"""Servicio público y casos de uso de `convenios` (nivel 3) [API 10], [MD 10].

`convenios` solo importa `core`, `auditoria`, `acceso`, `archivos`, `inicio`, `cargas`
y `parametros` por su servicio público (`import-linter`). Nunca importa `programacion`
ni niveles superiores [LT 5.1], [LT 5.3].
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date, timedelta

from sqlalchemy.orm import Session

from sgda.core.errores import NoEncontrado, SinPermiso
from sgda.core.paginacion import paginar
from sgda.core.seguridad import PERMISO_NEGADO, UsuarioActual, notificar_evento_seguridad
from sgda.core.tiempo import a_iso_utc, inicio_del_dia_local
from sgda.modulos.acceso import servicio as acceso_servicio
from sgda.modulos.convenios import dominio, repositorio
from sgda.modulos.convenios.esquemas import (
    FiltrosCambiosConvenio,
    FiltrosConvenios,
    FiltrosFestivos,
)
from sgda.modulos.convenios.modelos import (
    CambioConvenio,
    Convenio,
    CupoComida,
    FechaEspecial,
    Medico,
    ServicioMedico,
)
from sgda.modulos.parametros import servicio as parametros_servicio

_FAMILIAS_LECTURA = frozenset({"docencia", "hoteleria"})
_FAMILIAS_DOCENCIA = frozenset({"docencia"})

# --- Gancho entre niveles para uso de comidas [D1] ------------------------------

ProveedorUsoComidas = Callable[[Session, date, Sequence[int]], dict[int, dict[int, int]]]
_proveedor_uso_comidas: ProveedorUsoComidas | None = None


def registrar_proveedor_uso_comidas(funcion: ProveedorUsoComidas) -> None:
    """P7 (`consumos_medicos`, nivel 4) registra cómo obtener las comidas usadas por
    médico y franja en un mes en lote (`medico_id -> {franja_id: usadas}`) sin violar
    el orden de niveles [D1]."""
    global _proveedor_uso_comidas
    _proveedor_uso_comidas = funcion


def _obtener_uso_comidas(
    db: Session, mes: date, medico_ids: Sequence[int]
) -> dict[int, dict[int, int]]:
    if _proveedor_uso_comidas is None or not medico_ids:
        return {}
    return _proveedor_uso_comidas(db, mes, medico_ids)


# --- Helpers de autorización y serialización ------------------------------------


def _familia(usuario: UsuarioActual) -> str:
    return usuario.rol_base or usuario.rol


def _exigir_familia(usuario: UsuarioActual, familias: frozenset[str]) -> str:
    familia = _familia(usuario)
    if familia not in familias:
        notificar_evento_seguridad(usuario, PERMISO_NEGADO)
        raise SinPermiso()
    return familia


def _nombres_franjas(db: Session, fecha_referencia: date) -> dict[int, str]:
    franjas = parametros_servicio.obtener_franjas_del_dia(
        db, fecha_referencia, incluir_inactivas=True
    )
    return {int(f["id"]): str(f["nombre"]) for f in franjas}


def _serializar_convenio(
    convenio: Convenio,
    medico: Medico,
    servicio: ServicioMedico | None,
    cupos: list[CupoComida],
    fechas_especiales: list[FechaEspecial],
    nombres_franjas: dict[int, str],
    uso_medico: dict[int, int],
) -> dict:
    return {
        "id": convenio.id,
        "mes": dominio.formatear_mes(convenio.mes),
        "estado": convenio.estado,
        "tipo_menu": convenio.tipo_menu,
        "observaciones": convenio.observaciones,
        "version": convenio.version,
        "medico": {
            "id": medico.id,
            "documento": medico.documento,
            "nombre_completo": medico.nombre_completo,
        },
        "servicio_medico": (
            {"id": servicio.id, "nombre": servicio.nombre} if servicio is not None else None
        ),
        "cupos": [
            {
                "franja_id": c.franja_id,
                "franja_nombre": nombres_franjas.get(c.franja_id),
                "cantidad": c.cantidad,
                "usadas": int(uso_medico.get(c.franja_id, 0)),
            }
            for c in cupos
        ],
        "fechas_especiales": [
            {
                "fecha": fe.fecha.isoformat(),
                "franja_id": fe.franja_id,
                "franja_nombre": nombres_franjas.get(fe.franja_id),
            }
            for fe in fechas_especiales
        ],
    }


def _nombres_usuarios(db: Session, usuario_ids: Sequence[int]) -> dict[int, str | None]:
    if not usuario_ids:
        return {}
    resumenes = acceso_servicio.obtener_usuarios_resumen(db, set(usuario_ids))
    return {uid: str(info["nombre_completo"]) for uid, info in resumenes.items()}


def _serializar_cambio(
    cambio: CambioConvenio,
    nombres_usuarios: dict[int, str | None],
    *,
    convenio: Convenio | None = None,
    medico: Medico | None = None,
) -> dict:
    dato = {
        "id": cambio.id,
        "convenio_id": cambio.convenio_id,
        "en": a_iso_utc(cambio.en),
        "cambio": cambio.cambio,
        "antes": cambio.antes,
        "despues": cambio.despues,
        "origen": cambio.origen,
        "fila_carga_id": cambio.fila_carga_id,
        "usuario_id": cambio.usuario_id,
        "usuario_nombre": nombres_usuarios.get(cambio.usuario_id),
        "motivo": cambio.motivo,
    }
    if convenio is not None:
        dato["mes"] = dominio.formatear_mes(convenio.mes)
    if medico is not None:
        dato["medico"] = {
            "id": medico.id,
            "documento": medico.documento,
            "nombre_completo": medico.nombre_completo,
        }
    return dato


# --- Consultas públicas de API [API 10] -----------------------------------------


def listar_convenios(db: Session, usuario: UsuarioActual, filtros: FiltrosConvenios) -> dict:
    """`GET /convenios?mes=`: convenios del mes con cupos, uso y fechas especiales."""
    _exigir_familia(usuario, _FAMILIAS_LECTURA)
    mes = dominio.normalizar_mes(filtros.mes)
    consulta = repositorio.consulta_convenios(
        mes,
        estado=filtros.estado,
        servicio_medico_id=filtros.servicio_medico_id,
        tipo_menu=filtros.tipo_menu,
        q=filtros.q,
    )
    pagina = paginar(db, consulta, filtros)
    convenios: list[Convenio] = pagina.elementos
    if not convenios:
        return {
            "elementos": [],
            "total": pagina.total,
            "pagina": pagina.pagina,
            "tamano": pagina.tamano,
        }

    convenio_ids = [c.id for c in convenios]
    medico_ids = [c.medico_id for c in convenios]
    servicio_ids = [c.servicio_medico_id for c in convenios if c.servicio_medico_id is not None]

    medicos = repositorio.medicos_por_id(db, medico_ids)
    servicios = repositorio.servicios_por_id(db, servicio_ids)
    cupos_map = repositorio.cupos_por_convenios(db, convenio_ids)
    fechas_map = repositorio.fechas_especiales_por_convenios(db, convenio_ids)
    nombres_franjas = _nombres_franjas(db, mes)
    usos = _obtener_uso_comidas(db, mes, medico_ids)

    elementos = [
        _serializar_convenio(
            c,
            medicos[c.medico_id],
            servicios.get(c.servicio_medico_id) if c.servicio_medico_id is not None else None,
            cupos_map.get(c.id, []),
            fechas_map.get(c.id, []),
            nombres_franjas,
            usos.get(c.medico_id, {}),
        )
        for c in convenios
    ]
    return {
        "elementos": elementos,
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def obtener_convenio(db: Session, usuario: UsuarioActual, convenio_id: int) -> dict:
    """`GET /convenios/{id}`: detalle con cupos, uso, fechas especiales e historial."""
    _exigir_familia(usuario, _FAMILIAS_LECTURA)
    convenio = repositorio.obtener_convenio(db, convenio_id)
    if convenio is None:
        raise NoEncontrado("El convenio no existe.")

    medicos = repositorio.medicos_por_id(db, [convenio.medico_id])
    servicios = (
        repositorio.servicios_por_id(db, [convenio.servicio_medico_id])
        if convenio.servicio_medico_id is not None
        else {}
    )
    cupos = repositorio.cupos_por_convenios(db, [convenio.id]).get(convenio.id, [])
    fechas = repositorio.fechas_especiales_por_convenios(db, [convenio.id]).get(convenio.id, [])
    nombres_franjas = _nombres_franjas(db, convenio.mes)
    uso_medico = _obtener_uso_comidas(db, convenio.mes, [convenio.medico_id]).get(
        convenio.medico_id, {}
    )
    cambios = repositorio.cambios_de_convenio(db, convenio.id)

    nombres_usuarios = _nombres_usuarios(db, [ch.usuario_id for ch in cambios])
    detalle = _serializar_convenio(
        convenio,
        medicos[convenio.medico_id],
        servicios.get(convenio.servicio_medico_id)
        if convenio.servicio_medico_id is not None
        else None,
        cupos,
        fechas,
        nombres_franjas,
        uso_medico,
    )
    detalle["cambios"] = [_serializar_cambio(ch, nombres_usuarios) for ch in cambios]
    return detalle


def listar_cambios(db: Session, usuario: UsuarioActual, filtros: FiltrosCambiosConvenio) -> dict:
    """`GET /convenios/cambios`: historial filtrable de cambios (solo `docencia`)."""
    _exigir_familia(usuario, _FAMILIAS_DOCENCIA)
    mes = dominio.normalizar_mes(filtros.mes) if filtros.mes is not None else None
    assert filtros.desde is not None and filtros.hasta is not None
    desde_utc = inicio_del_dia_local(filtros.desde).replace(tzinfo=None)
    hasta_utc_exclusivo = inicio_del_dia_local(filtros.hasta + timedelta(days=1)).replace(
        tzinfo=None
    )

    consulta = repositorio.consulta_cambios_convenios(
        desde_utc=desde_utc,
        hasta_utc_exclusivo=hasta_utc_exclusivo,
        mes=mes,
        cambio=filtros.cambio,
        origen=filtros.origen,
        q=filtros.q,
    )
    pagina = paginar(db, consulta, filtros)
    cambios: list[CambioConvenio] = pagina.elementos
    if not cambios:
        return {
            "elementos": [],
            "total": pagina.total,
            "pagina": pagina.pagina,
            "tamano": pagina.tamano,
        }

    convenios = repositorio.convenios_por_id(db, [ch.convenio_id for ch in cambios])
    medicos = repositorio.medicos_por_id(db, [c.medico_id for c in convenios.values()])
    nombres_usuarios = _nombres_usuarios(db, [ch.usuario_id for ch in cambios])

    elementos = []
    for ch in cambios:
        conv = convenios.get(ch.convenio_id)
        med = medicos.get(conv.medico_id) if conv is not None else None
        elementos.append(_serializar_cambio(ch, nombres_usuarios, convenio=conv, medico=med))
    return {
        "elementos": elementos,
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def listar_servicios_medicos(db: Session, usuario: UsuarioActual) -> dict:
    """`GET /servicios-medicos`: catálogo de especialidades médicas (S-12)."""
    _exigir_familia(usuario, _FAMILIAS_LECTURA)
    servicios = repositorio.listar_servicios_medicos(db)
    return {"elementos": [{"id": s.id, "nombre": s.nombre} for s in servicios]}


def listar_festivos(db: Session, usuario: UsuarioActual, filtros: FiltrosFestivos) -> dict:
    """`GET /festivos?anio=`: festivos del año (activos por defecto)."""
    _exigir_familia(usuario, _FAMILIAS_LECTURA)
    festivos = repositorio.listar_festivos_anio(
        db, filtros.anio, incluir_inactivos=filtros.incluir_inactivos
    )
    return {
        "anio": filtros.anio,
        "elementos": [
            {
                "fecha": f.fecha.isoformat(),
                "nombre": f.nombre,
                "activo": f.activo,
                "registrado_por": f.registrado_por,
                "registrado_en": a_iso_utc(f.registrado_en),
            }
            for f in festivos
        ],
    }

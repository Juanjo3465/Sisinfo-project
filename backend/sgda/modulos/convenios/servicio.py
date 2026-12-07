"""Servicio público y casos de uso de `convenios` (nivel 3) [API 10], [MD 10].

`convenios` solo importa `core`, `auditoria`, `acceso`, `archivos`, `inicio`, `cargas`
y `parametros` por su servicio público (`import-linter`). Nunca importa `programacion`
ni niveles superiores [LT 5.1], [LT 5.3].
"""

from __future__ import annotations

import calendar
from collections.abc import Callable, Sequence
from datetime import date, timedelta

from sqlalchemy.orm import Session

from sgda.core import bitacora, eventos
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado, SinPermiso
from sgda.core.paginacion import paginar
from sgda.core.seguridad import (
    PERMISO_NEGADO,
    UsuarioActual,
    exigir_permiso,
    notificar_evento_seguridad,
)
from sgda.core.tiempo import a_iso_utc, ahora_utc, inicio_del_dia_local
from sgda.modulos.acceso import servicio as acceso_servicio
from sgda.modulos.convenios import dominio, repositorio
from sgda.modulos.convenios.esquemas import (
    ConvenioCrear,
    ConvenioEditar,
    CupoEntrada,
    FechaEspecialEntrada,
    FestivoCrear,
    FiltrosCambiosConvenio,
    FiltrosConvenios,
    FiltrosFestivos,
    MotivoEntrada,
)
from sgda.modulos.convenios.modelos import (
    CambioConvenio,
    Convenio,
    CupoComida,
    FechaEspecial,
    Festivo,
    Medico,
    ServicioMedico,
)
from sgda.modulos.parametros import servicio as parametros_servicio

_FAMILIAS_LECTURA = frozenset({"docencia", "hoteleria"})
_FAMILIAS_DOCENCIA = frozenset({"docencia"})
PERMISO_EDITAR = "convenios.editar"
PERMISO_FESTIVOS = "festivos.editar"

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


def _ultimo_dia_mes(mes: date) -> date:
    """Último día calendario del mes indicado (para consultas de vigencia y D2)."""
    return date(mes.year, mes.month, calendar.monthrange(mes.year, mes.month)[1])


def _validar_mes_no_en_periodo_aprobado(db: Session, mes: date) -> None:
    """Valida D2 sobre el rango completo del mes (inicio, mitad y fin de mes) para
    cubrir periodos mensuales, quincenales o especiales [D2]."""
    ultimo = _ultimo_dia_mes(mes)
    mitad = date(mes.year, mes.month, 15)
    for fecha_ref in (date(mes.year, mes.month, 1), mitad, ultimo):
        parametros_servicio.validar_fecha_no_en_periodo_aprobado(db, fecha_ref)


def _nombres_franjas(db: Session, franja_ids: Sequence[int]) -> dict[int, str]:
    """Resuelve nombres de franjas por id (incluye históricas o inactivas) [P2 §6]."""
    franjas = parametros_servicio.obtener_franjas_por_ids(db, franja_ids)
    return {int(fid): str(info["nombre"]) for fid, info in franjas.items()}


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
    franja_ids = [
        *[c.franja_id for lista in cupos_map.values() for c in lista],
        *[fe.franja_id for lista in fechas_map.values() for fe in lista],
    ]
    nombres_franjas = _nombres_franjas(db, franja_ids)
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
    franja_ids = [*(c.franja_id for c in cupos), *(fe.franja_id for fe in fechas)]
    nombres_franjas = _nombres_franjas(db, franja_ids)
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


# --- Helpers internos de escritura [guía P6 T2] ---------------------------------


def _instante_naive():
    return ahora_utc().replace(tzinfo=None)


def _limpiar_motivo(valor: str) -> str:
    motivo = valor.strip()
    if len(motivo) < 3:
        raise DatosInvalidos({"motivo": "El motivo es obligatorio (mínimo 3 caracteres)."})
    return motivo


def _franjas_medicos_activas(db: Session, mes: date) -> tuple[dict[int, str], int | None]:
    franjas = parametros_servicio.obtener_franjas_activas_en_rango(
        db, date(mes.year, mes.month, 1), _ultimo_dia_mes(mes), aplica_a="medicos"
    )
    validas = {int(f["id"]): str(f["nombre"]) for f in franjas}
    clave_defecto = dominio.normalizar_texto_sin_tildes(dominio.FRANJA_FECHA_ESPECIAL_POR_DEFECTO)
    por_defecto = next(
        (
            fid
            for fid, nombre in validas.items()
            if dominio.normalizar_texto_sin_tildes(nombre) == clave_defecto
        ),
        None,
    )
    return validas, por_defecto


def _validar_cupos(cupos: list[CupoEntrada], franjas_validas: dict[int, str]) -> dict[int, int]:
    resultado: dict[int, int] = {}
    for item in cupos:
        if item.franja_id in resultado:
            raise DatosInvalidos({"cupos": "No puede repetir la misma franja en los cupos."})
        if item.franja_id not in franjas_validas:
            raise DatosInvalidos(
                {"cupos": f"La franja {item.franja_id} no aplica a comidas de médicos."}
            )
        resultado[item.franja_id] = item.cantidad
    return resultado


def _validar_fechas_especiales(
    fechas: list[FechaEspecialEntrada],
    mes: date,
    festivos_activos: set[date],
    franjas_validas: dict[int, str],
    franja_por_defecto: int | None,
) -> set[tuple[date, int]]:
    resultado: set[tuple[date, int]] = set()
    for item in fechas:
        franja_id = item.franja_id if item.franja_id is not None else franja_por_defecto
        if franja_id is None or franja_id not in franjas_validas:
            raise DatosInvalidos(
                {"fechas_especiales": "La franja indicada para fecha especial no es válida."}
            )
        dominio.validar_fecha_especial(item.fecha, mes, festivos_activos)
        par = (item.fecha, franja_id)
        if par in resultado:
            raise DatosInvalidos(
                {"fechas_especiales": (f"Fecha especial duplicada para {item.fecha.isoformat()}.")}
            )
        resultado.add(par)
    return resultado


def _resolver_servicio_medico(
    db: Session,
    servicio_medico_id: int | None,
    servicio_medico_nombre: str | None,
) -> int | None:
    if servicio_medico_id is not None and servicio_medico_nombre is not None:
        raise DatosInvalidos(
            {"servicio_medico": ("Indique solo servicio_medico_id o servicio_medico, no ambos.")}
        )
    if servicio_medico_id is not None:
        srv = repositorio.obtener_servicio_medico(db, servicio_medico_id)
        if srv is None:
            raise DatosInvalidos({"servicio_medico_id": "La especialidad médica no existe."})
        return srv.id
    if servicio_medico_nombre is not None:
        if not servicio_medico_nombre.strip():
            return None
        nombre = dominio.normalizar_nombre_servicio(servicio_medico_nombre)
        existente = repositorio.obtener_servicio_medico_por_nombre(db, nombre)
        if existente is not None:
            return existente.id
        nuevo = ServicioMedico(nombre=nombre)
        db.add(nuevo)
        db.flush()
        return nuevo.id
    return None


def _snapshot_cupos(cupos: list[CupoComida]) -> dict[str, int]:
    return {str(c.franja_id): int(c.cantidad) for c in cupos if c.cantidad > 0}


def _snapshot_fechas(fechas: list[FechaEspecial]) -> list[dict]:
    return [
        {"fecha": fe.fecha.isoformat(), "franja_id": fe.franja_id}
        for fe in sorted(fechas, key=lambda x: (x.fecha, x.franja_id))
    ]


def _publicar_convenio_actualizado(db: Session, convenio: Convenio) -> None:
    """Publica `convenio_actualizado` solo con identificadores, `mes` y `fecha`
    (sin PII) [API 17]."""
    eventos.publicar(
        db,
        eventos.Evento.CONVENIO_ACTUALIZADO,
        {
            "convenio_id": convenio.id,
            "medico_id": convenio.medico_id,
            "mes": dominio.formatear_mes(convenio.mes),
            "fecha": convenio.mes.isoformat(),
        },
    )


def _serializar_festivo(festivo: Festivo) -> dict:
    return {
        "fecha": festivo.fecha.isoformat(),
        "nombre": festivo.nombre,
        "activo": festivo.activo,
        "registrado_por": festivo.registrado_por,
        "registrado_en": a_iso_utc(festivo.registrado_en),
    }


# --- Escrituras por formulario y festivos [API 10], [guía P6 T2] ----------------


def crear_convenio(db: Session, usuario: UsuarioActual, entrada: ConvenioCrear) -> dict:
    """`POST /convenios` (solo líder de Docencia, con `motivo` e idempotencia)."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    motivo = _limpiar_motivo(entrada.motivo)
    mes = dominio.normalizar_mes(entrada.mes)
    _validar_mes_no_en_periodo_aprobado(db, mes)

    documento = dominio.normalizar_documento(entrada.documento)
    nombre_completo = dominio.normalizar_nombre_completo(entrada.nombre_completo)

    franjas_validas, franja_defecto = _franjas_medicos_activas(db, mes)
    cupos_map = _validar_cupos(entrada.cupos, franjas_validas)
    festivos_activos = repositorio.fechas_festivos_activos_anio(db, mes.year)
    fechas_set = _validar_fechas_especiales(
        entrada.fechas_especiales, mes, festivos_activos, franjas_validas, franja_defecto
    )

    medico = repositorio.obtener_medico_por_documento(db, documento)
    if medico is None:
        medico = Medico(documento=documento, nombre_completo=nombre_completo)
        db.add(medico)
        db.flush()
    elif medico.nombre_completo != nombre_completo:
        nombre_anterior = medico.nombre_completo
        medico.nombre_completo = nombre_completo
        bitacora.registrar(
            db,
            usuario,
            "editar",
            tabla="medico",
            registro_id=medico.id,
            antes={"nombre_completo": nombre_anterior},
            despues={"nombre_completo": nombre_completo, "motivo": motivo},
        )

    existente = repositorio.obtener_convenio_medico_mes(db, medico.id, mes)
    if existente is not None:
        raise Conflicto(
            "Ya existe un convenio para ese médico en el mes indicado.",
            codigo=Codigos.YA_EXISTE,
        )

    servicio_id = _resolver_servicio_medico(db, entrada.servicio_medico_id, entrada.servicio_medico)
    observaciones = entrada.observaciones.strip() if entrada.observaciones else None

    convenio = Convenio(
        medico_id=medico.id,
        mes=mes,
        servicio_medico_id=servicio_id,
        tipo_menu=entrada.tipo_menu,
        observaciones=observaciones,
        estado="vigente",
    )
    db.add(convenio)
    db.flush()

    repositorio.sincronizar_cupos(db, convenio.id, cupos_map)
    repositorio.reemplazar_fechas_especiales(db, convenio.id, fechas_set)
    db.flush()

    ahora = _instante_naive()
    despues_cambio = {
        "mes": dominio.formatear_mes(mes),
        "estado": "vigente",
        "tipo_menu": convenio.tipo_menu,
        "servicio_medico_id": servicio_id,
        "cupos": {str(k): v for k, v in cupos_map.items() if v > 0},
        "fechas_especiales": [
            {"fecha": f.isoformat(), "franja_id": fid} for f, fid in sorted(fechas_set)
        ],
        "observaciones": observaciones,
    }
    db.add(
        CambioConvenio(
            convenio_id=convenio.id,
            en=ahora,
            cambio="creado",
            antes=None,
            despues=despues_cambio,
            origen="formulario",
            fila_carga_id=None,
            usuario_id=usuario.id,
            motivo=motivo,
        )
    )
    bitacora.registrar(
        db,
        usuario,
        "crear",
        tabla="convenio",
        registro_id=convenio.id,
        antes=None,
        despues={
            "medico_id": medico.id,
            "mes": dominio.formatear_mes(mes),
            "tipo_menu": convenio.tipo_menu,
            "estado": convenio.estado,
            "motivo": motivo,
        },
    )
    _publicar_convenio_actualizado(db, convenio)
    db.flush()
    return obtener_convenio(db, usuario, convenio.id)


def editar_convenio(
    db: Session, usuario: UsuarioActual, convenio_id: int, entrada: ConvenioEditar
) -> dict:
    """`PATCH /convenios/{id}` (solo líder de Docencia, `version` y `motivo`)."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    motivo = _limpiar_motivo(entrada.motivo)
    convenio = repositorio.bloquear_convenio(db, convenio_id)
    if convenio is None:
        raise NoEncontrado("El convenio no existe.")
    if convenio.version != entrada.version:
        raise Conflicto(
            "El convenio fue modificado por otra persona; recargue antes de guardar.",
            codigo=Codigos.CAMBIO_CONCURRENTE,
        )
    if convenio.estado == "terminado":
        raise Conflicto(
            "No se puede editar un convenio terminado.",
            codigo=Codigos.OPERACION_NO_PERMITIDA,
        )
    _validar_mes_no_en_periodo_aprobado(db, convenio.mes)

    campos = entrada.model_fields_set
    ahora = _instante_naive()
    cambios_registrados: list[tuple[str, dict | None, dict | None]] = []
    toco_tabla_convenio = False

    if "servicio_medico_id" in campos or "servicio_medico" in campos:
        nuevo_srv = _resolver_servicio_medico(
            db, entrada.servicio_medico_id, entrada.servicio_medico
        )
        if nuevo_srv != convenio.servicio_medico_id:
            cambios_registrados.append(
                (
                    "servicio",
                    {"servicio_medico_id": convenio.servicio_medico_id},
                    {"servicio_medico_id": nuevo_srv},
                )
            )
            convenio.servicio_medico_id = nuevo_srv
            toco_tabla_convenio = True

    if entrada.tipo_menu is not None and entrada.tipo_menu != convenio.tipo_menu:
        cambios_registrados.append(
            ("tipo_menu", {"tipo_menu": convenio.tipo_menu}, {"tipo_menu": entrada.tipo_menu})
        )
        convenio.tipo_menu = entrada.tipo_menu
        toco_tabla_convenio = True

    if "observaciones" in campos:
        nueva_obs = entrada.observaciones.strip() if entrada.observaciones else None
        if nueva_obs != convenio.observaciones:
            cambios_registrados.append(
                (
                    "observaciones",
                    {"observaciones": convenio.observaciones},
                    {"observaciones": nueva_obs},
                )
            )
            convenio.observaciones = nueva_obs
            toco_tabla_convenio = True

    if entrada.cupos is not None or entrada.fechas_especiales is not None:
        franjas_validas, franja_defecto = _franjas_medicos_activas(db, convenio.mes)
        if entrada.cupos is not None:
            cupos_antes = _snapshot_cupos(
                repositorio.cupos_por_convenios(db, [convenio.id]).get(convenio.id, [])
            )
            cupos_map = _validar_cupos(entrada.cupos, franjas_validas)
            cupos_despues = {str(k): v for k, v in cupos_map.items() if v > 0}
            if cupos_despues != cupos_antes:
                repositorio.sincronizar_cupos(db, convenio.id, cupos_map)
                cambios_registrados.append(("cupos", cupos_antes, cupos_despues))

        if entrada.fechas_especiales is not None:
            fechas_antes = _snapshot_fechas(
                repositorio.fechas_especiales_por_convenios(db, [convenio.id]).get(convenio.id, [])
            )
            festivos_activos = repositorio.fechas_festivos_activos_anio(db, convenio.mes.year)
            fechas_set = _validar_fechas_especiales(
                entrada.fechas_especiales,
                convenio.mes,
                festivos_activos,
                franjas_validas,
                franja_defecto,
            )
            fechas_despues = [
                {"fecha": f.isoformat(), "franja_id": fid} for f, fid in sorted(fechas_set)
            ]
            if fechas_despues != fechas_antes:
                repositorio.reemplazar_fechas_especiales(db, convenio.id, fechas_set)
                cambios_registrados.append(
                    (
                        "fechas_especiales",
                        {"fechas_especiales": fechas_antes},
                        {"fechas_especiales": fechas_despues},
                    )
                )

    if cambios_registrados:
        if not toco_tabla_convenio:
            # Si solo cambiaron tablas hijas (`cupo_comida`/`fecha_especial`), avanzar
            # `version` explícitamente para proteger la concurrencia optimista.
            convenio.version += 1
        for tipo_cambio, antes, despues in cambios_registrados:
            db.add(
                CambioConvenio(
                    convenio_id=convenio.id,
                    en=ahora,
                    cambio=tipo_cambio,
                    antes=antes,
                    despues=despues,
                    origen="formulario",
                    fila_carga_id=None,
                    usuario_id=usuario.id,
                    motivo=motivo,
                )
            )
        bitacora.registrar(
            db,
            usuario,
            "editar",
            tabla="convenio",
            registro_id=convenio.id,
            antes={tipo: antes for tipo, antes, _ in cambios_registrados},
            despues={
                **{tipo: despues for tipo, _, despues in cambios_registrados},
                "motivo": motivo,
            },
        )
        _publicar_convenio_actualizado(db, convenio)
        db.flush()

    return obtener_convenio(db, usuario, convenio.id)


def terminar_convenio(
    db: Session, usuario: UsuarioActual, convenio_id: int, entrada: MotivoEntrada
) -> dict:
    """`POST /convenios/{id}/terminar` (solo líder de Docencia, `FOR UPDATE`, sin DELETE)."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    motivo = _limpiar_motivo(entrada.motivo)
    convenio = repositorio.bloquear_convenio(db, convenio_id)
    if convenio is None:
        raise NoEncontrado("El convenio no existe.")
    _validar_mes_no_en_periodo_aprobado(db, convenio.mes)
    if convenio.estado == "terminado":
        raise Conflicto(
            "El convenio ya se encuentra terminado.",
            codigo=Codigos.OPERACION_NO_PERMITIDA,
        )

    convenio.estado = "terminado"
    ahora = _instante_naive()
    db.add(
        CambioConvenio(
            convenio_id=convenio.id,
            en=ahora,
            cambio="terminado",
            antes={"estado": "vigente"},
            despues={"estado": "terminado"},
            origen="formulario",
            fila_carga_id=None,
            usuario_id=usuario.id,
            motivo=motivo,
        )
    )
    bitacora.registrar(
        db,
        usuario,
        "terminar",
        tabla="convenio",
        registro_id=convenio.id,
        antes={"estado": "vigente"},
        despues={"estado": "terminado", "motivo": motivo},
    )
    _publicar_convenio_actualizado(db, convenio)
    db.flush()
    return obtener_convenio(db, usuario, convenio.id)


def guardar_festivo(db: Session, usuario: UsuarioActual, entrada: FestivoCrear) -> dict:
    """`POST /festivos` (solo líder de Docencia): crea, reactiva o corrige el nombre de
    un festivo en `fecha` fija (nunca cambia `fecha`, bloquea en periodo aprobado) [D2, D3]."""
    exigir_permiso(usuario, PERMISO_FESTIVOS)
    motivo = _limpiar_motivo(entrada.motivo)
    nombre = entrada.nombre.strip()
    if len(nombre) < 2:
        raise DatosInvalidos({"nombre": "El nombre del festivo es obligatorio."})
    parametros_servicio.validar_fecha_no_en_periodo_aprobado(db, entrada.fecha)

    ahora = _instante_naive()
    existente = repositorio.bloquear_festivo(db, entrada.fecha)
    if existente is not None and existente.activo and existente.nombre == nombre:
        # Sin cambios efectivos: evitar duplicar bitácora o evento innecesario.
        return _serializar_festivo(existente)
    if existente is None:
        festivo = Festivo(
            fecha=entrada.fecha,
            nombre=nombre,
            activo=True,
            registrado_por=usuario.id,
            registrado_en=ahora,
        )
        db.add(festivo)
        accion = "crear"
        antes = None
    else:
        antes = {
            "fecha": existente.fecha.isoformat(),
            "nombre": existente.nombre,
            "activo": existente.activo,
        }
        existente.nombre = nombre
        existente.activo = True
        existente.registrado_por = usuario.id
        existente.registrado_en = ahora
        festivo = existente
        accion = "editar"

    bitacora.registrar(
        db,
        usuario,
        accion,
        tabla="festivo",
        registro_id=None,
        antes=antes,
        despues={
            "fecha": festivo.fecha.isoformat(),
            "nombre": festivo.nombre,
            "activo": True,
            "motivo": motivo,
        },
    )
    eventos.publicar(
        db,
        eventos.Evento.CONVENIO_ACTUALIZADO,
        {
            "mes": dominio.formatear_mes(festivo.fecha),
            "fecha": festivo.fecha.isoformat(),
            "es_festivo": True,
        },
    )
    db.flush()
    return _serializar_festivo(festivo)


def deshabilitar_festivo(
    db: Session, usuario: UsuarioActual, fecha: date, entrada: MotivoEntrada
) -> dict:
    """`POST /festivos/{fecha}/deshabilitar` (solo líder de Docencia): marca `activo = False`
    sin `DELETE`, bloqueando si la fecha cae en un periodo aprobado [D2, D3]."""
    exigir_permiso(usuario, PERMISO_FESTIVOS)
    motivo = _limpiar_motivo(entrada.motivo)
    parametros_servicio.validar_fecha_no_en_periodo_aprobado(db, fecha)

    festivo = repositorio.bloquear_festivo(db, fecha)
    if festivo is None:
        raise NoEncontrado("El festivo no existe.")
    if not festivo.activo:
        raise Conflicto(
            "El festivo ya está deshabilitado.",
            codigo=Codigos.OPERACION_NO_PERMITIDA,
        )

    usos = repositorio.contar_convenios_vigentes_con_fecha_especial(db, fecha)
    if usos > 0:
        raise Conflicto(
            f"No se puede deshabilitar el festivo porque {usos} convenio(s) vigente(s) "
            "tienen registrada esa fecha especial.",
            codigo=Codigos.OPERACION_NO_PERMITIDA,
        )

    antes = {"fecha": festivo.fecha.isoformat(), "nombre": festivo.nombre, "activo": True}
    festivo.activo = False
    festivo.registrado_por = usuario.id
    festivo.registrado_en = _instante_naive()

    bitacora.registrar(
        db,
        usuario,
        "deshabilitar",
        tabla="festivo",
        registro_id=None,
        antes=antes,
        despues={
            "fecha": festivo.fecha.isoformat(),
            "nombre": festivo.nombre,
            "activo": False,
            "motivo": motivo,
        },
    )
    eventos.publicar(
        db,
        eventos.Evento.CONVENIO_ACTUALIZADO,
        {
            "mes": dominio.formatear_mes(festivo.fecha),
            "fecha": festivo.fecha.isoformat(),
            "es_festivo": True,
        },
    )
    db.flush()
    return _serializar_festivo(festivo)


# --- Contrato interno público para P7 (`consumos_medicos`) [guía P6 §6] ---------


def obtener_convenio_mes(db: Session, medico_id: int, mes: date) -> dict | None:
    """Devuelve el convenio del médico para `mes` (con cupos y fechas especiales) para
    que P7 evalúe el estado frente al convenio sin importar `convenios.modelos`."""
    mes_norm = dominio.normalizar_mes(mes)
    convenio = repositorio.obtener_convenio_medico_mes(db, medico_id, mes_norm)
    if convenio is None:
        return None
    cupos = {
        c.franja_id: int(c.cantidad)
        for c in repositorio.cupos_por_convenios(db, [convenio.id]).get(convenio.id, [])
    }
    fechas_especiales = [
        (fe.fecha, fe.franja_id)
        for fe in repositorio.fechas_especiales_por_convenios(db, [convenio.id]).get(
            convenio.id, []
        )
    ]
    return {
        "id": convenio.id,
        "medico_id": convenio.medico_id,
        "mes": convenio.mes,
        "estado": convenio.estado,
        "tipo_menu": convenio.tipo_menu,
        "servicio_medico_id": convenio.servicio_medico_id,
        "cupos": cupos,
        "fechas_especiales": fechas_especiales,
    }


def es_dia_habil(db: Session, fecha: date) -> bool:
    """Verdadero si `fecha` es lunes a viernes y no es un festivo activo en BD [MD 10]."""
    if fecha.weekday() >= 5:
        return False
    return not repositorio.es_festivo_activo(db, fecha)


def buscar_medico_por_documento(db: Session, documento: str) -> dict | None:
    """Busca un médico por su número de documento exacto como texto [MD 10]."""
    doc = documento.strip() if isinstance(documento, str) else ""
    if not doc:
        return None
    medico = repositorio.obtener_medico_por_documento(db, doc)
    if medico is None:
        return None
    return {
        "id": medico.id,
        "documento": medico.documento,
        "nombre_completo": medico.nombre_completo,
    }


def buscar_medicos(db: Session, q: str | None = None, *, limite: int | None = 50) -> list[dict]:
    """Busca médicos por nombre o documento en el catálogo único de `convenios` [D4 P7]."""
    medicos = repositorio.buscar_medicos(db, q, limite=limite)
    return [
        {
            "id": m.id,
            "documento": m.documento,
            "nombre_completo": m.nombre_completo,
        }
        for m in medicos
    ]


def obtener_medicos_por_ids(db: Session, medico_ids: Sequence[int]) -> dict[int, dict]:
    """Resuelve médicos en lote por id para listados de P7 sin importar `convenios.modelos`."""
    medicos = repositorio.medicos_por_id(db, medico_ids)
    return {
        mid: {
            "id": m.id,
            "documento": m.documento,
            "nombre_completo": m.nombre_completo,
        }
        for mid, m in medicos.items()
    }


def obtener_convenios_mes_por_medicos(
    db: Session, mes: date, medico_ids: Sequence[int]
) -> dict[int, dict]:
    """Resuelve en lote los convenios del mes (cupos y fechas especiales) para `medico_ids`."""
    if not medico_ids:
        return {}
    mes_norm = dominio.normalizar_mes(mes)
    convenios = repositorio.convenios_mes_por_medicos(db, mes_norm, medico_ids)
    if not convenios:
        return {}
    conv_ids = [c.id for c in convenios.values()]
    cupos_map = repositorio.cupos_por_convenios(db, conv_ids)
    fechas_map = repositorio.fechas_especiales_por_convenios(db, conv_ids)
    servicios_ids = [c.servicio_medico_id for c in convenios.values() if c.servicio_medico_id]
    servicios = repositorio.servicios_por_id(db, servicios_ids)
    resultado: dict[int, dict] = {}
    for mid, c in convenios.items():
        srv = servicios.get(c.servicio_medico_id) if c.servicio_medico_id is not None else None
        resultado[mid] = {
            "id": c.id,
            "medico_id": c.medico_id,
            "mes": c.mes,
            "estado": c.estado,
            "tipo_menu": c.tipo_menu,
            "servicio_medico_id": c.servicio_medico_id,
            "servicio_medico_nombre": srv.nombre if srv is not None else None,
            "cupos": {cu.franja_id: int(cu.cantidad) for cu in cupos_map.get(c.id, [])},
            "fechas_especiales": [(fe.fecha, fe.franja_id) for fe in fechas_map.get(c.id, [])],
        }
    return resultado


def obtener_festivos_mes(db: Session, mes: date) -> set[date]:
    """Fechas de festivos activos del mes indicado (para recálculo y conteos hábiles en P7)."""
    mes_norm = dominio.normalizar_mes(mes)
    return repositorio.fechas_festivos_activos_en_rango(db, mes_norm, _ultimo_dia_mes(mes_norm))


def obtener_festivos_en_rango(db: Session, desde: date, hasta: date) -> set[date]:
    """Fechas de festivos activos dentro de `[desde, hasta]`."""
    return repositorio.fechas_festivos_activos_en_rango(db, desde, hasta)

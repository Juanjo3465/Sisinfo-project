"""Casos de uso y consultas públicas de `consumos_medicos` (nivel 4) [API 11], [MD 11].

`consumos_medicos` solo importa `core`, `auditoria`, `acceso`, `cargas`, `parametros`
y `convenios` por su servicio público (`import-linter`). Nunca importa `programacion`,
`peticiones`, `envios`, `cierre`, `liquidacion` ni `reportes` [LT 5.1], [LT 5.3].
"""

from __future__ import annotations

import calendar
from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy.exc import IntegrityError, NoResultFound
from sqlalchemy.orm import Session

from sgda.core import eventos
from sgda.core.concurrencia import bloquear, mensaje_conflicto
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado, SinPermiso
from sgda.core.paginacion import paginar
from sgda.core.seguridad import (
    PERMISO_NEGADO,
    UsuarioActual,
    exigir_permiso,
    notificar_evento_seguridad,
)
from sgda.core.tiempo import a_iso_utc, ahora_utc, fecha_local
from sgda.modulos.acceso import servicio as acceso_servicio
from sgda.modulos.auditoria import servicio as auditoria_servicio
from sgda.modulos.consumos_medicos import dominio, repositorio
from sgda.modulos.consumos_medicos.esquemas import (
    ComidaMedicoCrear,
    ComidaMedicoEditar,
    FiltrosComidas,
    FiltrosComidasMedico,
    FiltrosMarcaciones,
    FiltrosMedicos,
)
from sgda.modulos.consumos_medicos.modelos import CambioComida, ComidaMedico, Marcacion
from sgda.modulos.convenios import servicio as convenios_servicio
from sgda.modulos.parametros import servicio as parametros_servicio

PERMISO_REGISTRAR = "comidas_medicos.registrar"
PERMISO_LECTURA_DOCENCIA = "convenios.cargar"


# --- Helpers internos -----------------------------------------------------------


def _instante_naive():
    return ahora_utc().replace(tzinfo=None)


def _primer_dia_mes(fecha: date) -> date:
    return date(fecha.year, fecha.month, 1)


def _ultimo_dia_mes(mes: date) -> date:
    return date(mes.year, mes.month, calendar.monthrange(mes.year, mes.month)[1])


def _parsear_mes_opcional(valor: str | None) -> date:
    if not valor:
        hoy = fecha_local(ahora_utc())
        return date(hoy.year, hoy.month, 1)
    texto = valor.strip()
    partes = texto.split("-")
    if len(partes) in (2, 3):
        try:
            anio = int(partes[0])
            mes = int(partes[1])
            if 2000 <= anio <= 2100 and 1 <= mes <= 12:
                return date(anio, mes, 1)
        except ValueError:
            pass
    raise DatosInvalidos({"mes": "El mes debe tener el formato AAAA-MM (por ejemplo, 2026-12)."})


def _exigir_algun_permiso(usuario: UsuarioActual, permisos: tuple[str, ...]) -> None:
    if any(p in usuario.permisos for p in permisos):
        return
    notificar_evento_seguridad(usuario, PERMISO_NEGADO)
    raise SinPermiso()


def _limpiar_motivo(valor: str) -> str:
    motivo = valor.strip()
    if len(motivo) < 3:
        raise DatosInvalidos({"motivo": "El motivo es obligatorio (mínimo 3 caracteres)."})
    return motivo


def _obtener_franja_para_fecha(db: Session, franja_id: int, fecha: date) -> dict[str, Any]:
    """Obtiene la franja activa y vigente para `fecha` y valida que aplique a médicos [CL-07]."""
    franjas_dia = parametros_servicio.obtener_franjas_del_dia(db, fecha)
    franja = next((f for f in franjas_dia if int(f["id"]) == franja_id), None)
    dominio.exigir_franja_de_medicos(franja)
    assert franja is not None
    return franja


def _publicar_evento_comida(db: Session, nombre_evento: str, comida: ComidaMedico) -> None:
    """Publica `COMIDA_REGISTRADA` o `COMIDA_MODIFICADA` solo con IDs (sin PII) [LT 11.5]."""
    eventos.publicar(
        db,
        nombre_evento,
        {
            "comida_medico_id": comida.id,
            "medico_id": comida.medico_id,
            "fecha": comida.fecha.isoformat(),
            "franja_id": comida.franja_id,
            "liquidable": bool(comida.liquidable),
        },
    )


def _conflicto_comida_duplicada(
    db: Session, medico_id: int, fecha: date, franja_id: int
) -> Conflicto:
    existente = repositorio.obtener_comida_por_clave(db, medico_id, fecha, franja_id)
    if existente is not None:
        resumen = acceso_servicio.obtener_usuario_resumen(db, existente.registrada_por)
        quien = resumen["nombre_completo"] if resumen else f"usuario #{existente.registrada_por}"
        mensaje = mensaje_conflicto(
            "Esta comida", quien, existente.registrada_en, accion="registrada"
        )
    else:
        mensaje = "Ya existe una comida registrada para ese médico en la misma fecha y franja."
    return Conflicto(mensaje, codigo=Codigos.YA_EXISTE)


def _recalcular_mes_medico(
    db: Session,
    medico_id: int,
    mes: date,
    *,
    excluir_evento_id: int | None = None,
) -> list[ComidaMedico]:
    """Recalcula `estado_convenio` y `convenio_id` de todas las comidas del `(medico_id, mes)`
    en periodos editables (excluye `aprobado` y `cerrando`), en orden determinista
    `(fecha ASC, id ASC)` y respetando `ORDEN_BLOQUEO` (`periodo -> registros`) [CL-05].

    Publica `COMIDA_MODIFICADA` para las comidas cuyo estado/convenio cambió (salvo
    `excluir_evento_id`, cuyo evento ya lo publica el caso de uso llamador).
    """
    desde = _primer_dia_mes(mes)
    hasta = _ultimo_dia_mes(mes)
    # 1. Bloquear los periodos del mes en orden determinista por ID antes de tocar
    # `comida_medico` para cumplir `ORDEN_BLOQUEO` (`periodo -> registros`) [CL-05].
    periodos_mes = parametros_servicio.bloquear_periodos_en_rango(db, desde, hasta)

    def _estado_periodo(fecha: date) -> str | None:
        for p in periodos_mes:
            if p.desde <= fecha <= p.hasta:
                return p.estado
        return None

    # 2. Leer las comidas del mes sin lock para separar congeladas (`aprobado`/`cerrando`)
    # de editables y calcular `usadas_iniciales` sin bloquear filas congeladas.
    comidas_mes = repositorio.comidas_de_medico_en_rango(
        db, medico_id, desde, hasta, bloquear=False
    )
    if not comidas_mes:
        return []

    elegibles_ids: list[int] = []
    congeladas: list[ComidaMedico] = []
    for c in comidas_mes:
        if _estado_periodo(c.fecha) in ("aprobado", "cerrando"):
            congeladas.append(c)
        else:
            elegibles_ids.append(c.id)

    if not elegibles_ids:
        return []

    convenio = convenios_servicio.obtener_convenio_mes(db, medico_id, desde)
    festivos = convenios_servicio.obtener_festivos_mes(db, desde)

    # 3. Calcular `usadas_iniciales` desde las comidas congeladas (aprobado/cerrando) que
    # ya consumieron cupo, y bloquear únicamente las comidas elegibles.
    usadas_iniciales: dict[int, int] = {}
    for c in congeladas:
        if c.estado_convenio != "dentro":
            continue
        es_habil_c = c.fecha.weekday() < 5 and c.fecha not in festivos
        if es_habil_c or not dominio.FECHAS_ESPECIALES_SE_SUMAN_AL_CUPO:
            usadas_iniciales[c.franja_id] = usadas_iniciales.get(c.franja_id, 0) + 1

    elegibles = repositorio.comidas_por_ids(db, elegibles_ids, bloquear=True)
    datos_elegibles = [{"id": c.id, "fecha": c.fecha, "franja_id": c.franja_id} for c in elegibles]
    recalculados = {
        cid: (est, conv_id)
        for cid, est, conv_id in dominio.recalcular_estados_mes(
            datos_elegibles,
            convenio,
            festivos,
            usadas_iniciales=usadas_iniciales,
        )
    }

    modificadas: list[ComidaMedico] = []
    for c in elegibles:
        nuevo_estado, nuevo_conv_id = recalculados[c.id]
        if c.estado_convenio != nuevo_estado or c.convenio_id != nuevo_conv_id:
            c.estado_convenio = nuevo_estado
            c.convenio_id = nuevo_conv_id
            modificadas.append(c)

    if modificadas:
        db.flush()
        for c in modificadas:
            db.refresh(c)
            if c.id != excluir_evento_id:
                _publicar_evento_comida(db, eventos.Evento.COMIDA_MODIFICADA, c)

    return modificadas


def recalcular_comidas_mes(db: Session, mes: date, *, medico_id: int | None = None) -> int:
    """Recalcula `estado_convenio` y `convenio_id` de las comidas del mes en periodos no
    aprobados (`abierto` o `en_revision`). Si `medico_id` es `None` (ej. cambio de festivo),
    recalcula todos los médicos con comidas en ese mes [CL-05]. Idempotente."""
    inicio = _primer_dia_mes(mes)
    fin = _ultimo_dia_mes(inicio)
    medico_ids = (
        [medico_id]
        if medico_id is not None
        else repositorio.medicos_con_comidas_en_rango(db, inicio, fin)
    )
    total_modificadas = 0
    for mid in medico_ids:
        total_modificadas += len(_recalcular_mes_medico(db, mid, inicio))
    return total_modificadas


def _nombres_usuarios(db: Session, usuario_ids: Sequence[int]) -> dict[int, str]:
    if not usuario_ids:
        return {}
    resumenes = acceso_servicio.obtener_usuarios_resumen(db, set(usuario_ids))
    return {uid: str(info["nombre_completo"]) for uid, info in resumenes.items()}


def _serializar_comida(
    comida: ComidaMedico,
    medicos: dict[int, dict],
    franjas: dict[int, dict],
    items: dict[int, dict],
    marcaciones: dict[int, Marcacion],
    usuarios: dict[int, str],
) -> dict[str, Any]:
    medico = medicos.get(comida.medico_id)
    franja = franjas.get(comida.franja_id)
    item = items.get(comida.menu_dieta_id)
    marcacion = marcaciones.get(comida.marcacion_id) if comida.marcacion_id is not None else None
    return {
        "id": comida.id,
        "medico_id": comida.medico_id,
        "medico": (
            {
                "id": medico["id"],
                "documento": medico["documento"],
                "nombre_completo": medico["nombre_completo"],
            }
            if medico is not None
            else None
        ),
        "fecha": comida.fecha.isoformat(),
        "franja_id": comida.franja_id,
        "franja_nombre": franja["nombre"] if franja is not None else None,
        "menu_dieta_id": comida.menu_dieta_id,
        "menu_dieta_nombre": item["nombre"] if item is not None else None,
        "menu_de_convenio": bool(comida.menu_de_convenio),
        "origen": comida.origen,
        "fila_carga_id": comida.fila_carga_id,
        "convenio_id": comida.convenio_id,
        "estado_convenio": comida.estado_convenio,
        "marcacion_id": comida.marcacion_id,
        "con_marcacion": comida.marcacion_id is not None,
        "marcacion": (
            {
                "id": marcacion.id,
                "marcada_en": a_iso_utc(marcacion.marcada_en),
                "fecha": marcacion.fecha.isoformat(),
                "franja_id": marcacion.franja_id,
            }
            if marcacion is not None
            else None
        ),
        "anulada": bool(comida.anulada),
        "liquidable": bool(comida.liquidable),
        "registrada_por": comida.registrada_por,
        "registrada_por_nombre": usuarios.get(comida.registrada_por),
        "registrada_en": a_iso_utc(comida.registrada_en),
        "version": comida.version,
    }


def _serializar_cambio(cambio: CambioComida, usuarios: dict[int, str]) -> dict[str, Any]:
    return {
        "id": cambio.id,
        "en": a_iso_utc(cambio.en),
        "campo": cambio.campo,
        "valor_anterior": cambio.valor_anterior,
        "valor_nuevo": cambio.valor_nuevo,
        "motivo": cambio.motivo,
        "usuario_id": cambio.usuario_id,
        "usuario_nombre": usuarios.get(cambio.usuario_id),
    }


def _enriquecer_comidas(db: Session, comidas: list[ComidaMedico]) -> list[dict[str, Any]]:
    if not comidas:
        return []
    medicos = convenios_servicio.obtener_medicos_por_ids(db, [c.medico_id for c in comidas])
    franjas = parametros_servicio.obtener_franjas_por_ids(db, [c.franja_id for c in comidas])
    items = parametros_servicio.obtener_items_por_ids(db, [c.menu_dieta_id for c in comidas])
    marcacion_ids = [c.marcacion_id for c in comidas if c.marcacion_id is not None]
    marcaciones = repositorio.marcaciones_por_ids(db, marcacion_ids)
    usuarios = _nombres_usuarios(db, [c.registrada_por for c in comidas])
    return [_serializar_comida(c, medicos, franjas, items, marcaciones, usuarios) for c in comidas]


# --- Consultas públicas de API [API 11] -----------------------------------------


def buscar_medicos(db: Session, usuario: UsuarioActual, filtros: FiltrosMedicos) -> dict:
    """`GET /medicos?q=`: busca médicos en el catálogo único de P6 y los enriquece con su
    convenio del mes, tipo de menú y comidas usadas de cada cupo [API 11, D4]."""
    _exigir_algun_permiso(usuario, (PERMISO_REGISTRAR, PERMISO_LECTURA_DOCENCIA))
    mes = _parsear_mes_opcional(filtros.mes)
    medicos = convenios_servicio.buscar_medicos(db, filtros.q, limite=filtros.limite)
    if not medicos:
        return {"mes": f"{mes.year:04d}-{mes.month:02d}", "elementos": []}

    medico_ids = [int(m["id"]) for m in medicos]
    convenios_map = convenios_servicio.obtener_convenios_mes_por_medicos(db, mes, medico_ids)
    festivos = convenios_servicio.obtener_festivos_mes(db, mes)
    usos_map = repositorio.comidas_habiles_usadas_por_medicos(
        db, mes, _ultimo_dia_mes(mes), medico_ids, festivos
    )

    franja_ids: set[int] = set()
    for conv in convenios_map.values():
        franja_ids.update(conv["cupos"].keys())
        franja_ids.update(fid for _, fid in conv["fechas_especiales"])
    franjas_map = parametros_servicio.obtener_franjas_por_ids(db, franja_ids)

    elementos: list[dict[str, Any]] = []
    for med in medicos:
        mid = int(med["id"])
        conv = convenios_map.get(mid)
        usos_med = usos_map.get(mid, {})
        if conv is not None:
            cupos_salida = [
                {
                    "franja_id": fid,
                    "franja_nombre": franjas_map.get(fid, {}).get("nombre"),
                    "cantidad": cant,
                    "usadas": int(usos_med.get(fid, 0)),
                    "restantes": max(0, cant - int(usos_med.get(fid, 0))),
                }
                for fid, cant in sorted(conv["cupos"].items())
            ]
            convenio_salida = {
                "id": conv["id"],
                "mes": f"{mes.year:04d}-{mes.month:02d}",
                "estado": conv["estado"],
                "tipo_menu": conv["tipo_menu"],
                "servicio_medico_nombre": conv.get("servicio_medico_nombre"),
                "cupos": cupos_salida,
                "fechas_especiales": [
                    {
                        "fecha": f.isoformat(),
                        "franja_id": fid,
                        "franja_nombre": franjas_map.get(fid, {}).get("nombre"),
                    }
                    for f, fid in conv["fechas_especiales"]
                ],
            }
        else:
            convenio_salida = None

        elementos.append(
            {
                "id": mid,
                "documento": med["documento"],
                "nombre_completo": med["nombre_completo"],
                "convenio": convenio_salida,
            }
        )

    return {"mes": f"{mes.year:04d}-{mes.month:02d}", "elementos": elementos}


def listar_comidas(db: Session, usuario: UsuarioActual, filtros: FiltrosComidas) -> dict:
    """`GET /comidas-medicos`: lista filtrable y paginada de comidas de médicos [API 11]."""
    exigir_permiso(usuario, PERMISO_REGISTRAR)
    assert filtros.desde is not None and filtros.hasta is not None

    medico_ids_q: list[int] | None = None
    if filtros.q and filtros.q.strip():
        encontrados = convenios_servicio.buscar_medicos(db, filtros.q, limite=None)
        if not encontrados:
            return {
                "elementos": [],
                "total": 0,
                "pagina": filtros.pagina,
                "tamano": filtros.tamano,
            }
        medico_ids_q = [int(m["id"]) for m in encontrados]

    consulta = repositorio.consulta_comidas(
        filtros.desde,
        filtros.hasta,
        medico_id=filtros.medico_id,
        medico_ids=medico_ids_q,
        franja_id=filtros.franja_id,
        origen=filtros.origen,
        estado_convenio=filtros.estado_convenio,
        menu_de_convenio=filtros.menu_de_convenio,
        con_marcacion=filtros.con_marcacion,
        liquidable=filtros.liquidable,
    )
    pagina = paginar(db, consulta, filtros)
    return {
        "elementos": _enriquecer_comidas(db, pagina.elementos),
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def obtener_comida(db: Session, usuario: UsuarioActual, comida_id: int) -> dict:
    """`GET /comidas-medicos/{id}`: detalle con su marcación y sus cambios [API 11]."""
    exigir_permiso(usuario, PERMISO_REGISTRAR)
    comida = repositorio.obtener_comida(db, comida_id)
    if comida is None:
        raise NoEncontrado("La comida de médico no existe.")

    detalle = _enriquecer_comidas(db, [comida])[0]
    cambios = repositorio.cambios_de_comida(db, comida.id)
    usuarios_cambios = _nombres_usuarios(db, [ch.usuario_id for ch in cambios])
    detalle["cambios"] = [_serializar_cambio(ch, usuarios_cambios) for ch in cambios]
    return detalle


def listar_comidas_de_medico(
    db: Session, usuario: UsuarioActual, medico_id: int, filtros: FiltrosComidasMedico
) -> dict:
    """`GET /medicos/{id}/comidas`: historial de consumo del médico frente a su convenio
    (Hotelería y Docencia) [API 11]."""
    _exigir_algun_permiso(usuario, (PERMISO_REGISTRAR, PERMISO_LECTURA_DOCENCIA))
    assert filtros.desde is not None and filtros.hasta is not None

    medico = convenios_servicio.obtener_medicos_por_ids(db, [medico_id]).get(medico_id)
    if medico is None:
        raise NoEncontrado("El médico no existe.")

    consulta = repositorio.consulta_comidas(
        filtros.desde,
        filtros.hasta,
        medico_id=medico_id,
        origen=filtros.origen,
    )
    pagina = paginar(db, consulta, filtros)

    mes_ref = _primer_dia_mes(filtros.hasta)
    convenio = convenios_servicio.obtener_convenio_mes(db, medico_id, mes_ref)
    festivos = convenios_servicio.obtener_festivos_mes(db, mes_ref)
    usos = repositorio.comidas_habiles_usadas_por_medicos(
        db, mes_ref, _ultimo_dia_mes(mes_ref), [medico_id], festivos
    ).get(medico_id, {})

    convenio_resumen = None
    if convenio is not None:
        franjas_map = parametros_servicio.obtener_franjas_por_ids(
            db, list(convenio["cupos"].keys())
        )
        convenio_resumen = {
            "id": convenio["id"],
            "mes": f"{mes_ref.year:04d}-{mes_ref.month:02d}",
            "estado": convenio["estado"],
            "tipo_menu": convenio["tipo_menu"],
            "cupos": [
                {
                    "franja_id": fid,
                    "franja_nombre": franjas_map.get(fid, {}).get("nombre"),
                    "cantidad": cant,
                    "usadas": int(usos.get(fid, 0)),
                }
                for fid, cant in sorted(convenio["cupos"].items())
            ],
        }

    return {
        "medico": medico,
        "convenio": convenio_resumen,
        "elementos": _enriquecer_comidas(db, pagina.elementos),
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def listar_marcaciones(db: Session, usuario: UsuarioActual, filtros: FiltrosMarcaciones) -> dict:
    """`GET /marcaciones`: marcaciones del biométrico (solo Hotelería) [API 11]."""
    exigir_permiso(usuario, PERMISO_REGISTRAR)
    assert filtros.desde is not None and filtros.hasta is not None

    medico_ids_q: list[int] | None = None
    if filtros.q and filtros.q.strip():
        encontrados = convenios_servicio.buscar_medicos(db, filtros.q, limite=None)
        if not encontrados:
            return {
                "elementos": [],
                "total": 0,
                "pagina": filtros.pagina,
                "tamano": filtros.tamano,
            }
        medico_ids_q = [int(m["id"]) for m in encontrados]

    consulta = repositorio.consulta_marcaciones(
        filtros.desde,
        filtros.hasta,
        medico_id=filtros.medico_id,
        medico_ids=medico_ids_q,
        con_comida=filtros.con_comida,
    )
    pagina = paginar(db, consulta, filtros)
    marcaciones: list[Marcacion] = pagina.elementos
    if not marcaciones:
        return {
            "elementos": [],
            "total": pagina.total,
            "pagina": pagina.pagina,
            "tamano": pagina.tamano,
        }

    medicos = convenios_servicio.obtener_medicos_por_ids(db, [m.medico_id for m in marcaciones])
    franja_ids = [m.franja_id for m in marcaciones if m.franja_id is not None]
    franjas = parametros_servicio.obtener_franjas_por_ids(db, franja_ids)
    comidas_por_marc = repositorio.comidas_por_marcacion_ids(db, [m.id for m in marcaciones])

    elementos = []
    for m in marcaciones:
        comida = comidas_por_marc.get(m.id)
        elementos.append(
            {
                "id": m.id,
                "medico_id": m.medico_id,
                "medico": medicos.get(m.medico_id),
                "marcada_en": a_iso_utc(m.marcada_en),
                "fecha": m.fecha.isoformat(),
                "franja_id": m.franja_id,
                "franja_nombre": franjas[m.franja_id]["nombre"]
                if m.franja_id is not None and m.franja_id in franjas
                else None,
                "fila_carga_id": m.fila_carga_id,
                "con_comida": comida is not None,
                "comida_medico_id": comida.id if comida is not None else None,
            }
        )

    return {
        "elementos": elementos,
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


# --- Escrituras: POST y PATCH /comidas-medicos [API 11], [guía P7 T2] -----------


def registrar_comida(db: Session, usuario: UsuarioActual, entrada: ComidaMedicoCrear) -> dict:
    """`POST /comidas-medicos` (Hotelería, con idempotencia) [API 11, CL-01..CL-08]."""
    exigir_permiso(usuario, PERMISO_REGISTRAR)

    # 1. Bloqueo de periodo primero [ORDEN_BLOQUEO, CL-08].
    parametros_servicio.exigir_periodo_abierto(db, entrada.fecha)

    # 2. Validar médico y franja de médicos [CL-07, S-08].
    medico = convenios_servicio.obtener_medicos_por_ids(db, [entrada.medico_id]).get(
        entrada.medico_id
    )
    if medico is None:
        raise NoEncontrado("El médico no existe.")
    franja = _obtener_franja_para_fecha(db, entrada.franja_id, entrada.fecha)

    # 3. Convenio del mes y resolución de menú [CL-06, S-06, S-40].
    mes = _primer_dia_mes(entrada.fecha)
    convenio = convenios_servicio.obtener_convenio_mes(db, entrada.medico_id, mes)
    catalogo_franja = parametros_servicio.obtener_menus_medicos_franja(
        db, entrada.franja_id, entrada.fecha
    )
    menu_enviado: dict[str, Any] | None = None
    if entrada.menu_dieta_id is not None:
        menu_enviado = parametros_servicio.obtener_items_por_ids(db, [entrada.menu_dieta_id]).get(
            entrada.menu_dieta_id
        )
        if menu_enviado is None:
            raise DatosInvalidos({"menu_dieta_id": "El menú seleccionado no existe."})

    menu_dieta_id, menu_de_convenio = dominio.resolver_menu_comida(
        menu_enviado, franja, convenio, catalogo_franja
    )

    # 4. Evaluar estado frente al convenio considerando la posición cronológica
    # (`fecha <= entrada.fecha`) para que una inserción retroactiva nazca con su estado
    # definitivo y `version = 1` [CL-01, S-01..S-03, S-07].
    es_habil = convenios_servicio.es_dia_habil(db, entrada.fecha)
    festivos_mes = convenios_servicio.obtener_festivos_mes(db, mes)
    usadas = (
        repositorio.comidas_habiles_usadas_por_medicos(
            db, mes, entrada.fecha, [entrada.medico_id], festivos_mes
        )
        .get(entrada.medico_id, {})
        .get(entrada.franja_id, 0)
    )
    estado_convenio, convenio_id = dominio.evaluar_estado_convenio(
        entrada.fecha, entrada.franja_id, convenio, es_habil, usadas
    )

    # 5. Cruce automático con marcación libre [CL-02, CL-03].
    marcacion = repositorio.buscar_marcacion_libre(
        db, entrada.medico_id, entrada.fecha, entrada.franja_id
    )
    marcacion_id = marcacion.id if marcacion is not None else None

    # 6. Insertar respetando unicidad `medico_fecha_franja` [CL-01, LT 7.4].
    comida = ComidaMedico(
        medico_id=entrada.medico_id,
        fecha=entrada.fecha,
        franja_id=entrada.franja_id,
        menu_dieta_id=menu_dieta_id,
        menu_de_convenio=menu_de_convenio,
        origen="sistema",
        fila_carga_id=None,
        convenio_id=convenio_id,
        estado_convenio=estado_convenio,
        marcacion_id=marcacion_id,
        registrada_por=usuario.id,
        registrada_en=_instante_naive(),
        version=1,
    )
    try:
        with db.begin_nested():
            db.add(comida)
            db.flush()
    except IntegrityError as exc:
        raise _conflicto_comida_duplicada(
            db, entrada.medico_id, entrada.fecha, entrada.franja_id
        ) from exc

    # Si se insertó una fecha anterior a comidas existentes del mismo mes, reordenar cupos.
    _recalcular_mes_medico(db, entrada.medico_id, mes, excluir_evento_id=comida.id)
    db.refresh(comida)

    auditoria_servicio.registrar(
        db,
        usuario,
        "crear",
        tabla="comida_medico",
        registro_id=comida.id,
        antes=None,
        despues={
            "medico_id": comida.medico_id,
            "fecha": comida.fecha.isoformat(),
            "franja_id": comida.franja_id,
            "menu_dieta_id": comida.menu_dieta_id,
            "menu_de_convenio": bool(comida.menu_de_convenio),
            "estado_convenio": comida.estado_convenio,
            "marcacion_id": comida.marcacion_id,
            "liquidable": bool(comida.liquidable),
        },
    )
    _publicar_evento_comida(db, eventos.Evento.COMIDA_REGISTRADA, comida)
    return obtener_comida(db, usuario, comida.id)


def editar_comida(
    db: Session, usuario: UsuarioActual, comida_id: int, entrada: ComidaMedicoEditar
) -> dict:
    """`PATCH /comidas-medicos/{id}` (Hotelería, exige `version` y `motivo`) [API 11, CL-09]."""
    exigir_permiso(usuario, PERMISO_REGISTRAR)
    motivo = _limpiar_motivo(entrada.motivo)

    # Patrón sin invertir ORDEN_BLOQUEO (periodo -> registros) [CL-09]:
    # 1. Leer fecha actual sin lock.
    comida_prev = repositorio.obtener_comida(db, comida_id)
    if comida_prev is None:
        raise NoEncontrado("La comida de médico no existe.")

    fecha_orig = comida_prev.fecha
    fecha_dest = entrada.fecha or fecha_orig

    # 2. Bloquear periodo(s) en orden determinista antes de bloquear `comida_medico`.
    for f_bloqueo in sorted({fecha_orig, fecha_dest}):
        parametros_servicio.exigir_periodo_abierto(db, f_bloqueo)

    # 3. Bloquear `ComidaMedico` por PK y revalidar `fecha` y `version`.
    try:
        comida = bloquear(db, ComidaMedico, comida_id)
    except NoResultFound as exc:
        raise NoEncontrado("La comida de médico no existe.") from exc

    if comida.version != entrada.version or comida.fecha != fecha_orig:
        raise Conflicto(
            "Esta comida fue modificada por otra persona; recargue antes de guardar.",
            codigo=Codigos.CAMBIO_CONCURRENTE,
        )
    if comida.anulada:
        raise Conflicto(
            "No se puede modificar una comida de médico que ya fue anulada.",
            codigo=Codigos.CAMBIO_CONCURRENTE,
        )

    campos_enviados = entrada.model_fields_set
    medico_orig = comida.medico_id
    franja_orig = comida.franja_id
    menu_orig = comida.menu_dieta_id
    menu_conv_orig = bool(comida.menu_de_convenio)
    marcacion_orig = comida.marcacion_id

    nuevo_medico_id = entrada.medico_id if entrada.medico_id is not None else comida.medico_id
    nueva_fecha = entrada.fecha if entrada.fecha is not None else comida.fecha
    nueva_franja_id = entrada.franja_id if entrada.franja_id is not None else comida.franja_id

    if nuevo_medico_id != medico_orig:
        if (
            convenios_servicio.obtener_medicos_por_ids(db, [nuevo_medico_id]).get(nuevo_medico_id)
            is None
        ):
            raise NoEncontrado("El médico no existe.")

    cambio_clave = (
        nuevo_medico_id != medico_orig
        or nueva_fecha != fecha_orig
        or nueva_franja_id != franja_orig
    )
    cambio_menu_explicito = "menu_dieta_id" in campos_enviados

    nuevo_menu_id = menu_orig
    nuevo_menu_de_convenio = menu_conv_orig

    if cambio_clave or cambio_menu_explicito:
        franja = _obtener_franja_para_fecha(db, nueva_franja_id, nueva_fecha)
        mes_dest = _primer_dia_mes(nueva_fecha)
        convenio_dest = convenios_servicio.obtener_convenio_mes(db, nuevo_medico_id, mes_dest)
        catalogo_franja = parametros_servicio.obtener_menus_medicos_franja(
            db, nueva_franja_id, nueva_fecha
        )
        if cambio_menu_explicito:
            if entrada.menu_dieta_id is not None:
                menu_env = parametros_servicio.obtener_items_por_ids(
                    db, [entrada.menu_dieta_id]
                ).get(entrada.menu_dieta_id)
                if menu_env is None:
                    raise DatosInvalidos({"menu_dieta_id": "El menú seleccionado no existe."})
            else:
                menu_env = None
            nuevo_menu_id, nuevo_menu_de_convenio = dominio.resolver_menu_comida(
                menu_env, franja, convenio_dest, catalogo_franja
            )
        else:
            # Cambió fecha/franja/médico sin tocar `menu_dieta_id`:
            # - si venía del convenio (`menu_de_convenio=True`), resolver del nuevo convenio/franja;
            # - si fue digitado (`menu_de_convenio=False`) y ya no aplica a la nueva franja, exigir
            #   un `menu_dieta_id` explícito (400) para no sobrescribir una elección manual.
            ids_disp = {int(it["id"]) for it in catalogo_franja}
            if menu_conv_orig:
                nuevo_menu_id, nuevo_menu_de_convenio = dominio.resolver_menu_comida(
                    None, franja, convenio_dest, catalogo_franja
                )
            elif menu_orig not in ids_disp:
                raise DatosInvalidos(
                    {
                        "menu_dieta_id": (
                            "El menú digitado anteriormente no está disponible en la nueva "
                            "franja; seleccione un menú válido."
                        )
                    }
                )

    nueva_marcacion_id = marcacion_orig
    if cambio_clave:
        marcacion_libre = repositorio.buscar_marcacion_libre(
            db, nuevo_medico_id, nueva_fecha, nueva_franja_id, excluir_comida_id=comida.id
        )
        nueva_marcacion_id = marcacion_libre.id if marcacion_libre is not None else None

    cambios_campos: list[tuple[str, str | None, str | None]] = []

    def _registrar_diff(nombre: str, antes_val: Any, despues_val: Any) -> None:
        if antes_val != despues_val:
            cambios_campos.append(
                (
                    nombre,
                    None if antes_val is None else str(antes_val),
                    None if despues_val is None else str(despues_val),
                )
            )

    _registrar_diff("medico_id", medico_orig, nuevo_medico_id)
    _registrar_diff("fecha", fecha_orig.isoformat(), nueva_fecha.isoformat())
    _registrar_diff("franja_id", franja_orig, nueva_franja_id)
    _registrar_diff("menu_dieta_id", menu_orig, nuevo_menu_id)
    _registrar_diff("menu_de_convenio", menu_conv_orig, nuevo_menu_de_convenio)
    _registrar_diff("marcacion_id", marcacion_orig, nueva_marcacion_id)

    if not cambios_campos:
        return obtener_comida(db, usuario, comida.id)

    comida.medico_id = nuevo_medico_id
    comida.fecha = nueva_fecha
    comida.franja_id = nueva_franja_id
    comida.menu_dieta_id = nuevo_menu_id
    comida.menu_de_convenio = nuevo_menu_de_convenio
    comida.marcacion_id = nueva_marcacion_id

    # Evaluar estado frente al convenio antes del flush para no emitir un segundo UPDATE
    # sobre `comida` que salte `version` en +2 durante un solo PATCH.
    if cambio_clave:
        mes_dest = _primer_dia_mes(nueva_fecha)
        convenio_dest_eval = convenios_servicio.obtener_convenio_mes(db, nuevo_medico_id, mes_dest)
        festivos_dest = convenios_servicio.obtener_festivos_mes(db, mes_dest)
        comidas_dest = repositorio.comidas_de_medico_en_rango(
            db, nuevo_medico_id, mes_dest, _ultimo_dia_mes(mes_dest), excluir_id=comida.id
        )
        datos_eval = [
            {"id": c.id, "fecha": c.fecha, "franja_id": c.franja_id} for c in comidas_dest
        ] + [{"id": comida.id, "fecha": nueva_fecha, "franja_id": nueva_franja_id}]
        estados_eval = {
            cid: (est, conv_id)
            for cid, est, conv_id in dominio.recalcular_estados_mes(
                datos_eval, convenio_dest_eval, festivos_dest
            )
        }
        comida.estado_convenio, comida.convenio_id = estados_eval[comida.id]

    try:
        with db.begin_nested():
            db.flush()
    except IntegrityError as exc:
        raise _conflicto_comida_duplicada(
            db, nuevo_medico_id, nueva_fecha, nueva_franja_id
        ) from exc

    # Recalcular las demás comidas de los `(medico, mes)` afectados [CL-09].
    pares_mes = sorted(
        {
            (medico_orig, _primer_dia_mes(fecha_orig)),
            (nuevo_medico_id, _primer_dia_mes(nueva_fecha)),
        }
    )
    for mid, mes_afectado in pares_mes:
        _recalcular_mes_medico(db, mid, mes_afectado, excluir_evento_id=comida.id)

    db.refresh(comida)

    ahora = _instante_naive()
    for campo, val_ant, val_nvo in cambios_campos:
        db.add(
            CambioComida(
                comida_medico_id=comida.id,
                en=ahora,
                campo=campo,
                valor_anterior=val_ant,
                valor_nuevo=val_nvo,
                motivo=motivo,
                usuario_id=usuario.id,
            )
        )

    auditoria_servicio.registrar(
        db,
        usuario,
        "editar",
        tabla="comida_medico",
        registro_id=comida.id,
        antes={campo: val_ant for campo, val_ant, _ in cambios_campos},
        despues={
            **{campo: val_nvo for campo, _, val_nvo in cambios_campos},
            "estado_convenio": comida.estado_convenio,
            "liquidable": bool(comida.liquidable),
            "motivo": motivo,
        },
    )
    _publicar_evento_comida(db, eventos.Evento.COMIDA_MODIFICADA, comida)
    db.flush()
    return obtener_comida(db, usuario, comida.id)


# --- Contrato interno público para P6, P8, P9 y P10 [guía P7 §6] ----------------
# Todas estas funciones corren dentro de la transacción del llamador (sin `@caso_de_uso`).


def uso_comidas_mes_por_medicos(
    db: Session, mes: date, medico_ids: Sequence[int]
) -> dict[int, dict[int, int]]:
    """Proveedor de uso de comidas para P6 (`convenios.servicio.registrar_proveedor_uso_comidas`).

    Devuelve `medico_id -> {franja_id: comidas_usadas_en_dias_habiles}` en `mes` (S-01:
    solo cuentan días hábiles; fines de semana y festivos no consumen cupo hábil).
    """
    if not medico_ids:
        return {}
    inicio = _primer_dia_mes(mes)
    fin = _ultimo_dia_mes(inicio)
    festivos = convenios_servicio.obtener_festivos_mes(db, inicio)
    return repositorio.comidas_habiles_usadas_por_medicos(db, inicio, fin, medico_ids, festivos)


def _exigir_periodo_editable_p8_p9(db: Session, fecha: date) -> None:
    """Admite periodos `abierto` y `en_revision` (con `FOR SHARE`); rechaza `aprobado`
    (`409 periodo_aprobado`) y `cerrando` (`409 tarea_en_curso`) [CL-08, API 1.10]."""
    parametros_servicio.validar_fecha_no_en_periodo_aprobado(db, fecha)
    if parametros_servicio.estado_periodo_de_fecha(db, fecha) == "cerrando":
        raise Conflicto(
            "El periodo está en proceso de cierre y no admite cambios en este momento.",
            codigo=Codigos.TAREA_EN_CURSO,
        )


def crear_comida_contingencia(
    db: Session,
    *,
    usuario: UsuarioActual,
    medico_id: int,
    fecha: date,
    franja_id: int,
    fila_carga_id: int,
    menu_dieta_id: int | None = None,
) -> dict[str, Any]:
    """Crea una comida de médico proveniente de carga de contingencia `pc03` (P8 `cierre`).

    Admite periodos `abierto` y `en_revision` (bloquea `aprobado` con `409 periodo_aprobado`
    y `cerrando` con `409 tarea_en_curso`). Corre en la transacción del llamador.
    """
    _exigir_periodo_editable_p8_p9(db, fecha)

    medico = convenios_servicio.obtener_medicos_por_ids(db, [medico_id]).get(medico_id)
    if medico is None:
        raise NoEncontrado("El médico no existe.")
    franja = _obtener_franja_para_fecha(db, franja_id, fecha)

    mes = _primer_dia_mes(fecha)
    convenio = convenios_servicio.obtener_convenio_mes(db, medico_id, mes)
    catalogo_franja = parametros_servicio.obtener_menus_medicos_franja(db, franja_id, fecha)
    menu_enviado: dict[str, Any] | None = None
    if menu_dieta_id is not None:
        menu_enviado = parametros_servicio.obtener_items_por_ids(db, [menu_dieta_id]).get(
            menu_dieta_id
        )
        if menu_enviado is None:
            raise DatosInvalidos({"menu_dieta_id": "El menú seleccionado no existe."})

    resuelto_menu_id, menu_de_convenio = dominio.resolver_menu_comida(
        menu_enviado, franja, convenio, catalogo_franja
    )
    es_habil = convenios_servicio.es_dia_habil(db, fecha)
    festivos_mes = convenios_servicio.obtener_festivos_mes(db, mes)
    usadas = (
        repositorio.comidas_habiles_usadas_por_medicos(db, mes, fecha, [medico_id], festivos_mes)
        .get(medico_id, {})
        .get(franja_id, 0)
    )
    estado_convenio, convenio_id = dominio.evaluar_estado_convenio(
        fecha, franja_id, convenio, es_habil, usadas
    )
    marcacion = repositorio.buscar_marcacion_libre(db, medico_id, fecha, franja_id)
    marcacion_id = marcacion.id if marcacion is not None else None

    comida = ComidaMedico(
        medico_id=medico_id,
        fecha=fecha,
        franja_id=franja_id,
        menu_dieta_id=resuelto_menu_id,
        menu_de_convenio=menu_de_convenio,
        origen="contingencia",
        fila_carga_id=fila_carga_id,
        convenio_id=convenio_id,
        estado_convenio=estado_convenio,
        marcacion_id=marcacion_id,
        registrada_por=usuario.id,
        registrada_en=_instante_naive(),
        version=1,
    )
    try:
        with db.begin_nested():
            db.add(comida)
            db.flush()
    except IntegrityError as exc:
        raise _conflicto_comida_duplicada(db, medico_id, fecha, franja_id) from exc

    _recalcular_mes_medico(db, medico_id, mes, excluir_evento_id=comida.id)
    db.refresh(comida)

    auditoria_servicio.registrar(
        db,
        usuario,
        "crear",
        tabla="comida_medico",
        registro_id=comida.id,
        antes=None,
        despues={
            "medico_id": comida.medico_id,
            "fecha": comida.fecha.isoformat(),
            "franja_id": comida.franja_id,
            "menu_dieta_id": comida.menu_dieta_id,
            "origen": "contingencia",
            "fila_carga_id": fila_carga_id,
            "estado_convenio": comida.estado_convenio,
            "marcacion_id": comida.marcacion_id,
            "liquidable": bool(comida.liquidable),
        },
    )
    _publicar_evento_comida(db, eventos.Evento.COMIDA_REGISTRADA, comida)
    return _serializar_para_liquidacion(comida)


def comidas_del_periodo_para_cruce(
    db: Session, desde: date, hasta: date
) -> dict[str, list[dict[str, Any]]]:
    """Entrega a P9 (`cierre`) todas las comidas y marcaciones huérfanas de `[desde, hasta]`
    para detectar `comida_sin_convenio`, `comida_sobre_limite` (incl. `fuera_de_fecha`) y
    `diferencia_biometrico` (incl. marcaciones fuera de franja `S-41`)."""
    comidas = repositorio.comidas_en_rango(db, desde, hasta)
    marcaciones_huerfanas = repositorio.marcaciones_sin_comida_en_rango(db, desde, hasta)
    return {
        "comidas": [_serializar_para_liquidacion(c) for c in comidas],
        "marcaciones_sin_comida": [
            {
                "id": m.id,
                "medico_id": m.medico_id,
                "fecha": m.fecha.isoformat(),
                "marcada_en": a_iso_utc(m.marcada_en),
                "franja_id": m.franja_id,
                "fila_carga_id": m.fila_carga_id,
            }
            for m in marcaciones_huerfanas
        ],
    }


def listar_marcaciones_libres_medico_fecha(
    db: Session, medico_id: int, fecha: date
) -> list[dict[str, Any]]:
    """Marcaciones disponibles (no enlazadas a ninguna comida) de un médico en una fecha,
    incluidas las fuera de franja (`franja_id = None`), para resolución de `diferencia_biometrico`
    en P9 [CL-12, SUP S-41]."""
    libres = repositorio.marcaciones_sin_comida_en_rango(db, fecha, fecha, medico_id=medico_id)
    return [
        {
            "id": m.id,
            "medico_id": m.medico_id,
            "fecha": m.fecha.isoformat(),
            "marcada_en": a_iso_utc(m.marcada_en),
            "franja_id": m.franja_id,
            "fila_carga_id": m.fila_carga_id,
        }
        for m in libres
    ]


def _validar_marcacion_para_enlace(
    db: Session,
    marcacion_id: int,
    *,
    medico_id: int,
    fecha: date,
    excluir_comida_id: int | None = None,
) -> Marcacion:
    """Garantiza invariante 1-a-1 al enlazar una `marcacion` desde un ajuste P9 [CL-12, S-41]."""
    marcacion = repositorio.obtener_marcacion_bloqueada(db, marcacion_id)
    if marcacion is None:
        raise NoEncontrado("La marcación indicada no existe.")
    if marcacion.medico_id != medico_id or marcacion.fecha != fecha:
        raise DatosInvalidos(
            {
                "marcacion_id": (
                    "La marcación debe corresponder al mismo médico y fecha de la comida."
                )
            }
        )
    if repositorio.marcacion_esta_enlazada(db, marcacion_id, excluir_comida_id=excluir_comida_id):
        raise Conflicto(
            "La marcación ya está enlazada a otra comida de médico.",
            codigo=Codigos.YA_EXISTE,
        )
    return marcacion


def aplicar_ajuste_comida(
    db: Session,
    *,
    usuario: UsuarioActual,
    accion: str,
    motivo: str,
    comida_medico_id: int | None = None,
    medico_id: int | None = None,
    fecha: date | None = None,
    franja_id: int | None = None,
    menu_dieta_id: int | None = None,
    marcacion_id: int | None = None,
    desvincular_marcacion: bool = False,
) -> dict[str, Any]:
    """Aplica un ajuste de P9 (`cierre`, `POST /ajustes` o resolución de `diferencia_biometrico`)
    sobre `comida_medico` dentro de la misma transacción del llamador [guía P7 §6, P9 CL-12].

    Acciones admitidas:
    - `"anadir"`: crea una comida en periodo `abierto` o `en_revision` (acepta `marcacion_id`
      explícita validando relación 1-a-1 o busca marcación libre).
    - `"modificar"`: modifica `menu_dieta_id`, enlaza una `marcacion_id` explícita (p. ej.
      marcación fuera de franja `franja_id = NULL` en resolución de `diferencia_biometrico`)
      garantizando relación 1-a-1 (`409 ya_existe`), o desvincula con `desvincular_marcacion=True`.
    - `"anular"`: sin `DELETE` [LT 9.1]; marca `anulada = True`, desvincula marcación, limpia
      `convenio_id` y deja `estado_convenio = 'sin_convenio'` para excluirla permanentemente de
      cupos, recálculos (`CONVENIO_ACTUALIZADO`), biométrico y cruce P9.
    """
    motivo_limpio = _limpiar_motivo(motivo)
    if accion not in ("anadir", "modificar", "anular"):
        raise DatosInvalidos({"accion": "La acción de ajuste debe ser anadir, modificar o anular."})

    ahora = _instante_naive()

    if accion == "anadir":
        if medico_id is None or fecha is None or franja_id is None:
            raise DatosInvalidos(
                {"registros": "Para añadir una comida se requieren medico_id, fecha y franja_id."}
            )
        _exigir_periodo_editable_p8_p9(db, fecha)
        if convenios_servicio.obtener_medicos_por_ids(db, [medico_id]).get(medico_id) is None:
            raise NoEncontrado("El médico no existe.")
        franja = _obtener_franja_para_fecha(db, franja_id, fecha)
        mes = _primer_dia_mes(fecha)
        convenio = convenios_servicio.obtener_convenio_mes(db, medico_id, mes)
        catalogo = parametros_servicio.obtener_menus_medicos_franja(db, franja_id, fecha)
        menu_env = None
        if menu_dieta_id is not None:
            menu_env = parametros_servicio.obtener_items_por_ids(db, [menu_dieta_id]).get(
                menu_dieta_id
            )
            if menu_env is None:
                raise DatosInvalidos({"menu_dieta_id": "El menú seleccionado no existe."})
        resuelto_menu, menu_conv = dominio.resolver_menu_comida(
            menu_env, franja, convenio, catalogo
        )
        es_habil = convenios_servicio.es_dia_habil(db, fecha)
        festivos_mes = convenios_servicio.obtener_festivos_mes(db, mes)
        usadas = (
            repositorio.comidas_habiles_usadas_por_medicos(
                db, mes, fecha, [medico_id], festivos_mes
            )
            .get(medico_id, {})
            .get(franja_id, 0)
        )
        estado_conv, conv_id = dominio.evaluar_estado_convenio(
            fecha, franja_id, convenio, es_habil, usadas
        )
        if marcacion_id is not None:
            _validar_marcacion_para_enlace(db, marcacion_id, medico_id=medico_id, fecha=fecha)
            marc_id_final: int | None = marcacion_id
        else:
            libre = repositorio.buscar_marcacion_libre(db, medico_id, fecha, franja_id)
            marc_id_final = libre.id if libre is not None else None

        comida = ComidaMedico(
            medico_id=medico_id,
            fecha=fecha,
            franja_id=franja_id,
            menu_dieta_id=resuelto_menu,
            menu_de_convenio=menu_conv,
            origen="sistema",
            fila_carga_id=None,
            convenio_id=conv_id,
            estado_convenio=estado_conv,
            marcacion_id=marc_id_final,
            registrada_por=usuario.id,
            registrada_en=ahora,
            version=1,
        )
        try:
            with db.begin_nested():
                db.add(comida)
                db.flush()
        except IntegrityError as exc:
            if marc_id_final is not None and repositorio.marcacion_esta_enlazada(db, marc_id_final):
                raise Conflicto(
                    "La marcación ya está enlazada a otra comida de médico.",
                    codigo=Codigos.YA_EXISTE,
                ) from exc
            raise _conflicto_comida_duplicada(db, medico_id, fecha, franja_id) from exc

        _recalcular_mes_medico(db, medico_id, mes, excluir_evento_id=comida.id)
        db.refresh(comida)
        despues = _serializar_para_liquidacion(comida)
        auditoria_servicio.registrar(
            db,
            usuario,
            "ajuste_anadir",
            tabla="comida_medico",
            registro_id=comida.id,
            antes=None,
            despues={**despues, "motivo": motivo_limpio},
        )
        _publicar_evento_comida(db, eventos.Evento.COMIDA_REGISTRADA, comida)
        return {
            "tabla": "comida_medico",
            "registro_id": comida.id,
            "antes": None,
            "despues": despues,
            "liquidable": bool(comida.liquidable),
        }

    # Acciones `modificar` y `anular` exigen `comida_medico_id`.
    if comida_medico_id is None:
        raise DatosInvalidos({"comida_medico_id": "Debe indicar la comida de médico a ajustar."})

    comida_prev = repositorio.obtener_comida(db, comida_medico_id)
    if comida_prev is None:
        raise NoEncontrado("La comida de médico no existe.")

    # Orden de bloqueo: periodo -> registros (rechaza `aprobado` y `cerrando`).
    _exigir_periodo_editable_p8_p9(db, comida_prev.fecha)
    try:
        comida = bloquear(db, ComidaMedico, comida_medico_id)
    except NoResultFound as exc:
        raise NoEncontrado("La comida de médico no existe.") from exc

    antes = _serializar_para_liquidacion(comida)
    cambios: list[tuple[str, str | None, str | None]] = []

    if accion == "modificar":
        if comida.anulada:
            raise Conflicto(
                "No se puede modificar una comida de médico que ya fue anulada.",
                codigo=Codigos.CAMBIO_CONCURRENTE,
            )
        if desvincular_marcacion and marcacion_id is not None:
            raise DatosInvalidos(
                {
                    "marcacion_id": (
                        "No se puede enviar marcacion_id y desvincular_marcacion a la vez."
                    )
                }
            )
        if menu_dieta_id is not None and menu_dieta_id != comida.menu_dieta_id:
            franja = _obtener_franja_para_fecha(db, comida.franja_id, comida.fecha)
            catalogo = parametros_servicio.obtener_menus_medicos_franja(
                db, comida.franja_id, comida.fecha
            )
            menu_env = parametros_servicio.obtener_items_por_ids(db, [menu_dieta_id]).get(
                menu_dieta_id
            )
            if menu_env is None:
                raise DatosInvalidos({"menu_dieta_id": "El menú seleccionado no existe."})
            convenio = convenios_servicio.obtener_convenio_mes(
                db, comida.medico_id, _primer_dia_mes(comida.fecha)
            )
            nuevo_menu_id, nuevo_menu_conv = dominio.resolver_menu_comida(
                menu_env, franja, convenio, catalogo
            )
            cambios.append(("menu_dieta_id", str(comida.menu_dieta_id), str(nuevo_menu_id)))
            if bool(comida.menu_de_convenio) != nuevo_menu_conv:
                cambios.append(
                    ("menu_de_convenio", str(bool(comida.menu_de_convenio)), str(nuevo_menu_conv))
                )
            comida.menu_dieta_id = nuevo_menu_id
            comida.menu_de_convenio = nuevo_menu_conv

        if desvincular_marcacion and comida.marcacion_id is not None:
            cambios.append(("marcacion_id", str(comida.marcacion_id), None))
            comida.marcacion_id = None
        elif marcacion_id is not None and marcacion_id != comida.marcacion_id:
            _validar_marcacion_para_enlace(
                db,
                marcacion_id,
                medico_id=comida.medico_id,
                fecha=comida.fecha,
                excluir_comida_id=comida.id,
            )
            cambios.append(
                (
                    "marcacion_id",
                    None if comida.marcacion_id is None else str(comida.marcacion_id),
                    str(marcacion_id),
                )
            )
            comida.marcacion_id = marcacion_id
    else:
        # `anular`: saca la comida de liquidación y de recálculos sin usar DELETE [LT 9.1].
        if not comida.anulada:
            cambios.append(("anulada", "False", "True"))
            comida.anulada = True
        if comida.marcacion_id is not None:
            cambios.append(("marcacion_id", str(comida.marcacion_id), None))
            comida.marcacion_id = None
        if comida.estado_convenio != "sin_convenio":
            cambios.append(("estado_convenio", comida.estado_convenio, "sin_convenio"))
            comida.estado_convenio = "sin_convenio"
        if comida.convenio_id is not None:
            cambios.append(("convenio_id", str(comida.convenio_id), None))
            comida.convenio_id = None

    if cambios:
        try:
            with db.begin_nested():
                db.flush()
        except IntegrityError as exc:
            raise Conflicto(
                "La marcación ya está enlazada a otra comida de médico.",
                codigo=Codigos.YA_EXISTE,
            ) from exc
        db.refresh(comida)
        if accion == "anular":
            _recalcular_mes_medico(
                db, comida.medico_id, _primer_dia_mes(comida.fecha), excluir_evento_id=comida.id
            )
        for campo, val_ant, val_nvo in cambios:
            db.add(
                CambioComida(
                    comida_medico_id=comida.id,
                    en=ahora,
                    campo=campo,
                    valor_anterior=val_ant,
                    valor_nuevo=val_nvo,
                    motivo=motivo_limpio,
                    usuario_id=usuario.id,
                )
            )
        despues = _serializar_para_liquidacion(comida)
        auditoria_servicio.registrar(
            db,
            usuario,
            f"ajuste_{accion}",
            tabla="comida_medico",
            registro_id=comida.id,
            antes=antes,
            despues={**despues, "motivo": motivo_limpio},
        )
        _publicar_evento_comida(db, eventos.Evento.COMIDA_MODIFICADA, comida)
        db.flush()
    else:
        despues = antes

    return {
        "tabla": "comida_medico",
        "registro_id": comida.id,
        "antes": antes,
        "despues": despues,
        "liquidable": bool(comida.liquidable),
    }


def _serializar_para_liquidacion(comida: ComidaMedico) -> dict[str, Any]:
    return {
        "id": comida.id,
        "medico_id": comida.medico_id,
        "fecha": comida.fecha.isoformat(),
        "franja_id": comida.franja_id,
        "menu_dieta_id": comida.menu_dieta_id,
        "menu_de_convenio": bool(comida.menu_de_convenio),
        "origen": comida.origen,
        "fila_carga_id": comida.fila_carga_id,
        "convenio_id": comida.convenio_id,
        "estado_convenio": comida.estado_convenio,
        "marcacion_id": comida.marcacion_id,
        "anulada": bool(comida.anulada),
        "liquidable": bool(comida.liquidable),
    }


def obtener_comida_para_liquidacion(db: Session, comida_medico_id: int) -> dict[str, Any] | None:
    """Lee una `comida_medico` para que P10 (`liquidacion`) arme `servicio_prestado` al
    escuchar `COMIDA_REGISTRADA` / `COMIDA_MODIFICADA` [guía P7 §6]."""
    comida = repositorio.obtener_comida(db, comida_medico_id)
    if comida is None:
        return None
    db.refresh(comida)
    return _serializar_para_liquidacion(comida)

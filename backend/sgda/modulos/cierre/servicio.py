"""Casos de uso de `cierre` (P9): detalle del periodo, cierre manual/automático.

Cada función pública corre dentro de una transacción `@caso_de_uso` (la abre quien
llama desde `api.py`) o, en el cierre automático, en su propia transacción corta.
Las transiciones de estado del periodo delegan en `parametros.servicio`, que ya
bloquea el periodo con `FOR UPDATE` y valida la transición.
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from sgda.core import eventos, trabajos
from sgda.core.db import FabricaSesion, caso_de_uso
from sgda.core.errores import Codigos, Conflicto, NoEncontrado
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import a_iso_utc, ahora_utc, fecha_local
from sgda.modulos.auditoria import servicio as auditoria
from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.cierre import dominio, repositorio
from sgda.modulos.cierre.modelos import Novedad
from sgda.modulos.parametros import servicio as parametros

_log = logging.getLogger("sgda.cierre")

_FAMILIA_HOTELERIA = "hoteleria"


def _es_hoteleria(usuario: UsuarioActual) -> bool:
    return (usuario.rol_base or "") == _FAMILIA_HOTELERIA


# --- GET /periodos/{id} [API 12], D3 --------------------------------------------


def _detalle_periodo(db: Session, periodo) -> dict:
    total_abiertas, por_tipo = repositorio.conteo_novedades_abiertas(db, periodo.id)
    revision_en_curso = _hay_revision_en_curso(db, periodo.id)
    listo = (
        periodo.estado == parametros.dominio.ESTADO_EN_REVISION
        and total_abiertas == 0
        and not revision_en_curso
        and not cargas.hay_cargas_aplicando(db, periodo.id)
    )
    return {
        "id": periodo.id,
        "nombre": periodo.nombre,
        "estado": periodo.estado,
        "desde": periodo.desde.isoformat(),
        "hasta": periodo.hasta.isoformat(),
        "cierre_forma": periodo.cierre_forma,
        "cerrado_en": a_iso_utc(periodo.cerrado_en) if periodo.cerrado_en else None,
        "aprobado_en": a_iso_utc(periodo.aprobado_en) if periodo.aprobado_en else None,
        "revision_en_curso": revision_en_curso,
        "cargas_tardias": repositorio.cargas_tardias_del_periodo(db, periodo.id),
        "novedades_abiertas": {"total": total_abiertas, "por_tipo": por_tipo},
        "listo_para_aprobar": listo,
    }


def obtener_periodo(db: Session, usuario: UsuarioActual, periodo_id: int) -> dict:
    """Detalle completo del periodo para Hotelería [API 12]."""
    if not _es_hoteleria(usuario):
        raise NoEncontrado()
    periodo = parametros.obtener_periodo(db, periodo_id)
    if periodo is None:
        raise NoEncontrado("El periodo no existe.")
    return _detalle_periodo(db, periodo)


def _hay_revision_en_curso(db: Session, periodo_id: int) -> bool:
    """¿Hay un trabajo `revisar_periodo` pendiente o en proceso para este periodo?"""
    from sqlalchemy import or_, select

    from sgda.core.modelos import Trabajo

    fila = db.execute(
        select(Trabajo.id)
        .where(Trabajo.tipo == "revisar_periodo")
        .where(or_(Trabajo.estado == "pendiente", Trabajo.estado == "en_proceso"))
        .where(Trabajo.datos["periodo_id"] == periodo_id)
        .limit(1)
    ).first()
    return fila is not None


# --- POST /periodos/{id}/cerrar (manual) [API 12], CL-01/CL-02 ------------------


@caso_de_uso
def cerrar_periodo(
    db: Session, usuario: UsuarioActual, periodo_id: int, justificacion: str
) -> dict:
    """Cierre manual: valida y encola el cruce, respondiendo 202 (lo arma la api).

    `cambiar_estado_periodo` bloquea el periodo con `FOR UPDATE` y valida la
    transición `abierto -> cerrando`; si ya no está `abierto` lanza 409. Además se
    exige que no haya cargas `aplicando` (CL-01)."""
    exigir_permiso(usuario, "periodos.cerrar")
    periodo = parametros.obtener_periodo(db, periodo_id)
    if periodo is None:
        raise NoEncontrado("El periodo no existe.")
    if periodo.estado == parametros.dominio.ESTADO_CERRANDO:
        raise Conflicto("El periodo ya se está cerrando.", codigo=Codigos.TAREA_EN_CURSO)
    if cargas.hay_cargas_aplicando(db, periodo_id):
        raise Conflicto(
            "Hay una carga aplicándose; espera a que termine para cerrar.",
            codigo=Codigos.TAREA_EN_CURSO,
        )
    return _pasar_a_cerrando(db, periodo_id, usuario.id, justificacion, "manual")


def _pasar_a_cerrando(
    db: Session, periodo_id: int, usuario_id: int | None, justificacion: str | None, forma: str
) -> dict:
    periodo = parametros.cambiar_estado_periodo(
        db,
        periodo_id,
        de_estado=parametros.dominio.ESTADO_ABIERTO,
        a_estado=parametros.dominio.ESTADO_CERRANDO,
        usuario_id=usuario_id,
        justificacion=justificacion,
    )
    periodo.cierre_forma = forma
    periodo.cerrado_por = usuario_id
    periodo.cerrado_en = ahora_utc().replace(tzinfo=None)
    periodo.justificacion_cierre = justificacion
    trabajo = trabajos.encolar(
        db, "cruzar_periodo", {"periodo_id": periodo_id}, creado_por=usuario_id
    )
    db.flush()
    return {"periodo": periodo, "trabajo": trabajo}


# --- Tarea automática: cerrar_periodos (00:05 Bogotá, TP-04) [API 12], D4 -------


def cerrar_periodos_vencidos(ahora=None) -> int:
    """Cierra automáticamente los periodos `abierto` cuya última fecha ya pasó en
    hora local de Bogotá (D4) y sin cargas aplicando. Idempotente: si ya pasó a
    `cerrando`, no lo vuelve a tomar. Devuelve cuántos cerró."""
    momento = ahora or ahora_utc()
    hoy = fecha_local(momento)
    cerrados = 0
    with FabricaSesion() as db:
        candidatos = parametros.periodos_en_estado(db, parametros.dominio.ESTADO_ABIERTO)
    for periodo_id, hasta in candidatos:
        if not dominio.periodo_vencido(hasta, hoy):
            continue
        try:
            with FabricaSesion() as db, db.begin():
                if cargas.hay_cargas_aplicando(db, periodo_id):
                    continue  # se reintenta en la próxima corrida
                actual = parametros.obtener_periodo(db, periodo_id)
                if actual is None or actual.estado != parametros.dominio.ESTADO_ABIERTO:
                    continue
                _pasar_a_cerrando(db, periodo_id, None, "Cierre automático", "automatico")
            cerrados += 1
        except Exception:  # noqa: BLE001 - un periodo no bloquea a los demás
            _log.exception("no se pudo cerrar el periodo", extra={"periodo": periodo_id})
    return cerrados


# --- Trabajo: cruzar_periodo [API 12] -------------------------------------------


def _crear_novedad_idempotente(db: Session, periodo_id: int, datos: dict) -> Novedad | None:
    """Crea una novedad si no existe ya por `(periodo_id, clave)` (CL-02).
    Registra sus destinos. Devuelve la novedad nueva, o `None` si ya existía."""
    existente = repositorio.novedad_por_clave(db, periodo_id, datos["clave"])
    if existente is not None:
        return None
    novedad = Novedad(periodo_id=periodo_id, estado=dominio.ESTADO_ABIERTA, **datos["campos"])
    db.add(novedad)
    db.flush()
    from sgda.modulos.cierre.modelos import NovedadDestino

    for rol in dominio.destinos_de(datos["campos"]["tipo"]):
        db.add(NovedadDestino(novedad_id=novedad.id, rol_codigo=rol))
    return novedad


def cruzar_periodo(db, trabajo, yo: str) -> dict:
    """Trabajo de cruce de cierre: crea novedades de cierre de forma idempotente y
    deja el periodo en `en_revision`. Reiniciable gracias a `(periodo_id, clave)`.

    El detalle del cruce de cada fuente (comidas sin convenio, sobre límite,
    diferencias de biométrico) se consulta vía `puertos.py`; mientras P7 no esté
    conectado, el cruce no genera esas novedades pero igual deja el periodo listo
    para revisión (idempotente y seguro)."""
    periodo_id = int(trabajo.datos["periodo_id"])
    from sgda.modulos.cierre import puertos

    puerto = puertos.puerto_medicos()
    creadas = 0
    if puerto is not None:
        with db.begin():
            for datos in _novedades_de_medicos(db, puerto, periodo_id):
                if _crear_novedad_idempotente(db, periodo_id, datos) is not None:
                    creadas += 1
    # Pasar a en_revision (idempotente: si ya está, no re-transiciona).
    with db.begin():
        actual = parametros.obtener_periodo(db, periodo_id)
        if actual is not None and actual.estado == parametros.dominio.ESTADO_CERRANDO:
            parametros.cambiar_estado_periodo(
                db,
                periodo_id,
                de_estado=parametros.dominio.ESTADO_CERRANDO,
                a_estado=parametros.dominio.ESTADO_EN_REVISION,
            )
            eventos.publicar(db, eventos.Evento.PERIODO_CERRADO, {"periodo_id": periodo_id})
    return {"novedades_creadas": creadas}


def _novedades_de_medicos(db: Session, puerto, periodo_id: int) -> list[dict]:
    """Traduce lo que reporta el puerto de médicos (P7) a novedades de cierre."""
    salida: list[dict] = []
    for comida in puerto.comidas_fuera_de_convenio(db, periodo_id):
        salida.append(_novedad_comida(dominio.TIPO_COMIDA_SIN_CONVENIO, comida))
    for comida in puerto.comidas_sobre_limite(db, periodo_id):
        salida.append(_novedad_comida(dominio.TIPO_COMIDA_SOBRE_LIMITE, comida))
    for comida in puerto.comidas_sin_marcacion(db, periodo_id):
        salida.append(_novedad_comida(dominio.TIPO_DIFERENCIA_BIOMETRICO, comida))
    return salida


def _novedad_comida(tipo: str, comida: dict) -> dict:
    clave = dominio.clave_novedad(
        tipo, comida.get("fecha_servicio"), comida.get("medico_id"), comida.get("comida_medico_id")
    )
    return {
        "clave": clave,
        "campos": {
            "tipo": tipo,
            "momento": dominio.MOMENTO_CIERRE,
            "clave": clave,
            "origen": dominio.ORIGEN_MEDICOS,
            "fecha_servicio": comida["fecha_servicio"],
            "franja_id": comida.get("franja_id"),
            "servicio_id": comida.get("servicio_id"),
            "medico_id": comida.get("medico_id"),
            "comida_medico_id": comida.get("comida_medico_id"),
            "que_paso": comida.get("que_paso", "Diferencia detectada en el cierre."),
            "registros_afectados": 1,
            "valor_en_juego": comida.get("valor_en_juego", 0),
            "detectada_en": ahora_utc().replace(tzinfo=None),
        },
    }


def revisar_periodo(db, trabajo, yo: str) -> dict:
    """Revisión de datos tardíos [API 12.1], [MD 2.9]. La lógica completa (crear
    novedades nuevas, cerrar solas las que ya no aplican, no tocar las resueltas por
    el líder) se implementa en T3. Hoy es un no-op idempotente para que el evento
    `DATOS_TARDIOS_INCLUIDOS` no quede fallido si llega antes de T3."""
    return {"revisado": True, "periodo_id": int(trabajo.datos.get("periodo_id", 0))}


def _registrar_cierre_en_bitacora(db, usuario, periodo_id: int) -> None:
    auditoria.registrar(
        db,
        usuario,
        "cerrar",
        tabla="periodo",
        registro_id=periodo_id,
        despues={"estado": "cerrando"},
    )


__all__ = [
    "cerrar_periodo",
    "cerrar_periodos_vencidos",
    "cruzar_periodo",
    "obtener_periodo",
    "revisar_periodo",
]

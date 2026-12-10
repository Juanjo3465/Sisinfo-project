"""Manejadores de eventos de `liquidacion` (P10) [API 17], [LT 6].

Al importarse (lo hacen `main.py` y `trabajador.py`) suscribe:

- `COMIDA_REGISTRADA` / `COMIDA_MODIFICADA`: refleja la comida en `servicio_prestado`. P7 también
  publica `COMIDA_MODIFICADA` cuando un cambio de convenio o una carga la recalcula, por eso
  `CONVENIO_ACTUALIZADO` y `CARGA_APLICADA` no necesitan manejador propio aquí (CL-06).
- `PERIODO_APROBADO`: congela la foto `final` (CL-02).
- Importa `trabajos` para registrar el trabajo `exportar_liquidacion`: `trabajador.py` solo
  auto-importa `manejadores`, `lector`, `resumen` y `tareas`.

- `ENVIO_CONFIRMADO` y `ENTREGA_MARCADA` (P5): reflejan las dietas, observaciones y peticiones del
  envío. Se lee el estado actual, no el payload; el payload solo dice **qué** revisar:
  `envio_id` (confirmación) o `dieta_id` / `observacion_id` / `peticion_id` (marca de entrega, que
  es el payload real de P5). También se aceptan las formas en plural `<clase>_ids`.

- `NOVEDAD_RESUELTA` y `AJUSTE_REGISTRADO` (P9): reflejan resoluciones de novedades y
  ajustes sobre registros de pacientes y médicos (CL-04, CL-05).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from sgda.core import eventos
from sgda.modulos.liquidacion import (  # noqa: F401 - registra @manejador("exportar_liquidacion")
    actualizacion,
    servicio,
    trabajos,
)


def _id(datos: dict, clave: str) -> int | None:
    valor = datos.get(clave)
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else None


@eventos.al(eventos.Evento.COMIDA_REGISTRADA)
def al_registrar_comida(db: Session, datos: dict) -> None:
    _aplicar_comida(db, datos)


@eventos.al(eventos.Evento.COMIDA_MODIFICADA)
def al_modificar_comida(db: Session, datos: dict) -> None:
    _aplicar_comida(db, datos)


def _aplicar_comida(db: Session, datos: dict) -> None:
    comida_id = _id(datos, "comida_medico_id")
    if comida_id is not None:
        actualizacion.aplicar_comida(db, comida_id)


def _ids(datos: dict, clave: str) -> list[int]:
    valor = datos.get(clave)
    if not isinstance(valor, list | tuple):
        return []
    return [i for i in valor if isinstance(i, int) and not isinstance(i, bool)]


def _uno_o_varios(datos: dict, singular: str) -> list[int]:
    """P5 publica `ENTREGA_MARCADA` con `<clase>_id`; aceptamos también la forma `<clase>_ids`."""
    unico = _id(datos, f"{singular}_id")
    return ([unico] if unico is not None else []) + _ids(datos, f"{singular}_ids")


def _aplicar_elementos(db: Session, datos: dict) -> None:
    actualizacion.aplicar_elementos(
        db,
        envio_id=_id(datos, "envio_id"),
        dieta_ids=_uno_o_varios(datos, "dieta"),
        observacion_ids=_uno_o_varios(datos, "observacion"),
        peticion_ids=_uno_o_varios(datos, "peticion"),
    )


@eventos.al(eventos.Evento.ENVIO_CONFIRMADO)
def al_confirmar_envio(db: Session, datos: dict) -> None:
    _aplicar_elementos(db, datos)


@eventos.al(eventos.Evento.ENTREGA_MARCADA)
def al_marcar_entrega(db: Session, datos: dict) -> None:
    _aplicar_elementos(db, datos)


@eventos.al(eventos.Evento.PERIODO_APROBADO)
def al_aprobar_periodo(db: Session, datos: dict) -> None:
    periodo_id = _id(datos, "periodo_id")
    if periodo_id is not None:
        servicio.congelar_liquidacion(db, periodo_id)


@eventos.al(eventos.Evento.NOVEDAD_RESUELTA)
def al_resolver_novedad(db: Session, datos: dict) -> None:
    """P9 (`cierre`, CL-04): actualiza `servicio_prestado` del registro de la novedad."""
    novedad_id = _id(datos, "novedad_id")
    if novedad_id is None:
        return
    from sgda.modulos.cierre import servicio as cierre_servicio

    novedad = cierre_servicio.obtener_resolucion_novedad(db, novedad_id)
    if novedad is None:
        return
    if novedad.get("comida_medico_id") is not None:
        actualizacion.aplicar_comida(db, int(novedad["comida_medico_id"]))
    dieta_ids = [int(novedad["dieta_programada_id"])] if novedad.get("dieta_programada_id") else []
    obs_ids = [int(novedad["observacion_dieta_id"])] if novedad.get("observacion_dieta_id") else []
    pet_ids = [int(novedad["peticion_extra_id"])] if novedad.get("peticion_extra_id") else []
    if dieta_ids or obs_ids or pet_ids:
        actualizacion.aplicar_elementos(
            db, dieta_ids=dieta_ids, observacion_ids=obs_ids, peticion_ids=pet_ids
        )


@eventos.al(eventos.Evento.AJUSTE_REGISTRADO)
def al_registrar_ajuste(db: Session, datos: dict) -> None:
    """P9 (`cierre`, CL-05): refleja ajustes sobre registros en `servicio_prestado`."""
    ajuste_id = _id(datos, "ajuste_id")
    if ajuste_id is None:
        return
    from sgda.modulos.cierre import servicio as cierre_servicio

    detalles = cierre_servicio.detalles_de_ajuste_para_liquidacion(db, ajuste_id)
    dieta_ids: list[int] = []
    obs_ids: list[int] = []
    pet_ids: list[int] = []
    envio_ids: list[int] = []
    for det in detalles:
        tabla, rid = det["tabla"], int(det["registro_id"])
        if tabla == "comida_medico":
            actualizacion.aplicar_comida(db, rid)
        elif tabla == "dieta_programada":
            dieta_ids.append(rid)
        elif tabla == "observacion_dieta":
            obs_ids.append(rid)
        elif tabla == "peticion_extra":
            pet_ids.append(rid)
        elif tabla == "envio":
            envio_ids.append(rid)
    if dieta_ids or obs_ids or pet_ids:
        actualizacion.aplicar_elementos(
            db, dieta_ids=dieta_ids, observacion_ids=obs_ids, peticion_ids=pet_ids
        )
    for envio_id in envio_ids:
        actualizacion.aplicar_elementos(db, envio_id=envio_id)

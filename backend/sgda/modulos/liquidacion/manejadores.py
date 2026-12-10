"""Manejadores de eventos de `liquidacion` (P10) [API 17], [LT 6].

Al importarse (lo hacen `main.py` y `trabajador.py`) suscribe:

- `COMIDA_REGISTRADA` / `COMIDA_MODIFICADA`: refleja la comida en `servicio_prestado`. P7 también
  publica `COMIDA_MODIFICADA` cuando un cambio de convenio o una carga la recalcula, por eso
  `CONVENIO_ACTUALIZADO` y `CARGA_APLICADA` no necesitan manejador propio aquí (CL-06).
- `PERIODO_APROBADO`: congela la foto `final` (CL-02).
- Importa `trabajos` para registrar el trabajo `exportar_liquidacion`: `trabajador.py` solo
  auto-importa `manejadores`, `lector`, `resumen` y `tareas`.

Los eventos de P4, P5 y P9 (`ENVIO_CONFIRMADO`, `ENTREGA_MARCADA`, `NOVEDAD_RESUELTA`,
`AJUSTE_REGISTRADO`) se suscriben cuando esos paquetes lleguen a `main`.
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


@eventos.al(eventos.Evento.PERIODO_APROBADO)
def al_aprobar_periodo(db: Session, datos: dict) -> None:
    periodo_id = _id(datos, "periodo_id")
    if periodo_id is not None:
        servicio.congelar_liquidacion(db, periodo_id)

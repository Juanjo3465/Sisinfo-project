"""Registro de `reportes` al importarse (web y trabajador) [guía P11 §0.1].

- Importa `trabajos` para registrar `@manejador("exportar_archivo")` (el trabajador
  solo auto-importa `manejadores`, `lector`, `resumen` y `tareas`).
- Importa `servicio` y `listas`, que registran las fuentes de exportación de reportes
  y listados, para que el trabajador las encuentre al procesar un 202.
- Fotos de desempeño por evento (CL-06, D6): `periodo_cerrado` guarda la de cierre y
  `periodo_aprobado` la final, inmutable. Los dos son idempotentes: re-entregar el
  evento no duplica la foto (`dominio.accion_foto`), y corren dentro de la
  transacción que abre `core.eventos` para cada manejador.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from sgda.core import eventos
from sgda.core.eventos import Evento
from sgda.modulos.reportes import (
    adaptadores,
    dominio,
    listas,  # noqa: F401 - registra fuentes de exportación de listas
    servicio,
    trabajos,  # noqa: F401 - registra exportar_archivo
)

# Conecta en producción (web y trabajador) los adaptadores reales de P2, P3, P4, P5, P7, P9 y P10.
adaptadores.conectar()


@eventos.al(Evento.PERIODO_CERRADO)
def foto_al_cerrar_periodo(db: Session, datos: dict) -> None:
    servicio.guardar_foto_de_periodo(db, int(datos["periodo_id"]), dominio.MOMENTO_CIERRE)


@eventos.al(Evento.PERIODO_APROBADO)
def foto_al_aprobar_periodo(db: Session, datos: dict) -> None:
    servicio.guardar_foto_de_periodo(db, int(datos["periodo_id"]), dominio.MOMENTO_APROBACION)

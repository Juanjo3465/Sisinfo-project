"""Trabajo `exportar_archivo`: exportaciones grandes (202) [API 1.8], [guía P11 T1].

Lo registra `reportes/manejadores.py` al importarse (el trabajador solo auto-importa
`manejadores`, `lector`, `resumen` y `tareas`).

- Genera el archivo con la **misma fuente** que el camino síncrono.
- Lo guarda en `archivos` con `clase = "exportacion"`, `subido_por` = quien lo pidió
  (nunca `ID_SISTEMA`: con otro dueño, su `GET /archivos/{id}` daría 403) y vence a
  los 7 días (la depuración es de B2).
- Idempotente: el `archivo_id` queda como punto de control en la misma transacción
  que la fila del archivo. Si el préstamo vence y otro trabajador lo retoma, devuelve
  el mismo archivo sin generar otro.
- No registra verificador de acceso para `"exportacion"`: sin verificador, `archivos`
  solo deja descargar a quien lo subió, que es lo que se quiere. Registrar uno
  chocaría con P10, que también exporta (ver guía P11 T1).
"""

from __future__ import annotations

import io
from datetime import datetime

from sqlalchemy.orm import Session

from sgda.core import trabajos
from sgda.core.tiempo import ahora_utc
from sgda.modulos.archivos import servicio as archivos
from sgda.modulos.reportes import exportacion


def _archivo_previo(punto_control: object) -> int | None:
    if isinstance(punto_control, dict) and isinstance(punto_control.get("archivo_id"), int):
        return punto_control["archivo_id"]
    return None


@trabajos.manejador(exportacion.TIPO_TRABAJO, reanudable=True)
def exportar_archivo(
    db: Session, trabajo: trabajos.TrabajoTomado, yo: str, ahora: datetime | None = None
) -> dict:
    previo = _archivo_previo(trabajo.punto_control)
    if previo is not None:
        return {"archivo_id": previo}

    datos = trabajo.datos
    momento = ahora or ahora_utc()
    solicitante = exportacion.Solicitante.desde_json(datos["solicitante"])
    origen = exportacion.obtener_fuente(datos["fuente"])
    with db.begin():
        archivo = exportacion.generar_archivo(
            db, solicitante, origen, datos["formato"], datos["filtros"], momento
        )
        info = archivos.guardar_archivo(
            db,
            nombre_original=archivo.nombre,
            clase=archivos.CLASE_EXPORTACION,
            flujo=io.BytesIO(archivo.contenido),
            subido_por=int(datos["usuario_solicitante_id"]),
            expira_en=momento + archivos.VIGENCIA_EXPORTACION,
            filas=archivo.filas,
        )
        trabajos.guardar_punto_control(db, trabajo.id, {"archivo_id": info.id})
    return {"archivo_id": info.id}

"""Trabajo en segundo plano `exportar_liquidacion` [API 13], [LT 8.3], [LT 11.4].

Arma el libro Excel (`factura` o `matriz`), lo guarda como archivo de clase `exportacion`
a nombre de quien lo pidió (así puede descargarlo con `GET /archivos/{id}`; P11 registrará el
verificador de acceso de la clase) y devuelve el `archivo_id`. Lo registra `manejadores.py`
al importarlo, porque el trabajador no importa `trabajos` por su cuenta.
"""

from __future__ import annotations

import io
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from sgda.core import trabajos
from sgda.core.tiempo import ahora_utc
from sgda.core.trabajos import TrabajoTomado
from sgda.modulos.archivos import servicio as archivos
from sgda.modulos.liquidacion import exportacion, servicio

VIGENCIA_ARCHIVO = timedelta(days=7)


@trabajos.manejador(servicio.TIPO_TRABAJO_EXPORTAR)
def exportar_liquidacion(db: Session, trabajo: TrabajoTomado, yo: str) -> dict[str, Any]:
    datos = trabajo.datos
    plantilla = str(datos["plantilla"])
    desde = date.fromisoformat(datos["desde"])
    hasta = date.fromisoformat(datos["hasta"])
    periodo_id = datos.get("periodo_id")
    solicitante = int(datos["usuario_solicitante_id"])

    with db.begin():
        contenido = servicio.datos_exportacion(
            db, desde, hasta, periodo_id=int(periodo_id) if periodo_id is not None else None
        )
        contenido["titulo"] = (
            "Factura de liquidación" if plantilla == "factura" else "Matriz de consumo"
        )
        libro = exportacion.construir(plantilla, contenido)
        flujo = io.BytesIO()
        libro.save(flujo)
        flujo.seek(0)
        info = archivos.guardar_archivo(
            db,
            nombre_original=f"liquidacion_{plantilla}_{desde.isoformat()}_{hasta.isoformat()}.xlsx",
            clase=archivos.CLASE_EXPORTACION,
            flujo=flujo,
            subido_por=solicitante,  # nunca ID_SISTEMA: no podría descargarlo
            expira_en=ahora_utc() + VIGENCIA_ARCHIVO,
        )
    return {"archivo_id": info.id, "plantilla": plantilla}

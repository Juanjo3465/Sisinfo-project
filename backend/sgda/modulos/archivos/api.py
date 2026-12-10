"""`GET /archivos/{id}` [API 5], [LT 10]: descarga de un archivo guardado.

Solo traduce HTTP ↔ servicio. El permiso lo decide el dueño de la clase del archivo
(`registrar_verificador_acceso`); sin dueño, solo quien lo subió.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from sgda.core.db import cerrar_lectura, sesion_bd
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.archivos import servicio
from sgda.modulos.archivos.validacion import disposicion_adjunto

router = APIRouter(prefix="/archivos", tags=["archivos"])


@router.get("/{archivo_id}")
def descargar(
    archivo_id: Annotated[int, Path(ge=1)],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> StreamingResponse:
    info = servicio.verificar_descarga(db, archivo_id, usuario)
    # Cierra la transacción implícita de lectura antes de `@caso_de_uso` en registrar_descarga.
    cerrar_lectura(db)
    flujo = servicio.flujo_para_descarga(info)
    try:
        servicio.registrar_descarga(db, usuario, info)
    except BaseException:
        flujo.close()  # type: ignore[attr-defined]
        raise
    return StreamingResponse(
        flujo,
        media_type=info.tipo_mime,
        headers={
            "Content-Disposition": disposicion_adjunto(info.nombre_original),
            "Content-Length": str(info.tamano_bytes),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )

"""Pruebas de `GET /archivos/{id}` contra MySQL 8 + S3 [API 5], [guía B2 T2].

Requieren `SGDA_TEST_BD_URL` y `SGDA_TEST_S3_*` (ver `conftest.py`).
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.seguridad import usuario_actual
from sgda.core.tiempo import ahora_utc
from sgda.modulos.archivos import servicio
from sgda.modulos.archivos.api import router
from sgda.modulos.auditoria.modelos import Bitacora

from .test_servicio import CONTENIDOS, _guardar

MIMES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "xls": "application/vnd.ms-excel",
    "csv": "text/csv",
}


@pytest.fixture
def cliente(fabrica_sesion_pruebas, monkeypatch):
    monkeypatch.setattr(servicio, "_verificadores", {})
    monkeypatch.setattr(
        "sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas, raising=False
    )
    from sgda.modulos.auditoria import manejadores  # noqa: F401 - registra la bitácora

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router, prefix="/api/v1")

    def abrir():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = abrir
    return app, TestClient(app)


def _como(app, usuario):
    app.dependency_overrides[usuario_actual] = lambda: usuario


def _acciones(fabrica) -> list[str]:
    with fabrica() as db:
        return list(db.scalars(select(Bitacora.accion).order_by(Bitacora.id)))


@pytest.mark.parametrize("tipo", ["xlsx", "xls", "csv"])
def test_descarga_los_bytes_exactos_y_deja_bitacora(
    cliente, fabrica_sesion_pruebas, almacen_s3, dos_usuarios, tipo
):
    app, http = cliente
    quien_sube, _ = dos_usuarios
    info = _guardar(fabrica_sesion_pruebas, quien_sube, CONTENIDOS[tipo], nombre=f"lista.{tipo}")
    _como(app, quien_sube)

    r = http.get(f"/api/v1/archivos/{info.id}")

    assert r.status_code == 200
    assert r.content == CONTENIDOS[tipo]
    assert r.headers["content-type"].startswith(MIMES[tipo])
    assert r.headers["content-length"] == str(len(CONTENIDOS[tipo]))
    assert f'filename="lista.{tipo}"' in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "private, no-store"
    assert _acciones(fabrica_sesion_pruebas) == ["descargar"]


def test_otro_usuario_recibe_403_y_evento_sin_descarga(
    cliente, fabrica_sesion_pruebas, almacen_s3, dos_usuarios
):
    app, http = cliente
    quien_sube, otra = dos_usuarios
    info = _guardar(fabrica_sesion_pruebas, quien_sube, CONTENIDOS["csv"])
    _como(app, otra)

    r = http.get(f"/api/v1/archivos/{info.id}")

    assert r.status_code == 403
    assert "descargar" not in _acciones(fabrica_sesion_pruebas)


def test_archivo_inexistente_da_404(cliente, esquema_creable, dos_usuarios):
    app, http = cliente
    _como(app, dos_usuarios[0])
    assert http.get("/api/v1/archivos/987654").status_code == 404


def test_id_invalido_da_400(cliente, esquema_creable, dos_usuarios):
    app, http = cliente
    _como(app, dos_usuarios[0])
    r = http.get("/api/v1/archivos/0")
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == "datos_invalidos"


def test_exportacion_vencida_da_404_sin_borrar_el_objeto(
    cliente, fabrica_sesion_pruebas, almacen_s3, dos_usuarios
):
    app, http = cliente
    quien_sube, _ = dos_usuarios
    info = _guardar(
        fabrica_sesion_pruebas,
        quien_sube,
        CONTENIDOS["csv"],
        clase="exportacion",
        expira_en=ahora_utc() - timedelta(minutes=1),
    )
    _como(app, quien_sube)

    assert http.get(f"/api/v1/archivos/{info.id}").status_code == 404
    almacen_s3.head_object(Bucket=almacen_s3_bucket(), Key=info.sha256_hex)


def almacen_s3_bucket() -> str:
    from sgda.core.config import ajustes

    return ajustes.s3_bucket


def test_objeto_ausente_da_503(cliente, fabrica_sesion_pruebas, almacen_s3, dos_usuarios):
    app, http = cliente
    quien_sube, _ = dos_usuarios
    info = _guardar(fabrica_sesion_pruebas, quien_sube, CONTENIDOS["csv"])
    almacen_s3.delete_object(Bucket=almacen_s3_bucket(), Key=info.sha256_hex)
    _como(app, quien_sube)

    assert http.get(f"/api/v1/archivos/{info.id}").status_code == 503
    assert "descargar" not in _acciones(fabrica_sesion_pruebas)

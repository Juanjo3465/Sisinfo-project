"""`POST /cargas` por HTTP (multipart, `Idempotency-Key`, 202) [API 1.6], [API 5].

Requieren `SGDA_TEST_BD_URL` y `SGDA_TEST_S3_*`, y `python-multipart` instalado."""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import Trabajo
from sgda.core.seguridad import usuario_actual
from sgda.modulos.archivos import servicio as archivos_servicio
from sgda.modulos.archivos.api import router as router_archivos
from sgda.modulos.archivos.modelos import Archivo
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.cargas import servicio as cargas_servicio
from sgda.modulos.cargas.api import router
from sgda.modulos.cargas.modelos import Carga

from .lector_falso import csv_de

CLAVE = "aaaaaaaa-1111-2222-3333-bbbbbbbbbbbb"
FORMULARIO = {"tipo": "convenios", "mes": "2026-11", "modo": "novedades"}


@pytest.fixture
def cliente(fabrica_sesion_pruebas, trabajos_en_pruebas, almacen_s3, lector):
    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router, prefix="/api/v1")

    def abrir():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = abrir
    return app, TestClient(app, raise_server_exceptions=False)


def _subir(http, *, clave=CLAVE, contenido=None, formulario=None):
    contenido = csv_de([("101", "NORMAL")]) if contenido is None else contenido
    cabeceras = {"Idempotency-Key": clave} if clave else {}
    return http.post(
        "/api/v1/cargas",
        data=FORMULARIO if formulario is None else formulario,
        files={"archivo": ("datos.csv", contenido, "text/csv")},
        headers=cabeceras,
    )


def _contar(fabrica, modelo) -> int:
    with fabrica() as db:
        return db.scalar(select(func.count()).select_from(modelo))


def test_subir_responde_202_con_trabajo_y_recurso(cliente, fabrica_sesion_pruebas, quien_carga):
    app, http = cliente
    app.dependency_overrides[usuario_actual] = lambda: quien_carga[0]

    r = _subir(http)

    assert r.status_code == 202
    cuerpo = r.json()
    assert cuerpo["trabajo"]["tipo"] == "validar_carga"
    assert cuerpo["trabajo"]["estado"] == "pendiente"
    with fabrica_sesion_pruebas() as db:
        carga_id = db.scalar(select(Carga.id))
        assert db.scalar(select(Bitacora.accion)) == "crear"
    assert cuerpo["recurso"] == f"/api/v1/cargas/{carga_id}"


def test_la_misma_clave_no_duplica_la_carga(cliente, fabrica_sesion_pruebas, quien_carga):
    app, http = cliente
    app.dependency_overrides[usuario_actual] = lambda: quien_carga[0]

    primera = _subir(http)
    segunda = _subir(http)

    assert primera.status_code == segunda.status_code == 202
    assert primera.json() == segunda.json()
    assert _contar(fabrica_sesion_pruebas, Carga) == 1
    assert _contar(fabrica_sesion_pruebas, Trabajo) == 1
    assert _contar(fabrica_sesion_pruebas, Archivo) == 1


def test_otra_clave_crea_otra_carga(cliente, fabrica_sesion_pruebas, quien_carga):
    app, http = cliente
    app.dependency_overrides[usuario_actual] = lambda: quien_carga[0]
    _subir(http, clave=CLAVE)
    _subir(http, clave="cccccccc-1111-2222-3333-dddddddddddd")
    assert _contar(fabrica_sesion_pruebas, Carga) == 2


def test_sin_idempotency_key_da_400(cliente, quien_carga):
    app, http = cliente
    app.dependency_overrides[usuario_actual] = lambda: quien_carga[0]
    assert _subir(http, clave=None).status_code == 400


def test_sin_permiso_da_403(cliente, fabrica_sesion_pruebas, quien_carga, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.notificar_evento_seguridad", lambda *a, **k: None)
    app, http = cliente
    app.dependency_overrides[usuario_actual] = lambda: quien_carga[1]

    r = _subir(http)

    assert r.status_code == 403
    assert _contar(fabrica_sesion_pruebas, Carga) == 0
    assert _contar(fabrica_sesion_pruebas, Archivo) == 0


def test_formulario_incompleto_da_400_con_el_campo(cliente, quien_carga):
    app, http = cliente
    app.dependency_overrides[usuario_actual] = lambda: quien_carga[0]

    r = _subir(http, formulario={"tipo": "convenios"})

    assert r.status_code == 400
    assert "mes" in r.text


def test_sin_archivo_da_400(cliente, quien_carga):
    app, http = cliente
    app.dependency_overrides[usuario_actual] = lambda: quien_carga[0]
    r = http.post("/api/v1/cargas", data=FORMULARIO, headers={"Idempotency-Key": CLAVE})
    assert r.status_code == 400


def test_un_fallo_no_cachea_la_clave_y_el_reintento_funciona(
    cliente, fabrica_sesion_pruebas, quien_carga
):
    app, http = cliente
    app.dependency_overrides[usuario_actual] = lambda: quien_carga[0]

    malo = _subir(http, formulario={"tipo": "convenios"})
    bueno = _subir(http)  # misma clave: el 400 anterior la liberó

    assert malo.status_code == 400
    assert bueno.status_code == 202
    assert _contar(fabrica_sesion_pruebas, Carga) == 1


def test_misma_clave_con_distinto_archivo_o_tipo_da_400(cliente, quien_carga):
    app, http = cliente
    app.dependency_overrides[usuario_actual] = lambda: quien_carga[0]

    primera = _subir(http, contenido=csv_de([("101", "NORMAL")]))
    assert primera.status_code == 202

    otro_archivo = _subir(http, contenido=csv_de([("102", "BLANDA")]))
    assert otro_archivo.status_code == 400
    assert otro_archivo.json()["error"]["codigo"] == "datos_invalidos"

    otro_tipo = _subir(
        http,
        formulario={"tipo": "biometrico", "mes": "2026-11", "modo": "novedades"},
    )
    assert otro_tipo.status_code == 400
    assert otro_tipo.json()["error"]["codigo"] == "datos_invalidos"


def test_descarga_archivo_carga_permisos_por_rol(
    cliente, fabrica_sesion_pruebas, quien_carga, monkeypatch
):
    app, http = cliente
    app.include_router(router_archivos, prefix="/api/v1")
    monkeypatch.setattr(
        archivos_servicio,
        "_verificadores",
        {archivos_servicio.CLASE_CARGA: cargas_servicio.puede_descargar_archivo_carga},
    )
    monkeypatch.setattr("sgda.core.seguridad.notificar_evento_seguridad", lambda *a, **k: None)

    creador, otro_usuario = quien_carga
    app.dependency_overrides[usuario_actual] = lambda: creador
    assert _subir(http).status_code == 202

    with fabrica_sesion_pruebas() as db:
        archivo_id = db.scalar(select(Archivo.id))

    colega = replace(otro_usuario, permisos=creador.permisos)
    hoteleria = replace(otro_usuario, permisos=frozenset({cargas_servicio.PERMISO_CONSULTAR_TODAS}))
    otro_rol = replace(otro_usuario, permisos=frozenset({"otro.permiso"}))

    app.dependency_overrides[usuario_actual] = lambda: hoteleria
    assert http.get(f"/api/v1/archivos/{archivo_id}").status_code == 200

    app.dependency_overrides[usuario_actual] = lambda: colega
    assert http.get(f"/api/v1/archivos/{archivo_id}").status_code == 200

    app.dependency_overrides[usuario_actual] = lambda: otro_rol
    assert http.get(f"/api/v1/archivos/{archivo_id}").status_code == 403

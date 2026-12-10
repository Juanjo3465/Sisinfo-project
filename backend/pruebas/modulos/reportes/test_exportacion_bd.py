"""Exportación de punta a punta contra MySQL 8 + MinIO/S3 [guía P11 T1], CL-02, CL-03.

Un endpoint de prueba `GET /api/v1/prueba/exportar?formato=` se monta como lo hará
cada `…/exportar` real (permiso ya comprobado, `FormatoExportacion` en el query,
`exportar_o_encolar` + `respuesta_http`) sobre una fuente sintética. Junto a él va el
router real de `GET /archivos/{id}` para probar la descarga.

Requieren `SGDA_TEST_BD_URL` y `SGDA_TEST_S3_*`; sin ellas se omiten.
"""

from __future__ import annotations

import io
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated

import pytest
from fastapi import APIRouter, Depends, FastAPI, Query
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sgda.core import trabajos
from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import Trabajo
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.core.tiempo import ahora_utc
from sgda.modulos.archivos import servicio as archivos
from sgda.modulos.archivos.api import router as router_archivos
from sgda.modulos.archivos.modelos import Archivo
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.reportes import exportacion
from sgda.modulos.reportes import trabajos as trabajos_reportes

from ..archivos.conftest import almacen_s3, dos_usuarios  # noqa: F401

YO = "trabajador-pruebas-p11"
FUENTE = "prueba"
MALICIOSO = '=HYPERLINK("http://ejemplo.test","clic")'


class _Datos:
    """Filas sintéticas de la fuente; cada prueba fija cuántas hay."""

    cantidad = 3
    fallar = False


def _filas(solicitante: exportacion.Solicitante) -> list[tuple]:
    filas = []
    for i in range(_Datos.cantidad):
        texto = MALICIOSO if i == 0 else f"Observación sintética {i}"
        # Alcance: Hotelería nunca recibe el texto clínico (como CL-08).
        clinico = None if solicitante.rol == "hoteleria" else texto
        filas.append((f"Piso {i % 3 + 4}", clinico, i + 1, Decimal("1234.50")))
    return filas


def _contar(db, solicitante, filtros) -> int:
    assert filtros["desde"] == "2026-11-01"  # la fuente siempre recibe JSON
    return _Datos.cantidad


def _generar(db, solicitante, filtros) -> exportacion.Tabla:
    if _Datos.fallar:
        raise RuntimeError("la fuente falló")
    return exportacion.Tabla(
        titulo="Lista sintética",
        columnas=("Servicio", "Observaciones", "Cantidad", "Valor"),
        filas=_filas(solicitante),
        columnas_total=(2, 3),
    )


@pytest.fixture
def app(fabrica_sesion_pruebas, monkeypatch, almacen_s3, dos_usuarios):  # noqa: F811
    monkeypatch.setattr(exportacion, "_fuentes", {})
    exportacion.registrar_fuente(
        exportacion.FuenteExportacion(FUENTE, "lista-sintetica", _contar, _generar)
    )
    monkeypatch.setattr(archivos, "_verificadores", {})
    monkeypatch.setattr(trabajos, "FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr(
        "sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas, raising=False
    )
    monkeypatch.setattr(_Datos, "cantidad", 3)
    monkeypatch.setattr(_Datos, "fallar", False)
    from sgda.modulos.auditoria import manejadores  # noqa: F401 - registra la bitácora
    from sgda.modulos.reportes import manejadores as _reportes  # noqa: F401

    router = APIRouter()

    @router.get("/prueba/exportar")
    def exportar(
        formato: Annotated[exportacion.FormatoExportacion, Query()],
        usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
        db: Annotated[Session, Depends(sesion_bd)],
    ):
        resultado = exportacion.exportar_o_encolar(
            db,
            usuario,
            fuente=FUENTE,
            formato=formato,
            filtros={"desde": date(2026, 11, 1), "q": "Paciente Sintético"},
        )
        return exportacion.respuesta_http(resultado)

    aplicacion = FastAPI()
    registrar_manejadores_error(aplicacion)
    aplicacion.include_router(router, prefix="/api/v1")
    aplicacion.include_router(router_archivos, prefix="/api/v1")

    def abrir():
        with fabrica_sesion_pruebas() as db:
            yield db

    aplicacion.dependency_overrides[sesion_bd] = abrir
    solicitante, otra = dos_usuarios
    return aplicacion, TestClient(aplicacion), solicitante, otra


def _como(aplicacion, usuario: UsuarioActual) -> None:
    aplicacion.dependency_overrides[usuario_actual] = lambda: usuario


def _exportaciones(fabrica) -> list[Bitacora]:
    with fabrica() as db:
        return list(db.scalars(select(Bitacora).where(Bitacora.accion == "exportar")))


def _contar_tabla(fabrica, modelo) -> int:
    with fabrica() as db:
        return db.scalar(select(func.count()).select_from(modelo))


# --- 200 síncrono ---------------------------------------------------------------


def test_cl03_exportacion_corta_responde_200_con_archivo_y_bitacora(app, fabrica_sesion_pruebas):
    aplicacion, cliente, solicitante, _ = app
    _como(aplicacion, solicitante)

    respuesta = cliente.get("/api/v1/prueba/exportar", params={"formato": "xlsx"})

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith(exportacion.TIPOS_MIME["xlsx"])
    assert respuesta.headers["content-disposition"].startswith('attachment; filename="lista-')
    assert respuesta.headers["cache-control"] == "private, no-store"
    hoja = load_workbook(io.BytesIO(respuesta.content)).active
    assert (hoja.cell(row=2, column=2).data_type, hoja.cell(row=2, column=2).value) == (
        "s",
        MALICIOSO,
    )  # CL-02 de punta a punta
    assert hoja.cell(row=5, column=3).value == "=SUM(C2:C4)"

    [fila] = _exportaciones(fabrica_sesion_pruebas)
    assert fila.usuario_id == solicitante.id
    assert fila.registro_id is None
    assert fila.despues == {
        "fuente": FUENTE,
        "formato": "xlsx",
        "filas": 3,
        "modo": "directa",
        "filtros": {"desde": "2026-11-01", "q": "[omitido]"},
    }
    assert _contar_tabla(fabrica_sesion_pruebas, Trabajo) == 0


def test_pdf_corto_es_sincrono(app, fabrica_sesion_pruebas):
    pytest.importorskip("reportlab")
    aplicacion, cliente, solicitante, _ = app
    _como(aplicacion, solicitante)
    respuesta = cliente.get("/api/v1/prueba/exportar", params={"formato": "pdf"})
    assert respuesta.status_code == 200
    assert respuesta.content.startswith(b"%PDF")
    assert _exportaciones(fabrica_sesion_pruebas)[0].despues["formato"] == "pdf"


def test_d4_csv_no_se_acepta_por_la_api(app, fabrica_sesion_pruebas):
    aplicacion, cliente, solicitante, _ = app
    _como(aplicacion, solicitante)
    respuesta = cliente.get("/api/v1/prueba/exportar", params={"formato": "csv"})
    assert respuesta.status_code == 400
    assert respuesta.json()["error"]["codigo"] == "datos_invalidos"
    assert _exportaciones(fabrica_sesion_pruebas) == []


# --- Umbral ---------------------------------------------------------------------


def test_cl03_justo_en_el_umbral_es_200_y_uno_mas_es_202(app, monkeypatch):
    aplicacion, cliente, solicitante, _ = app
    _como(aplicacion, solicitante)
    monkeypatch.setattr(exportacion, "UMBRAL_EXPORTACION_SYNC", 4)

    monkeypatch.setattr(_Datos, "cantidad", 4)
    assert cliente.get("/api/v1/prueba/exportar", params={"formato": "xlsx"}).status_code == 200

    monkeypatch.setattr(_Datos, "cantidad", 5)
    assert cliente.get("/api/v1/prueba/exportar", params={"formato": "xlsx"}).status_code == 202


def test_pdf_sobre_el_umbral_responde_400_sin_trabajo_ni_bitacora(
    app, monkeypatch, fabrica_sesion_pruebas
):
    aplicacion, cliente, solicitante, _ = app
    _como(aplicacion, solicitante)
    monkeypatch.setattr(exportacion, "UMBRAL_EXPORTACION_SYNC", 2)

    respuesta = cliente.get("/api/v1/prueba/exportar", params={"formato": "pdf"})

    assert respuesta.status_code == 400
    assert "formato" in respuesta.json()["error"]["campos"]
    assert _contar_tabla(fabrica_sesion_pruebas, Trabajo) == 0
    assert _exportaciones(fabrica_sesion_pruebas) == []


# --- 202 asíncrono y descarga ---------------------------------------------------


def _exportar_grande(app, monkeypatch, usuario) -> int:
    aplicacion, cliente, *_ = app
    _como(aplicacion, usuario)
    monkeypatch.setattr(exportacion, "UMBRAL_EXPORTACION_SYNC", 2)
    respuesta = cliente.get("/api/v1/prueba/exportar", params={"formato": "xlsx"})
    assert respuesta.status_code == 202
    cuerpo = respuesta.json()
    assert cuerpo["trabajo"]["tipo"] == exportacion.TIPO_TRABAJO
    assert cuerpo["trabajo"]["estado"] == "pendiente"
    return cuerpo["trabajo"]["id"]


def _resultado(fabrica, trabajo_id) -> Trabajo:
    with fabrica() as db:
        return db.get(Trabajo, trabajo_id)


def test_cl03_exportacion_grande_202_trabajo_y_descarga_solo_del_solicitante(
    app, monkeypatch, fabrica_sesion_pruebas
):
    aplicacion, cliente, solicitante, otra = app
    trabajo_id = _exportar_grande(app, monkeypatch, solicitante)

    trabajo = _resultado(fabrica_sesion_pruebas, trabajo_id)
    assert trabajo.creado_por == solicitante.id  # GET /trabajos/{id} es suyo
    assert trabajo.datos["usuario_solicitante_id"] == solicitante.id
    assert trabajo.datos["filtros"]["q"] == "Paciente Sintético"  # lo necesita la fuente
    [fila] = _exportaciones(fabrica_sesion_pruebas)
    assert (fila.tabla, fila.registro_id) == ("trabajo", trabajo_id)
    assert fila.despues["modo"] == "trabajo"
    assert fila.despues["filtros"]["q"] == "[omitido]"

    antes = ahora_utc().replace(tzinfo=None)
    assert trabajos.procesar_uno(YO)
    trabajo = _resultado(fabrica_sesion_pruebas, trabajo_id)
    assert trabajo.estado == "terminado"
    archivo_id = trabajo.resultado["archivo_id"]

    with fabrica_sesion_pruebas() as db:
        archivo = db.get(Archivo, archivo_id)
    assert archivo.clase == "exportacion"
    assert archivo.subido_por == solicitante.id  # nunca ID_SISTEMA
    assert archivo.filas == 3
    assert timedelta(days=6, hours=23) < archivo.expira_en - antes <= timedelta(days=7, minutes=1)

    _como(aplicacion, solicitante)
    descarga = cliente.get(f"/api/v1/archivos/{archivo_id}")
    assert descarga.status_code == 200
    hoja = load_workbook(io.BytesIO(descarga.content)).active
    assert hoja.cell(row=2, column=2).value == MALICIOSO
    assert hoja.cell(row=2, column=2).data_type == "s"

    _como(aplicacion, otra)
    assert cliente.get(f"/api/v1/archivos/{archivo_id}").status_code == 403


def test_trabajo_retomado_no_duplica_el_archivo(app, monkeypatch, fabrica_sesion_pruebas):
    _, _, solicitante, _ = app
    trabajo_id = _exportar_grande(app, monkeypatch, solicitante)
    assert trabajos.procesar_uno(YO)
    primero = _resultado(fabrica_sesion_pruebas, trabajo_id).resultado["archivo_id"]

    # Simula que el préstamo venció y otro trabajador lo retoma.
    with fabrica_sesion_pruebas() as db, db.begin():
        db.get(Trabajo, trabajo_id).estado = "pendiente"
    assert trabajos.procesar_uno(YO + "-2")

    assert _resultado(fabrica_sesion_pruebas, trabajo_id).resultado["archivo_id"] == primero
    assert _contar_tabla(fabrica_sesion_pruebas, Archivo) == 1


def test_el_trabajo_respeta_el_alcance_del_solicitante(app, monkeypatch, fabrica_sesion_pruebas):
    aplicacion, cliente, solicitante, _ = app
    hoteleria = replace(solicitante, rol="hoteleria")
    trabajo_id = _exportar_grande(app, monkeypatch, hoteleria)
    assert trabajos.procesar_uno(YO)
    archivo_id = _resultado(fabrica_sesion_pruebas, trabajo_id).resultado["archivo_id"]

    _como(aplicacion, hoteleria)
    hoja = load_workbook(io.BytesIO(cliente.get(f"/api/v1/archivos/{archivo_id}").content)).active
    textos = [hoja.cell(row=f, column=2).value for f in range(2, 5)]
    assert all(t in (None, "") for t in textos)  # sin texto clínico


def test_si_la_fuente_falla_no_queda_archivo(app, monkeypatch, fabrica_sesion_pruebas):
    _, _, solicitante, _ = app
    trabajo_id = _exportar_grande(app, monkeypatch, solicitante)
    monkeypatch.setattr(_Datos, "fallar", True)

    assert trabajos.procesar_uno(YO)

    trabajo = _resultado(fabrica_sesion_pruebas, trabajo_id)
    assert trabajo.estado != "terminado"
    assert "la fuente falló" not in (trabajo.ultimo_error or "")  # mensaje seguro
    assert _contar_tabla(fabrica_sesion_pruebas, Archivo) == 0


def test_manejador_directo_con_punto_de_control_devuelve_el_mismo_archivo():
    tomado = trabajos.TrabajoTomado(
        id=1,
        tipo=exportacion.TIPO_TRABAJO,
        datos={},
        punto_control={"archivo_id": 42},
        intentos=2,
        max_intentos=5,
    )
    assert trabajos_reportes.exportar_archivo(None, tomado, YO) == {"archivo_id": 42}

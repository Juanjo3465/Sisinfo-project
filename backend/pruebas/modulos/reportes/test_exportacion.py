"""Pruebas unitarias del servicio común de exportación (sin BD ni S3) [guía P11 T1].

CL-02 (anti-inyección de fórmulas), totales del sistema, formatos públicos (D4),
filtros sin texto libre en la bitácora, cabecera de descarga y registro de puertos.
"""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from decimal import Decimal

import pytest
from openpyxl import load_workbook
from pydantic import TypeAdapter, ValidationError

from sgda.core import trabajos
from sgda.modulos.reportes import exportacion, puertos
from sgda.modulos.reportes.exportacion import FuenteExportacion, Tabla

from .dobles import DobleEnvios, todos_los_dobles

MALICIOSOS = [
    "=CMD|' /C calc'!A0",
    "+SUM(A1:A2)",
    "-1+1",
    "@SUM(1+1)",
    "  =1+1",
    "\t=1+1",
    "\n=1+1",
    "\r=1+1",
    '=HYPERLINK("http://ejemplo.test","clic")',
]


def _hoja(contenido: bytes):
    return load_workbook(io.BytesIO(contenido)).active


def _tabla(filas, columnas_total=()):
    return Tabla(
        titulo="Prueba [x]: lista/2",
        columnas=("Servicio", "Cantidad", "Valor"),
        filas=filas,
        columnas_total=columnas_total,
    )


# --- CL-02 · XLSX y CSV ---------------------------------------------------------


@pytest.mark.parametrize("malicioso", MALICIOSOS)
def test_cl02_xlsx_escribe_formulas_de_usuario_como_texto(malicioso):
    hoja = _hoja(exportacion.renderizar(_tabla([(malicioso, 1, Decimal("2.50"))]), "xlsx"))
    celda = hoja.cell(row=2, column=1)
    assert celda.data_type == "s"
    # XML normaliza \r a \n al guardar; sigue siendo texto, que es lo que protege.
    assert celda.value == malicioso.replace("\r", "\n")


def test_cl02_xlsx_cabecera_maliciosa_tambien_es_texto():
    tabla = Tabla(titulo="t", columnas=("=1+1", "ok"), filas=[])
    celda = _hoja(exportacion.renderizar(tabla, "xlsx")).cell(row=1, column=1)
    assert (celda.data_type, celda.value) == ("s", "=1+1")


@pytest.mark.parametrize("malicioso", MALICIOSOS)
def test_cl02_csv_antepone_comilla(malicioso):
    contenido = exportacion.renderizar(_tabla([(malicioso, 1, Decimal("2.50"))]), "csv")
    filas = list(csv.reader(io.StringIO(contenido.decode("utf-8-sig"))))
    assert filas[1][0] == "'" + malicioso


def test_csv_numeros_reales_no_se_escapan_y_lleva_bom():
    contenido = exportacion.renderizar(_tabla([("Piso 4", -5, Decimal("-1.20"))]), "csv")
    assert contenido.startswith(b"\xef\xbb\xbf")
    filas = list(csv.reader(io.StringIO(contenido.decode("utf-8-sig"))))
    assert filas[1] == ["Piso 4", "-5", "-1.20"]


# --- Totales del sistema --------------------------------------------------------


def test_xlsx_fila_total_es_formula_del_sistema():
    filas = [("Piso 4", 2, Decimal("10.10")), ("Piso 5", 3, Decimal("0.20"))]
    hoja = _hoja(exportacion.renderizar(_tabla(filas, columnas_total=(1, 2)), "xlsx"))
    assert hoja.cell(row=4, column=1).value == "Total"
    assert hoja.cell(row=4, column=2).value == "=SUM(B2:B3)"
    assert hoja.cell(row=4, column=2).data_type == "f"
    assert hoja.cell(row=4, column=3).value == "=SUM(C2:C3)"


def test_xlsx_total_sin_filas_no_es_referencia_circular():
    hoja = _hoja(exportacion.renderizar(_tabla([], columnas_total=(1,)), "xlsx"))
    assert hoja.cell(row=2, column=1).value == "Total"
    assert hoja.cell(row=2, column=2).value == 0


def test_csv_total_en_decimal_exacto_e_ignora_vacios():
    filas = [("a", 1, Decimal("0.1")), ("b", None, Decimal("0.2"))]
    contenido = exportacion.renderizar(_tabla(filas, columnas_total=(1, 2)), "csv")
    ultima = list(csv.reader(io.StringIO(contenido.decode("utf-8-sig"))))[-1]
    assert ultima == ["Total", "1", "0.3"]  # no 0.30000000000000004


def test_columnas_total_fuera_de_rango_es_error_de_programacion():
    with pytest.raises(ValueError):
        exportacion.renderizar(_tabla([], columnas_total=(7,)), "xlsx")


def test_nombre_de_hoja_saneado_y_corto():
    tabla = Tabla(titulo="Reporte [nov]: a/b*c?" + "x" * 40, columnas=("a",), filas=[])
    hoja = _hoja(exportacion.renderizar(tabla, "xlsx"))
    assert len(hoja.title) <= 31
    assert not set("[]:*?/\\") & set(hoja.title)


# --- PDF ------------------------------------------------------------------------


def test_texto_pdf_escapa_marcas_de_reportlab():
    texto = exportacion.texto_pdf("<link href='http://ejemplo.test'>clic</link> & <b>")
    assert "<" not in texto and ">" not in texto
    assert texto.startswith("&lt;link")


def test_texto_pdf_formato_colombiano():
    assert exportacion.texto_pdf(Decimal("1234567.5")) == "1.234.567,50"
    assert exportacion.texto_pdf(12000) == "12.000"
    assert exportacion.texto_pdf(date(2026, 12, 8)) == "08/12/2026"
    assert exportacion.texto_pdf(True) == "Sí"
    assert exportacion.texto_pdf(None) == ""


def test_pdf_se_genera_con_texto_malicioso_y_totales():
    pytest.importorskip("reportlab")
    filas = [(m, 1, Decimal("1.00")) for m in MALICIOSOS] + [("<font size=90>x", 2, None)]
    contenido = exportacion.renderizar(_tabla(filas, columnas_total=(1, 2)), "pdf")
    assert contenido.startswith(b"%PDF")


# --- Formatos, filtros y cabecera -----------------------------------------------


def test_d4_formato_publico_solo_xlsx_y_pdf():
    adaptador = TypeAdapter(exportacion.FormatoExportacion)
    assert adaptador.validate_python("xlsx") == "xlsx"
    assert adaptador.validate_python("pdf") == "pdf"
    with pytest.raises(ValidationError):
        adaptador.validate_python("csv")


def test_d4_umbral_por_defecto_es_el_de_la_api():
    assert exportacion.UMBRAL_EXPORTACION_SYNC == 5000


def test_filtros_a_json_normaliza_y_quita_vacios():
    filtros = {"desde": date(2026, 11, 1), "monto": Decimal("1.10"), "q": None, "ids": (3, 1)}
    assert exportacion.filtros_a_json(filtros) == {
        "desde": "2026-11-01",
        "ids": [3, 1],
        "monto": "1.10",
    }


def test_filtros_no_serializables_fallan_temprano():
    with pytest.raises(TypeError):
        exportacion.filtros_a_json({"raro": object()})


def test_bitacora_no_guarda_texto_libre_de_busqueda():
    filtros = {"q": "Paciente Sintético", "historia_clinica": "9000000001", "servicio_id": 4}
    assert exportacion.filtros_para_bitacora(filtros) == {
        "q": "[omitido]",
        "historia_clinica": "[omitido]",
        "servicio_id": 4,
    }


def test_disposicion_no_permite_inyectar_cabeceras_y_conserva_tildes():
    valor = exportacion.disposicion_adjunto('consumo";\r\nX-Malo: 1 año.xlsx')
    assert "\r" not in valor and "\n" not in valor
    assert valor.count('"') == 2
    assert valor.startswith("attachment; ")
    assert "a%C3%B1o" in valor


def test_nombre_de_archivo_sin_rutas():
    assert exportacion._nombre_seguro("../../etc/passwd") == "passwd"
    assert exportacion._nombre_seguro("   ") == "exportacion"


def test_solicitante_viaja_en_json_sin_perder_alcance():
    original = exportacion.Solicitante(7, "hoteleria", None, frozenset({"b", "a"}))
    assert exportacion.Solicitante.desde_json(original.a_json()) == original


# --- Registros ------------------------------------------------------------------


def _fuente(nombre="prueba"):
    return FuenteExportacion(nombre, "prueba", lambda *a: 0, lambda *a: _tabla([]))


def test_registrar_fuente_dos_veces_es_error(monkeypatch):
    monkeypatch.setattr(exportacion, "_fuentes", {})
    exportacion.registrar_fuente(_fuente())
    with pytest.raises(ValueError):
        exportacion.registrar_fuente(_fuente())
    with pytest.raises(ValueError):
        exportacion.obtener_fuente("no-existe")


def test_manejador_exportar_archivo_queda_registrado_al_importar_manejadores():
    from sgda.modulos.reportes import manejadores  # noqa: F401

    assert exportacion.TIPO_TRABAJO in trabajos._manejadores
    assert trabajos._manejadores[exportacion.TIPO_TRABAJO].reanudable


def test_dobles_cumplen_los_protocolos_y_se_registran(monkeypatch):
    monkeypatch.setattr(puertos, "_registrados", {})
    for nombre, doble in todos_los_dobles().items():
        puertos.registrar_puerto(nombre, doble)
    assert isinstance(puertos.puerto_envios(), DobleEnvios)
    assert puertos.puerto_liquidacion() is not None
    puertos.limpiar_puertos()
    assert puertos.puerto_envios() is None


def test_registrar_puerto_rechaza_nombre_u_objeto_invalido(monkeypatch):
    monkeypatch.setattr(puertos, "_registrados", {})
    with pytest.raises(ValueError):
        puertos.registrar_puerto("no-existe", DobleEnvios())
    with pytest.raises(TypeError):
        puertos.registrar_puerto("envios", object())


def test_doble_de_envios_filtra_por_rango():
    envio = puertos.EnvioReporte(1, date(2026, 11, 5), 1, 4, None, datetime(2026, 11, 5, 17))
    doble = DobleEnvios(envios=[envio])
    assert doble.envios_para_reporte(None, date(2026, 11, 1), date(2026, 11, 30)) == [envio]
    assert doble.envios_para_reporte(None, date(2026, 12, 1), date(2026, 12, 31)) == []

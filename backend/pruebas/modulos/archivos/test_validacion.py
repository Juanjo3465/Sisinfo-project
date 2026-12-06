"""Pruebas de `archivos.validacion` [LT 10], [API 5], [guía B2 T1].

Son unitarias puras (sin MySQL ni S3): el tipo se decide por el **contenido**, nunca por
la extensión. Datos sintéticos únicamente.
"""

from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook

from sgda.modulos.archivos import validacion
from sgda.modulos.archivos.validacion import ArchivoNoValido, sanear_nombre, validar_flujo

DATOS = Path(__file__).parent / "datos"
MIME_XLS = "application/vnd.ms-excel"
MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _xlsx(con_formula: bool = False) -> bytes:
    libro = Workbook()
    hoja = libro.active
    hoja.append(["cama", "dieta"])
    hoja.append(["101", "NORMAL"])
    if con_formula:
        hoja["C2"] = "=1+1"
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def _zip(**archivos: bytes) -> bytes:
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w") as zip_:
        for nombre, contenido in archivos.items():
            zip_.writestr(nombre.replace("__", "/"), contenido)
    return salida.getvalue()


def _validar(contenido: bytes, **opciones):
    return validar_flujo(io.BytesIO(contenido), **opciones)


# --- Tipos válidos ---------------------------------------------------------------


@pytest.mark.parametrize("con_formula", [False, True])
def test_xlsx_valido_conserva_los_bytes_exactos(con_formula):
    contenido = _xlsx(con_formula)
    validado = _validar(contenido)
    assert validado.tipo == "xlsx"
    assert validado.tipo_mime == MIME_XLSX
    assert validado.tamano_bytes == len(contenido)
    assert validado.sha256 == hashlib.sha256(contenido).digest()
    assert validado.sha256_hex == hashlib.sha256(contenido).hexdigest()
    assert validado.flujo.tell() == 0  # listo para subir
    assert validado.flujo.read() == contenido  # el original, con sus fórmulas
    validado.flujo.close()


def test_xls_valido():
    contenido = (DATOS / "minimo.xls").read_bytes()
    validado = _validar(contenido)
    assert validado.tipo == "xls"
    assert validado.tipo_mime == MIME_XLS
    assert validado.flujo.read() == contenido
    validado.flujo.close()


@pytest.mark.parametrize(
    "contenido",
    [
        pytest.param(b"cama,dieta\r\n101,NORMAL\r\n", id="utf8-coma"),
        pytest.param(b"cama;dieta\n101;NORMAL\n", id="punto-y-coma"),
        pytest.param(b"cama\tdieta\n101\tNORMAL\n", id="tabulacion"),
        pytest.param(b"cama|dieta\n101|NORMAL\n", id="barra-vertical"),
        pytest.param(b"\xef\xbb\xbfcama;dieta\n101;Ni\xc3\xb1o\n", id="utf8-con-bom"),
        pytest.param(b"cama;dieta\r\n101;Ni\xf1o\r\n", id="latin1"),
        pytest.param(b"\n\ncama,dieta\n101,NORMAL\n", id="lineas-vacias-al-inicio"),
    ],
)
def test_csv_valido(contenido):
    validado = _validar(contenido)
    assert validado.tipo == "csv"
    assert validado.tipo_mime == "text/csv"
    assert validado.flujo.read() == contenido
    validado.flujo.close()


def test_el_tipo_sale_del_contenido_no_de_la_extension():
    # Un xlsx real se reconoce aunque en el nombre diga otra cosa: la validación
    # no recibe ni mira el nombre.
    assert _validar(_xlsx()).tipo == "xlsx"
    assert _validar(b"a,b\n1,2\n").tipo == "csv"


# --- Rechazos --------------------------------------------------------------------


def test_exe_renombrado_a_xlsx_se_rechaza():
    ejecutable = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00" + bytes(300)
    with pytest.raises(ArchivoNoValido):
        _validar(ejecutable)


def test_pdf_se_rechaza():
    pdf = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    with pytest.raises(ArchivoNoValido):
        _validar(pdf)


def test_zip_que_no_es_excel_se_rechaza():
    with pytest.raises(ArchivoNoValido):
        _validar(_zip(**{"hola.txt": b"hola"}))


def test_docx_se_rechaza():
    docx = _zip(**{"[Content_Types].xml": b"<Types/>", "word__document.xml": b"<w/>"})
    with pytest.raises(ArchivoNoValido):
        _validar(docx)


def test_ole2_que_no_es_excel_se_rechaza():
    # Firma OLE2 válida (la comparten .doc, .ppt y .xls) pero sin libro de Excel dentro.
    falso = bytes.fromhex("D0CF11E0A1B11AE1") + bytes(2000)
    with pytest.raises(ArchivoNoValido):
        _validar(falso)


def test_zip_corrupto_se_rechaza():
    corrupto = _xlsx()[:200]  # empieza como ZIP pero está cortado
    with pytest.raises(ArchivoNoValido):
        _validar(corrupto)


def test_archivo_vacio_se_rechaza():
    with pytest.raises(ArchivoNoValido, match="vacío"):
        _validar(b"")


def test_csv_con_bytes_nulos_se_rechaza():
    with pytest.raises(ArchivoNoValido):
        _validar(b"a,b\n1,\x002\n")


def test_csv_con_bytes_nulos_despues_de_muestra_se_rechaza():
    contenido = b"a,b\n" + (b"1,2\n" * 20_000) + b"1,\x002\n"
    assert len(contenido) > validacion._MUESTRA_CSV
    with pytest.raises(ArchivoNoValido):
        _validar(contenido)


@pytest.mark.parametrize(
    "contenido",
    [
        pytest.param(b"<!DOCTYPE html><html><body>a,b</body></html>", id="doctype"),
        pytest.param(b"  <html><body>a,b</body></html>", id="html"),
        pytest.param(b"<svg xmlns='http://www.w3.org/2000/svg'>a,b</svg>", id="svg"),
        pytest.param(b'<?xml version="1.0"?><root>a,b</root>', id="xml"),
        pytest.param(b"\xef\xbb\xbf<script>alert(1),2</script>", id="script-con-bom"),
    ],
)
def test_csv_con_cabecera_html_o_xml_se_rechaza(contenido):
    with pytest.raises(ArchivoNoValido):
        _validar(contenido)


def test_xlsx_con_xml_mal_formado_se_rechaza():
    mal_formado = _zip(
        **{
            "[Content_Types].xml": b"<Types/>",
            "xl__workbook.xml": b"<workbook><sin-cerrar></workbook>",
        }
    )
    with pytest.raises(ArchivoNoValido):
        _validar(mal_formado)


def test_texto_sin_columnas_se_rechaza():
    with pytest.raises(ArchivoNoValido, match="separadas"):
        _validar(b"esto es solo un texto sin columnas\nni separadores\n")


# --- Tamaño ----------------------------------------------------------------------


def test_supera_el_tamano_maximo():
    contenido = b"a,b\n" + b"x" * 100
    with pytest.raises(ArchivoNoValido, match="20 MB"):
        _validar(contenido, tamano_maximo=len(contenido) - 1)


def test_justo_el_tamano_maximo_pasa():
    contenido = b"a,b\n" + b"x" * 96
    validado = _validar(contenido, tamano_maximo=len(contenido))
    assert validado.tamano_bytes == len(contenido)
    validado.flujo.close()


def test_el_maximo_por_defecto_es_20_mb():
    assert validacion.TAMANO_MAXIMO_BYTES == 20 * 1024 * 1024


def test_bomba_zip_se_rechaza(monkeypatch):
    monkeypatch.setattr(validacion, "DESCOMPRIMIDO_MAXIMO_BYTES", 10)
    with pytest.raises(ArchivoNoValido, match="descomprimirlo"):
        _validar(_xlsx())


def test_archivo_grande_se_lee_por_bloques_y_conserva_hash():
    # Más de 4 MB: el temporal pasa de memoria a disco, y de 1 MB: se lee en varios bloques.
    contenido = b"a,b\n" + (b"1234567890,abcdefghij\n" * 250_000)
    assert len(contenido) > 5 * 1024 * 1024
    validado = _validar(contenido)
    assert validado.tipo == "csv"
    assert validado.sha256 == hashlib.sha256(contenido).digest()
    assert validado.flujo.read() == contenido
    validado.flujo.close()


# --- Nombre ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("lista.xlsx", "lista.xlsx"),
        ("C:\\Usuarios\\ana\\lista.xlsx", "lista.xlsx"),
        ("../../etc/passwd.csv", "passwd.csv"),
        ("lista\nde\tdietas.xlsx", "listadedietas.xlsx"),
        ("lista\u202egpj.xlsx", "listagpj.xlsx"),  # sin el carácter que invierte la extensión
        ("  .oculto.csv  ", "oculto.csv"),
        ("Censo mañana.xls", "Censo mañana.xls"),
        ("", "archivo"),
        (None, "archivo"),
        ("...", "archivo"),
    ],
)
def test_sanear_nombre(entrada, esperado):
    assert sanear_nombre(entrada) == esperado


def test_sanear_nombre_largo_conserva_la_extension():
    nombre = sanear_nombre("a" * 300 + ".xlsx")
    assert len(nombre) == 200
    assert nombre.endswith(".xlsx")


def test_sanear_nombre_largo_sin_extension():
    assert len(sanear_nombre("b" * 300)) == 200


# --- disposicion_adjunto [T2] ----------------------------------------------------


def test_disposicion_adjunto_nombre_simple():
    assert (
        validacion.disposicion_adjunto("lista.xlsx")
        == "attachment; filename=\"lista.xlsx\"; filename*=UTF-8''lista.xlsx"
    )


def test_disposicion_adjunto_conserva_tildes_en_utf8():
    assert validacion.disposicion_adjunto("Censo mañana.xls") == (
        "attachment; filename=\"Censo ma_ana.xls\"; filename*=UTF-8''Censo%20ma%C3%B1ana.xls"
    )


def test_disposicion_adjunto_no_permite_inyectar_cabeceras():
    valor = validacion.disposicion_adjunto('a"; filename=evil.exe\r\nX-Evil: 1.csv')
    assert "\r" not in valor
    assert "\n" not in valor
    assert valor.count('"') == 2

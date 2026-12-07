"""Validación de archivos por contenido real [LT 10], [LT 11.4], [API 5].

Módulo **puro**: no toca la base de datos ni S3, así que se prueba sin infraestructura.
Decide el tipo del archivo mirando sus bytes, **nunca su extensión**:

- `xls`  (Excel 97-2003): firma OLE2 y un libro que `xlrd` logra abrir.
- `xlsx` (OOXML): ZIP con `[Content_Types].xml` y `xl/workbook.xml`, sin tamaño
  descomprimido desmedido (defensa contra «bombas» ZIP).
- `csv`: texto (UTF-8 con o sin BOM, o Latin-1) sin bytes de control binarios y con
  la primera línea separada por coma, punto y coma, tabulación o barra vertical.

Un archivo que no es ninguno de los tres (un `.exe` renombrado a `.xlsx`, un `.docx`,
un PDF) se rechaza. El tope es de 20 MB. El conteo de filas (5.000) lo hace el lector
de cada tipo de carga [API 5], no este módulo.

El flujo que entrega `validar_flujo` contiene **exactamente** los bytes recibidos: el
objeto que se guarda es el archivo original, con sus fórmulas [LT 10].
"""

from __future__ import annotations

import codecs
import hashlib
import re
import tempfile
import zipfile
from dataclasses import dataclass
from typing import BinaryIO
from urllib.parse import quote

import openpyxl
import xlrd

TAMANO_MAXIMO_MB = 20
TAMANO_MAXIMO_BYTES = TAMANO_MAXIMO_MB * 1024 * 1024

# Defensa contra bombas ZIP: un xlsx de ≤ 20 MB comprimido no debería expandirse más
# que esto. Es un valor de seguridad, fácil de ajustar si Dinámica/censo lo exigen.
DESCOMPRIMIDO_MAXIMO_BYTES = 200 * 1024 * 1024

MIME_POR_TIPO = {
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv",
}
TIPO_POR_MIME = {mime: tipo for tipo, mime in MIME_POR_TIPO.items()}

_BLOQUE = 1024 * 1024
_MEMORIA_MAXIMA = 4 * 1024 * 1024  # el archivo temporal pasa a disco al superarla
_MUESTRA_CSV = 64 * 1024
_FIRMA_OLE2 = bytes.fromhex("D0CF11E0A1B11AE1")
_FIRMA_ZIP = b"PK\x03\x04"
# Controles que no aparecen en un texto delimitado (se permiten \t, \n y \r).
_CONTROL_BINARIO = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_SEPARADORES_CSV = (",", ";", "\t", "|")
_PREFIJOS_HTML_XML = ("<!doctype", "<html", "<svg", "<?xml", "<script")


class ArchivoNoValido(Exception):
    """El archivo no cumple las reglas de subida. El mensaje es apto para el usuario
    (sin nombre de archivo ni datos del contenido)."""

    def __init__(self, mensaje: str) -> None:
        self.mensaje = mensaje
        super().__init__(mensaje)


@dataclass
class ArchivoValidado:
    """Resultado de validar. `flujo` queda al inicio; quien lo recibe debe cerrarlo."""

    tipo: str  # 'xls' | 'xlsx' | 'csv'
    tipo_mime: str
    tamano_bytes: int
    sha256: bytes  # 32 bytes, tal como se guarda en `archivo.sha256`
    flujo: BinaryIO

    @property
    def sha256_hex(self) -> str:
        return self.sha256.hex()


def validar_flujo(flujo: BinaryIO, *, tamano_maximo: int = TAMANO_MAXIMO_BYTES) -> ArchivoValidado:
    """Lee `flujo` por bloques (sin cargarlo entero en memoria), calcula su SHA-256 y
    comprueba tamaño y contenido. Lanza `ArchivoNoValido` si no cumple."""
    if flujo.seekable():
        flujo.seek(0)
    copia = tempfile.SpooledTemporaryFile(max_size=_MEMORIA_MAXIMA)  # noqa: SIM115
    try:
        huella = hashlib.sha256()
        total = 0
        while True:
            bloque = flujo.read(_BLOQUE)
            if not bloque:
                break
            total += len(bloque)
            if total > tamano_maximo:
                raise ArchivoNoValido(f"El archivo supera los {TAMANO_MAXIMO_MB} MB permitidos.")
            huella.update(bloque)
            copia.write(bloque)
        if total == 0:
            raise ArchivoNoValido("El archivo está vacío.")

        tipo = _detectar_tipo(copia)
        copia.seek(0)
        return ArchivoValidado(
            tipo=tipo,
            tipo_mime=MIME_POR_TIPO[tipo],
            tamano_bytes=total,
            sha256=huella.digest(),
            flujo=copia,
        )
    except BaseException:
        copia.close()
        raise


def _detectar_tipo(copia: BinaryIO) -> str:
    copia.seek(0)
    cabecera = copia.read(8)
    copia.seek(0)
    # Un OLE2 o un ZIP que no es Excel NO cae al caso CSV: se rechaza.
    if cabecera.startswith(_FIRMA_OLE2):
        _revisar_xls(copia)
        return "xls"
    if cabecera.startswith(_FIRMA_ZIP):
        _revisar_xlsx(copia)
        return "xlsx"
    _revisar_csv(copia)
    return "csv"


def _revisar_xls(copia: BinaryIO) -> None:
    copia.seek(0)
    contenido = copia.read()
    try:
        libro = xlrd.open_workbook(file_contents=contenido, on_demand=True)
        libro.release_resources()
    except Exception as error:  # xlrd lanza XLRDError, struct.error, etc.
        raise ArchivoNoValido("El archivo no es un Excel 97-2003 (.xls) válido.") from error


def _revisar_xlsx(copia: BinaryIO) -> None:
    mensaje = "El archivo no es un Excel (.xlsx) válido."
    try:
        with zipfile.ZipFile(copia) as zip_:
            nombres = set(zip_.namelist())
            if "[Content_Types].xml" not in nombres or "xl/workbook.xml" not in nombres:
                raise ArchivoNoValido(mensaje)
            descomprimido = sum(entrada.file_size for entrada in zip_.infolist())
    except zipfile.BadZipFile as error:
        raise ArchivoNoValido(mensaje) from error
    if descomprimido > DESCOMPRIMIDO_MAXIMO_BYTES:
        raise ArchivoNoValido("El archivo Excel es demasiado grande al descomprimirlo.")

    copia.seek(0)
    libro = None
    try:
        libro = openpyxl.load_workbook(copia, read_only=True, data_only=True)
    except Exception as error:
        raise ArchivoNoValido(mensaje) from error
    finally:
        if libro is not None:
            libro.close()


def _revisar_csv(copia: BinaryIO) -> None:
    mensaje = "El archivo no es un CSV válido."
    copia.seek(0)
    muestra = copia.read(_MUESTRA_CSV)
    if _CONTROL_BINARIO.search(muestra):
        raise ArchivoNoValido(mensaje)
    while True:
        bloque = copia.read(_BLOQUE)
        if not bloque:
            break
        if b"\x00" in bloque:
            raise ArchivoNoValido(mensaje)
    # Decodificador incremental: un carácter UTF-8 partido justo al final de la muestra
    # no cuenta como error. Si no es UTF-8 válido se acepta como Latin-1 (siempre decodifica).
    try:
        texto = codecs.getincrementaldecoder("utf-8-sig")().decode(muestra, final=False)
    except UnicodeDecodeError:
        texto = muestra.decode("latin-1")
    if texto.lstrip().lower().startswith(_PREFIJOS_HTML_XML):
        raise ArchivoNoValido(mensaje)
    primera = next((linea for linea in texto.splitlines() if linea.strip()), "")
    if not any(separador in primera for separador in _SEPARADORES_CSV):
        raise ArchivoNoValido(
            "El archivo CSV debe tener columnas separadas por coma, punto y coma o tabulación."
        )


def sanear_nombre(nombre: str | None, *, maximo: int = 200) -> str:
    """Nombre seguro para guardar y mostrar: sin ruta, sin caracteres de control ni de
    formato (p. ej. el que invierte la extensión), de a lo sumo `maximo` caracteres
    (la columna `archivo.nombre_original` mide 200) y conservando la extensión."""
    texto = (nombre or "").replace("\\", "/").rsplit("/", 1)[-1]
    texto = "".join(caracter for caracter in texto if caracter.isprintable()).strip(" .")
    if not texto:
        return "archivo"
    if len(texto) > maximo:
        base, punto, extension = texto.rpartition(".")
        if punto and 0 < len(extension) <= 10:
            texto = base[: maximo - len(extension) - 1] + "." + extension
        else:
            texto = texto[:maximo]
    return texto


_ASCII_SEGURO = re.compile(r"[^A-Za-z0-9._ -]")


def disposicion_adjunto(nombre: str | None) -> str:
    """Valor de `Content-Disposition` para descargar `nombre` como adjunto [RFC 6266].

    Lleva un `filename` solo ASCII (navegadores viejos) y un `filename*` en UTF-8 con
    porcentajes, para conservar tildes y la ñ. El nombre se sanea otra vez aquí: el
    valor final nunca contiene comillas, punto y coma, barras ni saltos de línea, así
    que un nombre malicioso no puede inyectar cabeceras ni cambiar el tipo mostrado."""
    limpio = sanear_nombre(nombre)
    ascii_ = _ASCII_SEGURO.sub("_", limpio)
    return f"attachment; filename=\"{ascii_}\"; filename*=UTF-8''{quote(limpio, safe='')}"

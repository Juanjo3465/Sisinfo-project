"""Pruebas de `archivos.servicio` contra MySQL 8 + S3 en Docker [LT 13.2], [guía B2 T1].

Requieren `SGDA_TEST_BD_URL` y `SGDA_TEST_S3_*` (ver `conftest.py`); si faltan se omiten.
Cada prueba abre su propia sesión y transacción: el servicio no confirma por su cuenta.
"""

from __future__ import annotations

import hashlib
import io
from datetime import timedelta
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select

from sgda.core import bitacora
from sgda.core.config import ajustes
from sgda.core.errores import DatosInvalidos, NoEncontrado, SinPermiso
from sgda.modulos.archivos import s3, servicio
from sgda.modulos.archivos.modelos import Archivo
from sgda.modulos.archivos.s3 import AlmacenamientoNoDisponible

from .conftest import claves_en_bucket

DATOS = Path(__file__).parent / "datos"


def _xlsx_con_formula() -> bytes:
    libro = Workbook()
    hoja = libro.active
    hoja.append(["cama", "dieta"])
    hoja.append(["101", "NORMAL"])
    hoja["C2"] = "=1+1"
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


CONTENIDOS = {
    "xlsx": _xlsx_con_formula(),
    "xls": (DATOS / "minimo.xls").read_bytes(),
    "csv": b"cama;dieta\r\n101;Ni\xf1o\r\n",
}


def _guardar(fabrica, usuario, contenido, *, nombre="lista.xlsx", clase="carga", **extra):
    with fabrica() as db, db.begin():
        return servicio.guardar_archivo(
            db,
            nombre_original=nombre,
            clase=clase,
            flujo=io.BytesIO(contenido),
            subido_por=usuario.id,
            **extra,
        )


def _cuantos_archivos(fabrica) -> int:
    with fabrica() as db:
        return db.scalar(select(func.count()).select_from(Archivo))


@pytest.mark.parametrize("tipo", ["xlsx", "xls", "csv"])
def test_guarda_y_descarga_exactamente_los_mismos_bytes(
    tipo, fabrica_sesion_pruebas, almacen_s3, dos_usuarios
):
    quien_sube, _ = dos_usuarios
    contenido = CONTENIDOS[tipo]

    info = _guardar(fabrica_sesion_pruebas, quien_sube, contenido)

    assert info.tipo == tipo
    assert info.tamano_bytes == len(contenido)
    assert info.sha256_hex == hashlib.sha256(contenido).hexdigest()
    assert info.clase == "carga"
    assert info.expira_en is None
    with fabrica_sesion_pruebas() as db:
        fila = db.get(Archivo, info.id)
        assert bytes(fila.sha256) == hashlib.sha256(contenido).digest()
        with servicio.abrir_archivo(db, info.id) as abierto:
            assert abierto.flujo.read() == contenido
        assert (
            b"".join(servicio.flujo_para_descarga(servicio.obtener_info(db, info.id))) == contenido
        )


def test_exe_renombrado_se_rechaza_y_no_deja_rastro(
    fabrica_sesion_pruebas, almacen_s3, dos_usuarios
):
    quien_sube, _ = dos_usuarios
    ejecutable = b"MZ\x90\x00\x03\x00\x00\x00" + bytes(500)

    with pytest.raises(DatosInvalidos) as error:
        _guardar(fabrica_sesion_pruebas, quien_sube, ejecutable, nombre="censo.xlsx")

    assert "archivo" in error.value.campos
    assert _cuantos_archivos(fabrica_sesion_pruebas) == 0
    assert claves_en_bucket(almacen_s3, ajustes.s3_bucket) == []


def test_archivo_de_mas_de_20_mb_se_rechaza(fabrica_sesion_pruebas, almacen_s3, dos_usuarios):
    quien_sube, _ = dos_usuarios
    grande = b"a,b\n" + b"x" * (20 * 1024 * 1024)

    with pytest.raises(DatosInvalidos) as error:
        _guardar(fabrica_sesion_pruebas, quien_sube, grande, nombre="grande.csv")

    assert "20 MB" in error.value.campos["archivo"]
    assert _cuantos_archivos(fabrica_sesion_pruebas) == 0


def test_mismo_contenido_comparte_un_solo_objeto(fabrica_sesion_pruebas, almacen_s3, dos_usuarios):
    quien_sube, _ = dos_usuarios
    contenido = CONTENIDOS["csv"]

    primero = _guardar(fabrica_sesion_pruebas, quien_sube, contenido, nombre="uno.csv")
    segundo = _guardar(fabrica_sesion_pruebas, quien_sube, contenido, nombre="dos.csv")

    assert primero.id != segundo.id  # dos filas de metadatos
    assert claves_en_bucket(almacen_s3, ajustes.s3_bucket) == [primero.sha256_hex]


def test_el_nombre_se_guarda_saneado(fabrica_sesion_pruebas, almacen_s3, dos_usuarios):
    quien_sube, _ = dos_usuarios
    info = _guardar(
        fabrica_sesion_pruebas, quien_sube, CONTENIDOS["csv"], nombre="C:\\Users\\ana\\lista.csv"
    )
    assert info.nombre_original == "lista.csv"


def test_las_exportaciones_expiran_a_los_7_dias_y_las_cargas_no(
    fabrica_sesion_pruebas, almacen_s3, dos_usuarios
):
    quien_sube, _ = dos_usuarios
    exportacion = _guardar(
        fabrica_sesion_pruebas, quien_sube, CONTENIDOS["csv"], nombre="e.csv", clase="exportacion"
    )
    carga = _guardar(fabrica_sesion_pruebas, quien_sube, CONTENIDOS["xlsx"], nombre="c.xlsx")

    assert exportacion.expira_en - exportacion.subido_en == servicio.VIGENCIA_EXPORTACION
    assert servicio.VIGENCIA_EXPORTACION == timedelta(days=7)
    assert carga.expira_en is None


def test_sin_credenciales_s3_responde_503_y_no_inserta(
    fabrica_sesion_pruebas, esquema_creable, dos_usuarios, monkeypatch
):
    quien_sube, _ = dos_usuarios
    monkeypatch.setattr(ajustes, "s3_access_key", "")
    s3.reiniciar_cliente()
    try:
        with pytest.raises(AlmacenamientoNoDisponible):
            _guardar(fabrica_sesion_pruebas, quien_sube, CONTENIDOS["csv"])
        assert _cuantos_archivos(fabrica_sesion_pruebas) == 0
    finally:
        s3.reiniciar_cliente()


def test_objeto_ausente_en_s3_responde_503(fabrica_sesion_pruebas, almacen_s3, dos_usuarios):
    quien_sube, _ = dos_usuarios
    info = _guardar(fabrica_sesion_pruebas, quien_sube, CONTENIDOS["csv"])
    almacen_s3.delete_object(Bucket=ajustes.s3_bucket, Key=info.sha256_hex)

    with fabrica_sesion_pruebas() as db:
        with pytest.raises(AlmacenamientoNoDisponible):
            servicio.abrir_archivo(db, info.id)
        with pytest.raises(AlmacenamientoNoDisponible):
            servicio.flujo_para_descarga(servicio.obtener_info(db, info.id))


# --- Permiso de descarga y bitácora (D4) -----------------------------------------


@pytest.fixture
def bitacora_falsa(monkeypatch):
    llamadas = []

    def registrar(db, usuario, accion, tabla, registro_id, antes, despues):
        llamadas.append(
            {"usuario": usuario.id, "accion": accion, "tabla": tabla, "id": registro_id}
        )

    monkeypatch.setattr(bitacora, "_registrador", registrar)
    return llamadas


@pytest.fixture
def eventos_de_seguridad(monkeypatch):
    eventos = []
    monkeypatch.setattr(
        servicio,
        "notificar_evento_seguridad",
        lambda usuario, accion, ip="": eventos.append(accion),
    )
    return eventos


@pytest.fixture
def sin_verificadores(monkeypatch):
    monkeypatch.setattr(servicio, "_verificadores", {})


def test_sin_verificador_solo_descarga_quien_subio(
    fabrica_sesion_pruebas,
    almacen_s3,
    dos_usuarios,
    bitacora_falsa,
    eventos_de_seguridad,
    sin_verificadores,
):
    quien_sube, otra = dos_usuarios
    info = _guardar(fabrica_sesion_pruebas, quien_sube, CONTENIDOS["csv"])

    with fabrica_sesion_pruebas() as db:
        permitido = servicio.obtener_para_descarga(db, info.id, quien_sube)
        assert permitido.id == info.id
        with pytest.raises(SinPermiso):
            servicio.obtener_para_descarga(db, info.id, otra)

    assert bitacora_falsa == [
        {"usuario": quien_sube.id, "accion": "descargar", "tabla": "archivo", "id": info.id}
    ]
    assert eventos_de_seguridad == ["permiso_negado"]  # el 403 deja evento de seguridad


def test_el_verificador_de_la_clase_decide(
    fabrica_sesion_pruebas, almacen_s3, dos_usuarios, bitacora_falsa, sin_verificadores
):
    quien_sube, otra = dos_usuarios
    info = _guardar(fabrica_sesion_pruebas, quien_sube, CONTENIDOS["csv"])
    servicio.registrar_verificador_acceso("carga", lambda db, usuario, archivo: True)

    with fabrica_sesion_pruebas() as db:
        assert servicio.obtener_para_descarga(db, info.id, otra).id == info.id


def test_verificador_que_niega_da_403_aunque_sea_quien_subio(
    fabrica_sesion_pruebas,
    almacen_s3,
    dos_usuarios,
    bitacora_falsa,
    eventos_de_seguridad,
    sin_verificadores,
):
    quien_sube, _ = dos_usuarios
    info = _guardar(fabrica_sesion_pruebas, quien_sube, CONTENIDOS["csv"])
    servicio.registrar_verificador_acceso("carga", lambda db, usuario, archivo: False)

    with fabrica_sesion_pruebas() as db, pytest.raises(SinPermiso):
        servicio.obtener_para_descarga(db, info.id, quien_sube)
    assert bitacora_falsa == []


def test_archivo_inexistente_da_404(fabrica_sesion_pruebas, esquema_creable, dos_usuarios):
    quien_sube, _ = dos_usuarios
    with fabrica_sesion_pruebas() as db, pytest.raises(NoEncontrado):
        servicio.obtener_para_descarga(db, 987_654, quien_sube)


def test_registrar_verificador_rechaza_clase_desconocida_y_duplicados(sin_verificadores):
    with pytest.raises(ValueError, match="desconocida"):
        servicio.registrar_verificador_acceso("otra", lambda db, u, a: True)
    servicio.registrar_verificador_acceso("exportacion", lambda db, u, a: True)
    with pytest.raises(ValueError, match="Ya hay"):
        servicio.registrar_verificador_acceso("exportacion", lambda db, u, a: True)


def test_guardar_rechaza_clase_desconocida(fabrica_sesion_pruebas, esquema_creable):
    with fabrica_sesion_pruebas() as db, db.begin(), pytest.raises(ValueError, match="desconocida"):
        servicio.guardar_archivo(
            db, nombre_original="x.csv", clase="otra", flujo=io.BytesIO(b"a,b\n"), subido_por=1
        )

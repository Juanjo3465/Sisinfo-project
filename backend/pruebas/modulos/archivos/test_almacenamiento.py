"""La interfaz del almacén y su registro [guía B2 T4, desacople de `boto3`].
No necesitan MySQL ni S3."""

from __future__ import annotations

from datetime import datetime

import pytest

from sgda.modulos.archivos import almacenamiento, servicio
from sgda.modulos.archivos.almacenamiento import AlmacenamientoNoDisponible, ObjetoNoEncontrado


class AlmacenFalso:
    """Almacén en memoria, sintético."""

    def __init__(self, objetos: dict[str, bytes] | None = None) -> None:
        self.objetos = objetos or {}

    def comprobar_bucket(self) -> bool:
        return True

    def subir_objeto(self, sha256_hex, flujo, tamano, content_type) -> None:
        self.objetos.setdefault(sha256_hex, flujo.read())

    def descargar_a(self, sha256_hex, destino) -> None:
        if sha256_hex not in self.objetos:
            raise ObjetoNoEncontrado()
        destino.write(self.objetos[sha256_hex])

    def iterar_objeto(self, sha256_hex, tamano_bloque=65536):
        if sha256_hex not in self.objetos:
            raise ObjetoNoEncontrado()
        datos = self.objetos[sha256_hex]
        for i in range(0, len(datos), tamano_bloque):
            yield datos[i : i + tamano_bloque]

    def eliminar_objeto(self, sha256_hex) -> None:
        self.objetos.pop(sha256_hex, None)


@pytest.fixture(autouse=True)
def _sin_almacen(monkeypatch):
    monkeypatch.setattr(almacenamiento, "_almacen", None)


def _info(sha256_hex: str) -> servicio.InfoArchivo:
    return servicio.InfoArchivo(
        id=1,
        nombre_original="a.csv",
        clase="carga",
        tipo="csv",
        tipo_mime="text/csv",
        tamano_bytes=3,
        sha256_hex=sha256_hex,
        filas=None,
        subido_por=1,
        subido_en=datetime(2026, 1, 1),
        expira_en=None,
    )


def test_sin_almacen_registrado_es_un_error_de_arranque():
    with pytest.raises(RuntimeError, match="archivos.manejadores"):
        almacenamiento.almacen()


def test_registra_y_reemplaza_el_almacen():
    primero, segundo = AlmacenFalso(), AlmacenFalso()
    almacenamiento.registrar_almacen(primero)
    assert almacenamiento.almacen() is primero
    almacenamiento.registrar_almacen(segundo)
    assert almacenamiento.almacen() is segundo


def test_un_objeto_que_no_cumple_la_interfaz_se_rechaza():
    with pytest.raises(ValueError, match="Almacen"):
        almacenamiento.registrar_almacen(object())  # type: ignore[arg-type]


def test_el_adaptador_de_s3_cumple_la_interfaz():
    from sgda.modulos.archivos import s3

    assert isinstance(s3.ALMACEN, almacenamiento.Almacen)


def test_las_excepciones_son_las_mismas_en_s3_y_en_la_interfaz():
    from sgda.modulos.archivos import s3

    assert s3.AlmacenamientoNoDisponible is AlmacenamientoNoDisponible
    assert s3.ObjetoNoEncontrado is ObjetoNoEncontrado


def test_el_servicio_lee_del_almacen_registrado():
    almacenamiento.registrar_almacen(AlmacenFalso({"ab" * 32: b"a;b"}))
    flujo = servicio.flujo_para_descarga(_info("ab" * 32))
    assert b"".join(flujo) == b"a;b"


def test_objeto_ausente_en_el_almacen_da_503_antes_de_responder():
    almacenamiento.registrar_almacen(AlmacenFalso())
    with pytest.raises(AlmacenamientoNoDisponible):
        servicio.flujo_para_descarga(_info("cd" * 32))

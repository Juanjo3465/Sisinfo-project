"""Pruebas de `cargas.servicio`: registro de lectores y ganchos de periodo y corte
[guía B2 T3]. No usan base de datos ni S3."""

from __future__ import annotations

import importlib
from datetime import date, datetime

import pytest

from sgda.modulos.cargas import servicio


class LectorDePrueba:
    """Lector mínimo y sintético que cumple el contrato."""

    subtipos: tuple[str, ...] = ()
    campos_requeridos: tuple[str, ...] = ("mes",)

    def __init__(self, tipo="convenios", subtipos=(), campos=("mes",)):
        self.tipo = tipo
        self.subtipos = subtipos
        self.campos_requeridos = campos

    def permiso_cargar(self, subtipo):
        return "convenios.cargar"

    def validar_campos(self, db, campos):
        return {}

    def leer(self, flujo, tipo_archivo):
        return servicio.Lectura(filas=[])

    def validar(self, db, carga, fila):
        return servicio.ResultadoFila()

    def aplicar(self, db, carga, filas):
        return servicio.ResultadoAplicacion(filas_aplicadas=len(filas))

    def resumen(self, db, carga_id):
        return {}


@pytest.fixture(autouse=True)
def registros_limpios(monkeypatch):
    monkeypatch.setattr(servicio, "_lectores", {})
    monkeypatch.setattr(servicio, "_verificador_periodo", None)
    monkeypatch.setattr(servicio, "_verificador_corte", None)
    monkeypatch.setattr(servicio, "_resolutores", {})


def test_registra_y_obtiene_un_lector():
    lector = LectorDePrueba()
    servicio.registrar_lector(lector)
    assert servicio.obtener_lector("convenios") is lector
    assert servicio.tipos_registrados() == ("convenios",)


def test_tipo_duplicado_es_error():
    servicio.registrar_lector(LectorDePrueba())
    with pytest.raises(ValueError, match="Ya hay un lector"):
        servicio.registrar_lector(LectorDePrueba())


def test_dos_instancias_para_tipos_distintos_conviven():
    servicio.registrar_lector(LectorDePrueba("dinamica_hospitalizacion"))
    servicio.registrar_lector(LectorDePrueba("dinamica_urgencias"))
    assert servicio.tipos_registrados() == ("dinamica_hospitalizacion", "dinamica_urgencias")


def test_tipo_desconocido_es_error():
    with pytest.raises(ValueError, match="Tipo de carga"):
        servicio.registrar_lector(LectorDePrueba("otro_tipo"))


def test_objeto_que_no_cumple_el_contrato_es_error():
    class Incompleto:
        tipo = "convenios"

    with pytest.raises(ValueError, match="contrato"):
        servicio.registrar_lector(Incompleto())  # type: ignore[arg-type]


def test_solo_contingencia_tiene_subtipos():
    with pytest.raises(ValueError, match="Solo `contingencia`"):
        servicio.registrar_lector(LectorDePrueba("convenios", subtipos=("pc01",)))
    with pytest.raises(ValueError, match="debe declarar sus subtipos"):
        servicio.registrar_lector(LectorDePrueba("contingencia", subtipos=()))
    with pytest.raises(ValueError, match="desconocidos"):
        servicio.registrar_lector(LectorDePrueba("contingencia", subtipos=("pc09",)))
    servicio.registrar_lector(LectorDePrueba("contingencia", subtipos=("pc01", "pc02", "pc03")))


def test_campo_de_formulario_desconocido_es_error():
    with pytest.raises(ValueError, match="desconocidos"):
        servicio.registrar_lector(LectorDePrueba(campos=("mes", "color")))


def test_campos_requeridos_repetidos_es_error():
    with pytest.raises(ValueError, match="repite"):
        servicio.registrar_lector(LectorDePrueba(campos=("mes", "mes")))


def test_lector_no_registrado_da_400_sin_datos_internos():
    with pytest.raises(servicio.LectorNoRegistrado) as error:
        servicio.obtener_lector("biometrico")
    assert error.value.http == 400
    assert "biometrico" not in error.value.mensaje


def test_gancho_opcional_de_correccion_se_detecta():
    class ConCorreccion(LectorDePrueba):
        def al_corregir_observacion(self, db, observacion):
            return None

    assert not isinstance(LectorDePrueba(), servicio.LectorConCorreccion)
    assert isinstance(ConCorreccion(), servicio.LectorConCorreccion)


def test_verificador_de_periodo_se_registra_una_vez():
    servicio.registrar_verificador_periodo(lambda db, fecha: servicio.PeriodoInfo(7, "en_revision"))
    assert servicio.periodo_de(None, date(2026, 5, 1)) == servicio.PeriodoInfo(7, "en_revision")
    with pytest.raises(ValueError, match="periodo"):
        servicio.registrar_verificador_periodo(lambda db, fecha: None)


def test_verificador_de_corte_se_registra_una_vez():
    servicio.registrar_verificador_corte(lambda db, fecha, franja, ahora: franja == 1)
    ahora = datetime(2026, 5, 1, 12)
    assert servicio.corte_pasado(None, date(2026, 5, 1), 1, ahora) is True
    assert servicio.corte_pasado(None, date(2026, 5, 1), 2, ahora) is False
    with pytest.raises(ValueError, match="corte"):
        servicio.registrar_verificador_corte(lambda db, fecha, franja, ahora: False)


def test_sin_verificadores_registrados_falla_fuerte():
    with pytest.raises(RuntimeError, match="periodo"):
        servicio.periodo_de(None, date(2026, 5, 1))
    with pytest.raises(RuntimeError, match="corte"):
        servicio.corte_pasado(None, date(2026, 5, 1), 1, datetime(2026, 5, 1))


def test_web_y_trabajador_cargan_y_registran_lectores_reales(monkeypatch):
    """Arrancar web y trabajador no rompe, registra los lectores del MVP y conecta resolutores."""
    import sys

    from sgda import main, trabajador

    # `registros_limpios` vacía `_lectores`, y los lectores se registran al importar su
    # módulo. En la suite completa esos módulos ya están en `sys.modules` (otra prueba los
    # importó) e `import_module` no los re-ejecuta: se sacan de `sys.modules` y del paquete
    # para que el arranque los ejecute de nuevo. `monkeypatch` restaura todo al terminar,
    # así la prueba no depende del orden de importación.
    lectores_importados = [
        nombre
        for nombre in list(sys.modules)
        if nombre.startswith("sgda.modulos.") and nombre.endswith(".lector")
    ]
    for nombre in lectores_importados:
        paquete, _, hijo = nombre.rpartition(".")
        monkeypatch.delitem(sys.modules, nombre)
        if hasattr(sys.modules.get(paquete), hijo):
            monkeypatch.delattr(sys.modules[paquete], hijo)

    main._cargar_modulos()
    trabajador.registrar_manejadores()
    importlib.import_module("sgda.modulos.cargas.servicio")
    registrados = set(servicio.tipos_registrados())
    assert {"dinamica_hospitalizacion", "convenios", "biometrico", "contingencia"} <= registrados
    assert {"periodo", "franja", "seccion"} <= set(servicio._resolutores)

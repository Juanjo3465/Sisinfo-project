"""Pruebas puras de `cargas.dominio`: estados y contrato del lector [guía B2 T3].
No usan base de datos ni S3."""

from __future__ import annotations

import pytest

from sgda.modulos.cargas import dominio
from sgda.modulos.cargas.dominio import (
    ESTADOS,
    TIPOS,
    TIPOS_CON_APLICAR,
    TIPOS_SIN_APLICAR,
    ObservacionDetectada,
    ResultadoFila,
    TransicionInvalida,
)

TIPO_SIN = "dinamica_hospitalizacion"
TIPO_CON = "biometrico"


def test_los_tipos_y_estados_coinciden_con_los_check_del_modelo():
    from sgda.modulos.cargas.modelos import Carga

    texto = " ".join(str(c.sqltext) for c in Carga.__table__.constraints if hasattr(c, "sqltext"))
    for tipo in TIPOS:
        assert f"'{tipo}'" in texto
    for estado in ESTADOS:
        assert f"'{estado}'" in texto


def test_tipos_con_y_sin_aplicar_son_una_particion():
    assert set(TIPOS_SIN_APLICAR) | set(TIPOS_CON_APLICAR) == set(TIPOS)
    assert not set(TIPOS_SIN_APLICAR) & set(TIPOS_CON_APLICAR)
    assert not dominio.se_aplica("censo_urgencias")
    assert dominio.se_aplica("contingencia")


@pytest.mark.parametrize(
    ("tipo", "origen", "destino"),
    [
        (TIPO_SIN, "validando", "rechazada"),
        (TIPO_SIN, "validando", "por_corregir"),
        (TIPO_SIN, "validando", "lista"),
        (TIPO_SIN, "por_corregir", "lista"),
        (TIPO_SIN, "lista", "por_corregir"),  # ⇄: una corrección nueva reabre la carga
        (TIPO_SIN, "lista", "publicada"),
        (TIPO_SIN, "lista", "descartada"),
        (TIPO_SIN, "por_corregir", "descartada"),
        (TIPO_CON, "validando", "lista"),
        (TIPO_CON, "lista", "aplicando"),
        (TIPO_CON, "aplicando", "incluida"),
    ],
)
def test_transiciones_validas(tipo, origen, destino):
    assert dominio.puede_pasar(tipo, origen, destino)
    dominio.exigir_transicion(tipo, origen, destino)  # no lanza


@pytest.mark.parametrize(
    ("tipo", "origen", "destino"),
    [
        (TIPO_SIN, "lista", "aplicando"),  # Dinámica y censo no se aplican
        (TIPO_SIN, "lista", "incluida"),
        (TIPO_CON, "lista", "publicada"),  # convenios, biométrico y contingencia no se publican
        (TIPO_CON, "lista", "descartada"),  # solo se descarta Dinámica o censo
        (TIPO_CON, "por_corregir", "aplicando"),  # /aplicar exige `lista`
        (TIPO_CON, "por_corregir", "descartada"),
        (TIPO_SIN, "validando", "publicada"),
        (TIPO_CON, "validando", "aplicando"),
        (TIPO_CON, "aplicando", "lista"),
        (TIPO_SIN, "por_corregir", "publicada"),
    ],
)
def test_transiciones_invalidas(tipo, origen, destino):
    assert not dominio.puede_pasar(tipo, origen, destino)
    with pytest.raises(TransicionInvalida) as error:
        dominio.exigir_transicion(tipo, origen, destino)
    assert (error.value.origen, error.value.destino) == (origen, destino)


@pytest.mark.parametrize("tipo", TIPOS)
@pytest.mark.parametrize("final", ["rechazada", "incluida", "publicada", "descartada"])
def test_los_estados_finales_no_tienen_salida(tipo, final):
    assert dominio.es_final(tipo, final)
    for destino in ESTADOS:
        assert not dominio.puede_pasar(tipo, final, destino)


@pytest.mark.parametrize("tipo", TIPOS)
def test_ninguna_transicion_vuelve_a_validando(tipo):
    for origen in ESTADOS:
        assert "validando" not in dominio.transiciones_permitidas(tipo, origen)


def test_tipo_o_estado_desconocido_es_error_de_programacion():
    with pytest.raises(ValueError, match="Tipo de carga"):
        dominio.puede_pasar("otro", "lista", "aplicando")
    with pytest.raises(ValueError, match="Estado de carga"):
        dominio.puede_pasar(TIPO_CON, "inventado", "lista")


def test_observacion_valida_el_tipo_y_recorta_los_textos():
    larga = "x" * 400
    obs = ObservacionDetectada(
        tipo="error", campo="c" * 100, que_corregir=larga, valor_archivo=larga
    )
    assert len(obs.campo) == 60
    assert len(obs.que_corregir) == 255
    assert len(obs.valor_archivo) == 255
    with pytest.raises(ValueError, match="observación"):
        ObservacionDetectada(tipo="inventado", campo="c", que_corregir="q")


def test_solo_el_aviso_de_nada_via_oral_no_bloquea():
    for tipo in dominio.TIPOS_OBSERVACION:
        obs = ObservacionDetectada(tipo=tipo, campo="c", que_corregir="q")
        assert obs.bloquea == (tipo != "aviso_nada_via_oral")


def test_estado_de_la_fila_segun_sus_observaciones():
    aviso = ObservacionDetectada(tipo="aviso_nada_via_oral", campo="dieta", que_corregir="q")
    error = ObservacionDetectada(tipo="error", campo="cama", que_corregir="q")
    assert ResultadoFila().estado_fila == "valida"
    assert ResultadoFila(observaciones=[aviso]).estado_fila == "valida"
    assert ResultadoFila(observaciones=[aviso, error]).estado_fila == "con_error"
    assert ResultadoFila(es_novedad=True).estado_fila == "novedad"
    assert ResultadoFila(observaciones=[error], es_novedad=True).estado_fila == "con_error"


def test_resultado_de_fila_rechaza_vinculos_y_resultados_desconocidos():
    assert ResultadoFila(vinculos={"cama_id": 3}, resultado="nuevo").vinculos == {"cama_id": 3}
    with pytest.raises(ValueError, match="Vínculos"):
        ResultadoFila(vinculos={"documento": "123"})
    with pytest.raises(ValueError, match="Resultado"):
        ResultadoFila(resultado="raro")


def test_fila_leida_empieza_en_1():
    assert dominio.FilaLeida(numero_fila=1, datos={}).seccion is None
    with pytest.raises(ValueError):
        dominio.FilaLeida(numero_fila=0, datos={})

from __future__ import annotations

from sgda.modulos.cargas.modelos import Carga
from sgda.modulos.programacion import servicio

from .test_versiones_t4 import (
    ANTES_DEL_CORTE,
    DESPUES_DEL_CORTE,
    FECHA,
    _borrador,
    _cliente,
    _fila,
    _lista,
    _primera_version,
    _usuario,
    base,
)

assert base


def _hoy(fabrica_sesion_pruebas, base, ahora=ANTES_DEL_CORTE) -> dict:
    with fabrica_sesion_pruebas() as db, db.begin():
        return servicio.programacion_hoy(db, _usuario(base), FECHA, ahora)


def _almuerzo(resumen: dict) -> dict:
    (franja,) = resumen["franjas"]
    return franja


def test_sin_listas_muestra_el_corte_y_el_censo(fabrica_sesion_pruebas, base):
    resumen = _hoy(fabrica_sesion_pruebas, base)
    assert resumen["fecha"] == "2026-12-20"
    almuerzo = _almuerzo(resumen)
    assert almuerzo["nombre"] == "Almuerzo"
    assert almuerzo["estado"] == "sin_listas"
    assert almuerzo["corte"] == "2026-12-20T14:00:00Z"
    assert almuerzo["corte_paso"] is False
    assert almuerzo["cargas"] == []
    assert almuerzo["borrador"] is None
    assert almuerzo["version"] is None
    assert almuerzo["censos"] == [
        {"area": "hospitalizacion", "generado_en": "2026-12-20T10:30:00Z"},
        {"area": "urgencias", "generado_en": None},
    ]


def test_sin_listas_despues_del_corte(fabrica_sesion_pruebas, base):
    almuerzo = _almuerzo(_hoy(fabrica_sesion_pruebas, base, DESPUES_DEL_CORTE))
    assert almuerzo["corte_paso"] is True
    assert almuerzo["estado"] == "corte_pasado"


def test_lista_cargada_queda_para_publicar_y_muestra_el_borrador(fabrica_sesion_pruebas, base):
    carga_id = _lista(
        fabrica_sesion_pruebas, base, [_fila("05C", "50501", "ANA PRUEBA UNO", "BLANDA")]
    )
    borrador = _borrador(fabrica_sesion_pruebas, base)
    almuerzo = _almuerzo(_hoy(fabrica_sesion_pruebas, base))
    assert almuerzo["estado"] == "lista_para_publicar"
    assert [(c["id"], c["tipo"], c["estado"]) for c in almuerzo["cargas"]] == [
        (carga_id, "dinamica_hospitalizacion", "lista")
    ]
    assert almuerzo["borrador"] == {"id": borrador["id"], "numero": borrador["numero"]}


def test_lista_con_inconsistencias(fabrica_sesion_pruebas, base):
    carga_id = _lista(
        fabrica_sesion_pruebas, base, [_fila("05C", "50501", "ANA PRUEBA UNO", "BLANDA")]
    )
    with fabrica_sesion_pruebas() as db, db.begin():
        carga = db.get(Carga, carga_id)
        carga.estado = "por_corregir"
        carga.filas_con_error = 2
    almuerzo = _almuerzo(_hoy(fabrica_sesion_pruebas, base))
    assert almuerzo["estado"] == "por_corregir"
    assert almuerzo["inconsistencias"] == 2


def test_publicada_y_luego_definitiva(fabrica_sesion_pruebas, base):
    version = _primera_version(fabrica_sesion_pruebas, base)
    almuerzo = _almuerzo(_hoy(fabrica_sesion_pruebas, base))
    assert almuerzo["estado"] == "publicada"
    assert [c["estado"] for c in almuerzo["cargas"]] == ["publicada"]
    assert almuerzo["version"]["id"] == version["id"]
    assert almuerzo["version"]["estado"] == "vigente"
    with fabrica_sesion_pruebas() as db, db.begin():
        servicio.marcar_versiones_definitivas(db, DESPUES_DEL_CORTE)
    almuerzo = _almuerzo(_hoy(fabrica_sesion_pruebas, base, DESPUES_DEL_CORTE))
    assert almuerzo["estado"] == "definitiva"


def test_api_programacion_hoy_exige_permiso(fabrica_sesion_pruebas, base):
    r = _cliente(fabrica_sesion_pruebas, base).get("/programacion/hoy")
    assert r.status_code == 200, r.text
    assert set(r.json()) == {"fecha", "franjas"}
    sin_permiso = _cliente(fabrica_sesion_pruebas, base, frozenset({"dietas.consultar"}))
    assert sin_permiso.get("/programacion/hoy").status_code == 403

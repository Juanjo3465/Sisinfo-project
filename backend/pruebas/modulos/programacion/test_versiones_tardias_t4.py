from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import select

from sgda.core.errores import Codigos, Conflicto
from sgda.core.modelos import EventoPendiente
from sgda.modulos.parametros.modelos import Contrato, Periodo
from sgda.modulos.programacion.modelos import DietaProgramada, VersionProgramacion

from .test_consultas_t5 import publicada
from .test_servicios_dietas_t6 import _envio
from .test_versiones_t4 import (
    DESPUES_DEL_CORTE,
    _borrador,
    _fila,
    _lista,
    _publicar,
    base,
)

assert base
assert publicada


def _periodo_en_revision(fabrica) -> int:
    with fabrica() as db, db.begin():
        contrato = db.scalars(select(Contrato)).first()
        periodo = Periodo(
            contrato_id=contrato.id,
            nombre="Diciembre 2026",
            tipo="mensual",
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
            estado="en_revision",
        )
        db.add(periodo)
        db.flush()
        return periodo.id


def _eventos(fabrica, nombre: str) -> list[dict]:
    with fabrica() as db:
        return [
            e.datos
            for e in db.scalars(select(EventoPendiente).where(EventoPendiente.nombre == nombre))
        ]


def test_version_tardia_nace_definitiva_y_avisa_a_cierre(fabrica_sesion_pruebas, base):
    periodo_id = _periodo_en_revision(fabrica_sesion_pruebas)
    _lista(fabrica_sesion_pruebas, base, [_fila("05C", "50501", "ANA PRUEBA UNO", "BLANDA")])
    borrador = _borrador(fabrica_sesion_pruebas, base)
    version = _publicar(fabrica_sesion_pruebas, base, borrador["id"], DESPUES_DEL_CORTE)
    assert version["estado"] == "definitiva"
    assert version["tardia"] is True
    assert _eventos(fabrica_sesion_pruebas, "datos_tardios_incluidos") == [
        {
            "version_id": borrador["id"],
            "fecha": "2026-12-20",
            "franja_id": base["almuerzo"],
            "periodo_id": periodo_id,
        }
    ]


def test_version_normal_no_avisa_datos_tardios(fabrica_sesion_pruebas, publicada):
    assert _eventos(fabrica_sesion_pruebas, "datos_tardios_incluidos") == []


def test_tardia_no_toca_una_seccion_ya_enviada(fabrica_sesion_pruebas, publicada):
    envio_id = _envio(fabrica_sesion_pruebas, publicada)
    with fabrica_sesion_pruebas() as db, db.begin():
        db.get(DietaProgramada, publicada["dietas"][publicada["ana"]]).envio_id = envio_id
    _periodo_en_revision(fabrica_sesion_pruebas)
    _lista(
        fabrica_sesion_pruebas,
        publicada,
        [_fila("05C", "50501", "ANA PRUEBA UNO", "HIPOGLUCIDA")],
    )
    borrador = _borrador(fabrica_sesion_pruebas, publicada)
    with pytest.raises(Conflicto) as error:
        _publicar(fabrica_sesion_pruebas, publicada, borrador["id"], DESPUES_DEL_CORTE)
    assert error.value.codigo == Codigos.OPERACION_NO_PERMITIDA
    assert "envíos confirmados" in str(error.value)
    with fabrica_sesion_pruebas() as db:
        assert db.get(VersionProgramacion, publicada["version"]).estado == "vigente"
        assert db.get(VersionProgramacion, borrador["id"]).estado == "borrador"
    assert _eventos(fabrica_sesion_pruebas, "datos_tardios_incluidos") == []


def test_tardia_reemplaza_una_seccion_sin_envios(fabrica_sesion_pruebas, publicada):
    _periodo_en_revision(fabrica_sesion_pruebas)
    _lista(
        fabrica_sesion_pruebas,
        publicada,
        [_fila("12S", "122701", "SOFIA PRUEBA TRES", "HIPOGLUCIDA")],
    )
    borrador = _borrador(fabrica_sesion_pruebas, publicada)
    version = _publicar(fabrica_sesion_pruebas, publicada, borrador["id"], DESPUES_DEL_CORTE)
    assert version["tardia"] is True
    with fabrica_sesion_pruebas() as db:
        assert db.get(VersionProgramacion, publicada["version"]).estado == "reemplazada"
        dietas = db.scalars(
            select(DietaProgramada).where(DietaProgramada.version_id == borrador["id"])
        ).all()
        assert len(dietas) == 3
    assert len(_eventos(fabrica_sesion_pruebas, "datos_tardios_incluidos")) == 1

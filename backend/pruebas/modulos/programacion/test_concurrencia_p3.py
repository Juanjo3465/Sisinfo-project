from __future__ import annotations

import pytest
from sqlalchemy import func, select

from pruebas.concurrencia.ayudas import dos_peticiones_a_la_vez
from sgda.core.errores import Codigos, Conflicto
from sgda.modulos.programacion import servicio
from sgda.modulos.programacion.modelos import DietaProgramada, VersionProgramacion

from .test_consultas_t5 import NUTRICION, publicada
from .test_versiones_t4 import (
    ANTES_DEL_CORTE,
    _borrador,
    _fila,
    _lista,
    _publicar,
    _usuario,
    base,
)

pytestmark = pytest.mark.concurrencia

assert base
assert publicada


def _resultado(accion):
    def _correr():
        try:
            return accion()
        except Conflicto as error:
            return error

    return _correr


def _uno_gana(resultados) -> Conflicto:
    errores = [r for r in resultados if isinstance(r, Conflicto)]
    exitos = [r for r in resultados if not isinstance(r, Conflicto)]
    assert len(exitos) == 1, resultados
    assert len(errores) == 1, resultados
    return errores[0]


def test_dos_publicaciones_a_la_vez_una_gana(fabrica_sesion_pruebas, base):
    _lista(
        fabrica_sesion_pruebas,
        base,
        [
            _fila("05C", "50501", "ANA PRUEBA UNO", "BLANDA"),
            _fila("05C", "50502", "LUIS PRUEBA DOS", "HIPOGLUCIDA"),
        ],
    )
    borrador = _borrador(fabrica_sesion_pruebas, base)

    def publicar():
        return _publicar(fabrica_sesion_pruebas, base, borrador["id"])

    perdedor = _uno_gana(dos_peticiones_a_la_vez(_resultado(publicar), _resultado(publicar)))
    assert perdedor.codigo == Codigos.VERSION_NO_VIGENTE
    with fabrica_sesion_pruebas() as db:
        assert db.get(VersionProgramacion, borrador["id"]).estado == "vigente"
        assert (
            db.scalar(
                select(func.count())
                .select_from(DietaProgramada)
                .where(DietaProgramada.version_id == borrador["id"])
            )
            == 2
        )


def test_dos_retiros_a_la_vez_uno_gana(fabrica_sesion_pruebas, publicada):
    def retirar():
        with fabrica_sesion_pruebas() as db, db.begin():
            return servicio.retirar_version(
                db, _usuario(publicada), publicada["version"], "Lista equivocada", ANTES_DEL_CORTE
            )

    perdedor = _uno_gana(dos_peticiones_a_la_vez(_resultado(retirar), _resultado(retirar)))
    assert perdedor.codigo == Codigos.VERSION_NO_VIGENTE
    with fabrica_sesion_pruebas() as db:
        assert db.get(VersionProgramacion, publicada["version"]).estado == "retirada"


def test_dos_cancelaciones_a_la_vez_una_gana(fabrica_sesion_pruebas, publicada):
    dieta_id = publicada["dietas"][publicada["ana"]]

    def cancelar():
        with fabrica_sesion_pruebas() as db, db.begin():
            return servicio.cancelar_dieta(
                db, _usuario(publicada, NUTRICION), dieta_id, "Paciente en ayuno", ANTES_DEL_CORTE
            )

    perdedor = _uno_gana(dos_peticiones_a_la_vez(_resultado(cancelar), _resultado(cancelar)))
    assert perdedor.codigo == Codigos.OPERACION_NO_PERMITIDA
    with fabrica_sesion_pruebas() as db:
        assert db.get(DietaProgramada, dieta_id).estado == "cancelada"

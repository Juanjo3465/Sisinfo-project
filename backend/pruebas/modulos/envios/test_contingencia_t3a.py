"""Contrato con P8 (PC-02) contra MySQL 8 [guía P5 T3a]: `envio_registrado` y
`crear_envio_contingencia`. Llamadas directas al servicio, con la misma sesión que los
fixtures."""

from __future__ import annotations

from sqlalchemy import select

from sgda.modulos.acceso.modelos import Usuario
from sgda.modulos.envios import servicio
from sgda.modulos.envios.modelos import Envio
from sgda.modulos.programacion.modelos import DietaProgramada

from .conftest import CONTRATISTA, DIA, bog
from .test_confirmar_t2a import _seccion


def _usuario_id(e, usuario: str) -> int:
    with e.fabrica() as db:
        return db.scalar(select(Usuario.id).where(Usuario.usuario == usuario))


def _registrado(e, paciente_id=None) -> bool:
    with e.fabrica() as db:
        return servicio.envio_registrado(
            db,
            fecha=DIA,
            franja_id=e.franjas["Almuerzo"],
            seccion_id=e.seccion_id,
            paciente_id=paciente_id,
        )


def _contingencia(e, paciente_id=None) -> int:
    with e.fabrica() as db:
        envio_id = servicio.crear_envio_contingencia(
            db,
            fecha=DIA,
            franja_id=e.franjas["Almuerzo"],
            seccion_id=e.seccion_id,
            paciente_id=paciente_id,
            enviado_en=bog(12, 45).replace(tzinfo=None),
            usuario_id=_usuario_id(e, CONTRATISTA),
            fila_carga_id=None,
        )
        db.commit()
        return envio_id


def test_envio_registrado_por_seccion_y_por_paciente(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    assert _registrado(e) is False
    assert _registrado(e, e.paciente_id) is False

    e.reloj.ahora = bog(12, 30)
    assert e.post(CONTRATISTA, _seccion(e)).status_code == 201

    assert _registrado(e) is True
    assert _registrado(e, e.paciente_id) is True
    assert _registrado(e, e.paciente_sin_prioridad_id) is False


def test_contingencia_de_seccion_marca_lo_pendiente_como_envio_de_contingencia(entorno):
    e = entorno
    primera, segunda = e.programar(
        [
            ("dieta", "programada", e.paciente_id),
            ("dieta", "programada", e.paciente_sin_prioridad_id),
        ]
    )["dietas"]

    envio_id = _contingencia(e)

    with e.fabrica() as db:
        envio = db.get(Envio, envio_id)
        assert envio.origen == "contingencia" and envio.tardio is True
        assert envio.modo == "seccion" and envio.elementos == 2
        assert db.get(DietaProgramada, primera).envio_id == envio_id
        assert db.get(DietaProgramada, segunda).estado == "enviada"


def test_contingencia_de_paciente_solo_marca_a_ese_paciente(entorno):
    e = entorno
    uno, dos = e.programar(
        [
            ("dieta", "programada", e.paciente_id),
            ("dieta", "programada", e.paciente_sin_prioridad_id),
        ]
    )["dietas"]

    envio_id = _contingencia(e, paciente_id=e.paciente_id)

    with e.fabrica() as db:
        assert db.get(Envio, envio_id).modo == "individual"
        assert db.get(DietaProgramada, uno).estado == "enviada"
        assert db.get(DietaProgramada, dos).estado == "programada"
    assert _registrado(e, e.paciente_id) is True
    assert _registrado(e, e.paciente_sin_prioridad_id) is False


def test_envio_registrado_por_paciente_tambien_mira_peticiones(entorno):
    from .test_confirmar_t2a import _peticion_almuerzo

    e = entorno
    peticion = _peticion_almuerzo(e, e.paciente_id)
    assert _registrado(e, e.paciente_id) is False
    e.reloj.ahora = bog(12, 30)
    from .conftest import CONTRATISTA as _C
    from .test_confirmar_t2a import _individual as _ind

    assert e.post(_C, _ind(e, [("peticion", peticion)])).status_code == 201

    assert _registrado(e, e.paciente_id) is True
    assert _registrado(e, e.paciente_sin_prioridad_id) is False


# --- F-P5-1: periodo en la contingencia --------------------------------------------------


def test_f_p5_1_contingencia_con_periodo_en_revision_se_registra(entorno):
    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    e.fijar_estado_periodo("en_revision")

    envio_id = _contingencia(e)

    assert envio_id is not None


def test_f_p5_1_contingencia_con_periodo_aprobado_responde_409(entorno):
    import pytest

    from sgda.core.errores import Codigos, Conflicto

    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    e.fijar_estado_periodo("aprobado")

    with pytest.raises(Conflicto) as error:
        _contingencia(e)
    assert error.value.codigo == Codigos.PERIODO_APROBADO
    assert e.envios() == []


def test_f_p5_1_contingencia_con_periodo_cerrando_responde_409(entorno):
    import pytest

    from sgda.core.errores import Codigos, Conflicto

    e = entorno
    e.programar([("dieta", "programada", e.paciente_id)])
    e.fijar_estado_periodo("cerrando")

    with pytest.raises(Conflicto) as error:
        _contingencia(e)
    assert error.value.codigo == Codigos.TAREA_EN_CURSO
    assert e.envios() == []

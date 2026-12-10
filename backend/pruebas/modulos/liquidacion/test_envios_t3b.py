"""Dietas, observaciones y peticiones enviadas → `servicio_prestado` [guía P10 T3], [CL-02, CL-04].

P5 (envíos) todavía no publica sus eventos: las pruebas insertan los registros de P3/P4 y el
encabezado del envío a mano y corren el manejador como lo haría el trabajador. Las FK a tablas
de otros paquetes se desactivan solo durante cada inserción (ver `conftest._sin_fk`)."""

from __future__ import annotations

from datetime import date, datetime

import pytest
from sqlalchemy import select

from sgda.modulos.envios.modelos import Envio
from sgda.modulos.liquidacion import actualizacion, manejadores, puertos
from sgda.modulos.liquidacion.modelos import ServicioPrestado
from sgda.modulos.parametros.modelos import Periodo
from sgda.modulos.peticiones.modelos import PeticionExtra
from sgda.modulos.programacion.modelos import Area, DietaProgramada, ObservacionDieta, Servicio

from .conftest import (
    _sin_fk,
    crear_catalogos_liquidacion,
    crear_costo,
    crear_impuesto,
    crear_periodo,
    crear_usuario,
)

FECHA = date(2026, 3, 10)
AHORA = datetime(2026, 3, 10, 12, 0)


@pytest.fixture
def base(entorno):
    """Periodo abierto, costo 10000.55555 (ítem 1, franja 1), impuesto 8 % y dos áreas."""
    with entorno() as db, db.begin():
        pid = crear_periodo(db, date(2026, 3, 1), date(2026, 3, 31))
        crear_costo(db, "10000.55555")
        crear_impuesto(db, "8", "dieta")
        crear_impuesto(db, "19", "adicional")
        _sin_fk(db, Area(id=1, codigo="hospitalizacion", nombre="Hospitalización"))
        _sin_fk(db, Area(id=2, codigo="urgencias", nombre="Urgencias"))
        _sin_fk(db, Servicio(id=1, area_id=1, piso=2, nombre="Medicina interna"))
        _sin_fk(db, Servicio(id=2, area_id=2, piso=1, nombre="Urgencias adultos"))
        crear_catalogos_liquidacion(db)
        crear_usuario(db, 7)
    return pid


def _envio(db, *, origen="sistema", tardio=False) -> int:
    envio = Envio(
        fecha=FECHA,
        franja_id=1,
        servicio_id=1,
        seccion_id=1,
        modo="seccion",
        version_id=None,
        origen=origen,
        elementos=1,
        tardio=tardio,
        confirmado_por=1,
        confirmado_en=AHORA,
    )
    _sin_fk(db, envio)
    return envio.id


def _dieta(db, envio_id, *, estado="enviada", registro=1, paciente=1, sin_dieta=False, menu=1):
    fila = DietaProgramada(
        version_id=1,
        fecha=FECHA,
        franja_id=1,
        paciente_id=paciente,
        registro=registro,
        servicio_id=1,
        seccion_id=1,
        especialidad_id=None,
        menu_dieta_id=None if sin_dieta else menu,
        sin_dieta=sin_dieta,
        prioridad_orden=3,
        cambio="sin_cambios",
        estado=estado,
        envio_id=envio_id,
    )
    _sin_fk(db, fila)
    return fila.id


def _observacion(db, dieta_id, envio_id, *, cantidad=2, estado="enviada"):
    fila = ObservacionDieta(
        dieta_programada_id=dieta_id,
        menu_dieta_id=1,
        cantidad=cantidad,
        texto_origen="1 jugo",
        estado=estado,
        envio_id=envio_id,
    )
    _sin_fk(db, fila)
    return fila.id


def _peticion(
    db, envio_id, *, es_dieta=True, cantidad=1, estado="enviada", servicio_id=2, paciente=1
):
    fila = PeticionExtra(
        paciente_id=paciente,
        servicio_id=servicio_id,
        seccion_id=1,
        menu_dieta_id=1,
        es_dieta=es_dieta,
        cantidad=cantidad,
        fecha=FECHA,
        entrega_tipo="ahora",
        hora_entrega=AHORA,
        franja_id=1,
        estado=estado,
        registrada_por=7,
        registrada_en=AHORA,
        envio_id=envio_id,
        version=1,
    )
    _sin_fk(db, fila)
    return fila.id


def _filas(entorno):
    with entorno() as db:
        return list(db.scalars(select(ServicioPrestado).order_by(ServicioPrestado.clave_origen)))


def _confirmar(entorno, envio_id):
    with entorno() as db, db.begin():
        manejadores.al_confirmar_envio(db, {"envio_id": envio_id})


def test_un_envio_crea_dieta_observacion_y_peticiones(entorno, base):
    with entorno() as db, db.begin():
        envio = _envio(db)
        dieta = _dieta(db, envio)
        obs = _observacion(db, dieta, envio, cantidad=2)
        dieta_extra = _peticion(db, envio, es_dieta=True, cantidad=1)
        producto = _peticion(db, envio, es_dieta=False, cantidad=3, paciente=2)
    _confirmar(entorno, envio)
    filas = {f.clave_origen: f for f in _filas(entorno)}
    assert set(filas) == {
        f"dieta:{dieta}",
        f"obs:{obs}",
        f"pet:{dieta_extra}",
        f"pet:{producto}",
    }
    d = filas[f"dieta:{dieta}"]
    assert (d.concepto, d.subcategoria, d.area_id, d.solicitante) == (
        "dieta",
        "hospitalizacion",
        1,
        "dinamica",
    )
    assert d.liquidable is True and d.estado == "vigente" and d.periodo_id == base
    assert str(d.valor) == "10000.55555" and str(d.valor_impuesto) == "800.04444"
    o = filas[f"obs:{obs}"]
    assert (o.concepto, o.subcategoria, o.cantidad) == ("adicional", "observacion", 2)
    assert str(o.valor) == "20001.11110"  # 2 × 10000.55555, sin redondear
    assert (filas[f"pet:{dieta_extra}"].subcategoria, filas[f"pet:{producto}"].subcategoria) == (
        "dieta_adicional",
        "producto",
    )
    assert (
        filas[f"pet:{dieta_extra}"].area_id == 2 and filas[f"pet:{dieta_extra}"].solicitado_por == 7
    )


def test_nada_via_oral_no_crea_fila_pero_su_observacion_si(entorno, base):
    with entorno() as db, db.begin():
        envio = _envio(db)
        dieta = _dieta(db, envio, sin_dieta=True)
        obs = _observacion(db, dieta, envio)
    _confirmar(entorno, envio)
    assert [f.clave_origen for f in _filas(entorno)] == [f"obs:{obs}"]


def test_dos_registros_del_mismo_paciente_se_cobran_por_separado(entorno, base):
    with entorno() as db, db.begin():
        envio = _envio(db)
        _dieta(db, envio, registro=1, paciente=5)
        _dieta(db, envio, registro=2, paciente=5)
    _confirmar(entorno, envio)
    assert len(_filas(entorno)) == 2


def test_repetir_el_evento_no_duplica(entorno, base):
    with entorno() as db, db.begin():
        envio = _envio(db)
        _dieta(db, envio)
        _peticion(db, envio)
    _confirmar(entorno, envio)
    antes = [(f.clave_origen, str(f.valor), f.liquidable) for f in _filas(entorno)]
    _confirmar(entorno, envio)
    _confirmar(entorno, envio)
    assert [(f.clave_origen, str(f.valor), f.liquidable) for f in _filas(entorno)] == antes


@pytest.mark.parametrize("estado", ["programada", "reemplazada", "cancelada", "no_elaborada"])
def test_lo_que_no_se_envio_no_crea_fila(entorno, base, estado):
    with entorno() as db, db.begin():
        envio = _envio(db)
        dieta = _dieta(db, envio, estado=estado)
    with entorno() as db, db.begin():
        manejadores.al_marcar_entrega(db, {"dieta_id": dieta, "no_elaborada": True})
    assert _filas(entorno) == []


def test_no_entregada_queda_sin_liquidar_hasta_que_se_resuelve(entorno, base, monkeypatch):
    with entorno() as db, db.begin():
        envio = _envio(db)
        dieta = _dieta(db, envio)
    _confirmar(entorno, envio)
    (fila,) = _filas(entorno)
    assert fila.liquidable is True

    # P5 marca la entrega fallida: la dieta pasa a `no_entregada`.
    with entorno() as db, db.begin():
        db.get(DietaProgramada, dieta).estado = "no_entregada"
    with entorno() as db, db.begin():
        manejadores.al_marcar_entrega(db, {"dieta_id": dieta})
    (fila,) = _filas(entorno)
    assert (fila.liquidable, fila.motivo_no_liquidable) == (False, "no_entregada_pendiente")

    # P9 resuelve la novedad: se paga. Al reprocesar, la fila se vuelve liquidable.
    monkeypatch.setattr(
        puertos,
        "_fuente_resoluciones",
        lambda db, clase, registro_id: "resuelta_se_paga" if clase == "dieta" else None,
    )
    with entorno() as db, db.begin():
        manejadores.al_marcar_entrega(db, {"dieta_ids": [dieta]})
    (fila,) = _filas(entorno)
    assert fila.liquidable is True and fila.motivo_no_liquidable is None


def test_no_entregada_con_resolucion_previa_nace_resuelta(entorno, base, monkeypatch):
    """Fuera de orden: la novedad llegó antes que el evento de la entrega."""
    monkeypatch.setattr(puertos, "_fuente_resoluciones", lambda db, c, r: "resuelta_no_se_paga")
    with entorno() as db, db.begin():
        envio = _envio(db)
        _dieta(db, envio, estado="no_entregada")
    _confirmar(entorno, envio)
    (fila,) = _filas(entorno)
    assert (fila.liquidable, fila.motivo_no_liquidable) == (False, "no_entregada")


def test_envio_de_contingencia_y_tardio(entorno, base):
    with entorno() as db, db.begin():
        envio = _envio(db, origen="contingencia", tardio=True)
        _dieta(db, envio)
        _peticion(db, envio)
    _confirmar(entorno, envio)
    for fila in _filas(entorno):
        assert (fila.origen, fila.solicitante, fila.tardio) == (
            "contingencia",
            "contingencia",
            True,
        )


def test_solicitante_de_la_peticion_sale_del_rol(entorno, base, monkeypatch):
    monkeypatch.setattr(
        actualizacion.acceso_servicio,
        "obtener_usuarios_resumen",
        lambda db, ids: {7: {"id": 7, "rol": {"codigo": "nutricionista", "nombre": "Nutrición"}}},
    )
    with entorno() as db, db.begin():
        envio = _envio(db)
        _peticion(db, envio)
    _confirmar(entorno, envio)
    assert _filas(entorno)[0].solicitante == "nutricion"


def test_periodo_aprobado_no_se_toca(entorno, base):
    with entorno() as db, db.begin():
        envio = _envio(db)
        dieta = _dieta(db, envio)
    _confirmar(entorno, envio)
    with entorno() as db, db.begin():
        db.get(Periodo, base).estado = "aprobado"
        db.get(DietaProgramada, dieta).estado = "no_entregada"
    antes = [(f.clave_origen, f.liquidable) for f in _filas(entorno)]
    with entorno() as db, db.begin():
        manejadores.al_marcar_entrega(db, {"envio_id": envio})
    assert [(f.clave_origen, f.liquidable) for f in _filas(entorno)] == antes


def test_sin_costo_vigente_falla_para_reintentar(entorno):
    with entorno() as db, db.begin():
        crear_periodo(db, date(2026, 3, 1), date(2026, 3, 31))
        _sin_fk(db, Area(id=1, codigo="hospitalizacion", nombre="Hospitalización"))
        _sin_fk(db, Servicio(id=1, area_id=1, piso=2, nombre="Medicina interna"))
        envio = _envio(db)
        _dieta(db, envio)
    with pytest.raises(actualizacion.SinPrecio), entorno() as db, db.begin():
        manejadores.al_confirmar_envio(db, {"envio_id": envio})
    assert _filas(entorno) == []


@pytest.mark.parametrize("datos", [{}, {"envio_id": "x"}, {"dieta_ids": "1"}, {"envio_id": 99999}])
def test_payload_vacio_o_raro_no_rompe(entorno, base, datos):
    with entorno() as db, db.begin():
        manejadores.al_confirmar_envio(db, datos)
        manejadores.al_marcar_entrega(db, datos)
    assert _filas(entorno) == []

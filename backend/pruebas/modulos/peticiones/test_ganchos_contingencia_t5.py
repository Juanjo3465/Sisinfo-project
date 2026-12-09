"""T5 con P3 real: ganchos de lectura, contingencia (P8), semillas y doble cambio de dieta
a la vez [guía P4 T5]."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import func, select

from pruebas.concurrencia.ayudas import dos_peticiones_a_la_vez
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado
from sgda.core.seguridad import UsuarioActual, hash_contrasena
from sgda.modulos.peticiones import resumen
from sgda.modulos.peticiones import servicio as peticiones
from sgda.modulos.peticiones.modelos import PeticionExtra
from sgda.modulos.programacion import servicio as programacion

from .ayudas import bitacora, crear, cuerpo, eventos, leer
from .conftest import DIA, bog, iso


def en_tx(entorno, funcion, *args, **kwargs):
    with entorno.fabrica() as db, db.begin():
        return funcion(db, *args, **kwargs)


# --- Ganchos de lectura en P3 ------------------------------------------------------------------


def test_proveedor_de_consumos_registrado_en_p3():
    resumen.registrar()  # idempotente: P3 acepta registrar la misma función otra vez
    assert programacion.gancho("proveedor_consumos_peticiones") is peticiones.consumos_de_paciente


def test_consumos_de_paciente_con_filtros(entorno):
    almuerzo = crear(entorno, item="GEL")
    comida = crear(entorno, item="YOG", franja="Comida", cantidad=2)
    crear(entorno, item="GEL", paciente_id=entorno.paciente_sin_prioridad_id)  # otro paciente
    with entorno.fabrica() as db:
        todos = peticiones.consumos_de_paciente(db, entorno.paciente_id, DIA, DIA, None)
        solo_comida = peticiones.consumos_de_paciente(
            db, entorno.paciente_id, DIA, DIA, entorno.franjas["Comida"]
        )
        otro_dia = peticiones.consumos_de_paciente(
            db, entorno.paciente_id, date(2026, 12, 10), date(2026, 12, 10), None
        )
        sin_rango = peticiones.consumos_de_paciente(db, entorno.paciente_id, None, None, None)
    assert [c["id"] for c in todos] == [comida["id"], almuerzo["id"]]  # recientes primero
    assert solo_comida == [
        {
            "id": comida["id"],
            "fecha": DIA.isoformat(),
            "producto": comida["producto"]["nombre"],
            "cantidad": 2,
            "franja": "Comida",
            "hora_entrega": iso(bog(17, 30)),
            "estado": "registrada",
        }
    ]
    assert otro_dia == []
    assert len(sin_rango) == 2  # sin rango: últimos TOPE_DIAS días hasta hoy


def test_peticiones_por_dieta_agrupa_por_paciente_fecha_y_franja(entorno):
    almuerzo = crear(entorno, item="GEL")
    crear(entorno, item="YOG", franja="Comida")
    claves = {
        501: (entorno.paciente_id, DIA, entorno.franjas["Almuerzo"]),
        502: (entorno.paciente_sin_prioridad_id, DIA, entorno.franjas["Almuerzo"]),
    }
    with entorno.fabrica() as db:
        por_dieta = peticiones.peticiones_por_dieta(db, claves)
        assert peticiones.peticiones_por_dieta(db, {}) == {}
    assert [p["id"] for p in por_dieta[501]] == [almuerzo["id"]]
    assert por_dieta[501][0]["franja"] == "Almuerzo"
    assert por_dieta[502] == []


# --- crear_peticion_contingencia (P8) ------------------------------------------------------


def _contingencia(entorno, **extra):
    datos = {
        "fecha": DIA,
        "franja_id": entorno.franjas["Almuerzo"],
        "paciente_id": entorno.paciente_id,
        "menu_dieta_id": entorno.items["GEL"],
        "cantidad": 1,
        "usuario_id": 1,
        "ahora": bog(16),
    }
    datos.update(extra)
    return en_tx(entorno, peticiones.crear_peticion_contingencia, **datos)


def test_contingencia_crea_la_peticion_sin_ventanas(entorno):
    pid = _contingencia(entorno)  # 16:00: el almuerzo ya pasó; es lo que ocurrió
    p = leer(entorno, pid)
    assert (p.estado, p.es_dieta, p.entrega_tipo, p.editable_hasta) == (
        "registrada",
        False,
        "franja",
        None,
    )
    assert p.hora_entrega == bog(12).replace(tzinfo=None)
    assert (p.seccion_id, p.cama_id, p.prioridad_orden) == (
        entorno.seccion_id,
        entorno.cama_id,
        2,
    )
    assert eventos(entorno, "peticion_registrada")[-1]["peticion_id"] == pid


def test_contingencia_sin_usuario_no_escribe_bitacora(entorno):
    pid = _contingencia(entorno, fila_carga_id=None)
    assert bitacora(entorno, pid) == []


def test_contingencia_con_usuario_escribe_bitacora(entorno):
    hoteleria = UsuarioActual(
        id=1, usuario="hoteleria", nombre="Hotelería", rol="hoteleria", rol_base="hoteleria",
        es_lider=False, permisos=frozenset(), sesion_id=0,
    )  # fmt: skip
    pid = _contingencia(entorno, usuario_id=1, usuario=hoteleria)
    filas = bitacora(entorno, pid)
    assert [f.accion for f in filas] == ["crear"]
    assert filas[0].despues["menu_dieta_id"] == entorno.items["GEL"]
    assert "justificacion" not in filas[0].despues


def test_contingencia_en_periodo_en_revision(entorno):
    entorno.fijar_estado_periodo("en_revision")
    assert _contingencia(entorno) > 0


@pytest.mark.parametrize("estado", ["aprobado", "cerrando"])
def test_contingencia_rechaza_periodo_aprobado_o_cerrando(entorno, estado):
    entorno.fijar_estado_periodo(estado)
    with pytest.raises(Conflicto):
        _contingencia(entorno)


def test_contingencia_rechaza_dietas_y_duplicados(entorno):
    with pytest.raises(DatosInvalidos):
        _contingencia(entorno, menu_dieta_id=entorno.items["BL"])
    _contingencia(entorno)
    with pytest.raises(Conflicto) as e:
        _contingencia(entorno)
    assert e.value.codigo == Codigos.YA_EXISTE


def test_contingencia_paciente_fuera_del_censo(entorno):
    with pytest.raises(NoEncontrado):
        _contingencia(entorno, paciente_id=999999)


# --- Concurrencia: dos cambios de dieta a la vez --------------------------------------------


def test_dos_cambios_de_dieta_a_la_vez_uno_201_y_otro_cambio_dieta_repetido(entorno):
    entorno.programar_dieta([("N", "programada")])
    entorno.reloj.ahora = bog(12, 30)
    a, b = entorno.cliente("dsuarez"), entorno.cliente("npardo")  # login antes de la barrera

    def pedir(sesion, codigo):
        return lambda: entorno.post(sesion, {**cuerpo(entorno, item=codigo), "confirmar": True})

    r1, r2 = dos_peticiones_a_la_vez(pedir(a, "BL"), pedir(b, "S/S"))
    assert sorted((r1.status_code, r2.status_code)) == [201, 409]
    perdedor = r1 if r1.status_code == 409 else r2
    assert perdedor.json()["error"]["codigo"] == Codigos.CAMBIO_DIETA_REPETIDO
    with entorno.fabrica() as db:
        activas = db.scalar(
            select(func.count())
            .select_from(PeticionExtra)
            .where(PeticionExtra.es_dieta.is_(True), PeticionExtra.estado == "registrada")
        )
    assert activas == 1


# --- Semillas ---------------------------------------------------------------------------------


def test_semillas_de_peticiones_son_idempotentes(fabrica_sesion_pruebas, esquema_creable):
    from sgda.semillas import Contexto, aplicar
    from sgda.semillas import peticiones as semillas

    with fabrica_sesion_pruebas() as db:
        ctx = Contexto(db=db, entorno="desarrollo", clave_hash=hash_contrasena("ClaveP4Pruebas"))
        aplicar(ctx, ["core", "acceso", "parametros", "programacion", "peticiones"])
        primera = db.scalar(select(func.count()).select_from(PeticionExtra))
    with fabrica_sesion_pruebas() as db, db.begin():
        otra = Contexto(db=db, entorno="desarrollo", clave_hash="")
        semillas.sembrar(otra)
        assert otra.creados == 0
        assert db.scalar(select(func.count()).select_from(PeticionExtra)) == primera
    assert primera == 3

"""Pruebas de eventos asíncronos [LT 6], [API 17], [guía B1 T11]."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from sgda.core import eventos
from sgda.core.db import caso_de_uso
from sgda.core.eventos import Evento, EventoInvalido
from sgda.core.tiempo import ahora_utc


@pytest.fixture
def entorno(monkeypatch, fabrica_sesion_pruebas, esquema_creable):
    """Registro de manejadores vacío por prueba y las sesiones de eventos (reclamar,
    manejadores, finalizar) apuntando a la base de pruebas."""
    monkeypatch.setattr(eventos, "_manejadores", {})
    monkeypatch.setattr("sgda.core.eventos.FabricaSesion", fabrica_sesion_pruebas)
    return fabrica_sesion_pruebas


def _contar(fabrica, nombre: str) -> int:
    with fabrica() as db:
        return db.execute(
            text("SELECT COUNT(*) FROM evento_pendiente WHERE nombre=:n"), {"n": nombre}
        ).scalar_one()


def _estado(fabrica, nombre: str):
    with fabrica() as db:
        return db.execute(
            text("SELECT estado FROM evento_pendiente WHERE nombre=:n"), {"n": nombre}
        ).scalar_one()


# --- Publicar [LT 6] ------------------------------------------------------------


def test_publicar_en_caso_de_uso_revertido_no_deja_evento(entorno):
    @caso_de_uso
    def cuerpo(db):
        eventos.publicar(db, Evento.AJUSTE_REGISTRADO, {"periodo_id": 1})
        raise RuntimeError("se revierte")

    with entorno() as db, pytest.raises(RuntimeError):
        cuerpo(db)
    assert _contar(entorno, Evento.AJUSTE_REGISTRADO) == 0


def test_publicar_confirmado_lo_entrega_el_trabajador(entorno):
    recibidos = []
    eventos.al(Evento.AJUSTE_REGISTRADO)(lambda db, datos: recibidos.append(datos))

    @caso_de_uso
    def cuerpo(db):
        eventos.publicar(db, Evento.AJUSTE_REGISTRADO, {"periodo_id": 7})

    with entorno() as db:
        cuerpo(db)
    eventos.procesar_pendientes("trabajador-pruebas", ahora=ahora_utc())
    assert recibidos == [{"periodo_id": 7}]
    assert _estado(entorno, Evento.AJUSTE_REGISTRADO) == "terminado"


def test_publicar_fuera_del_catalogo_falla(entorno):
    with entorno() as db, pytest.raises(EventoInvalido):
        eventos.publicar(db, "x_registrado", {"periodo_id": 1})


@pytest.mark.parametrize(
    "datos",
    [
        {"nombre": "Juan"},  # clave no permitida + texto suelto
        {"periodo_id": 1.5},  # float
        {"config": {"a": 1}},  # diccionario anidado
        {"texto": "x" * 101},  # texto largo
    ],
)
def test_publicar_datos_mal_formados_falla_por_la_forma(entorno, datos):
    with entorno() as db, pytest.raises(EventoInvalido):
        eventos.publicar(db, Evento.AJUSTE_REGISTRADO, datos)


def test_publicar_acepta_identificadores_y_banderas(entorno):
    # No debe lanzar: *_id, *_ids, fecha y banderas.
    @caso_de_uso
    def cuerpo(db):
        eventos.publicar(
            db,
            Evento.CARGA_APLICADA,
            {"carga_id": 3, "secciones_ids": [1, 2], "fecha": "2026-11-08", "tardia": True},
        )

    with entorno() as db:
        cuerpo(db)
    assert _contar(entorno, Evento.CARGA_APLICADA) == 1


# --- Despacho -------------------------------------------------------------------


def test_un_manejador_que_falla_se_reintenta_sin_repetir_a_los_demas(entorno):
    llamadas = {"ok": 0, "falla": 0}

    @eventos.al(Evento.AJUSTE_REGISTRADO)
    def manejador_ok(db, datos):
        llamadas["ok"] += 1

    @eventos.al(Evento.AJUSTE_REGISTRADO)
    def manejador_falla(db, datos):
        llamadas["falla"] += 1
        if llamadas["falla"] == 1:
            raise RuntimeError("falla la primera vez")

    t0 = ahora_utc()
    with entorno() as db:
        # Se publica con el mismo instante simulado para controlar `disponible_desde`.
        caso_de_uso(
            lambda db: eventos.publicar(db, Evento.AJUSTE_REGISTRADO, {"periodo_id": 9}, ahora=t0)
        )(db)

    eventos.procesar_pendientes("w", ahora=t0)  # ronda 1: ok hecho, falla reintenta
    assert llamadas == {"ok": 1, "falla": 1}
    assert _estado(entorno, Evento.AJUSTE_REGISTRADO) == "pendiente"

    luego = t0 + timedelta(minutes=10)
    eventos.procesar_pendientes("w", ahora=luego)  # ronda 2: solo corre el que faltaba
    assert llamadas == {"ok": 1, "falla": 2}  # el ok NO se repitió
    assert _estado(entorno, Evento.AJUSTE_REGISTRADO) == "terminado"


def test_evento_sin_manejadores_queda_terminado(entorno):
    @caso_de_uso
    def cuerpo(db):
        eventos.publicar(db, Evento.VERSION_PUBLICADA, {"version_id": 1})

    with entorno() as db:
        cuerpo(db)
    eventos.procesar_pendientes("w", ahora=ahora_utc())
    assert _estado(entorno, Evento.VERSION_PUBLICADA) == "terminado"


def test_reintento_por_deadlock_no_duplica_el_evento(entorno):
    intentos = {"n": 0}

    @caso_de_uso
    def cuerpo(db):
        eventos.publicar(db, Evento.AJUSTE_REGISTRADO, {"periodo_id": 5})
        intentos["n"] += 1
        if intentos["n"] == 1:
            raise OperationalError("deadlock", {}, Exception(1213))  # se reintenta una vez

    with entorno() as db:
        cuerpo(db)
    assert intentos["n"] == 2  # corrió dos veces
    assert _contar(entorno, Evento.AJUSTE_REGISTRADO) == 1  # la primera se revirtió


# --- hay_pendientes [guía P10 D1] -------------------------------------------------


def test_hay_pendientes_distingue_por_nombre_y_estado(entorno):
    @caso_de_uso
    def cuerpo(db):
        eventos.publicar(db, Evento.AJUSTE_REGISTRADO, {"periodo_id": 7})

    with entorno() as db:
        cuerpo(db)
    with entorno() as db:
        assert eventos.hay_pendientes(db, [Evento.AJUSTE_REGISTRADO]) is True
        assert eventos.hay_pendientes(db, [Evento.CARGA_APLICADA]) is False
        assert eventos.hay_pendientes(db, []) is False

    eventos.procesar_pendientes("trabajador-pruebas", ahora=ahora_utc())
    with entorno() as db:
        # Ya `terminado`: no cuenta como pendiente.
        assert eventos.hay_pendientes(db, [Evento.AJUSTE_REGISTRADO]) is False

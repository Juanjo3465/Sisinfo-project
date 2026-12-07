"""Pruebas de trabajos en segundo plano y GET /trabajos/{id} [LT 8.2], [LT 8.3],
[API 1.7], [API 2], [guía B1 T12]."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from sgda.core import trabajos
from sgda.core.db import caso_de_uso, sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import Trabajo
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso.modelos import Rol, Usuario


@pytest.fixture
def entorno(monkeypatch, fabrica_sesion_pruebas, esquema_creable):
    monkeypatch.setattr(trabajos, "_manejadores", {})
    monkeypatch.setattr("sgda.core.trabajos.FabricaSesion", fabrica_sesion_pruebas)
    return fabrica_sesion_pruebas


def _encolar(fabrica, tipo, datos=None, creado_por=None, ahora=None) -> int:
    with fabrica() as db:
        trabajo = caso_de_uso(
            lambda db: trabajos.encolar(db, tipo, datos or {}, creado_por, ahora)
        )(db)
        return trabajo.id


def _estado(fabrica, trabajo_id: int):
    with fabrica() as db:
        return db.execute(
            text("SELECT estado, ultimo_error, punto_control FROM trabajo WHERE id=:i"),
            {"i": trabajo_id},
        ).one()


# --- Encolar [LT 8.1] -----------------------------------------------------------


def test_encolar_en_caso_de_uso_revertido_no_deja_trabajo(entorno):
    @caso_de_uso
    def cuerpo(db):
        trabajos.encolar(db, "muestra_contar", {"hasta": 3})
        raise RuntimeError("se revierte")

    with entorno() as db, pytest.raises(RuntimeError):
        cuerpo(db)
    with entorno() as db:
        total = db.execute(text("SELECT COUNT(*) FROM trabajo")).scalar_one()
    assert total == 0


# --- Préstamo y SKIP LOCKED [LT 8.2] --------------------------------------------


def test_dos_trabajadores_no_toman_el_mismo(entorno):
    # Nota: SKIP LOCKED se prueba aquí con dos hilos (conexiones propias); T22
    # amplía con dos procesos reales.
    _encolar(entorno, "x")
    _encolar(entorno, "x")
    barrera = threading.Barrier(2)

    def tomar(yo):
        barrera.wait()
        t = trabajos.tomar(yo)
        return t.id if t else None

    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = [f.result() for f in [pool.submit(tomar, "A"), pool.submit(tomar, "B")]]

    assert None not in ids
    assert len(set(ids)) == 2  # cada uno tomó un trabajo distinto


def test_renovar_desde_no_dueno_lanza_prestamo_perdido(entorno):
    trabajo_id = _encolar(entorno, "x")
    trabajos.tomar("A")  # A es el dueño
    with pytest.raises(trabajos.PrestamoPerdido):
        trabajos.renovar(trabajo_id, "B")  # B no es el dueño


def test_el_que_perdio_el_prestamo_no_puede_marcar_terminado(entorno):
    trabajo_id = _encolar(entorno, "x")
    trabajos.tomar("A")
    # B se lo roba (p. ej. tras un vencimiento); A ya no es dueño.
    with entorno() as db:
        db.execute(text("UPDATE trabajo SET tomado_por='B' WHERE id=:i"), {"i": trabajo_id})
        db.commit()
    marco = trabajos._terminar(trabajo_id, "A", {"ok": True}, ahora_utc())
    assert marco is False
    assert _estado(entorno, trabajo_id).estado == "en_proceso"  # no lo terminó


# --- Reanudable: retomar desde el punto de control [LT 8.3] ---------------------


def test_trabajador_que_muere_lo_retoma_otro_sin_repetir_lotes(entorno):
    procesados = []

    @trabajos.manejador("muestra", reanudable=True)
    def contar(db, trabajo, yo):
        inicio = int(trabajo.punto_control or 0) + 1
        for i in range(inicio, int(trabajo.datos["hasta"]) + 1):
            with db.begin():
                trabajos.guardar_punto_control(db, trabajo.id, i)
            procesados.append(i)
            trabajos.renovar(trabajo.id, yo)
        return {"contado": int(trabajo.datos["hasta"])}

    # A «murió» tras guardar el punto de control 2: queda en_proceso con préstamo
    # vencido y punto_control=2.
    ahora = ahora_utc().replace(tzinfo=None)
    with entorno() as db:
        trabajo = Trabajo(
            tipo="muestra",
            datos={"hasta": 4},
            estado="en_proceso",
            intentos=1,
            max_intentos=5,
            disponible_desde=ahora - timedelta(minutes=10),
            tomado_por="A",
            vence_en=ahora - timedelta(minutes=1),
            punto_control=2,
            creado_en=ahora - timedelta(minutes=10),
        )
        db.add(trabajo)
        db.commit()
        trabajo_id = trabajo.id

    assert trabajos.procesar_uno("B", ahora=ahora_utc()) is True
    assert procesados == [3, 4]  # no repitió 1 ni 2
    fila = _estado(entorno, trabajo_id)
    assert fila.estado == "terminado"
    assert int(fila.punto_control) == 4  # SQL crudo devuelve el JSON como texto


# --- Fallos -------------------------------------------------------------------


def test_tipo_sin_manejador_queda_fallido(entorno):
    trabajo_id = _encolar(entorno, "desconocido")
    assert trabajos.procesar_uno("w", ahora=ahora_utc()) is True
    fila = _estado(entorno, trabajo_id)
    assert fila.estado == "fallido"
    assert "manejador" in fila.ultimo_error


def test_falla_reintenta_y_a_los_max_intentos_queda_fallido_sin_datos_personales(entorno):
    @trabajos.manejador("rompe")
    def rompe(db, trabajo, yo):
        raise RuntimeError("fallo con el documento 1.234.567 de un paciente")

    # max_intentos=2 para llegar a fallido en dos vueltas.
    ahora = ahora_utc().replace(tzinfo=None)
    with entorno() as db:
        trabajo = Trabajo(
            tipo="rompe",
            datos={},
            estado="pendiente",
            intentos=0,
            max_intentos=2,
            disponible_desde=ahora,
            creado_en=ahora,
        )
        db.add(trabajo)
        db.commit()
        trabajo_id = trabajo.id

    trabajos.procesar_uno("w", ahora=ahora_utc())  # intento 1 -> reprograma
    assert _estado(entorno, trabajo_id).estado == "pendiente"
    trabajos.procesar_uno("w", ahora=ahora_utc() + timedelta(minutes=10))  # intento 2 -> fallido
    fila = _estado(entorno, trabajo_id)
    assert fila.estado == "fallido"
    assert "1.234.567" not in fila.ultimo_error  # el mensaje no trae datos personales


# --- 202 y GET /trabajos/{id} [API 1.7], [API 2] --------------------------------


def test_respuesta_aceptada_arma_el_202():
    trabajo = Trabajo(tipo="validar_carga", estado="pendiente")
    trabajo.id = 812
    cuerpo = trabajos.respuesta_aceptada(trabajo, recurso="/api/v1/cargas/77")
    assert cuerpo == {
        "trabajo": {"id": 812, "tipo": "validar_carga", "estado": "pendiente"},
        "recurso": "/api/v1/cargas/77",
    }
    assert "recurso" not in trabajos.respuesta_aceptada(trabajo)


def _usuario(db, nombre: str, documento: str) -> int:
    rol = Rol(
        codigo=f"rol_{nombre}",
        nombre=nombre,
        es_lider=False,
        descripcion="-",
        alcance="-",
        pantalla_inicio="/inicio",
    )
    db.add(rol)
    db.flush()
    u = Usuario(
        usuario=nombre,
        nombre_completo=nombre.title(),
        documento=documento,
        correo=f"{nombre}@example.test",
        rol_id=rol.id,
        estado="activo",
        acceso_desde=date(2020, 1, 1),
        contrasena_hash="x",
        contrasena_cambiada_en=datetime(2026, 1, 1),
        debe_cambiar_contrasena=False,
        creado_en=datetime(2026, 1, 1),
        version=1,
    )
    db.add(u)
    db.flush()
    return u.id


@pytest.fixture
def cliente(entorno):
    with entorno() as db:
        dueno = _usuario(db, "duena", "100")
        otro = _usuario(db, "otro", "200")
        db.commit()
    trabajo_id = _encolar(entorno, "muestra_contar", {"hasta": 1}, creado_por=dueno)

    actual = {
        "u": UsuarioActual(
            id=dueno,
            usuario="duena",
            nombre="Dueña",
            rol="rol_duena",
            rol_base=None,
            es_lider=False,
            permisos=frozenset(),
            sesion_id=1,
        )
    }

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(trabajos.router)
    app.dependency_overrides[usuario_actual] = lambda: actual["u"]

    def _sesion():
        with entorno() as db:
            yield db

    app.dependency_overrides[sesion_bd] = _sesion
    return TestClient(app), trabajo_id, dueno, otro, actual


def test_trabajos_del_dueno_200_y_de_otro_404(cliente):
    cli, trabajo_id, dueno, otro, actual = cliente
    r = cli.get(f"/trabajos/{trabajo_id}")
    assert r.status_code == 200
    assert set(r.json()) >= {"id", "estado", "avance", "resultado", "mensaje"}

    actual["u"] = UsuarioActual(
        id=otro,
        usuario="otro",
        nombre="Otro",
        rol="rol_otro",
        rol_base=None,
        es_lider=False,
        permisos=frozenset(),
        sesion_id=2,
    )
    r2 = cli.get(f"/trabajos/{trabajo_id}")
    assert r2.status_code == 404
    # Idéntico a un id inexistente.
    r3 = cli.get("/trabajos/999999")
    assert r3.status_code == 404 and r3.json() == r2.json()


# --- Trabajo de muestra solo en pruebas -----------------------------------------


def test_muestra_contar_se_registra_solo_en_pruebas(monkeypatch):
    monkeypatch.setattr(trabajos, "_manejadores", {})
    monkeypatch.setattr("sgda.core.config.ajustes", SimpleNamespace(entorno="produccion"))
    trabajos.registrar_muestra()
    assert "muestra_contar" not in trabajos._manejadores

    monkeypatch.setattr("sgda.core.config.ajustes", SimpleNamespace(entorno="pruebas"))
    trabajos.registrar_muestra()
    assert "muestra_contar" in trabajos._manejadores


def test_al_fallar_solo_se_invoca_al_agotar_reintentos(entorno, monkeypatch):
    monkeypatch.setattr(trabajos, "_manejadores", {})
    llamadas = []

    def _cuando_falla(db, trabajo, error):
        llamadas.append((trabajo.id, error))
        raise RuntimeError("error en callback no debe tumbar al worker")

    @trabajos.manejador("falla_con_callback", al_fallar=_cuando_falla)
    def _falla(db, trabajo, yo):
        raise RuntimeError("fallo técnico")

    ahora = ahora_utc().replace(tzinfo=None)
    with entorno() as db:
        trabajo = Trabajo(
            tipo="falla_con_callback",
            datos={},
            estado="pendiente",
            intentos=0,
            max_intentos=2,
            disponible_desde=ahora,
            creado_en=ahora,
        )
        db.add(trabajo)
        db.commit()
        trabajo_id = trabajo.id

    trabajos.procesar_uno("w", ahora=ahora_utc())
    assert llamadas == []
    assert _estado(entorno, trabajo_id).estado == "pendiente"

    trabajos.procesar_uno("w", ahora=ahora_utc() + timedelta(minutes=10))
    assert len(llamadas) == 1
    assert llamadas[0][0] == trabajo_id
    assert _estado(entorno, trabajo_id).estado == "fallido"

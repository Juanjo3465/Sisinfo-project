"""Pruebas de idempotencia de acciones POST [API 1.6], [LT 7.4 r7], [D7],
[guía B1 T10]."""

from __future__ import annotations

import hashlib
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, registrar_manejadores_error
from sgda.core.idempotencia import ENCABEZADO, con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso.modelos import Rol, Usuario

CLAVE = "11111111-2222-3333-4444-555555555555"
# Huella que calcula el decorador para un POST sin cuerpo (SHA-256 de b"").
_HUELLA_VACIA = hashlib.sha256(b"").hexdigest()


def _usuario(nombre: str, rol_id: int, documento: str) -> Usuario:
    return Usuario(
        usuario=nombre,
        nombre_completo=nombre.title(),
        documento=documento,
        correo=f"{nombre}@example.test",
        rol_id=rol_id,
        estado="activo",
        acceso_desde=date(2020, 1, 1),
        contrasena_hash="x",
        contrasena_cambiada_en=datetime(2026, 1, 1),
        debe_cambiar_contrasena=False,
        creado_en=datetime(2026, 1, 1),
        version=1,
    )


@pytest.fixture
def sembrado(fabrica_sesion_pruebas, esquema_creable):
    with fabrica_sesion_pruebas() as db:
        rol = Rol(
            codigo="nutricion",
            nombre="Nutrición",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/inicio",
        )
        db.add(rol)
        db.flush()
        a = _usuario("usuaria", rol.id, "100")
        b = _usuario("usuariob", rol.id, "200")
        db.add_all([a, b])
        db.commit()
        datos = {"a": (a.id, "usuaria"), "b": (b.id, "usuariob")}
    return datos


def _actual(par: tuple[int, str]) -> UsuarioActual:
    return UsuarioActual(
        id=par[0],
        usuario=par[1],
        nombre=par[1].title(),
        rol="nutricion",
        rol_base=None,
        es_lider=False,
        permisos=frozenset(),
        sesion_id=1,
    )


@pytest.fixture
def cliente(sembrado, fabrica_sesion_pruebas, monkeypatch):
    # El decorador reserva/guarda la clave en su propia sesión: apuntarla a la de
    # pruebas (igual que el resolutor de sesión y el logger de seguridad).
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)

    contador = {"accion": 0, "otra": 0, "falla": 0, "cuerpo": 0}
    actual: dict[str, UsuarioActual] = {"u": _actual(sembrado["a"])}

    app = FastAPI()
    registrar_manejadores_error(app)

    @app.post("/idem/accion")
    @con_idempotencia
    def accion(usuario: Annotated[UsuarioActual, Depends(usuario_actual)]) -> dict:
        contador["accion"] += 1
        return {"ejecuciones": contador["accion"], "quien": usuario.usuario}

    @app.post("/idem/otra")
    @con_idempotencia
    def otra(usuario: Annotated[UsuarioActual, Depends(usuario_actual)]) -> dict:
        contador["otra"] += 1
        return {"otra": contador["otra"]}

    @app.post("/idem/falla")
    @con_idempotencia
    def falla(usuario: Annotated[UsuarioActual, Depends(usuario_actual)]) -> dict:
        contador["falla"] += 1
        raise RuntimeError("falla a mitad")

    @app.post("/idem/concuerpo")
    @con_idempotencia
    def concuerpo(datos: dict, usuario: Annotated[UsuarioActual, Depends(usuario_actual)]) -> dict:
        contador["cuerpo"] += 1
        return {"n": contador["cuerpo"], "datos": datos}

    app.dependency_overrides[usuario_actual] = lambda: actual["u"]
    app.dependency_overrides[sesion_bd] = _sesion_noop

    cli = TestClient(app, raise_server_exceptions=False)
    return cli, contador, actual, sembrado, fabrica_sesion_pruebas


def _sesion_noop():
    # Los endpoints de prueba no tocan la base por `db`; la idempotencia usa la suya.
    yield None


# --- Casos de aceptación --------------------------------------------------------


def test_misma_clave_ejecuta_una_sola_vez_y_repite_respuesta(cliente):
    cli, contador, *_ = cliente
    h = {ENCABEZADO: CLAVE}
    r1 = cli.post("/idem/accion", headers=h)
    r2 = cli.post("/idem/accion", headers=h)
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json() == r2.json() == {"ejecuciones": 1, "quien": "usuaria"}
    assert contador["accion"] == 1  # una sola ejecución


def test_sin_encabezado_da_400_datos_invalidos(cliente):
    cli, *_ = cliente
    r = cli.post("/idem/accion")
    assert r.status_code == 400
    cuerpo = r.json()["error"]
    assert cuerpo["codigo"] == Codigos.DATOS_INVALIDOS
    assert ENCABEZADO in cuerpo["campos"]


def test_misma_clave_de_otro_usuario_no_choca(cliente):
    cli, contador, actual, sembrado, _ = cliente
    h = {ENCABEZADO: CLAVE}
    r1 = cli.post("/idem/accion", headers=h)
    actual["u"] = _actual(sembrado["b"])  # ahora es el otro usuario
    r2 = cli.post("/idem/accion", headers=h)
    assert r1.json()["quien"] == "usuaria"
    assert r2.json()["quien"] == "usuariob"
    assert contador["accion"] == 2  # ambas ejecutaron


def test_misma_clave_en_otra_ruta_da_400(cliente):
    # D7: la clave ya se usó en otra acción.
    cli, *_ = cliente
    h = {ENCABEZADO: CLAVE}
    cli.post("/idem/accion", headers=h)
    r = cli.post("/idem/otra", headers=h)
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == Codigos.DATOS_INVALIDOS


def _insertar_en_curso(fabrica, usuario_id: int, creada_en: datetime) -> None:
    with fabrica() as db:
        db.execute(
            text(
                "INSERT INTO clave_idempotencia (usuario_id, clave, ruta, huella, creada_en) "
                "VALUES (:u, :c, 'POST /idem/accion', :h, :t)"
            ),
            {"u": usuario_id, "c": CLAVE, "h": _HUELLA_VACIA, "t": creada_en},
        )
        db.commit()


def test_clave_en_curso_reciente_da_409(cliente):
    # Reserva «en curso» reciente (estado_http NULL) -> la repetición espera (409).
    cli, contador, _, sembrado, fabrica = cliente
    _insertar_en_curso(fabrica, sembrado["a"][0], ahora_utc().replace(tzinfo=None))
    r = cli.post("/idem/accion", headers={ENCABEZADO: CLAVE})
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == Codigos.TAREA_EN_CURSO
    assert contador["accion"] == 0  # no ejecutó


def test_clave_en_curso_huerfana_se_retoma(cliente):
    # Reserva «en curso» vieja (proceso caído): se retoma y se ejecuta.
    cli, contador, _, sembrado, fabrica = cliente
    vieja = (ahora_utc() - timedelta(minutes=10)).replace(tzinfo=None)
    _insertar_en_curso(fabrica, sembrado["a"][0], vieja)
    r = cli.post("/idem/accion", headers={ENCABEZADO: CLAVE})
    assert r.status_code == 200
    assert contador["accion"] == 1  # la retomó y ejecutó
    with fabrica() as db:
        estado = db.execute(
            text("SELECT estado_http FROM clave_idempotencia WHERE clave=:c"), {"c": CLAVE}
        ).scalar_one()
    assert estado == 200  # quedó terminada


def test_huella_distinto_cuerpo_misma_clave_da_400(cliente):
    # D7 por cuerpo: misma clave con otros datos -> 400, no replay del primero.
    cli, contador, *_ = cliente
    h = {ENCABEZADO: CLAVE}
    r1 = cli.post("/idem/concuerpo", json={"x": 1}, headers=h)
    r2 = cli.post("/idem/concuerpo", json={"x": 2}, headers=h)
    r3 = cli.post("/idem/concuerpo", json={"x": 1}, headers=h)  # mismo cuerpo -> replay
    assert r1.status_code == 200
    assert r2.status_code == 400
    assert r2.json()["error"]["codigo"] == Codigos.DATOS_INVALIDOS
    assert r3.status_code == 200 and r3.json() == r1.json()
    assert contador["cuerpo"] == 1  # solo ejecutó una vez


def test_encabezado_con_formato_invalido_da_400(cliente):
    cli, *_ = cliente
    r = cli.post("/idem/accion", headers={ENCABEZADO: "corta"})  # < 8 caracteres
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == Codigos.DATOS_INVALIDOS


def test_si_el_caso_de_uso_falla_libera_la_clave(cliente):
    cli, contador, _, sembrado, fabrica = cliente
    h = {ENCABEZADO: CLAVE}
    r1 = cli.post("/idem/falla", headers=h)
    assert r1.status_code == 500
    # La clave se liberó: no quedó fila que bloquee el reintento.
    with fabrica() as db:
        quedan = db.execute(
            text("SELECT COUNT(*) FROM clave_idempotencia WHERE clave=:c"), {"c": CLAVE}
        ).scalar_one()
    assert quedan == 0
    # Un reintento vuelve a ejecutar (no se quedó bloqueado).
    r2 = cli.post("/idem/falla", headers=h)
    assert r2.status_code == 500
    assert contador["falla"] == 2


def test_concurrencia_dos_simultaneos_una_sola_ejecucion(cliente):
    cli, contador, *_ = cliente
    h = {ENCABEZADO: CLAVE}
    barrera = threading.Barrier(2)

    def llamar():
        barrera.wait()
        return cli.post("/idem/accion", headers=h)

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1, r2 = (f.result() for f in [pool.submit(llamar), pool.submit(llamar)])

    codigos = sorted([r1.status_code, r2.status_code])
    # Nunca dos ejecuciones: una respuesta exitosa y la otra la misma o 409.
    assert contador["accion"] == 1
    assert 200 in codigos
    otra = codigos[1] if codigos[0] == 200 else codigos[0]
    assert otra in (200, 409)

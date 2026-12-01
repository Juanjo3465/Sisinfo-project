"""Pruebas de concurrencia contra MySQL real [guía B1 T22].

Reglas aplicadas:
- Cada hilo/proceso abre su propia sesión o ``TestClient``.
- La barrera sincroniza justo antes de la operación crítica.
- Se repite N veces o se fuerza el entrelazado para evitar falsos positivos.
- Se verifica el estado final en la base de datos (filas, versiones, bitácora).
"""

from __future__ import annotations

import multiprocessing
import os
import threading
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from pruebas.concurrencia.ayudas import TIMEOUT_CONCURRENCIA_S, ejecutar_en_paralelo
from sgda.core import configuracion, tareas, trabajos
from sgda.core.db import CODIGO_DEADLOCK, caso_de_uso, sesion_bd
from sgda.core.errores import Codigos, registrar_manejadores_error
from sgda.core.idempotencia import ENCABEZADO, con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.acceso.modelos import Rol, Usuario

pytestmark = pytest.mark.concurrencia

REPETICIONES = 20


def _sembrar_usuario(db: Any, nombre: str = "conc_user", rol: str = "admin_ti") -> UsuarioActual:
    r = Rol(
        codigo=rol,
        nombre=rol,
        es_lider=False,
        descripcion="-",
        alcance="-",
        pantalla_inicio="/",
    )
    db.add(r)
    db.flush()
    u = Usuario(
        usuario=nombre,
        nombre_completo=nombre.title(),
        documento="9001",
        correo=f"{nombre}@example.test",
        rol_id=r.id,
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
    return UsuarioActual(
        id=u.id,
        usuario=nombre,
        nombre=nombre.title(),
        rol=rol,
        rol_base=None,
        es_lider=False,
        permisos=frozenset({"configuracion.editar_sesion"}),
        sesion_id=1,
    )


def _sembrar_parametros(db: Any) -> None:
    db.execute(
        text(
            "INSERT INTO parametro_sistema (clave, valor, tipo, permiso_edicion, version) VALUES "
            "('sesion_inactividad_min','10','entero','configuracion.editar_sesion',1), "
            "('peticiones_antelacion_min','30','entero','configuracion.editar_nutricion',1)"
        )
    )


# --- 1. Idempotencia concurrente -------------------------------------------------


def test_idempotencia_concurrente_misma_clave_ejecuta_una_sola_vez(
    fabrica_sesion_pruebas, esquema_creable, monkeypatch
):
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    with fabrica_sesion_pruebas() as db:
        actual = _sembrar_usuario(db)
        db.commit()

    ejecuciones = {"n": 0}
    lock = threading.Lock()

    def _crear_app() -> FastAPI:
        app = FastAPI()
        registrar_manejadores_error(app)

        @app.post("/accion")
        @con_idempotencia
        def accion(usuario: Annotated[UsuarioActual, Depends(usuario_actual)]) -> dict:
            with lock:
                ejecuciones["n"] += 1
                n = ejecuciones["n"]
            return {"ok": True, "n": n, "uid": usuario.id}

        app.dependency_overrides[usuario_actual] = lambda: actual
        app.dependency_overrides[sesion_bd] = lambda: iter([None])
        return app

    app = _crear_app()

    for ronda in range(REPETICIONES):
        clave = f"clave-conc-{ronda:04d}-12345678"
        antes_ej = ejecuciones["n"]

        def _peticion(barrera: threading.Barrier, key: str = clave) -> tuple[int, dict]:
            with TestClient(app) as cli:
                barrera.wait()
                resp = cli.post("/accion", headers={ENCABEZADO: key})
                return resp.status_code, resp.json()

        resultados = ejecutar_en_paralelo([_peticion, _peticion])
        codigos = sorted(r[0] for r in resultados)
        assert codigos in ([200, 200], [200, 409])
        assert ejecuciones["n"] - antes_ej == 1

    with fabrica_sesion_pruebas() as db:
        filas = db.execute(text("SELECT COUNT(*) FROM clave_idempotencia")).scalar_one()
        assert filas == REPETICIONES


def test_idempotencia_claves_distintas_mismo_usuario_no_se_bloquean(
    fabrica_sesion_pruebas, esquema_creable, monkeypatch
):
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    with fabrica_sesion_pruebas() as db:
        actual = _sembrar_usuario(db)
        db.commit()

    cruce = threading.Barrier(2, timeout=TIMEOUT_CONCURRENCIA_S)
    ejecuciones = {"n": 0}
    lock = threading.Lock()

    app = FastAPI()
    registrar_manejadores_error(app)

    @app.post("/accion-paralela")
    @con_idempotencia
    def accion_paralela(usuario: Annotated[UsuarioActual, Depends(usuario_actual)]) -> dict:
        # Si una clave bloqueara a la otra del mismo usuario, esta barrera haría timeout.
        cruce.wait()
        with lock:
            ejecuciones["n"] += 1
        return {"ok": True, "uid": usuario.id}

    app.dependency_overrides[usuario_actual] = lambda: actual
    app.dependency_overrides[sesion_bd] = lambda: iter([None])

    def _hacer(clave: str):
        def _paso(barrera: threading.Barrier) -> int:
            with TestClient(app) as cli:
                barrera.wait()
                return cli.post("/accion-paralela", headers={ENCABEZADO: clave}).status_code

        return _paso

    codigos = ejecutar_en_paralelo([_hacer("clave-a-12345678"), _hacer("clave-b-12345678")])
    assert codigos == [200, 200]
    assert ejecuciones["n"] == 2
    with fabrica_sesion_pruebas() as db:
        filas = db.execute(text("SELECT COUNT(*) FROM clave_idempotencia")).scalar_one()
        assert filas == 2


# --- 2. PATCH /configuracion/{clave} con misma version --------------------------


def test_patch_configuracion_concurrente_misma_version(fabrica_sesion_pruebas, esquema_creable):
    import sgda.modulos.auditoria.manejadores  # noqa: F401 - registra gancho de bitácora

    with fabrica_sesion_pruebas() as db:
        actual = _sembrar_usuario(db)
        _sembrar_parametros(db)
        db.commit()

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(configuracion.router)
    app.dependency_overrides[usuario_actual] = lambda: actual

    def _sesion():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = _sesion

    for ronda in range(REPETICIONES):
        version_actual = ronda + 1
        nuevo_valor = 15 + ronda

        def _patch(barrera: threading.Barrier, ver: int = version_actual, val: int = nuevo_valor):
            with TestClient(app) as cli:
                barrera.wait()
                resp = cli.patch(
                    "/configuracion/sesion_inactividad_min",
                    json={"valor": val, "motivo": "prueba concurrencia", "version": ver},
                )
                return resp.status_code, resp.json()

        resultados = ejecutar_en_paralelo([_patch, _patch])
        por_codigo = dict(resultados)
        assert sorted(status for status, _ in resultados) == [200, 409]
        assert por_codigo[409]["error"]["codigo"] == Codigos.CAMBIO_CONCURRENTE

        with fabrica_sesion_pruebas() as db:
            ver_bd = db.execute(
                text("SELECT version FROM parametro_sistema WHERE clave = 'sesion_inactividad_min'")
            ).scalar_one()
            bitacora_total = db.execute(text("SELECT COUNT(*) FROM bitacora")).scalar_one()
            assert ver_bd == version_actual + 1
            assert bitacora_total == ronda + 1


# --- 3. Tareas programadas en el mismo minuto -----------------------------------


def test_tareas_programadas_mismo_minuto_una_sola_ejecucion(
    fabrica_sesion_pruebas, esquema_creable, monkeypatch
):
    monkeypatch.setattr(tareas, "_tareas", {})
    monkeypatch.setattr("sgda.core.tareas.FabricaSesion", fabrica_sesion_pruebas)

    llamadas = {"n": 0}
    lock = threading.Lock()

    @tareas.programada("tarea_conc")
    def _tarea(_ahora: datetime) -> None:
        with lock:
            llamadas["n"] += 1

    base = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
    for ronda in range(REPETICIONES):
        ahora = base + timedelta(minutes=ronda * 2)
        proxima_ini = ahora.replace(tzinfo=None)
        with fabrica_sesion_pruebas() as db:
            db.execute(text("DELETE FROM tarea_programada"))
            db.execute(
                text(
                    "INSERT INTO tarea_programada (nombre, cada, hora, proxima_en) "
                    "VALUES ('tarea_conc', 'minuto', NULL, :p)"
                ),
                {"p": proxima_ini},
            )
            db.commit()

        antes = llamadas["n"]

        def _worker(yo: str, momento: datetime = ahora):
            def _paso(barrera: threading.Barrier) -> int:
                barrera.wait()
                return tareas.procesar_tareas(yo, ahora=momento)

            return _paso

        corridas = ejecutar_en_paralelo([_worker("w1"), _worker("w2")])
        assert sum(corridas) == 1
        assert llamadas["n"] - antes == 1

        with fabrica_sesion_pruebas() as db:
            proxima_bd = db.execute(
                text("SELECT proxima_en FROM tarea_programada WHERE nombre = 'tarea_conc'")
            ).scalar_one()
            assert proxima_bd == proxima_ini + timedelta(minutes=1)


# --- 4. Deadlock real (1213) con y sin reintento --------------------------------


def test_deadlock_real_reintenta_y_sin_reintento_falla(fabrica_sesion_pruebas, esquema_creable):
    with fabrica_sesion_pruebas() as db:
        _sembrar_parametros(db)
        db.commit()

    def _bloquear_en_orden(
        db: Any, primera: str, segunda: str, valor_nuevo: str, barrera: threading.Barrier
    ) -> None:
        db.execute(
            text("SELECT valor FROM parametro_sistema WHERE clave = :c FOR UPDATE"),
            {"c": primera},
        )
        barrera.wait()
        db.execute(
            text("SELECT valor FROM parametro_sistema WHERE clave = :c FOR UPDATE"),
            {"c": segunda},
        )
        db.execute(
            text("UPDATE parametro_sistema SET valor = :v WHERE clave = :c"),
            {"c": segunda, "v": valor_nuevo},
        )

    # 4a) Sin @caso_de_uso (sin reintento): el deadlock 1213 debe manifestarse.
    barrera_cruda = threading.Barrier(2, timeout=TIMEOUT_CONCURRENCIA_S)

    def _sin_reintento(primera: str, segunda: str):
        def _paso(barrera_ini: threading.Barrier) -> int | None:
            with fabrica_sesion_pruebas() as db:
                barrera_ini.wait()
                try:
                    with db.begin():
                        _bloquear_en_orden(db, primera, segunda, "99", barrera_cruda)
                    return None
                except OperationalError as exc:
                    orig = getattr(exc, "orig", None)
                    return orig.args[0] if orig and orig.args else None

        return _paso

    codigos_error = ejecutar_en_paralelo(
        [
            _sin_reintento("sesion_inactividad_min", "peticiones_antelacion_min"),
            _sin_reintento("peticiones_antelacion_min", "sesion_inactividad_min"),
        ]
    )
    assert CODIGO_DEADLOCK in codigos_error

    # 4b) Con @caso_de_uso: el perdedor reintenta y ambos completan sin error.
    barrera_reintento = threading.Barrier(2, timeout=TIMEOUT_CONCURRENCIA_S)

    def _con_reintento(primera: str, segunda: str, valor_nuevo: str):
        intentos = {"n": 0}

        @caso_de_uso
        def _op(db: Any) -> str:
            intentos["n"] += 1
            db.execute(
                text("SELECT valor FROM parametro_sistema WHERE clave = :c FOR UPDATE"),
                {"c": primera},
            )
            if intentos["n"] == 1:
                barrera_reintento.wait()
            db.execute(
                text("SELECT valor FROM parametro_sistema WHERE clave = :c FOR UPDATE"),
                {"c": segunda},
            )
            db.execute(
                text("UPDATE parametro_sistema SET valor = :v WHERE clave = :c"),
                {"c": segunda, "v": valor_nuevo},
            )
            return valor_nuevo

        def _paso(barrera_ini: threading.Barrier) -> tuple[str, int]:
            with fabrica_sesion_pruebas() as db:
                barrera_ini.wait()
                res = _op(db)
                return res, intentos["n"]

        return _paso

    resultados = ejecutar_en_paralelo(
        [
            _con_reintento("sesion_inactividad_min", "peticiones_antelacion_min", "45"),
            _con_reintento("peticiones_antelacion_min", "sesion_inactividad_min", "25"),
        ]
    )
    assert sorted(r[0] for r in resultados) == ["25", "45"]
    assert any(r[1] == 2 for r in resultados)  # al menos uno sufrió deadlock y reintentó

    with fabrica_sesion_pruebas() as db:
        vals = dict(
            db.execute(
                text(
                    "SELECT clave, valor FROM parametro_sistema "
                    "WHERE clave IN ('sesion_inactividad_min', 'peticiones_antelacion_min')"
                )
            ).all()
        )
        assert vals["sesion_inactividad_min"] == "25"
        assert vals["peticiones_antelacion_min"] == "45"


# --- 5. Toma de trabajos con procesos reales (SKIP LOCKED) ---------------------


def _trabajador_proceso(url_bd: str, yo: str, barrera: Any, cola: Any) -> None:
    motor = create_engine(url_bd, pool_pre_ping=True, future=True)
    fabrica = sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)
    trabajos.FabricaSesion = fabrica
    try:
        barrera.wait(timeout=TIMEOUT_CONCURRENCIA_S)
        tomado = trabajos.tomar(yo)
        cola.put((yo, tomado.id if tomado else None))
    finally:
        motor.dispose()


def test_trabajos_dos_procesos_reales_skip_locked(fabrica_sesion_pruebas, esquema_creable):
    url_bd = os.environ["SGDA_TEST_BD_URL"]
    with fabrica_sesion_pruebas() as db:
        caso_de_uso(lambda s: trabajos.encolar(s, "prueba_proc", {"n": 1}))(db)
        caso_de_uso(lambda s: trabajos.encolar(s, "prueba_proc", {"n": 2}))(db)

    ctx = multiprocessing.get_context("spawn")
    barrera = ctx.Barrier(2)
    cola = ctx.Queue()
    p1 = ctx.Process(target=_trabajador_proceso, args=(url_bd, "proc-A", barrera, cola))
    p2 = ctx.Process(target=_trabajador_proceso, args=(url_bd, "proc-B", barrera, cola))
    p1.start()
    p2.start()
    try:
        p1.join(timeout=TIMEOUT_CONCURRENCIA_S)
        p2.join(timeout=TIMEOUT_CONCURRENCIA_S)
        assert p1.exitcode == 0
        assert p2.exitcode == 0
    finally:
        for p in (p1, p2):
            if p.is_alive():
                p.terminate()
                p.join(timeout=2)

    tomados = [cola.get(timeout=2), cola.get(timeout=2)]
    ids = [tid for _, tid in tomados]
    assert all(tid is not None for tid in ids)
    assert len(set(ids)) == 2

    with fabrica_sesion_pruebas() as db:
        filas = db.execute(text("SELECT id, estado, tomado_por FROM trabajo ORDER BY id")).all()
        assert len(filas) == 2
        assert all(estado == "en_proceso" for _, estado, _ in filas)
        assert {quien for _, _, quien in filas} == {"proc-A", "proc-B"}

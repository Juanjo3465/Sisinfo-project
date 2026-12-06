"""Pruebas de tareas programadas [LT 7.5], [MD 14], [guía B1 T14]."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy import text

from sgda.core import tareas
from sgda.core.tareas import _decidir, _proxima, depurar_tecnicas
from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso.modelos import Rol, Usuario


@pytest.fixture
def entorno(monkeypatch, fabrica_sesion_pruebas, esquema_creable):
    monkeypatch.setattr(tareas, "_tareas", {})
    monkeypatch.setattr("sgda.core.tareas.FabricaSesion", fabrica_sesion_pruebas)
    # El gancho de exportaciones (archivos) abre su propia sesión: apuntarla a la base de pruebas.
    monkeypatch.setattr("sgda.modulos.archivos.depuracion.FabricaSesion", fabrica_sesion_pruebas)
    return fabrica_sesion_pruebas


def _insertar_tarea(fabrica, nombre, cada="minuto", hora=None, proxima=None):
    proxima = proxima or (ahora_utc().replace(tzinfo=None) - timedelta(minutes=1))
    with fabrica() as db:
        db.execute(
            text(
                "INSERT INTO tarea_programada (nombre, cada, hora, proxima_en) "
                "VALUES (:n, :c, :h, :p)"
            ),
            {"n": nombre, "c": cada, "h": hora, "p": proxima},
        )
        db.commit()


def _tarea_row(fabrica, nombre):
    with fabrica() as db:
        return db.execute(
            text("SELECT proxima_en, ultima_en FROM tarea_programada WHERE nombre=:n"),
            {"n": nombre},
        ).one()


# --- Despachador [LT 7.5] -------------------------------------------------------


def test_despacha_y_avanza_proxima_antes_de_ejecutar(entorno):
    corridas = []
    tareas.programada("t")(lambda ahora: corridas.append(ahora))
    _insertar_tarea(entorno, "t")

    ahora = ahora_utc()
    assert tareas.procesar_tareas("w", ahora=ahora) == 1
    assert len(corridas) == 1
    fila = _tarea_row(entorno, "t")
    assert fila.ultima_en is not None
    assert fila.proxima_en > ahora.replace(tzinfo=None)  # avanzó


def test_dos_trabajadores_en_el_mismo_minuto_una_sola_ejecucion(entorno):
    corridas = {"n": 0}
    lock = threading.Lock()

    def contar(ahora):
        with lock:
            corridas["n"] += 1

    tareas.programada("t")(contar)
    _insertar_tarea(entorno, "t")
    barrera = threading.Barrier(2)
    ahora = ahora_utc()

    def correr():
        barrera.wait()
        return tareas.procesar_tareas("w", ahora=ahora)

    with ThreadPoolExecutor(max_workers=2) as pool:
        [f.result() for f in [pool.submit(correr), pool.submit(correr)]]

    assert corridas["n"] == 1  # SKIP LOCKED + avance: una sola corrida


def test_tarea_sin_funcion_se_salta_y_no_impide_las_demas(entorno):
    corridas = []
    tareas.programada("con_funcion")(lambda ahora: corridas.append("ok"))
    _insertar_tarea(entorno, "sin_funcion")  # no registrada
    _insertar_tarea(entorno, "con_funcion")

    assert tareas.procesar_tareas("w", ahora=ahora_utc()) == 2  # reclamó las dos
    assert corridas == ["ok"]  # la registrada corrió; la otra se saltó sin romper
    # La que no tiene función igual avanzó su proxima_en (no se queda girando).
    assert _tarea_row(entorno, "sin_funcion").proxima_en > ahora_utc().replace(tzinfo=None)


def test_una_tarea_que_falla_no_impide_las_demas(entorno):
    corridas = []

    def rompe(ahora):
        raise RuntimeError("falla")

    tareas.programada("a_rompe")(rompe)
    tareas.programada("b_ok")(lambda ahora: corridas.append("ok"))
    _insertar_tarea(entorno, "a_rompe")
    _insertar_tarea(entorno, "b_ok")

    tareas.procesar_tareas("w", ahora=ahora_utc())
    assert corridas == ["ok"]  # la segunda corrió pese al fallo de la primera


def test_recuperacion_no_ejecuta_en_rafaga(entorno):
    corridas = []
    tareas.programada("t")(lambda ahora: corridas.append(1))
    # proxima_en muy atrasada (el trabajador estuvo apagado días).
    vieja = ahora_utc().replace(tzinfo=None) - timedelta(days=3)
    _insertar_tarea(entorno, "t", proxima=vieja)

    ahora = ahora_utc()
    assert tareas.procesar_tareas("w", ahora=ahora) == 1  # una sola, no una ráfaga
    assert corridas == [1]
    # proxima_en se recalcula DESDE ahora (próximo minuto), no encadena las perdidas.
    fila = _tarea_row(entorno, "t")
    assert fila.proxima_en <= ahora.replace(tzinfo=None) + timedelta(minutes=2)


# --- Cálculo de la próxima (hora local de Bogotá) -------------------------------


def test_proxima_diaria_en_hora_de_bogota():
    ahora = datetime(2026, 11, 8, 12, 0, tzinfo=UTC)  # mediodía UTC
    # Bogotá es UTC-5 (sin horario de verano): 00:05 local = 05:05 UTC del día sgte.
    p0005 = _proxima("diario", time(0, 5), ahora)
    assert p0005 == datetime(2026, 11, 9, 5, 5)
    # 03:00 local = 08:00 UTC; como ahora (12:00 UTC = 07:00 local) ya pasó, es mañana.
    p0300 = _proxima("diario", time(3, 0), ahora)
    assert p0300 == datetime(2026, 11, 9, 8, 0)


def test_proxima_por_minuto():
    ahora = datetime(2026, 11, 8, 12, 0, 30, tzinfo=UTC)
    assert _proxima("minuto", None, ahora) == datetime(2026, 11, 8, 12, 1)


# --- depurar_tecnicas [LT 9.1], [MD 14] -----------------------------------------


def _seembrar_para_depurar(fabrica, momento):
    with fabrica() as db:
        rol = Rol(
            codigo="r",
            nombre="R",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/",
        )
        db.add(rol)
        db.flush()
        u = Usuario(
            usuario="u",
            nombre_completo="U",
            documento="1",
            correo="u@e.test",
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
        uid = u.id
        viejo = momento - timedelta(days=31)
        reciente = momento - timedelta(days=1)
        params = {
            "u": uid,
            "viejo": viejo,
            "reciente": reciente,
            "venc": momento - timedelta(hours=1),
            "vig": momento + timedelta(hours=1),
            "vieja24": momento - timedelta(hours=25),
        }
        db.execute(
            text(
                "INSERT INTO sesion (token_hash, csrf_hash, usuario_id, creada_en, "
                "ultima_actividad_en, vence_en, ip) "
                "VALUES (:a, :b, :u, :venc, :venc, :venc, '1'), (:c, :d, :u, :vig, :vig, :vig, '1')"
            ),
            {"a": b"\x01" * 32, "b": b"\x02" * 32, "c": b"\x03" * 32, "d": b"\x04" * 32, **params},
        )
        db.execute(
            text(
                "INSERT INTO clave_idempotencia (usuario_id, clave, ruta, creada_en) "
                "VALUES (:u, 'vieja', 'POST /x', :vieja24), (:u, 'nueva', 'POST /x', :venc)"
            ),
            params,
        )
        db.execute(
            text(
                "INSERT INTO trabajo (tipo, estado, intentos, max_intentos, "
                "disponible_desde, creado_en, terminado_en) VALUES "
                "('t','terminado',1,5,:viejo,:viejo,:viejo), "
                "('t','terminado',1,5,:reciente,:reciente,:reciente), "
                "('t','fallido',5,5,:viejo,:viejo,:viejo), "
                "('t','pendiente',0,5,:venc,:venc,NULL)"
            ),
            params,
        )
        db.execute(
            text(
                "INSERT INTO evento_pendiente (nombre, estado, intentos, "
                "disponible_desde, creado_en, procesado_en) VALUES "
                "('ajuste_registrado','terminado',1,:viejo,:viejo,:viejo), "
                "('ajuste_registrado','fallido',5,:viejo,:viejo,NULL)"
            ),
            params,
        )
        db.execute(
            text(
                "INSERT INTO bitacora (en, usuario_id, rol, accion, id_peticion) "
                "VALUES (:venc, :u, 'r', 'crear', 'x')"
            ),
            params,
        )
        db.commit()


def _contar(fabrica, tabla, cond=""):
    with fabrica() as db:
        return db.execute(text(f"SELECT COUNT(*) FROM {tabla} {cond}")).scalar_one()


def test_depurar_borra_solo_lo_vencido_y_no_toca_la_bitacora(entorno):
    momento = ahora_utc().replace(tzinfo=None)
    _seembrar_para_depurar(entorno, momento)
    depurar_tecnicas(ahora_utc())

    assert _contar(entorno, "sesion") == 1  # la vencida se borró, la vigente quedó
    assert _contar(entorno, "clave_idempotencia") == 1  # la vieja se borró
    # terminado viejo borrado; quedan terminado reciente, fallido y pendiente.
    assert _contar(entorno, "trabajo") == 3
    assert _contar(entorno, "trabajo", "WHERE estado='fallido'") == 1
    assert _contar(entorno, "evento_pendiente") == 1  # terminado viejo borrado; fallido queda
    assert _contar(entorno, "bitacora") == 1  # NUNCA se toca la bitácora


def test_depurar_es_idempotente(entorno):
    momento = ahora_utc().replace(tzinfo=None)
    _seembrar_para_depurar(entorno, momento)
    depurar_tecnicas(ahora_utc())
    depurar_tecnicas(ahora_utc())  # no rompe ni borra de más
    assert _contar(entorno, "bitacora") == 1


# --- vigilar_transacciones: decisión pura [LT 7.5] ------------------------------


def test_decidir_avisa_a_los_10s_y_mata_a_los_60s():
    filas = [
        {
            "hilo": 10,
            "segundos": 15,
            "bloqueos": 0,
            "consulta": "SELECT 1",
        },  # aviso, no mata (activa, sin locks)
        {"hilo": 11, "segundos": 70, "bloqueos": 0, "consulta": None},  # inactiva >60 -> mata
        {
            "hilo": 12,
            "segundos": 70,
            "bloqueos": 3,
            "consulta": "UPDATE x",
        },  # bloqueando >60 -> mata
        {"hilo": 99, "segundos": 999, "bloqueos": 9, "consulta": None},  # propia: excluida
        {"hilo": 50, "segundos": 999, "bloqueos": 9, "consulta": None},  # excluida autorizada
    ]
    avisos, matar = _decidir(filas, propia=99, excluidos=frozenset({50}))
    assert {h for h, _, _ in avisos} == {10, 11, 12}
    assert set(matar) == {11, 12}
    # El hash de la consulta, nunca el texto SQL.
    assert all(len(d) == 16 for _, _, d in avisos)

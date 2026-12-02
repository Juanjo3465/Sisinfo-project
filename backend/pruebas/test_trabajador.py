"""Pruebas del proceso trabajador [LT 8.1], [LT 8.4], [guía B1 T13]."""

from __future__ import annotations

import threading

from sqlalchemy import text

from sgda import trabajador
from sgda.core import eventos, tareas, trabajos


def test_importar_no_arranca_el_ciclo():
    # Importar el módulo no debe correr main() ni arrancar hilos/bucles: el ciclo
    # solo corre desde main() bajo __main__ (regla 3 de la sección 2).
    import importlib

    modulo = importlib.import_module("sgda.trabajador")
    assert hasattr(modulo, "main") and hasattr(modulo, "ciclo")
    # No quedó un hilo de latido del simple import.
    assert not any(h.name.startswith("latido") for h in threading.enumerate())


def test_un_fallo_en_un_paso_no_detiene_el_ciclo(monkeypatch):
    llamados = {"tareas": 0, "eventos": 0, "trabajos": 0}

    def tareas_rompe(yo, limite):
        llamados["tareas"] += 1
        raise RuntimeError("falla el paso de tareas")

    monkeypatch.setattr(tareas, "procesar_tareas", tareas_rompe)
    monkeypatch.setattr(
        eventos,
        "procesar_pendientes",
        lambda yo, limite: llamados.__setitem__("eventos", llamados["eventos"] + 1) or 0,
    )
    monkeypatch.setattr(
        trabajos,
        "procesar_uno",
        lambda yo: bool(llamados.__setitem__("trabajos", llamados["trabajos"] + 1)),
    )

    # Dos vueltas completas pese a que el paso de tareas revienta en cada una.
    trabajador.ciclo("w", lambda: False, max_vueltas=2)
    assert llamados["tareas"] == 2
    assert llamados["eventos"] == 2  # el fallo de tareas no impidió los demás pasos
    assert llamados["trabajos"] == 2


def test_sigterm_detiene_tras_el_paso_en_curso(monkeypatch):
    parar = threading.Event()
    llamados = {"eventos": 0, "trabajos": 0}

    # El paso de tareas levanta la bandera (como el manejador de SIGTERM).
    monkeypatch.setattr(tareas, "procesar_tareas", lambda yo, limite: parar.set() or 0)
    monkeypatch.setattr(
        eventos, "procesar_pendientes", lambda yo, limite: llamados.__setitem__("eventos", 1) or 0
    )
    monkeypatch.setattr(
        trabajos, "procesar_uno", lambda yo: llamados.__setitem__("trabajos", 1) or False
    )

    trabajador.ciclo("w", parar.is_set)
    # Tras tareas se revisa la bandera y se corta: eventos/trabajos no corren.
    assert llamados == {"eventos": 0, "trabajos": 0}


def test_escribir_latido_crea_y_actualiza_una_sola_fila(
    monkeypatch, fabrica_sesion_pruebas, esquema_creable
):
    monkeypatch.setattr("sgda.trabajador.FabricaSesion", fabrica_sesion_pruebas)
    trabajador.escribir_latido("trabajador-1")
    trabajador.escribir_latido("trabajador-1")  # upsert: no duplica
    with fabrica_sesion_pruebas() as db:
        total = db.execute(text("SELECT COUNT(*) FROM latido_trabajador")).scalar_one()
        version = db.execute(
            text("SELECT version_codigo FROM latido_trabajador WHERE trabajador='trabajador-1'")
        ).scalar_one()
    assert total == 1
    assert version == trabajador.version_codigo()


def test_registrar_manejadores_tolera_submodulos_ausentes_y_registra_core(monkeypatch):
    # No debe fallar porque la mayoría de módulos aún no tienen manejadores/tareas.
    trabajador.registrar_manejadores()
    assert tareas.registrada("depurar_tecnicas") is not None
    assert tareas.registrada("vigilar_transacciones") is not None


def test_identidad_incluye_pid():
    import os

    assert str(os.getpid()) in trabajador.yo()

from __future__ import annotations

from datetime import date

from sqlalchemy import text

from sgda.modulos.programacion import repositorio

from .test_consultas_t5 import CONTRATISTA, _programacion, publicada
from .test_versiones_t4 import base

assert base
assert publicada

FILTROS_VACIOS = {
    "desde": None,
    "hasta": None,
    "franja_id": None,
    "servicio_id": None,
    "seccion_id": None,
    "estado": None,
    "prioritaria": None,
    "criterio_prioridad_id": None,
    "q": None,
}


def _indices_posibles(db, **filtros) -> set[str]:
    consulta = repositorio.consulta_dietas(**{**FILTROS_VACIOS, **filtros})
    sql = str(consulta.compile(db.bind, compile_kwargs={"literal_binds": True}))
    plan = db.execute(text(f"EXPLAIN {sql}")).mappings().all()
    posibles = set()
    for fila in plan:
        if fila["table"] == "dieta_programada":
            posibles |= set((fila.get("possible_keys") or "").split(","))
    return posibles


def test_la_tabla_de_dietas_tiene_sus_indices(fabrica_sesion_pruebas, publicada):
    with fabrica_sesion_pruebas() as db:
        nombres = {
            fila["Key_name"]
            for fila in db.execute(text("SHOW INDEX FROM dieta_programada")).mappings()
        }
    assert {
        "servicio_fecha",
        "seccion_fecha_franja",
        "fecha_franja_estado",
        "paciente_fecha",
        "envio",
    } <= nombres


def test_explain_historial_por_fecha_franja_y_estado(fabrica_sesion_pruebas, publicada):
    with fabrica_sesion_pruebas() as db:
        posibles = _indices_posibles(
            db,
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
            franja_id=publicada["almuerzo"],
            estado="programada",
        )
    assert "fecha_franja_estado" in posibles


def test_explain_historial_por_seccion(fabrica_sesion_pruebas, publicada):
    with fabrica_sesion_pruebas() as db:
        posibles = _indices_posibles(
            db, seccion_id=1, desde=date(2026, 12, 1), franja_id=publicada["almuerzo"]
        )
    assert "seccion_fecha_franja" in posibles


def test_explain_historial_por_servicio(fabrica_sesion_pruebas, publicada):
    with fabrica_sesion_pruebas() as db:
        posibles = _indices_posibles(db, servicio_id=1, desde=date(2026, 12, 1))
    assert "servicio_fecha" in posibles


def test_explain_consumos_del_paciente(fabrica_sesion_pruebas, publicada):
    with fabrica_sesion_pruebas() as db:
        posibles = _indices_posibles(
            db, paciente_id=publicada["ana"], desde=date(2026, 12, 1), hasta=date(2026, 12, 31)
        )
    assert "paciente_fecha" in posibles


def test_programacion_dice_desde_cuando_puede_enviar_la_cocina(fabrica_sesion_pruebas, publicada):
    lista = _programacion(fabrica_sesion_pruebas, publicada, CONTRATISTA)
    assert lista["corte"] == "2026-12-20T14:00:00Z"
    assert lista["definitiva"] is False

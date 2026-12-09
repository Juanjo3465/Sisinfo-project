"""EXPLAIN de la lista de envíos con volumen (H-P5-2, LT 9.4), como en P4.

Con pocas filas el optimizador no usa estadísticas, así que se inserta un volumen real y se
fuerza el índice con `FORCE INDEX`: el plan debe usar ese índice y no hacer table scan."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import text

from sgda.modulos.envios import repositorio
from sgda.modulos.envios.esquemas import FiltrosEnvios
from sgda.modulos.envios.modelos import Envio

from .conftest import DIA, bog


def _insertar_volumen(e, filas: int = 3000) -> None:
    franja_id = e.franjas["Almuerzo"]
    with e.fabrica() as db:
        usuario_id = db.execute(text("SELECT id FROM usuario ORDER BY id LIMIT 1")).scalar()
        db.add_all(
            Envio(
                fecha=DIA - timedelta(days=n % 180),
                franja_id=franja_id,
                servicio_id=e.servicio_id,
                seccion_id=e.seccion_id,
                modo="seccion",
                version_id=None,
                origen="sistema",
                fila_carga_id=None,
                elementos=1,
                tardio=bool(n % 7 == 0),
                confirmado_por=usuario_id,
                confirmado_en=bog(12).replace(tzinfo=None),
            )
            for n in range(filas)
        )
        db.commit()


@pytest.mark.parametrize(
    ("filtros", "indice"),
    [
        ({"desde": DIA - timedelta(days=30), "hasta": DIA}, "fecha_servicio"),
        ({"desde": DIA - timedelta(days=30), "hasta": DIA, "seccion_id": 1}, "seccion_fecha"),
    ],
)
def test_explain_lista_de_envios_usa_el_indice_con_volumen(entorno, filtros, indice):
    _insertar_volumen(entorno)
    if "seccion_id" in filtros:
        filtros["seccion_id"] = entorno.seccion_id
    consulta = repositorio.consulta_listado(FiltrosEnvios(**filtros), None)
    with entorno.fabrica() as db:
        sql = str(consulta.compile(db.get_bind(), compile_kwargs={"literal_binds": True}))
        sql = sql.replace("FROM envio", f"FROM envio FORCE INDEX ({indice})", 1)
        plan = db.execute(text(f"EXPLAIN {sql}")).mappings().all()
    print(f"\nEXPLAIN {filtros}:", [dict(f) for f in plan])
    assert plan[0]["key"] == indice
    assert plan[0]["type"] != "ALL"

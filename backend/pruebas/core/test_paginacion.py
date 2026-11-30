from datetime import date, timedelta
from typing import Annotated

import pytest
from fastapi import FastAPI, Query
from fastapi.testclient import TestClient
from sqlalchemy import Integer, String, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sgda.core.errores import Codigos, RangoInvalido, registrar_manejadores_error
from sgda.core.paginacion import (
    FiltrosBase,
    Pagina,
    RangoFechas,
    RangoFechasAgrupado,
    paginar,
)
from sgda.core.tiempo import ahora_utc, fecha_local

# --- Unitarias (sin servidor ni BD) ---------------------------------------------


def test_filtros_valores_por_defecto():
    filtros = FiltrosBase()
    assert filtros.pagina == 1
    assert filtros.tamano == 50
    assert filtros.q is None
    assert filtros.desplazamiento == 0


def test_rango_por_defecto_son_los_ultimos_15_dias():
    rango = RangoFechas()
    hoy = fecha_local(ahora_utc())
    assert rango.hasta == hoy
    assert rango.desde == hoy - timedelta(days=14)


def test_rango_de_94_dias_es_invalido():
    with pytest.raises(RangoInvalido):
        RangoFechas(desde=date(2026, 1, 1), hasta=date(2026, 4, 4))  # 94 días


def test_rango_agrupado_admite_366_dias():
    rango = RangoFechasAgrupado(desde=date(2026, 1, 1), hasta=date(2026, 12, 31))
    assert (rango.hasta - rango.desde).days + 1 == 365


def test_desde_posterior_a_hasta_es_invalido():
    with pytest.raises(RangoInvalido):
        RangoFechas(desde=date(2026, 5, 1), hasta=date(2026, 1, 1))


# --- Vía API (validación traducida al formato de error) -------------------------


def _app() -> FastAPI:
    app = FastAPI()
    registrar_manejadores_error(app)

    @app.get("/lista")
    def _lista(filtros: Annotated[FiltrosBase, Query()]):
        return {"pagina": filtros.pagina, "tamano": filtros.tamano}

    @app.get("/con-rango")
    def _con_rango(rango: Annotated[RangoFechas, Query()]):
        return {"desde": str(rango.desde), "hasta": str(rango.hasta)}

    return app


def test_filtro_desconocido_da_400_filtro_no_permitido():
    cliente = TestClient(_app())
    r = cliente.get("/lista", params={"desconocido": "1"})
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == Codigos.FILTRO_NO_PERMITIDO


def test_un_parametro_de_consulta_no_declarado_da_400():
    # Guarda: `extra="forbid"` solo rechaza parámetros de consulta desconocidos si
    # el modelo se recibe con Annotated[FiltrosBase, Query()] (ver `_lista`). Si se
    # quitara esa anotación, FastAPI ignoraría `?ordenar_por=x` en silencio y este
    # test fallaría.
    cliente = TestClient(_app())
    r = cliente.get("/lista", params={"ordenar_por": "x"})
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == Codigos.FILTRO_NO_PERMITIDO


def test_tamano_mayor_al_maximo_da_400():
    cliente = TestClient(_app())
    r = cliente.get("/lista", params={"tamano": 201})
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == Codigos.DATOS_INVALIDOS


def test_rango_fuera_de_tope_da_400_rango_invalido():
    cliente = TestClient(_app())
    r = cliente.get("/con-rango", params={"desde": "2026-01-01", "hasta": "2026-06-01"})
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == Codigos.RANGO_INVALIDO


# --- paginar contra MySQL -------------------------------------------------------


class _BasePag(DeclarativeBase):
    pass


class _Item(_BasePag):
    __tablename__ = "t_item_paginacion"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(20))
    orden: Mapped[int] = mapped_column(Integer)


@pytest.fixture
def tabla_items(motor_mysql):
    _BasePag.metadata.drop_all(motor_mysql)
    _BasePag.metadata.create_all(motor_mysql)
    yield
    _BasePag.metadata.drop_all(motor_mysql)


def test_paginar_devuelve_total_y_una_pagina(fabrica_sesion_pruebas, tabla_items):
    with fabrica_sesion_pruebas() as db:
        db.add_all([_Item(id=i, nombre=f"it{i}", orden=i) for i in range(1, 8)])
        db.commit()

    consulta = select(_Item).order_by(_Item.orden.desc(), _Item.id.desc())
    with fabrica_sesion_pruebas() as db:
        pagina = paginar(db, consulta, FiltrosBase(pagina=1, tamano=3))

    assert isinstance(pagina, Pagina)
    assert pagina.total == 7
    assert pagina.tamano == 3
    assert len(pagina.elementos) == 3
    # Orden estable: lo más reciente primero (orden desc).
    assert [it.orden for it in pagina.elementos] == [7, 6, 5]

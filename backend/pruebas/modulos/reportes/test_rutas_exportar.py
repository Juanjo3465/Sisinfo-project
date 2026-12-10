"""D7: rutas `…/exportar` sombreadas por una ruta `/{id}` de otro router [API 16].

Starlette prueba las rutas en orden de registro y `reportes` se registra al final.
P11 monta `GET /<lista>/exportar` en `reportes/api.py` (T3b), pero si el dueño de la
lista declaró antes `GET /<lista>/{x}` sin convertidor (`{x:int}`), la petición nunca
llega a la exportación: la toma `/{x}` y responde 422. No se editan routers ajenos
(D7): esta prueba deja a la vista cuáles están sombreadas hoy y falla si cambia el
conjunto (una nueva sombreada, o una corregida por su dueño que hay que sacar de la
lista). Sin base de datos.
"""

from __future__ import annotations

import pytest
from starlette.routing import compile_path

from sgda.main import PREFIJO, _cargar_modulos, rutas_declaradas

# Listas de [API 16] que aceptan `…/exportar` (las de liquidación son de P10).
LISTAS_API_16 = (
    "/dietas-programadas",
    "/pacientes/7/consumos",
    "/peticiones-extra",
    "/versiones-programacion",
    "/cargas",
    "/envios",
    "/novedades",
    "/convenios/cambios",
    "/medicos/7/comidas",
    "/periodos/7/ajustes",
    "/reportes",
    "/usuarios/cambios",
)
DE_P10 = ("/liquidacion/exportar", "/periodos/7/liquidacion/exportar")

# Sombreadas hoy en `main` (documentadas en docs/sprints/sprint-p11.md). La
# corrección es del dueño: declarar `/{id:int}` o poner `/exportar` antes de `/{id}`.
# P9 (`/novedades`) tiene el mismo problema en su rama y entrará aquí al fusionarse
# si no lo corrige. P4 no: su rama ya declara `/{peticion_id:int}`.
SOMBREADAS_CONOCIDAS = frozenset(
    {
        "/dietas-programadas/exportar",
        "/versiones-programacion/exportar",
        "/cargas/exportar",
    }
)


@pytest.fixture(scope="module")
def rutas_get():
    return [(p, r) for p, r in rutas_declaradas(_cargar_modulos()) if "GET" in r.methods]


def _primera(rutas_get, path: str):
    """Ruta que atendería `GET path`: la primera cuyo patrón casa, como Starlette."""
    completo = PREFIJO + path
    return next((p for p, _ in rutas_get if compile_path(p)[0].match(completo)), None)


def _propia(rutas_get, path: str) -> str | None:
    """La ruta `…/exportar` montada para `path` (con o sin parámetros)."""
    completo = PREFIJO + path
    return next(
        (p for p, _ in rutas_get if p.endswith("/exportar") and compile_path(p)[0].match(completo)),
        None,
    )


def sombreadas(rutas_get) -> set[str]:
    """Exportaciones de [API 16] que tomaría otra ruta con parámetro."""
    resultado = set()
    for lista in LISTAS_API_16:
        exportar = f"{lista}/exportar"
        primera = _primera(rutas_get, exportar)
        if primera is not None and primera != _propia(rutas_get, exportar) and "{" in primera:
            resultado.add(exportar)
    return resultado


def test_d7_detecta_las_rutas_exportar_sombreadas_por_id(rutas_get):
    encontradas = sombreadas(rutas_get)
    assert encontradas == SOMBREADAS_CONOCIDAS, (
        f"Nuevas sombreadas: {sorted(encontradas - SOMBREADAS_CONOCIDAS)}; "
        f"ya corregidas (sacar de la lista): {sorted(SOMBREADAS_CONOCIDAS - encontradas)}"
    )


def test_t3b_toda_lista_de_api_16_tiene_su_exportar_montada(rutas_get):
    for lista in LISTAS_API_16:
        assert _propia(rutas_get, f"{lista}/exportar") is not None, lista
    assert _propia(rutas_get, "/programacion/exportar") is not None
    for ruta in DE_P10:  # no son de P11
        assert _propia(rutas_get, ruta) is None, ruta


def test_d7_las_exportar_no_sombreadas_llegan_a_su_ruta(rutas_get):
    """Toda `…/exportar` montada que no está en la lista conocida la atiende ella misma."""
    extra = ("/reportes/desempeno/exportar", "/reportes/exportar", "/programacion/exportar")
    for path in [f"{lista}/exportar" for lista in LISTAS_API_16] + list(extra):
        if path in SOMBREADAS_CONOCIDAS:
            continue
        assert _primera(rutas_get, path) == _propia(rutas_get, path), path


def test_d7_rutas_de_reportes_no_se_sombrean_entre_si(rutas_get):
    for fija in (
        "/reportes/desempeno",
        "/reportes/desempeno/exportar",
        "/reportes/consumo",
        "/reportes/presupuesto",
    ):
        assert _primera(rutas_get, fija) == PREFIJO + fija
    assert _primera(rutas_get, "/reportes/12") == PREFIJO + "/reportes/{reporte_id:int}"
    # `:int` no deja que un texto caiga en el detalle.
    assert _primera(rutas_get, "/reportes/otra-cosa") is None

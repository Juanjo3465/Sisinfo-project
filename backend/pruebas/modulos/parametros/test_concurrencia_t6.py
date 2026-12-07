"""Pruebas de concurrencia de `parametros` (T6) [guía P2 T6], [LT 13.2].

Dos escrituras simultáneas sobre el mismo recurso: una gana y la otra recibe 409.
Se marcan con `concurrencia` y corren contra MySQL real (bloqueos y únicos).
"""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from sgda.modulos.parametros.modelos import Contrato, Periodo

from .conftest import iniciar_sesion

pytestmark = pytest.mark.concurrencia


def _idem() -> dict[str, str]:
    return {"Idempotency-Key": uuid.uuid4().hex}


def _contrato(fabrica_sesion) -> int:
    with fabrica_sesion() as db:
        c = Contrato(
            numero="2026-2030",
            contratista="Contratista",
            nombre="Contrato 2026-2030",
            vigente_desde=date(2020, 1, 1),
            vigente_hasta=date(2035, 12, 31),
            valor_total=0,
            version=1,
        )
        db.add(c)
        db.commit()
        return c.id


def test_dos_patch_menu_misma_version_uno_gana(cliente, fabrica_sesion_pruebas):
    _contrato(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    # Crear un adicional para editarlo.
    r = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "adicional",
            "nombre": "Gelatina",
            "codigo": "GEL",
            "disponible_desde": "2026-12-01",
            "motivo": "x",
            "costo": "3900.00000",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    item_id = r.json()["id"]
    version = r.json()["version"]

    def editar(nuevo_nombre: str):
        with TestClient(cliente.app, cookies=dict(cliente.cookies)) as c_hilo:
            return c_hilo.patch(
                f"/menus-dietas/{item_id}",
                json={"nombre": nuevo_nombre, "motivo": "Edición", "version": version},
                headers={"X-CSRF-Token": csrf},
            )

    with ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(editar, "Gelatina A")
        f2 = ex.submit(editar, "Gelatina B")
        r1, r2 = f1.result(), f2.result()

    codigos = sorted([r1.status_code, r2.status_code])
    # Una edición gana (200) y la otra choca por versión (409).
    assert codigos == [200, 409], f"{r1.status_code}/{r2.status_code}"
    perdedor = r1 if r1.status_code == 409 else r2
    assert perdedor.json()["error"]["codigo"] == "cambio_concurrente"


def test_dos_post_periodos_traslapados_uno_gana(cliente, fabrica_sesion_pruebas):
    _contrato(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")

    def abrir(desde: str, hasta: str):
        with TestClient(cliente.app, cookies=dict(cliente.cookies)) as c_hilo:
            return c_hilo.post(
                "/periodos",
                json={"desde": desde, "hasta": hasta},
                headers={"X-CSRF-Token": csrf, **_idem()},
            )

    # Dos periodos que se traslapan (ambos tocan dic 2026).
    with ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(abrir, "2026-12-01", "2026-12-31")
        f2 = ex.submit(abrir, "2026-12-15", "2027-01-15")
        r1, r2 = f1.result(), f2.result()

    estados = sorted([r1.status_code, r2.status_code])
    # Uno crea (201); el otro choca por traslape (409). Nunca dos periodos traslapados.
    assert estados == [201, 409], f"{r1.status_code}/{r2.status_code}"
    with fabrica_sesion_pruebas() as db:
        total = db.scalar(select(func.count()).select_from(Periodo))
        assert total == 1

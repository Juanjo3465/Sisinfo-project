"""Concurrencia en aprobar un periodo (P9, CL-08): dos aprobaciones a la vez dejan
una sola ganadora. Contra MySQL 8."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from pruebas.concurrencia.ayudas import dos_peticiones_a_la_vez


@pytest.mark.concurrencia
def test_dos_aprobaciones_concurrentes_una_sola_gana(app_cierre, sesion_de):
    app, ids, _fabrica = app_cierre
    periodo_id = ids["periodo_revision"]  # en_revision, sin novedades abiertas

    def _aprobar(key):
        def _hacer():
            cliente = TestClient(app)
            csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
            return cliente.post(
                f"/api/v1/periodos/{periodo_id}/aprobar",
                headers={"X-CSRF-Token": csrf, "Idempotency-Key": key},
            )

        return _hacer

    r_a, r_b = dos_peticiones_a_la_vez(
        _aprobar("aprobar-concurrente-a-0001"),
        _aprobar("aprobar-concurrente-b-0002"),
    )

    codigos = sorted([r_a.status_code, r_b.status_code])
    # Una aprueba (200); la otra choca con el estado ya cambiado (409).
    assert codigos == [200, 409], f"{r_a.status_code}/{r_b.status_code}"

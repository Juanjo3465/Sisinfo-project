"""Pruebas del catálogo de dietas/menús y costos (T3) [guía P2 T3]."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select

from sgda.modulos.parametros.modelos import (
    Contrato,
    Costo,
    Franja,
    MenuDieta,
    Periodo,
)

from .conftest import iniciar_sesion


def _idem() -> dict[str, str]:
    return {"Idempotency-Key": uuid.uuid4().hex}


def _usuario_id(fabrica_sesion, usuario: str) -> int:
    from sgda.modulos.acceso.modelos import Usuario

    with fabrica_sesion() as db:
        return db.execute(select(Usuario).filter_by(usuario=usuario)).scalar_one().id


def _contrato_con_franja(fabrica_sesion) -> tuple[int, int]:
    """Contrato vigente a hoy + una franja de pacientes. Devuelve (contrato, franja)."""
    with fabrica_sesion() as db:
        c = Contrato(
            numero="2026-2030",
            contratista="Contratista",
            nombre="Contrato 2026-2030",
            vigente_desde=date(2020, 1, 1),
            vigente_hasta=date(2035, 12, 31),
            valor_total=Decimal("0.00"),
            version=1,
        )
        db.add(c)
        db.flush()
        f = Franja(
            contrato_id=c.id,
            tipo="normal",
            nombre="Almuerzo",
            orden=1,
            aplica_a="pacientes",
            activa=True,
            version=1,
        )
        db.add(f)
        db.commit()
        return c.id, f.id


def test_crear_dieta_con_costo_por_franja(cliente, fabrica_sesion_pruebas):
    _, franja_id = _contrato_con_franja(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "dieta",
            "nombre": "Normal",
            "codigo": "N",
            "descripcion": "Minuta patrón",
            "disponible_desde": "2026-12-01",
            "motivo": "Contrato 2026-2030",
            "franjas": [{"franja_id": franja_id, "costo": "21675.92000"}],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 201, r.text
    cuerpo = r.json()
    assert cuerpo["nombre"] == "Normal"
    assert cuerpo["costos"][0]["valor"] == "21675.92000"  # 5 decimales exactos


def test_nombre_duplicado_responde_409(cliente, fabrica_sesion_pruebas):
    _, franja_id = _contrato_con_franja(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    cuerpo = {
        "categoria": "dieta",
        "nombre": "Normal",
        "codigo": "N",
        "disponible_desde": "2026-12-01",
        "motivo": "x",
        "franjas": [{"franja_id": franja_id, "costo": "100.00000"}],
    }
    r1 = cliente.post("/menus-dietas", json=cuerpo, headers={"X-CSRF-Token": csrf, **_idem()})
    assert r1.status_code == 201
    cuerpo2 = {**cuerpo, "codigo": "N2"}  # mismo nombre, otro código
    r2 = cliente.post("/menus-dietas", json=cuerpo2, headers={"X-CSRF-Token": csrf, **_idem()})
    assert r2.status_code == 409
    assert r2.json()["error"]["codigo"] == "ya_existe"


def test_codigo_duplicado_responde_409(cliente, fabrica_sesion_pruebas):
    _, franja_id = _contrato_con_franja(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    base = {
        "categoria": "dieta",
        "disponible_desde": "2026-12-01",
        "motivo": "x",
        "franjas": [{"franja_id": franja_id, "costo": "100.00000"}],
    }
    r1 = cliente.post(
        "/menus-dietas",
        json={**base, "nombre": "Normal", "codigo": "N"},
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r1.status_code == 201
    r2 = cliente.post(
        "/menus-dietas",
        json={**base, "nombre": "Blanda", "codigo": "N"},  # otro nombre, mismo código
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r2.status_code == 409
    assert r2.json()["error"]["codigo"] == "ya_existe"


def test_adicional_con_costo_unico_y_nada_via_oral(cliente, fabrica_sesion_pruebas):
    _contrato_con_franja(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    # Adicional con costo único y cantidad máxima.
    r = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "adicional",
            "nombre": "Gelatina sin azúcar",
            "codigo": "GEL",
            "cantidad_maxima": 2,
            "disponible_desde": "2026-12-01",
            "motivo": "x",
            "costo": "3900.00000",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 201, r.text
    assert r.json()["costos"][0]["valor"] == "3900.00000"
    # Nada vía oral: sin precio.
    r2 = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "dieta",
            "nombre": "Nada vía oral",
            "codigo": "NVO",
            "sin_servicio": True,
            "disponible_desde": "2026-12-01",
            "motivo": "x",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r2.status_code == 201, r2.text
    assert r2.json()["costos"] == []
    assert r2.json()["sin_servicio"] is True


def test_s06_menu_medico_vegetariano(cliente, fabrica_sesion_pruebas):
    # S-06: existe el menú vegetariano de médicos, configurable.
    _, franja_id = _contrato_con_franja(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "menu_medico",
            "nombre": "Almuerzo de médicos vegetariano",
            "codigo": "AMV",
            "disponible_desde": "2026-12-01",
            "motivo": "S-06 menú vegetariano",
            "franjas": [{"franja_id": franja_id, "costo": "7600.00000"}],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 201, r.text
    assert r.json()["categoria"] == "menu_medico"
    assert r.json()["costos"][0]["valor"] == "7600.00000"


def test_eliminar_solo_fija_disponible_hasta(cliente, fabrica_sesion_pruebas):
    contrato_id, franja_id = _contrato_con_franja(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "dieta",
            "nombre": "Renal",
            "codigo": "R",
            "disponible_desde": "2026-12-01",
            "motivo": "x",
            "franjas": [{"franja_id": franja_id, "costo": "100.00000"}],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    item_id = r.json()["id"]
    version = r.json()["version"]
    r2 = cliente.patch(
        f"/menus-dietas/{item_id}",
        json={"disponible_hasta": "2027-01-31", "motivo": "Fin de oferta", "version": version},
        headers={"X-CSRF-Token": csrf},
    )
    assert r2.status_code == 200, r2.text
    # El ítem sigue existiendo en la base, solo con disponible_hasta.
    with fabrica_sesion_pruebas() as db:
        item = db.get(MenuDieta, item_id)
        assert item is not None
        assert item.disponible_hasta == date(2027, 1, 31)


def test_costo_en_periodo_aprobado_responde_409(cliente, fabrica_sesion_pruebas):
    contrato_id, franja_id = _contrato_con_franja(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "dieta",
            "nombre": "Normal",
            "codigo": "N",
            "disponible_desde": "2026-01-01",
            "motivo": "x",
            "franjas": [{"franja_id": franja_id, "costo": "100.00000"}],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    item_id = r.json()["id"]
    # Periodo aprobado que cubre marzo 2027.
    with fabrica_sesion_pruebas() as db:
        db.add(
            Periodo(
                contrato_id=contrato_id,
                nombre="Marzo 2027",
                tipo="mensual",
                desde=date(2027, 3, 1),
                hasta=date(2027, 3, 31),
                estado="aprobado",
                version=1,
            )
        )
        db.commit()
    r2 = cliente.post(
        f"/menus-dietas/{item_id}/costos",
        json={
            "franja_id": franja_id,
            "valor": "120.00000",
            "vigente_desde": "2027-03-15",
            "motivo": "Incremento",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r2.status_code == 409
    assert r2.json()["error"]["codigo"] == "periodo_aprobado"


def test_costo_nuevo_cierra_el_anterior(cliente, fabrica_sesion_pruebas):
    contrato_id, franja_id = _contrato_con_franja(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "dieta",
            "nombre": "Normal",
            "codigo": "N",
            "disponible_desde": "2026-12-01",
            "motivo": "x",
            "franjas": [{"franja_id": franja_id, "costo": "100.00000"}],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    item_id = r.json()["id"]
    r2 = cliente.post(
        f"/menus-dietas/{item_id}/costos",
        json={
            "franja_id": franja_id,
            "valor": "150.00000",
            "vigente_desde": "2027-01-01",
            "motivo": "Incremento 2027",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r2.status_code == 201, r2.text
    # El costo anterior quedó cerrado el 31 dic 2026; el nuevo abierto.
    with fabrica_sesion_pruebas() as db:
        costos = (
            db.execute(
                select(Costo)
                .filter_by(menu_dieta_id=item_id, franja_id=franja_id)
                .order_by(Costo.vigente_desde)
            )
            .scalars()
            .all()
        )
        assert len(costos) == 2
        assert costos[0].vigente_hasta == date(2026, 12, 31)
        assert costos[1].vigente_desde == date(2027, 1, 1)
        assert costos[1].vigente_hasta is None


def test_listar_filtra_por_categoria(cliente, fabrica_sesion_pruebas):
    _, franja_id = _contrato_con_franja(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    cliente.post(
        "/menus-dietas",
        json={
            "categoria": "dieta",
            "nombre": "Normal",
            "codigo": "N",
            "disponible_desde": "2026-12-01",
            "motivo": "x",
            "franjas": [{"franja_id": franja_id, "costo": "100.00000"}],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    cliente.post(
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
    r = cliente.get("/menus-dietas?categoria=adicional")
    assert r.status_code == 200
    assert r.json()["total"] == 1
    assert r.json()["elementos"][0]["categoria"] == "adicional"


def test_filtro_no_permitido_responde_400(cliente, fabrica_sesion_pruebas):
    _contrato_con_franja(fabrica_sesion_pruebas)
    iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria")
    r = cliente.get("/menus-dietas?color=rojo")
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == "filtro_no_permitido"

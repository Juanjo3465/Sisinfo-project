"""Pruebas de incrementos de precio e impuestos (T4) [guía P2 T4]."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select

from sgda.modulos.parametros.modelos import (
    Contrato,
    Costo,
    Franja,
    Impuesto,
    MenuDieta,
    MenuFranja,
    Periodo,
)

from .conftest import iniciar_sesion


def _idem() -> dict[str, str]:
    return {"Idempotency-Key": uuid.uuid4().hex}


def _usuario_id(fabrica_sesion, usuario: str) -> int:
    from sgda.modulos.acceso.modelos import Usuario

    with fabrica_sesion() as db:
        return db.execute(select(Usuario).filter_by(usuario=usuario)).scalar_one().id


def _contrato_con_catalogo(fabrica_sesion, registrado_por: int) -> int:
    """Contrato vigente a hoy, una franja, una dieta con costo por franja y un
    adicional con costo único. Devuelve el id del contrato."""
    ahora = datetime(2026, 11, 1)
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
        db.flush()
        dieta = MenuDieta(
            contrato_id=c.id,
            categoria="dieta",
            nombre="Normal",
            codigo="N",
            sin_servicio=False,
            disponible_desde=date(2020, 1, 1),
            motivo="x",
            version=1,
        )
        adicional = MenuDieta(
            contrato_id=c.id,
            categoria="adicional",
            nombre="Gelatina",
            codigo="GEL",
            sin_servicio=False,
            disponible_desde=date(2020, 1, 1),
            motivo="x",
            version=1,
        )
        db.add_all([dieta, adicional])
        db.flush()
        db.add(MenuFranja(menu_dieta_id=dieta.id, franja_id=f.id))
        db.add(
            Costo(
                menu_dieta_id=dieta.id,
                franja_id=f.id,
                valor=Decimal("19716.45390"),
                vigente_desde=date(2020, 1, 1),
                motivo="x",
                registrado_por=registrado_por,
                registrado_en=ahora,
            )
        )
        db.add(
            Costo(
                menu_dieta_id=adicional.id,
                franja_id=None,
                valor=Decimal("3900.00000"),
                vigente_desde=date(2020, 1, 1),
                motivo="x",
                registrado_por=registrado_por,
                registrado_en=ahora,
            )
        )
        db.commit()
        return c.id


def test_previsualizar_no_persiste_y_aplicar_coincide(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    _contrato_con_catalogo(fabrica_sesion_pruebas, uid)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")

    prev = cliente.post(
        "/incrementos-precio/previsualizar",
        json={"porcentaje": "5.1", "desde": "2027-01-01"},
        headers={"X-CSRF-Token": csrf},
    )
    assert prev.status_code == 200, prev.text
    elementos = prev.json()["elementos"]
    # 5.1% sobre 19716.45390 -> 20721.99305 a 5 decimales (ROUND_HALF_UP)
    dieta_fila = next(e for e in elementos if e["nombre"] == "Normal")
    assert dieta_fila["costo_actual"] == "19716.45390"
    assert dieta_fila["costo_nuevo"] == "20721.99305"

    # Previsualizar no crea costos nuevos.
    with fabrica_sesion_pruebas() as db:
        assert db.execute(select(Costo)).scalars().all().__len__() == 2

    # Aplicar coincide exacto con la previsualización.
    ap = cliente.post(
        "/incrementos-precio",
        json={"porcentaje": "5.1", "desde": "2027-01-01", "motivo": "IPC 2026 DANE"},
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert ap.status_code == 201, ap.text
    assert ap.json()["costos_creados"] == 2

    with fabrica_sesion_pruebas() as db:
        nuevos = db.execute(select(Costo).where(Costo.incremento_id.isnot(None))).scalars().all()
        assert len(nuevos) == 2
        dieta_nuevo = next(c for c in nuevos if c.valor == Decimal("20721.99305"))
        assert dieta_nuevo.vigente_desde == date(2027, 1, 1)
        # El costo anterior quedó cerrado el 31 dic 2026.
        anterior = db.execute(
            select(Costo).where(
                Costo.menu_dieta_id == dieta_nuevo.menu_dieta_id,
                Costo.incremento_id.is_(None),
            )
        ).scalar_one()
        assert anterior.vigente_hasta == date(2026, 12, 31)


def test_incremento_por_categoria(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    _contrato_con_catalogo(fabrica_sesion_pruebas, uid)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    ap = cliente.post(
        "/incrementos-precio",
        json={
            "porcentaje": "10",
            "categoria": "adicional",
            "desde": "2027-01-01",
            "motivo": "Solo adicionales",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert ap.status_code == 201, ap.text
    assert ap.json()["costos_creados"] == 1  # solo el adicional


def test_incremento_en_periodo_aprobado_responde_409(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    contrato_id = _contrato_con_catalogo(fabrica_sesion_pruebas, uid)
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
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    ap = cliente.post(
        "/incrementos-precio",
        json={"porcentaje": "5", "desde": "2027-03-10", "motivo": "x"},
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert ap.status_code == 409
    assert ap.json()["error"]["codigo"] == "periodo_aprobado"


def test_s23_impuesto_por_concepto_configurable(cliente, fabrica_sesion_pruebas):
    # S-23: el impuesto es configurable por concepto. 8% a menús de médicos.
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    _contrato_con_catalogo(fabrica_sesion_pruebas, uid)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r = cliente.post(
        "/impuestos",
        json={
            "concepto": "menu_medico",
            "nombre": "Impuesto al consumo",
            "porcentaje": "8.00",
            "vigente_desde": "2026-12-01",
            "motivo": "Contrato 2026-2030",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 201, r.text
    lista = cliente.get("/impuestos")
    assert lista.status_code == 200
    concepto = next(e for e in lista.json()["elementos"] if e["concepto"] == "menu_medico")
    assert concepto["porcentaje"] == "8.00"


def test_impuesto_nuevo_cierra_el_anterior(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    _contrato_con_catalogo(fabrica_sesion_pruebas, uid)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    base = {"concepto": "menu_medico", "nombre": "Impuesto al consumo"}
    r1 = cliente.post(
        "/impuestos",
        json={**base, "porcentaje": "8.00", "vigente_desde": "2026-12-01", "motivo": "a"},
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r1.status_code == 201
    r2 = cliente.post(
        "/impuestos",
        json={**base, "porcentaje": "10.00", "vigente_desde": "2027-01-01", "motivo": "b"},
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r2.status_code == 201
    with fabrica_sesion_pruebas() as db:
        impuestos = (
            db.execute(
                select(Impuesto).filter_by(concepto="menu_medico").order_by(Impuesto.vigente_desde)
            )
            .scalars()
            .all()
        )
        assert len(impuestos) == 2
        assert impuestos[0].vigente_hasta == date(2026, 12, 31)
        assert impuestos[1].vigente_hasta is None


def test_impuesto_sin_permiso_responde_403(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    _contrato_con_catalogo(fabrica_sesion_pruebas, uid)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria")  # no es líder
    r = cliente.post(
        "/impuestos",
        json={
            "concepto": "dieta",
            "nombre": "x",
            "porcentaje": "0.00",
            "vigente_desde": "2026-12-01",
            "motivo": "x",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 403
    assert r.json()["error"]["codigo"] == "sin_permiso"


def test_listar_impuestos_fuera_de_hoteleria_403_y_vigencia_futura(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    _contrato_con_catalogo(fabrica_sesion_pruebas, uid)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r_post = cliente.post(
        "/impuestos",
        json={
            "concepto": "dieta",
            "nombre": "IVA futuro",
            "porcentaje": "5.00",
            "vigente_desde": "2030-01-01",
            "motivo": "Programado",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r_post.status_code == 201
    assert r_post.json()["nombre"] == "IVA futuro"
    assert r_post.json()["motivo"] == "Programado"

    r_list = cliente.get("/impuestos")
    assert r_list.status_code == 200
    assert any(i["nombre"] == "IVA futuro" for i in r_list.json()["elementos"])

    iniciar_sesion(cliente, fabrica_sesion_pruebas, "nutricion")
    assert cliente.get("/impuestos").status_code == 403


def test_incremento_porcentaje_invalido_y_coherencia_vigente_desde_futuro(
    cliente, fabrica_sesion_pruebas
):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    contrato_id = _contrato_con_catalogo(fabrica_sesion_pruebas, uid)
    with fabrica_sesion_pruebas() as db:
        # Costo adicional ya vigente desde 2027-01-01 (>= desde del incremento).
        adic = db.execute(
            select(MenuDieta).filter_by(contrato_id=contrato_id, categoria="adicional")
        ).scalar_one()
        c = db.execute(select(Costo).filter_by(menu_dieta_id=adic.id)).scalar_one()
        c.vigente_desde = date(2027, 1, 1)
        db.commit()

    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r_bad = cliente.post(
        "/incrementos-precio/previsualizar",
        json={"porcentaje": "-100.0000", "desde": "2027-01-01"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_bad.status_code == 400

    # El adicional con vigente_desde == 2027-01-01 no debe aparecer ni en preview ni en aplicar.
    r_prev = cliente.post(
        "/incrementos-precio/previsualizar",
        json={"porcentaje": "5.0000", "desde": "2027-01-01"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_prev.status_code == 200
    assert r_prev.json()["total"] == 1
    assert r_prev.json()["elementos"][0]["categoria"] == "dieta"

    r_app = cliente.post(
        "/incrementos-precio",
        json={"porcentaje": "5.0000", "desde": "2027-01-01", "motivo": "IPC"},
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r_app.status_code == 201
    assert r_app.json()["costos_creados"] == 1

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


def test_franjas_de_item_dieta_y_adicional(cliente, fabrica_sesion_pruebas):
    # H-a: contrato público franjas_de_item (usado por P4). Una dieta devuelve sus franjas
    # normales; un adicional (sin menu_franja, S-43) devuelve lista vacía.
    from sgda.modulos.parametros import servicio as parametros_servicio

    _, franja_id = _contrato_con_franja(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    dieta = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "dieta", "nombre": "Normal", "codigo": "N",
            "disponible_desde": "2026-12-01", "motivo": "x",
            "franjas": [{"franja_id": franja_id, "costo": "100.00000"}],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )  # fmt: skip
    assert dieta.status_code == 201, dieta.text
    adicional = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "adicional", "nombre": "Gelatina", "codigo": "GEL",
            "disponible_desde": "2026-12-01", "motivo": "x", "cantidad_maxima": 2,
            "costo": "1500.00000",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )  # fmt: skip
    assert adicional.status_code == 201, adicional.text
    with fabrica_sesion_pruebas() as db:
        assert parametros_servicio.franjas_de_item(db, dieta.json()["id"]) == [franja_id]
        assert parametros_servicio.franjas_de_item(db, adicional.json()["id"]) == []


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
    contrato_id, _ = _contrato_con_franja(fabrica_sesion_pruebas)
    with fabrica_sesion_pruebas() as db:
        franja_med = Franja(
            contrato_id=contrato_id,
            tipo="normal",
            nombre="Almuerzo médicos",
            orden=1,
            aplica_a="medicos",
            activa=True,
            version=1,
        )
        db.add(franja_med)
        db.commit()
        franja_id = franja_med.id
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


def test_historial_costos_fuera_de_hoteleria_responde_403(cliente, fabrica_sesion_pruebas):
    _, franja_id = _contrato_con_franja(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r_crear = cliente.post(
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
    item_id = r_crear.json()["id"]
    iniciar_sesion(cliente, fabrica_sesion_pruebas, "nutricion")
    r = cliente.get(f"/menus-dietas/{item_id}/costos")
    assert r.status_code == 403
    assert r.json()["error"]["codigo"] == "sin_permiso"


def test_registrar_costo_cinco_decimales_y_coherencia(cliente, fabrica_sesion_pruebas):
    _, franja_id = _contrato_con_franja(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r_dieta = cliente.post(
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
    dieta_id = r_dieta.json()["id"]
    r_adic = cliente.post(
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
    adic_id = r_adic.json()["id"]

    # Precisión exacta de 5 decimales.
    r_ok = cliente.post(
        f"/menus-dietas/{dieta_id}/costos",
        json={
            "franja_id": franja_id,
            "valor": "21675.12345",
            "vigente_desde": "2027-01-01",
            "motivo": "Ajuste",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r_ok.status_code == 201
    assert r_ok.json()["valor"] == "21675.12345"

    # Dieta sin franja_id -> 400; adicional con franja_id -> 400.
    r_bad1 = cliente.post(
        f"/menus-dietas/{dieta_id}/costos",
        json={"valor": "10.00000", "vigente_desde": "2027-02-01", "motivo": "x"},
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r_bad1.status_code == 400
    r_bad2 = cliente.post(
        f"/menus-dietas/{adic_id}/costos",
        json={
            "franja_id": franja_id,
            "valor": "10.00000",
            "vigente_desde": "2027-02-01",
            "motivo": "x",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r_bad2.status_code == 400


def test_patch_menu_dieta_concurrencia_franjas_y_disponible_hasta(cliente, fabrica_sesion_pruebas):
    contrato_id, franja_id = _contrato_con_franja(fabrica_sesion_pruebas)
    with fabrica_sesion_pruebas() as db:
        db.add(
            Periodo(
                contrato_id=contrato_id,
                nombre="Diciembre 2026",
                tipo="mensual",
                desde=date(2026, 12, 1),
                hasta=date(2026, 12, 31),
                estado="aprobado",
                version=1,
            )
        )
        db.commit()
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")

    # Franja inexistente o duplicada -> 400 datos_invalidos.
    r_dup = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "dieta",
            "nombre": "Dup",
            "disponible_desde": "2027-01-01",
            "motivo": "x",
            "franjas": [
                {"franja_id": franja_id, "costo": "10.00000"},
                {"franja_id": franja_id, "costo": "10.00000"},
            ],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r_dup.status_code == 400

    r_inex = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "dieta",
            "nombre": "Inex",
            "disponible_desde": "2027-01-01",
            "motivo": "x",
            "franjas": [{"franja_id": 999999, "costo": "10.00000"}],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r_inex.status_code == 400

    r_ok = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "dieta",
            "nombre": "Normal",
            "codigo": "N",
            "disponible_desde": "2027-01-01",
            "motivo": "x",
            "franjas": [{"franja_id": franja_id, "costo": "100.00000"}],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    item_id = r_ok.json()["id"]

    # 409 cambio_concurrente.
    r_conc = cliente.patch(
        f"/menus-dietas/{item_id}",
        json={"nombre": "Otro", "motivo": "x", "version": 99},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_conc.status_code == 409
    assert r_conc.json()["error"]["codigo"] == "cambio_concurrente"

    # disponible_hasta en periodo aprobado -> 409 periodo_aprobado (o < disponible_desde -> 400).
    r_aprob = cliente.patch(
        f"/menus-dietas/{item_id}",
        json={"disponible_hasta": "2026-12-15", "motivo": "x", "version": 1},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_aprob.status_code == 400  # 2026-12-15 < disponible_desde (2027-01-01)

    # Crear otro en 2026-11-01 para probar disponible_hasta en diciembre (aprobado).
    r_nov = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "adicional",
            "nombre": "Jugo",
            "codigo": "JUG",
            "disponible_desde": "2026-11-01",
            "motivo": "x",
            "costo": "1000.00000",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    r_per = cliente.patch(
        f"/menus-dietas/{r_nov.json()['id']}",
        json={"disponible_hasta": "2026-12-15", "motivo": "Retiro", "version": 1},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_per.status_code == 409
    assert r_per.json()["error"]["codigo"] == "periodo_aprobado"

    # Buscar por código en q.
    r_q = cliente.get("/menus-dietas?q=jug")
    assert r_q.status_code == 200
    assert [e["codigo"] for e in r_q.json()["elementos"]] == ["JUG"]


def test_dieta_con_franja_medicos_y_sin_servicio_no_dieta_responde_400(
    cliente, fabrica_sesion_pruebas
):
    contrato_id, franja_pac_id = _contrato_con_franja(fabrica_sesion_pruebas)
    with fabrica_sesion_pruebas() as db:
        franja_med = Franja(
            contrato_id=contrato_id,
            tipo="normal",
            nombre="Almuerzo médicos",
            orden=1,
            aplica_a="medicos",
            activa=True,
            version=1,
        )
        db.add(franja_med)
        db.commit()
        franja_med_id = franja_med.id

    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")

    # Dieta asociada a franja exclusiva de médicos -> 400.
    r_med = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "dieta",
            "nombre": "Dieta inválida",
            "disponible_desde": "2026-12-01",
            "motivo": "x",
            "franjas": [{"franja_id": franja_med_id, "costo": "100.00000"}],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r_med.status_code == 400
    assert r_med.json()["error"]["codigo"] == "datos_invalidos"

    # Adicional / menu_medico con sin_servicio=True -> 400.
    for cat in ("adicional", "menu_medico"):
        r_ss = cliente.post(
            "/menus-dietas",
            json={
                "categoria": cat,
                "nombre": f"SS {cat}",
                "sin_servicio": True,
                "disponible_desde": "2026-12-01",
                "motivo": "x",
            },
            headers={"X-CSRF-Token": csrf, **_idem()},
        )
        assert r_ss.status_code == 400
        assert r_ss.json()["error"]["codigo"] == "datos_invalidos"

    # PATCH solo cambiando franjas con mismo motivo incrementa version.
    r_ok = cliente.post(
        "/menus-dietas",
        json={
            "categoria": "dieta",
            "nombre": "Dieta ok",
            "disponible_desde": "2026-12-01",
            "motivo": "Mismo motivo",
            "franjas": [{"franja_id": franja_pac_id, "costo": "100.00000"}],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r_ok.status_code == 201
    item_id = r_ok.json()["id"]
    r_patch = cliente.patch(
        f"/menus-dietas/{item_id}",
        json={"franjas": [franja_pac_id], "motivo": "Mismo motivo", "version": 1},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["version"] == 2

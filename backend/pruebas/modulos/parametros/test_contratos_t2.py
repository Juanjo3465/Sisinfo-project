"""Pruebas de contratos y vigencias (T2) [guía P2 T2]."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select

from sgda.modulos.parametros.modelos import (
    Contrato,
    Costo,
    Franja,
    HorarioFranja,
    Impuesto,
    MenuDieta,
    MenuFranja,
    VigenciaPresupuestal,
)

from .conftest import iniciar_sesion


def _idem() -> dict[str, str]:
    return {"Idempotency-Key": uuid.uuid4().hex}


def _usuario_id(fabrica_sesion, usuario: str) -> int:
    from sgda.modulos.acceso.modelos import Usuario

    with fabrica_sesion() as db:
        return db.execute(select(Usuario).filter_by(usuario=usuario)).scalar_one().id


def _contrato_origen_completo(fabrica_sesion, registrado_por: int) -> int:
    """Contrato con una franja normal de pacientes (con horario), un ítem dieta con
    su costo por franja, un adicional con costo único, y un impuesto vigente."""
    ahora = datetime(2026, 11, 1)
    with fabrica_sesion() as db:
        c = Contrato(
            numero="305/2025",
            contratista="DIABEN SAS",
            nombre="Contrato 305/2025",
            vigente_desde=date(2025, 1, 1),
            vigente_hasta=date(2026, 11, 30),
            valor_total=Decimal("1000000.00"),
            version=1,
        )
        db.add(c)
        db.flush()
        franja = Franja(
            contrato_id=c.id,
            tipo="normal",
            nombre="Almuerzo",
            orden=1,
            aplica_a="pacientes",
            activa=True,
            version=1,
        )
        db.add(franja)
        db.flush()
        db.add(
            HorarioFranja(
                franja_id=franja.id,
                desde=__import__("datetime").time(12, 0),
                hasta=__import__("datetime").time(13, 30),
                vigente_desde=date(2025, 1, 1),
                motivo="Contrato 305/2025",
                registrado_por=registrado_por,
                registrado_en=ahora,
            )
        )
        dieta = MenuDieta(
            contrato_id=c.id,
            categoria="dieta",
            nombre="Normal",
            codigo="N",
            descripcion="Minuta patrón",
            sin_servicio=False,
            disponible_desde=date(2025, 1, 1),
            motivo="Contrato 305/2025",
            version=1,
        )
        adicional = MenuDieta(
            contrato_id=c.id,
            categoria="adicional",
            nombre="Gelatina sin azúcar",
            codigo="GEL",
            cantidad_maxima=2,
            sin_servicio=False,
            disponible_desde=date(2025, 1, 1),
            motivo="Contrato 305/2025",
            version=1,
        )
        db.add_all([dieta, adicional])
        db.flush()
        db.add(MenuFranja(menu_dieta_id=dieta.id, franja_id=franja.id))
        db.add(
            Costo(
                menu_dieta_id=dieta.id,
                franja_id=franja.id,
                valor=Decimal("21675.92000"),
                vigente_desde=date(2025, 1, 1),
                motivo="Contrato 305/2025",
                registrado_por=registrado_por,
                registrado_en=ahora,
            )
        )
        db.add(
            Costo(
                menu_dieta_id=adicional.id,
                franja_id=None,
                valor=Decimal("3900.00000"),
                vigente_desde=date(2025, 1, 1),
                motivo="Contrato 305/2025",
                registrado_por=registrado_por,
                registrado_en=ahora,
            )
        )
        db.add(
            Impuesto(
                concepto="menu_medico",
                nombre="Impuesto al consumo",
                porcentaje=Decimal("8.00"),
                vigente_desde=date(2025, 1, 1),
                motivo="Contrato 305/2025",
                registrado_por=registrado_por,
                registrado_en=ahora,
            )
        )
        db.commit()
        return c.id


def test_obtener_y_listar_contrato(cliente, fabrica_sesion_pruebas):
    with fabrica_sesion_pruebas() as db:
        c = Contrato(
            numero="2026-2030",
            contratista="Contratista de alimentación",
            nombre="Contrato 2026-2030",
            vigente_desde=date(2026, 12, 1),
            vigente_hasta=date(2030, 7, 31),
            valor_total=Decimal("50220549420.00"),
            version=1,
        )
        db.add(c)
        db.flush()
        db.add(
            VigenciaPresupuestal(
                contrato_id=c.id, anio=2026, valor=Decimal("906000000.00"), motivo="Contrato"
            )
        )
        db.commit()
    iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria")

    r = cliente.get("/contrato")
    assert r.status_code == 200, r.text
    assert r.json()["numero"] == "2026-2030"
    assert len(r.json()["vigencias"]) == 1
    assert r.json()["vigencias"][0]["valor"] == "906000000.00"

    r2 = cliente.get("/contratos")
    assert r2.status_code == 200
    assert len(r2.json()["elementos"]) == 1


def test_crear_contrato_traslapado_responde_409(cliente, fabrica_sesion_pruebas):
    with fabrica_sesion_pruebas() as db:
        db.add(
            Contrato(
                numero="A",
                contratista="A",
                nombre="A",
                vigente_desde=date(2026, 1, 1),
                vigente_hasta=date(2026, 12, 31),
                valor_total=Decimal("0.00"),
                version=1,
            )
        )
        db.commit()
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r = cliente.post(
        "/contratos",
        json={
            "numero": "B",
            "contratista": "B",
            "nombre": "B",
            "vigente_desde": "2026-06-01",
            "vigente_hasta": "2027-06-01",
            "valor_total": "0.00",
            "vigencias": [],
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == "ya_existe"


def test_patch_contrato_version_vieja_responde_409(cliente, fabrica_sesion_pruebas):
    # SQLAlchemy gestiona `version` (version_id_col): al crear queda en 1. Enviar una
    # version distinta de la vigente simula que otra persona ya guardó.
    with fabrica_sesion_pruebas() as db:
        c = Contrato(
            numero="A",
            contratista="A",
            nombre="A",
            vigente_desde=date(2026, 12, 1),
            vigente_hasta=date(2030, 7, 31),
            valor_total=Decimal("0.00"),
        )
        db.add(c)
        db.commit()
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r = cliente.patch(
        "/contrato",
        json={"nombre": "Nuevo nombre", "motivo": "Corrección", "version": 99},
        headers={"X-CSRF-Token": csrf},
    )
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == "cambio_concurrente"


def test_patch_contrato_edita_y_reemplaza_vigencias(cliente, fabrica_sesion_pruebas):
    with fabrica_sesion_pruebas() as db:
        c = Contrato(
            numero="A",
            contratista="A",
            nombre="A",
            vigente_desde=date(2026, 12, 1),
            vigente_hasta=date(2030, 7, 31),
            valor_total=Decimal("0.00"),
            version=1,
        )
        db.add(c)
        db.flush()
        db.add(
            VigenciaPresupuestal(contrato_id=c.id, anio=2026, valor=Decimal("1.00"), motivo="viejo")
        )
        db.commit()
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r = cliente.patch(
        "/contrato",
        json={
            "nombre": "Contrato corregido",
            "vigencias": [
                {"anio": 2026, "valor": "906000000.00", "motivo": "Ajuste"},
                {"anio": 2027, "valor": "12067920000.00", "motivo": "Ajuste"},
            ],
            "motivo": "Otrosí n.º 1",
            "version": 1,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert r.status_code == 200, r.text
    assert r.json()["nombre"] == "Contrato corregido"
    assert len(r.json()["vigencias"]) == 2
    assert r.json()["version"] == 2  # version subió


def test_copiar_de_duplica_catalogo_costos_franjas_e_impuestos(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    origen_id = _contrato_origen_completo(fabrica_sesion_pruebas, uid)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r = cliente.post(
        "/contratos",
        json={
            "numero": "2026-2030",
            "contratista": "Contratista de alimentación",
            "nombre": "Contrato 2026-2030",
            "vigente_desde": "2026-12-01",
            "vigente_hasta": "2030-07-31",
            "valor_total": "50220549420.00",
            "vigencias": [{"anio": 2026, "valor": "906000000.00", "motivo": "Contrato"}],
            "copiar_de": origen_id,
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 201, r.text
    nuevo_id = r.json()["id"]

    with fabrica_sesion_pruebas() as db:
        # Franjas copiadas con vigente_desde del nuevo contrato.
        franjas = db.execute(select(Franja).filter_by(contrato_id=nuevo_id)).scalars().all()
        assert len(franjas) == 1 and franjas[0].nombre == "Almuerzo"
        horario = db.execute(select(HorarioFranja).filter_by(franja_id=franjas[0].id)).scalar_one()
        assert horario.vigente_desde == date(2026, 12, 1)

        # Catálogo copiado (dieta + adicional).
        items = db.execute(select(MenuDieta).filter_by(contrato_id=nuevo_id)).scalars().all()
        assert {i.nombre for i in items} == {"Normal", "Gelatina sin azúcar"}
        for i in items:
            assert i.disponible_desde == date(2026, 12, 1)

        # Costos copiados exactos (5 decimales conservados).
        dieta = next(i for i in items if i.nombre == "Normal")
        costo = db.execute(select(Costo).filter_by(menu_dieta_id=dieta.id)).scalar_one()
        assert costo.valor == Decimal("21675.92000")
        assert costo.vigente_desde == date(2026, 12, 1)

        # Impuesto copiado.
        impuestos = (
            db.execute(select(Impuesto).where(Impuesto.motivo.like("Copiado%"))).scalars().all()
        )
        assert any(
            imp.concepto == "menu_medico" and imp.porcentaje == Decimal("8.00") for imp in impuestos
        )

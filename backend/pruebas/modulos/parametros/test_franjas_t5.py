"""Pruebas de franjas, horarios y reglas (T5) [guía P2 T5]."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time

from sqlalchemy import select

from sgda.modulos.parametros.modelos import (
    Contrato,
    Franja,
    HorarioFranja,
    Periodo,
    ReglaFranja,
)

from .conftest import iniciar_sesion

# Franjas de pacientes del contrato 2026-2030 [API 6]: (nombre, desde, hasta, corte, ventana).
_PACIENTES = [
    ("Desayuno", time(7, 0), time(8, 30), 30, 30),
    ("Nueves", time(10, 0), time(10, 30), 30, 0),
    ("Almuerzo", time(12, 0), time(13, 30), 30, 90),
    ("Onces", time(15, 0), time(15, 30), 30, 0),
    ("Comida", time(17, 30), time(19, 0), 30, 0),
    ("Refrigerio", time(19, 30), time(20, 0), 30, 0),
]
_MEDICOS = [
    ("Desayuno", time(6, 0), time(8, 30)),
    ("Almuerzo", time(12, 0), time(14, 30)),
    ("Comida", time(17, 30), time(19, 30)),
    ("Refrigerio", time(20, 0), time(21, 0)),
]


def _idem() -> dict[str, str]:
    return {"Idempotency-Key": uuid.uuid4().hex}


def _usuario_id(fabrica_sesion, usuario: str) -> int:
    from sgda.modulos.acceso.modelos import Usuario

    with fabrica_sesion() as db:
        return db.execute(select(Usuario).filter_by(usuario=usuario)).scalar_one().id


def _sembrar_franjas(fabrica_sesion, registrado_por: int) -> int:
    """Contrato vigente con las franjas de pacientes y médicos, sus horarios y las
    reglas de pacientes. Las intermedias se dejan sin sembrar (las crea el servicio
    al regenerar, pero aquí probamos GET con las normales; el test de intermedias
    las crea vía POST)."""
    ahora = datetime(2026, 11, 1)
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
        db.flush()
        for orden, (nombre, desde, hasta, corte, ventana) in enumerate(_PACIENTES, start=1):
            f = Franja(
                contrato_id=c.id,
                tipo="normal",
                nombre=nombre,
                orden=orden,
                aplica_a="pacientes",
                activa=True,
                version=1,
            )
            db.add(f)
            db.flush()
            db.add(
                HorarioFranja(
                    franja_id=f.id,
                    desde=desde,
                    hasta=hasta,
                    vigente_desde=date(2020, 1, 1),
                    motivo="Contrato",
                    registrado_por=registrado_por,
                    registrado_en=ahora,
                )
            )
            db.add(
                ReglaFranja(
                    franja_id=f.id,
                    antelacion_corte_min=corte,
                    ventana_dietas_min=ventana,
                    vigente_desde=date(2020, 1, 1),
                    motivo="Contrato",
                    registrado_por=registrado_por,
                    registrado_en=ahora,
                )
            )
        for orden, (nombre, desde, hasta) in enumerate(_MEDICOS, start=1):
            f = Franja(
                contrato_id=c.id,
                tipo="normal",
                nombre=nombre,
                orden=orden,
                aplica_a="medicos",
                activa=True,
                version=1,
            )
            db.add(f)
            db.flush()
            db.add(
                HorarioFranja(
                    franja_id=f.id,
                    desde=desde,
                    hasta=hasta,
                    vigente_desde=date(2020, 1, 1),
                    motivo="Contrato",
                    registrado_por=registrado_por,
                    registrado_en=ahora,
                )
            )
        db.commit()
        return c.id


def test_get_franjas_formato_api(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    _sembrar_franjas(fabrica_sesion_pruebas, uid)
    iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria")
    r = cliente.get("/franjas?fecha=2026-12-15")
    assert r.status_code == 200, r.text
    elementos = r.json()["elementos"]
    # Desayuno de pacientes con corte y ventana [API 6 ejemplo].
    desayuno = next(
        e for e in elementos if e["nombre"] == "Desayuno" and e.get("aplica_a") == "pacientes"
    )
    assert desayuno["tipo"] == "normal"
    assert desayuno["desde"] == "07:00" and desayuno["hasta"] == "08:30"
    assert desayuno["corte"] == "06:30"  # S-24: corte 30 min antes
    assert desayuno["ventana_dietas_hasta"] == "09:00"  # ventana 30 min después


def test_s24_cortes_y_ventanas_por_defecto(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    _sembrar_franjas(fabrica_sesion_pruebas, uid)
    iniciar_sesion(cliente, fabrica_sesion_pruebas, "nutricion")
    r = cliente.get("/franjas?fecha=2026-12-15")
    elementos = r.json()["elementos"]
    almuerzo = next(
        e for e in elementos if e["nombre"] == "Almuerzo" and e.get("aplica_a") == "pacientes"
    )
    assert almuerzo["corte"] == "11:30"  # 12:00 - 30
    assert almuerzo["ventana_dietas_hasta"] == "15:00"  # 13:30 + 90 (S-24)


def test_s08_refrigerio_medicos_separado(cliente, fabrica_sesion_pruebas):
    # S-08: los médicos tienen su propia franja de refrigerio, distinta de pacientes.
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    _sembrar_franjas(fabrica_sesion_pruebas, uid)
    iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria")
    r = cliente.get("/franjas?fecha=2026-12-15")
    elementos = r.json()["elementos"]
    refrigerios = [e for e in elementos if e["nombre"] == "Refrigerio"]
    # Dos franjas Refrigerio: una de pacientes (19:30-20:00) y una de médicos (20:00-21:00).
    assert len(refrigerios) == 2
    medicos = next(e for e in refrigerios if e.get("aplica_a") == "medicos")
    assert medicos["desde"] == "20:00" and medicos["hasta"] == "21:00"
    # Las franjas de médicos no tienen corte.
    assert "corte" not in medicos


def test_crear_franja_regenera_intermedias(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    contrato_id = _sembrar_franjas(fabrica_sesion_pruebas, uid)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    # Crear una franja nueva de pacientes dispara la regeneración de intermedias.
    r = cliente.post(
        "/franjas",
        json={
            "nombre": "Merienda",
            "aplica_a": "pacientes",
            "desde": "21:00",
            "hasta": "21:30",
            "vigente_desde": "2026-12-01",
            "motivo": "Otrosí n.º 1",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 201, r.text
    # Ahora GET devuelve intermedias (Madrugada, Entre..., Noche).
    g = cliente.get("/franjas?fecha=2026-12-15")
    intermedias = [e for e in g.json()["elementos"] if e["tipo"] == "intermedia"]
    assert any(e["nombre"] == "Madrugada" for e in intermedias)
    madrugada = next(e for e in intermedias if e["nombre"] == "Madrugada")
    assert madrugada["desde"] == "00:00" and madrugada["hasta"] == "07:00"


def test_horario_traslapado_responde_400(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    _sembrar_franjas(fabrica_sesion_pruebas, uid)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    # Nueva franja de pacientes que se traslapa con Almuerzo (12:00-13:30).
    r = cliente.post(
        "/franjas",
        json={
            "nombre": "Solapada",
            "aplica_a": "pacientes",
            "desde": "13:00",
            "hasta": "14:00",
            "vigente_desde": "2026-12-01",
            "motivo": "x",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == "datos_invalidos"


def test_s27_reglas_solo_nutricion_lider(cliente, fabrica_sesion_pruebas):
    # S-27: el corte y la ventana los configura el líder de Nutrición, no hotelería.
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    _sembrar_franjas(fabrica_sesion_pruebas, uid)
    with fabrica_sesion_pruebas() as db:
        franja_id = (
            db.execute(select(Franja).filter_by(nombre="Desayuno", aplica_a="pacientes"))
            .scalars()
            .first()
            .id
        )
    cuerpo = {
        "antelacion_corte_min": 45,
        "ventana_dietas_min": 30,
        "vigente_desde": "2027-01-01",
        "motivo": "Ajuste de corte",
    }

    # Líder de hotelería NO puede (no tiene franjas.reglas_editar) -> 403.
    csrf_hot = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r_hot = cliente.post(
        f"/franjas/{franja_id}/reglas",
        json=cuerpo,
        headers={"X-CSRF-Token": csrf_hot, **_idem()},
    )
    assert r_hot.status_code == 403
    assert r_hot.json()["error"]["codigo"] == "sin_permiso"

    # Líder de Nutrición SÍ puede.
    csrf_nut = iniciar_sesion(cliente, fabrica_sesion_pruebas, "nutricion_lider")
    r_nut = cliente.post(
        f"/franjas/{franja_id}/reglas",
        json=cuerpo,
        headers={"X-CSRF-Token": csrf_nut, **_idem()},
    )
    assert r_nut.status_code == 201, r_nut.text
    assert r_nut.json()["antelacion_corte_min"] == 45


def test_reglas_solo_franjas_pacientes(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    _sembrar_franjas(fabrica_sesion_pruebas, uid)
    with fabrica_sesion_pruebas() as db:
        franja_medicos = (
            db.execute(select(Franja).filter_by(nombre="Almuerzo", aplica_a="medicos"))
            .scalars()
            .first()
            .id
        )
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "nutricion_lider")
    r = cliente.post(
        f"/franjas/{franja_medicos}/reglas",
        json={
            "antelacion_corte_min": 30,
            "ventana_dietas_min": 0,
            "vigente_desde": "2027-01-01",
            "motivo": "x",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 400  # franja de médicos no admite reglas de corte


def test_regla_en_periodo_aprobado_responde_409(cliente, fabrica_sesion_pruebas):
    uid = _usuario_id(fabrica_sesion_pruebas, "hoteleria_lider")
    contrato_id = _sembrar_franjas(fabrica_sesion_pruebas, uid)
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
        franja_id = (
            db.execute(select(Franja).filter_by(nombre="Desayuno", aplica_a="pacientes"))
            .scalars()
            .first()
            .id
        )
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "nutricion_lider")
    r = cliente.post(
        f"/franjas/{franja_id}/reglas",
        json={
            "antelacion_corte_min": 45,
            "ventana_dietas_min": 30,
            "vigente_desde": "2027-03-10",
            "motivo": "x",
        },
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == "periodo_aprobado"

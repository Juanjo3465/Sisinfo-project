"""Pruebas de periodos (T1): GET/POST /periodos y funciones públicas [guía P2 T1]."""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select

from sgda.modulos.parametros import servicio
from sgda.modulos.parametros.modelos import CambioPeriodo, Contrato, Periodo

from .conftest import iniciar_sesion


def _sembrar_contrato(fabrica_sesion) -> int:
    with fabrica_sesion() as db:
        c = Contrato(
            numero="2026-2030",
            contratista="Contratista de alimentación",
            nombre="Contrato 2026-2030",
            vigente_desde=date(2026, 12, 1),
            vigente_hasta=date(2030, 7, 31),
            valor_total=0,
            version=1,
        )
        db.add(c)
        db.commit()
        return c.id


def _idem() -> dict[str, str]:
    return {"Idempotency-Key": uuid.uuid4().hex}


def test_abrir_periodo_y_listar(cliente, fabrica_sesion_pruebas):
    _sembrar_contrato(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")

    r = cliente.post(
        "/periodos",
        json={"desde": "2026-12-01", "hasta": "2026-12-31"},
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 201, r.text
    cuerpo = r.json()
    assert cuerpo["estado"] == "abierto"
    assert cuerpo["nombre"] == "Diciembre 2026"  # mensual dentro de un mes
    assert cuerpo["tipo"] == "mensual"  # por defecto de la configuración

    r2 = cliente.get("/periodos")
    assert r2.status_code == 200
    assert r2.json()["total"] == 1
    assert r2.json()["elementos"][0]["contrato_id"]  # hotelería ve campos completos


def test_periodo_traslapado_responde_409_ya_existe(cliente, fabrica_sesion_pruebas):
    _sembrar_contrato(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    base = {"X-CSRF-Token": csrf}

    r1 = cliente.post(
        "/periodos",
        json={"desde": "2026-12-01", "hasta": "2026-12-31"},
        headers={**base, **_idem()},
    )
    assert r1.status_code == 201
    r2 = cliente.post(
        "/periodos",
        json={"desde": "2026-12-15", "hasta": "2027-01-15"},
        headers={**base, **_idem()},
    )
    assert r2.status_code == 409
    assert r2.json()["error"]["codigo"] == "ya_existe"


def test_abrir_periodo_sin_permiso_responde_403(cliente, fabrica_sesion_pruebas):
    _sembrar_contrato(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria")  # no es líder
    r = cliente.post(
        "/periodos",
        json={"desde": "2026-12-01", "hasta": "2026-12-31"},
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 403
    assert r.json()["error"]["codigo"] == "sin_permiso"


def test_lista_reducida_para_nutricion(cliente, fabrica_sesion_pruebas):
    _sembrar_contrato(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    cliente.post(
        "/periodos",
        json={"desde": "2026-12-01", "hasta": "2026-12-31"},
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    # Nueva sesión como Nutrición: solo nombre, fechas y estado.
    iniciar_sesion(cliente, fabrica_sesion_pruebas, "nutricion")
    r = cliente.get("/periodos")
    assert r.status_code == 200
    elemento = r.json()["elementos"][0]
    assert set(elemento.keys()) == {"id", "nombre", "tipo", "desde", "hasta", "estado"}
    assert "contrato_id" not in elemento


def test_post_sin_idempotency_key_responde_400(cliente, fabrica_sesion_pruebas):
    _sembrar_contrato(fabrica_sesion_pruebas)
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r = cliente.post(
        "/periodos",
        json={"desde": "2026-12-01", "hasta": "2026-12-31"},
        headers={"X-CSRF-Token": csrf},
    )
    assert r.status_code == 400
    assert "Idempotency-Key" in r.json()["error"]["campos"]


def test_validar_fecha_no_en_periodo_aprobado(cliente, fabrica_sesion_pruebas):
    contrato_id = _sembrar_contrato(fabrica_sesion_pruebas)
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
    from sgda.core.errores import Conflicto

    with fabrica_sesion_pruebas() as db:
        # Dentro del periodo aprobado -> 409 periodo_aprobado.
        try:
            servicio.validar_fecha_no_en_periodo_aprobado(db, date(2026, 12, 15))
            raise AssertionError("debió lanzar Conflicto")
        except Conflicto as e:
            assert e.codigo == "periodo_aprobado"
        # Fuera del periodo -> no lanza.
        servicio.validar_fecha_no_en_periodo_aprobado(db, date(2027, 1, 15))


def test_cambiar_estado_periodo_registra_cambio(app_parametros, fabrica_sesion_pruebas):
    # app_parametros siembra los roles/usuarios; tomamos un usuario real para la FK.
    from sgda.modulos.acceso.modelos import Usuario

    with fabrica_sesion_pruebas() as db:
        usuario_id = (
            db.execute(select(Usuario).filter_by(usuario="hoteleria_lider")).scalar_one().id
        )
        c = Contrato(
            numero="X",
            contratista="X",
            nombre="X",
            vigente_desde=date(2026, 12, 1),
            vigente_hasta=date(2030, 7, 31),
            valor_total=0,
            version=1,
        )
        db.add(c)
        db.flush()
        p = Periodo(
            contrato_id=c.id,
            nombre="Diciembre 2026",
            tipo="mensual",
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
            estado="abierto",
            version=1,
        )
        db.add(p)
        db.commit()
        periodo_id = p.id

    with fabrica_sesion_pruebas() as db:
        with db.begin():
            servicio.cambiar_estado_periodo(
                db, periodo_id, "abierto", "cerrando", usuario_id=usuario_id
            )
        p = db.get(Periodo, periodo_id)
        assert p.estado == "cerrando"
        cambios = (
            db.execute(select(CambioPeriodo).filter_by(periodo_id=periodo_id, a_estado="cerrando"))
            .scalars()
            .all()
        )
        assert len(cambios) == 1

    # Transición con estado de origen equivocado -> 409 cambio_concurrente.
    from sgda.core.errores import Conflicto

    with fabrica_sesion_pruebas() as db:
        try:
            with db.begin():
                servicio.cambiar_estado_periodo(
                    db, periodo_id, "abierto", "en_revision", usuario_id=usuario_id
                )
            raise AssertionError("debió lanzar Conflicto")
        except Conflicto as e:
            assert e.codigo == "cambio_concurrente"

    # Transición inválida según el grafo (cerrando -> aprobado no existe) -> 400 datos_invalidos.
    from sgda.core.errores import DatosInvalidos

    with fabrica_sesion_pruebas() as db:
        try:
            with db.begin():
                servicio.cambiar_estado_periodo(db, periodo_id, "cerrando", "aprobado")
            raise AssertionError("debió lanzar DatosInvalidos")
        except DatosInvalidos:
            pass

    # Transición válida con usuario_id=None (cierre automático) y luego nunca salir de aprobado.
    with fabrica_sesion_pruebas() as db:
        with db.begin():
            servicio.cambiar_estado_periodo(db, periodo_id, "cerrando", "en_revision")
        with db.begin():
            servicio.cambiar_estado_periodo(db, periodo_id, "en_revision", "aprobado")
        try:
            with db.begin():
                servicio.cambiar_estado_periodo(db, periodo_id, "aprobado", "abierto")
            raise AssertionError("no se puede salir de aprobado")
        except DatosInvalidos:
            pass


def test_listar_periodos_rol_no_autorizado_responde_403(cliente, fabrica_sesion_pruebas):
    _sembrar_contrato(fabrica_sesion_pruebas)
    iniciar_sesion(cliente, fabrica_sesion_pruebas, "contratista")
    r = cliente.get("/periodos")
    assert r.status_code == 403
    assert r.json()["error"]["codigo"] == "sin_permiso"


def test_abrir_periodo_fuera_de_contrato_responde_400(cliente, fabrica_sesion_pruebas):
    _sembrar_contrato(fabrica_sesion_pruebas)  # 2026-12-01 a 2030-07-31
    csrf = iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria_lider")
    r = cliente.post(
        "/periodos",
        json={"desde": "2026-11-01", "hasta": "2026-11-30"},
        headers={"X-CSRF-Token": csrf, **_idem()},
    )
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == "datos_invalidos"


def test_exigir_periodo_abierto_y_filtro_q(cliente, fabrica_sesion_pruebas):
    from sgda.core.errores import Conflicto

    contrato_id = _sembrar_contrato(fabrica_sesion_pruebas)
    with fabrica_sesion_pruebas() as db:
        db.add_all(
            [
                Periodo(
                    contrato_id=contrato_id,
                    nombre="Diciembre 2026",
                    tipo="mensual",
                    desde=date(2026, 12, 1),
                    hasta=date(2026, 12, 31),
                    estado="cerrando",
                    version=1,
                ),
                Periodo(
                    contrato_id=contrato_id,
                    nombre="Enero 2027",
                    tipo="mensual",
                    desde=date(2027, 1, 1),
                    hasta=date(2027, 1, 31),
                    estado="en_revision",
                    version=1,
                ),
                Periodo(
                    contrato_id=contrato_id,
                    nombre="Febrero 2027",
                    tipo="mensual",
                    desde=date(2027, 2, 1),
                    hasta=date(2027, 2, 28),
                    estado="abierto",
                    version=1,
                ),
            ]
        )
        db.commit()

    with fabrica_sesion_pruebas() as db:
        servicio.exigir_periodo_abierto(db, date(2027, 2, 15))
        servicio.exigir_periodo_abierto(db, date(2027, 3, 10))  # sin periodo
        for fecha_p, codigo in [
            (date(2026, 12, 15), "tarea_en_curso"),
            (date(2027, 1, 15), "periodo_en_revision"),
        ]:
            try:
                servicio.exigir_periodo_abierto(db, fecha_p)
                raise AssertionError(f"debió lanzar {codigo}")
            except Conflicto as e:
                assert e.codigo == codigo

    iniciar_sesion(cliente, fabrica_sesion_pruebas, "hoteleria")
    r_q = cliente.get("/periodos?q=Ene")
    assert r_q.status_code == 200
    assert [p["nombre"] for p in r_q.json()["elementos"]] == ["Enero 2027"]

    r_bad = cliente.get("/periodos?desde=2027-02-01&hasta=2027-01-01")
    assert r_bad.status_code == 400
    assert r_bad.json()["error"]["codigo"] == "datos_invalidos"

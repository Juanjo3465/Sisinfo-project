"""Pruebas de integración de T1: detalle de periodo, cierre manual/automático y cruce.

Contra MySQL 8. Se omiten si `SGDA_TEST_BD_URL` no está definido (conftest raíz).
"""

from __future__ import annotations

from datetime import date

from sgda.core import trabajos
from sgda.modulos.cierre import puertos, servicio
from sgda.modulos.cierre.repositorio import conteo_novedades_abiertas


class _PuertoMedicosFalso:
    """Doble del puerto de médicos (P7): reporta una comida de cada clase."""

    def comidas_sin_marcacion(self, db, periodo_id):
        # comida_medico_id None: no sembramos comidas (P7 no está); la clave usa la fecha.
        return [
            {
                "comida_medico_id": None,
                "fecha_servicio": date(2026, 11, 10),
                "franja_id": None,
                "medico_id": None,
                "servicio_id": None,
                "que_paso": "Comida sin marcación biométrica.",
                "valor_en_juego": 0,
            }
        ]

    def comidas_fuera_de_convenio(self, db, periodo_id):
        return []

    def comidas_sobre_limite(self, db, periodo_id):
        return []


class _TrabajoFalso:
    def __init__(self, periodo_id, trabajo_id=1):
        self.id = trabajo_id
        self.datos = {"periodo_id": periodo_id}
        self.punto_control = None


# --- GET /periodos/{id} ---------------------------------------------------------


def test_detalle_periodo_hoteleria_200(cliente, app_cierre, sesion_de):
    _app, ids, _f = app_cierre
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = cliente.get(f"/api/v1/periodos/{ids['periodo_revision']}", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["estado"] == "en_revision"
    assert cuerpo["novedades_abiertas"]["total"] == 0
    assert cuerpo["listo_para_aprobar"] is True
    assert cuerpo["cargas_tardias"] == []
    assert cuerpo["fuentes"] == []  # [API 12]: fuentes con su última carga


def test_detalle_periodo_otro_rol_403(cliente, app_cierre, sesion_de):
    """Solo Hotelería ve el detalle [API 12]: otro rol recibe 403, como en P8."""
    _app, ids, _f = app_cierre
    csrf = sesion_de(cliente, ids["usuarios"]["nutricion"])
    r = cliente.get(f"/api/v1/periodos/{ids['periodo_revision']}", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 403


# --- POST /periodos/{id}/cerrar -------------------------------------------------


def _cerrar(cliente, periodo_id, csrf, key="cierre-t1-clave-0001"):
    return cliente.post(
        f"/api/v1/periodos/{periodo_id}/cerrar",
        json={"justificacion": "Cierre anticipado por fin de contrato."},
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": key},
    )


def test_cerrar_manual_202_y_queda_cerrando(cliente, app_cierre, sesion_de):
    app, ids, fabrica = app_cierre
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = _cerrar(cliente, ids["periodo_abierto"], csrf)
    assert r.status_code == 202, r.text
    assert r.json()["trabajo"]["tipo"] == "cruzar_periodo"
    from sgda.modulos.parametros import servicio as parametros

    with fabrica() as db:
        p = parametros.obtener_periodo(db, ids["periodo_abierto"])
        assert p.estado == "cerrando"
        assert p.cierre_forma == "manual"
        assert p.cerrado_por == ids["usuarios"]["hoteleria"]
        # El cierre manual queda en la bitácora (antes no se registraba).
        from sqlalchemy import select

        from sgda.modulos.auditoria.modelos import Bitacora

        fila = db.scalars(
            select(Bitacora).where(
                Bitacora.tabla == "periodo", Bitacora.registro_id == ids["periodo_abierto"]
            )
        ).one()
        assert (fila.accion, fila.usuario_id) == ("cerrar", ids["usuarios"]["hoteleria"])


def test_cerrar_sin_permiso_403(cliente, app_cierre, sesion_de):
    _app, ids, _f = app_cierre
    csrf = sesion_de(cliente, ids["usuarios"]["nutricion"])
    r = _cerrar(cliente, ids["periodo_abierto"], csrf)
    assert r.status_code == 403


def test_cerrar_con_carga_aplicando_409(cliente, app_cierre, sesion_de, monkeypatch):
    _app, ids, _f = app_cierre
    monkeypatch.setattr(
        "sgda.modulos.cierre.servicio.cargas.hay_cargas_aplicando", lambda db, pid: True
    )
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = _cerrar(cliente, ids["periodo_abierto"], csrf)
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == "tarea_en_curso"


def test_cerrar_periodo_en_revision_no_abierto(cliente, app_cierre, sesion_de):
    _app, ids, _f = app_cierre
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = _cerrar(cliente, ids["periodo_revision"], csrf)
    # No está 'abierto': cambiar_estado_periodo detecta el estado distinto (409).
    assert r.status_code == 409


# --- Cruce idempotente ----------------------------------------------------------


def test_cruce_idempotente_no_duplica(app_cierre, monkeypatch):
    app, ids, fabrica = app_cierre
    monkeypatch.setattr(trabajos, "FabricaSesion", fabrica, raising=False)
    puertos.registrar_puerto_medicos(_PuertoMedicosFalso())
    try:
        # Primero el periodo abierto pasa a cerrando (requisito del cruce).
        from sgda.modulos.parametros import servicio as parametros

        with fabrica() as db, db.begin():
            parametros.cambiar_estado_periodo(db, ids["periodo_abierto"], "abierto", "cerrando")
        trabajo = _TrabajoFalso(ids["periodo_abierto"])
        with fabrica() as db:
            r1 = servicio.cruzar_periodo(db, trabajo, "yo")
        with fabrica() as db:
            r2 = servicio.cruzar_periodo(db, trabajo, "yo")
        assert r1["novedades_creadas"] == 1
        assert r2["novedades_creadas"] == 0  # idempotente: no duplica
        with fabrica() as db:
            total, por_tipo = conteo_novedades_abiertas(db, ids["periodo_abierto"])
        assert total == 1
        assert por_tipo.get("diferencia_biometrico") == 1
        with fabrica() as db:
            p = parametros.obtener_periodo(db, ids["periodo_abierto"])
            assert p.estado == "en_revision"
    finally:
        puertos.registrar_puerto_medicos(None)


def test_cruce_por_lotes_guarda_punto_control_y_reanuda(app_cierre, monkeypatch):
    """El cruce procesa por lotes, actualiza avance y punto de control y se puede reanudar."""
    _app, ids, fabrica = app_cierre
    monkeypatch.setattr(trabajos, "FabricaSesion", fabrica, raising=False)
    monkeypatch.setattr(servicio, "LOTE_CRUCE", 2)

    class _PuertoLotes:
        def comidas_sin_marcacion(self, db, periodo_id):
            return [
                {
                    "comida_medico_id": None,
                    "fecha_servicio": date(2026, 11, dia),
                    "franja_id": None,
                    "medico_id": None,
                    "servicio_id": None,
                    "que_paso": f"Sin marcación día {dia}.",
                    "valor_en_juego": 0,
                }
                for dia in (1, 2, 3, 4, 5)
            ]

        def comidas_fuera_de_convenio(self, db, periodo_id):
            return []

        def comidas_sobre_limite(self, db, periodo_id):
            return []

    from sgda.core.modelos import Trabajo
    from sgda.modulos.parametros import servicio as parametros

    puertos.registrar_puerto_medicos(_PuertoLotes())
    try:
        with fabrica() as db, db.begin():
            parametros.cambiar_estado_periodo(db, ids["periodo_abierto"], "abierto", "cerrando")
            t = trabajos.encolar(db, "cruzar_periodo", {"periodo_id": ids["periodo_abierto"]})
            trabajo_id = t.id
        # Simula reanudación desde el lote 1 (procesadas=2): crea las 3 restantes.
        trabajo = _TrabajoFalso(ids["periodo_abierto"], trabajo_id=trabajo_id)
        trabajo.punto_control = {"procesadas": 2}
        with fabrica() as db:
            res = servicio.cruzar_periodo(db, trabajo, "yo")
        assert res["novedades_creadas"] == 3
        with fabrica() as db:
            fila = db.get(Trabajo, trabajo_id)
            assert (fila.avance_hechas, fila.avance_total) == (5, 5)
            assert fila.punto_control == {"procesadas": 5}
    finally:
        puertos.registrar_puerto_medicos(None)


# --- Cierre automático ----------------------------------------------------------


def test_cerrar_periodos_vencidos_solo_vencidos(app_cierre, monkeypatch):
    _app, ids, fabrica = app_cierre
    from datetime import datetime

    from sgda.modulos.parametros import servicio as parametros

    # El 1 dic 2026, Noviembre (hasta 30 nov) ya venció; se cierra solo.
    ahora = datetime(2026, 12, 1, 5, 10)
    cerrados = servicio.cerrar_periodos_vencidos(ahora=ahora)
    assert cerrados == 1
    with fabrica() as db:
        p = parametros.obtener_periodo(db, ids["periodo_abierto"])
        assert p.estado == "cerrando"
        assert p.cierre_forma == "automatico"


def test_cerrar_periodos_vencidos_no_cierra_futuros(app_cierre, monkeypatch):
    _app, ids, fabrica = app_cierre
    from datetime import datetime

    from sgda.modulos.parametros import servicio as parametros

    # El 15 nov 2026, Noviembre aún no vence: no se cierra.
    ahora = datetime(2026, 11, 15, 5, 10)
    cerrados = servicio.cerrar_periodos_vencidos(ahora=ahora)
    assert cerrados == 0
    with fabrica() as db:
        p = parametros.obtener_periodo(db, ids["periodo_abierto"])
        assert p.estado == "abierto"

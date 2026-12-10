"""Pruebas de integración de T2: bandeja de novedades, detalle, seguimientos y
manejadores de eventos operativos. Contra MySQL 8."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sgda.modulos.cierre import dominio, servicio
from sgda.modulos.cierre.modelos import Novedad, NovedadDestino


def _sembrar_novedad(
    fabrica,
    periodo_id,
    tipo,
    *,
    clave,
    estado="abierta",
    fecha=None,
    paciente_id=None,
    franja_id=None,
):
    """Crea una novedad con sus destinos canónicos y devuelve su id."""
    with fabrica() as db, db.begin():
        n = Novedad(
            periodo_id=periodo_id,
            tipo=tipo,
            momento=dominio.MOMENTO_POR_TIPO[tipo],
            clave=clave,
            origen=dominio.ORIGEN_POR_TIPO[tipo],
            fecha_servicio=fecha or date(2026, 10, 10),
            paciente_id=paciente_id,
            franja_id=franja_id,
            que_paso="Algo pasó.",
            registros_afectados=1,
            valor_en_juego=Decimal("18400.00"),
            estado=estado,
            detectada_en=date(2026, 10, 11),
        )
        db.add(n)
        db.flush()
        for rol in dominio.destinos_de(tipo):
            db.add(NovedadDestino(novedad_id=n.id, rol_codigo=rol))
        return n.id


# --- Bandeja: aislamiento por rol (CL-11) ---------------------------------------


def test_bandeja_filtra_por_rol(cliente, app_cierre, sesion_de):
    _app, ids, fabrica = app_cierre
    per = ids["periodo_revision"]
    _sembrar_novedad(fabrica, per, "no_elaborada", clave="k-noelab")  # nutricion, hoteleria
    _sembrar_novedad(fabrica, per, "comida_sin_convenio", clave="k-sinconv")  # docencia, hot

    # Docencia ve la de convenio, no la de no_elaborada.
    csrf = sesion_de(cliente, ids["usuarios"]["docencia"])
    r = cliente.get("/api/v1/novedades", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    tipos = {e["tipo"] for e in r.json()["elementos"]}
    assert tipos == {"comida_sin_convenio"}

    # Hotelería ve ambas.
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = cliente.get("/api/v1/novedades", headers={"X-CSRF-Token": csrf})
    tipos = {e["tipo"] for e in r.json()["elementos"]}
    assert tipos == {"no_elaborada", "comida_sin_convenio"}


def test_bandeja_admin_ti_sin_novedades_403(cliente, app_cierre, sesion_de):
    _app, ids, _f = app_cierre
    csrf = sesion_de(cliente, ids["usuarios"]["admin_ti"])
    r = cliente.get("/api/v1/novedades", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 403


def test_bandeja_filtro_no_permitido_400(cliente, app_cierre, sesion_de):
    _app, ids, _f = app_cierre
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = cliente.get("/api/v1/novedades?inventado=1", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == "filtro_no_permitido"


# --- Detalle y seguimiento ------------------------------------------------------


def test_detalle_novedad_rol_no_destino_403(cliente, app_cierre, sesion_de):
    _app, ids, fabrica = app_cierre
    nid = _sembrar_novedad(fabrica, ids["periodo_revision"], "no_elaborada", clave="k1")
    # Docencia NO es destino de no_elaborada.
    csrf = sesion_de(cliente, ids["usuarios"]["docencia"])
    r = cliente.get(f"/api/v1/novedades/{nid}", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 403


def test_detalle_y_seguimiento(cliente, app_cierre, sesion_de):
    _app, ids, fabrica = app_cierre
    nid = _sembrar_novedad(fabrica, ids["periodo_revision"], "no_elaborada", clave="k2")
    csrf = sesion_de(cliente, ids["usuarios"]["nutricion"])
    r = cliente.get(f"/api/v1/novedades/{nid}", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 200, r.text
    assert r.json()["tipo"] == "no_elaborada"
    assert r.json()["seguimientos"] == []

    r = cliente.post(
        f"/api/v1/novedades/{nid}/seguimientos",
        json={"descripcion": "Lo revisé con la central."},
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "seg-t2-clave-00001"},
    )
    assert r.status_code == 201, r.text

    r = cliente.get(f"/api/v1/novedades/{nid}", headers={"X-CSRF-Token": csrf})
    seg = r.json()["seguimientos"]
    assert len(seg) == 1
    assert seg[0]["descripcion"] == "Lo revisé con la central."
    assert seg[0]["usuario"] == "Usuario nutricion"


# --- Manejadores de eventos -----------------------------------------------------


def test_autocierre_muchas_peticiones(app_cierre):
    _app, ids, fabrica = app_cierre
    per = ids["periodo_revision"]
    franja_id = ids["franja_id"]
    fecha = date(2026, 10, 10)
    clave = dominio.clave_novedad(dominio.TIPO_MUCHAS_PETICIONES, fecha, franja_id, 55)
    nid = _sembrar_novedad(
        fabrica, per, "muchas_peticiones", clave=clave, fecha=fecha, franja_id=franja_id
    )

    class _PuertoPacientesFalso:
        def supera_umbral_muchas_peticiones(self, db, paciente_id, f, franja_id):
            return False  # bajó del umbral S-14

    from sgda.modulos.cierre import operativas, puertos

    puertos.registrar_puerto_pacientes(_PuertoPacientesFalso())
    try:
        with fabrica() as db, db.begin():
            operativas.al_peticion_cancelada(
                db,
                {
                    "paciente_id": 55,
                    "fecha": "2026-10-10",
                    "franja_id": franja_id,
                    "es_dieta": False,
                },
            )
        with fabrica() as db:
            n = db.get(Novedad, nid)
            assert n.estado == "cerrada"
    finally:
        puertos.registrar_puerto_pacientes(None)


def test_datos_tardios_encola_revision_idempotente(app_cierre):
    _app, ids, fabrica = app_cierre
    from sqlalchemy import func, select

    from sgda.core.modelos import Trabajo

    per = ids["periodo_revision"]
    with fabrica() as db, db.begin():
        servicio.al_datos_tardios_incluidos(db, {"periodo_id": per, "carga_id": 9})
    # Segunda vez: ya hay una revisión pendiente, no debe encolar otra.
    with fabrica() as db, db.begin():
        servicio.al_datos_tardios_incluidos(db, {"periodo_id": per, "carga_id": 9})
    with fabrica() as db:
        n = db.scalar(
            select(func.count()).select_from(Trabajo).where(Trabajo.tipo == "revisar_periodo")
        )
    assert n == 1

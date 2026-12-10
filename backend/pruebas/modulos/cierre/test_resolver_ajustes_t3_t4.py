"""Pruebas de integración T3/T4: cerrar muchas_peticiones, resolver novedades,
ajustes (S-26) y aprobación del periodo. Contra MySQL 8."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sgda.modulos.cierre import dominio, servicio
from sgda.modulos.cierre.modelos import Ajuste, Novedad, NovedadDestino

_KEY = "cierre-t34-clave-00001"


class _TrabajoFalso:
    def __init__(self, periodo_id, carga_id=140):
        self.id = 1
        self.datos = {"periodo_id": periodo_id, "carga_id": carga_id}
        self.punto_control = None


def _sembrar(fabrica, periodo_id, tipo, *, clave, estado="abierta"):
    with fabrica() as db, db.begin():
        n = Novedad(
            periodo_id=periodo_id,
            tipo=tipo,
            momento=dominio.MOMENTO_POR_TIPO[tipo],
            clave=clave,
            origen=dominio.ORIGEN_POR_TIPO[tipo],
            fecha_servicio=date(2026, 10, 10),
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


# --- Cerrar muchas_peticiones (T3) ----------------------------------------------


def test_cerrar_muchas_peticiones_nutricion(cliente, app_cierre, sesion_de):
    _a, ids, fabrica = app_cierre
    nid = _sembrar(fabrica, ids["periodo_revision"], "muchas_peticiones", clave="mp1")
    csrf = sesion_de(cliente, ids["usuarios"]["nutricion"])
    r = cliente.post(
        f"/api/v1/novedades/{nid}/cerrar",
        json={"observacion": "Se mantienen las peticiones."},
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": _KEY},
    )
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "cerrada"


def test_cerrar_muchas_peticiones_hoteleria_sin_permiso_403(cliente, app_cierre, sesion_de):
    _a, ids, fabrica = app_cierre
    nid = _sembrar(fabrica, ids["periodo_revision"], "muchas_peticiones", clave="mp2")
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = cliente.post(
        f"/api/v1/novedades/{nid}/cerrar",
        json={"observacion": "x"},
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": _KEY},
    )
    assert r.status_code == 403


# --- Resolver (T3), matriz CL-03 ------------------------------------------------


def _resolver(cliente, nid, csrf, body, key=_KEY):
    return cliente.post(
        f"/api/v1/novedades/{nid}/resolver",
        json=body,
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": key},
    )


def test_resolver_informativa_ok(cliente, app_cierre, sesion_de):
    _a, ids, fabrica = app_cierre
    nid = _sembrar(fabrica, ids["periodo_revision"], "no_elaborada", clave="r1")
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = _resolver(cliente, nid, csrf, {"resultado": "informativa", "observacion": "No se liquida."})
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "cerrada"


def test_resolver_resultado_invalido_para_tipo_400(cliente, app_cierre, sesion_de):
    _a, ids, fabrica = app_cierre
    nid = _sembrar(fabrica, ids["periodo_revision"], "no_elaborada", clave="r2")
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = _resolver(cliente, nid, csrf, {"resultado": "se_paga", "observacion": "x"})
    assert r.status_code == 400


def test_resolver_ya_resuelta_409(cliente, app_cierre, sesion_de):
    _a, ids, fabrica = app_cierre
    nid = _sembrar(
        fabrica, ids["periodo_revision"], "no_entregada", clave="r3", estado="resuelta_no_se_paga"
    )
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = _resolver(cliente, nid, csrf, {"resultado": "se_paga", "observacion": "x"})
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == "ya_enviado"


def test_resolver_ya_resuelta_409_dice_quien_la_resolvio(cliente, app_cierre, sesion_de):
    """CL-04: el 409 nombra a quien la resolvió y cuándo, no a quien vuelve a intentarlo."""
    from datetime import datetime

    _a, ids, fabrica = app_cierre
    nid = _sembrar(
        fabrica, ids["periodo_revision"], "no_entregada", clave="r3b", estado="resuelta_se_paga"
    )
    with fabrica() as db, db.begin():
        novedad = db.get(Novedad, nid)
        novedad.resuelta_por = ids["usuarios"]["nutricion"]
        novedad.resuelta_en = datetime(2026, 10, 12, 17, 48)  # 12:48 en Bogotá
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = _resolver(cliente, nid, csrf, {"resultado": "se_paga", "observacion": "x"})
    assert r.status_code == 409
    assert r.json()["error"]["mensaje"] == (
        "La novedad ya fue resuelta por Usuario nutricion a las 12:48."
    )


def test_resolver_biometrico_se_paga_exige_ajuste_400(cliente, app_cierre, sesion_de):
    _a, ids, fabrica = app_cierre
    nid = _sembrar(fabrica, ids["periodo_revision"], "diferencia_biometrico", clave="r4")
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = _resolver(cliente, nid, csrf, {"resultado": "se_paga", "observacion": "x"})
    assert r.status_code == 400
    assert "ajuste" in r.json()["error"]["campos"]


def test_resolver_con_ajuste_valor_cierra_ciclo_fk(cliente, app_cierre, sesion_de):
    _a, ids, fabrica = app_cierre
    nid = _sembrar(fabrica, ids["periodo_revision"], "diferencia_biometrico", clave="r5")
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = _resolver(
        cliente,
        nid,
        csrf,
        {
            "resultado": "se_paga",
            "observacion": "Se confirma con ajuste.",
            "ajuste": {
                "accion": "valor",
                "observacion": "Menú médico sin marcación.",
                "concepto": "menu_medico",
                "valor": "7300.00000",
            },
        },
    )
    assert r.status_code == 200, r.text
    ajuste_id = r.json()["ajuste_id"]
    assert ajuste_id is not None
    with fabrica() as db:
        n = db.get(Novedad, nid)
        a = db.get(Ajuste, ajuste_id)
        assert n.estado == "resuelta_se_paga"
        assert n.ajuste_id == ajuste_id
        assert a.novedad_id == nid
        assert a.valor == Decimal("7300.00000")


# --- Ajustes (T4), S-26 ---------------------------------------------------------


def test_ajuste_valor_s26(cliente, app_cierre, sesion_de):
    _a, ids, fabrica = app_cierre
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = cliente.post(
        "/api/v1/ajustes",
        json={
            "periodo_id": ids["periodo_revision"],
            "accion": "valor",
            "observacion": "Monto manual a favor del contratista.",
            "concepto": "otro",
            "valor": "-50000.00000",
        },
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": _KEY},
    )
    assert r.status_code == 201, r.text


def test_ajuste_valor_cero_400(cliente, app_cierre, sesion_de):
    _a, ids, fabrica = app_cierre
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = cliente.post(
        "/api/v1/ajustes",
        json={
            "periodo_id": ids["periodo_revision"],
            "accion": "valor",
            "observacion": "x",
            "concepto": "otro",
            "valor": "0",
        },
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": _KEY},
    )
    assert r.status_code == 400


def test_previsualizar_ajuste_valor(cliente, app_cierre, sesion_de):
    _a, ids, fabrica = app_cierre
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = cliente.post(
        "/api/v1/ajustes/previsualizar",
        json={
            "periodo_id": ids["periodo_revision"],
            "accion": "valor",
            "observacion": "x",
            "concepto": "dieta",
            "valor": "441600.00000",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert r.status_code == 200, r.text
    assert r.json()["valor"] == "441600.00000"


# --- Aprobar (T4), CL-08 --------------------------------------------------------


def test_aprobar_bloqueado_por_novedades_abiertas_409(cliente, app_cierre, sesion_de):
    _a, ids, fabrica = app_cierre
    _sembrar(fabrica, ids["periodo_revision"], "no_elaborada", clave="ap1")
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    r = cliente.post(
        f"/api/v1/periodos/{ids['periodo_revision']}/aprobar",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": _KEY},
    )
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == "novedades_abiertas"


def test_aprobar_exitoso_y_luego_periodo_aprobado(cliente, app_cierre, sesion_de):
    _a, ids, fabrica = app_cierre
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    # Sin novedades abiertas: aprueba.
    r = cliente.post(
        f"/api/v1/periodos/{ids['periodo_revision']}/aprobar",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": _KEY},
    )
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "aprobado"
    # Un ajuste posterior sobre el periodo aprobado: 409 periodo_aprobado.
    r = cliente.post(
        "/api/v1/ajustes",
        json={
            "periodo_id": ids["periodo_revision"],
            "accion": "valor",
            "observacion": "x",
            "concepto": "otro",
            "valor": "100",
        },
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "otra-clave-aprobado-01"},
    )
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == "periodo_aprobado"


# --- revisar_periodo: no pisa resoluciones del líder (CL-09) --------------------


def test_revisar_periodo_no_toca_resueltas_crea_tardia(app_cierre):
    """CL-09: la carga tardía hace que una novedad ya resuelta deje de aplicar. La resuelta
    no se toca y se crea una nueva `:tardia:` para el líder; una abierta que ya no aplica
    se cierra sola (CL-10)."""
    _a, ids, fabrica = app_cierre
    per = ids["periodo_revision"]
    fecha = date(2026, 10, 10)
    resuelta = dominio.clave_novedad(dominio.TIPO_DIFERENCIA_BIOMETRICO, fecha, 1, 10)
    abierta = dominio.clave_novedad(dominio.TIPO_DIFERENCIA_BIOMETRICO, fecha, 2, 20)
    _sembrar(fabrica, per, "diferencia_biometrico", clave=resuelta, estado="resuelta_no_se_paga")
    abierta_id = _sembrar(fabrica, per, "diferencia_biometrico", clave=abierta)

    class _PuertoMedicosFalso:
        # Con la carga tardía ya no hay comidas sin marcación.
        def comidas_sin_marcacion(self, db, periodo_id):
            return []

        def comidas_fuera_de_convenio(self, db, periodo_id):
            return []

        def comidas_sobre_limite(self, db, periodo_id):
            return []

    from sgda.modulos.cierre import puertos

    puertos.registrar_puerto_medicos(_PuertoMedicosFalso())
    try:
        with fabrica() as db:
            resultado = servicio.revisar_periodo(db, _TrabajoFalso(per, carga_id=None), "yo")
        assert (resultado["cerradas"], resultado["contradichas"]) == (1, 1)
        with fabrica() as db:
            from sqlalchemy import func, select

            resueltas = db.scalar(
                select(func.count())
                .select_from(Novedad)
                .where(Novedad.periodo_id == per, Novedad.estado == "resuelta_no_se_paga")
            )
            tardias = db.scalar(
                select(func.count())
                .select_from(Novedad)
                .where(Novedad.periodo_id == per, Novedad.clave.like("%:tardia:%"))
            )
            assert db.get(Novedad, abierta_id).estado == "cerrada"
        assert resueltas == 1
        assert tardias == 1
        # Reiniciable: otra corrida no duplica nada.
        with fabrica() as db:
            otra = servicio.revisar_periodo(db, _TrabajoFalso(per, carga_id=None), "yo")
        assert (otra["creadas"], otra["cerradas"], otra["contradichas"]) == (0, 0, 0)
    finally:
        puertos.registrar_puerto_medicos(None)


def test_listar_ajustes_pagina(cliente, app_cierre, sesion_de):
    """GET /periodos/{id}/ajustes pagina con pagina y tamano [API 12]."""
    _a, ids, _f = app_cierre
    csrf = sesion_de(cliente, ids["usuarios"]["hoteleria"])
    for i in range(3):
        r = cliente.post(
            "/api/v1/ajustes",
            json={
                "periodo_id": ids["periodo_revision"],
                "accion": "valor",
                "observacion": f"Ajuste paginado {i}.",
                "concepto": "otro",
                "valor": f"{(i + 1) * 1000}",
            },
            headers={"X-CSRF-Token": csrf, "Idempotency-Key": f"pag-ajuste-000{i}"},
        )
        assert r.status_code == 201, r.text
    p1 = cliente.get(
        f"/api/v1/periodos/{ids['periodo_revision']}/ajustes?pagina=1&tamano=2",
        headers={"X-CSRF-Token": csrf},
    )
    assert p1.status_code == 200, p1.text
    d1 = p1.json()
    assert (d1["total"], d1["pagina"], d1["tamano"], len(d1["elementos"])) == (3, 1, 2, 2)
    p2 = cliente.get(
        f"/api/v1/periodos/{ids['periodo_revision']}/ajustes?pagina=2&tamano=2",
        headers={"X-CSRF-Token": csrf},
    )
    assert p2.status_code == 200, p2.text
    d2 = p2.json()
    assert (d2["total"], d2["pagina"], d2["tamano"], len(d2["elementos"])) == (3, 2, 2, 1)

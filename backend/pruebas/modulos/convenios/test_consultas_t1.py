"""Pruebas de integración contra MySQL 8 para T1 de P6 (`GET /convenios*`,
`/servicios-medicos`, `/festivos`) y verificación `EXPLAIN` [guía P6 T1], [API 10]."""

from __future__ import annotations

from datetime import date, datetime

from fastapi.testclient import TestClient
from sqlalchemy import text

from sgda.modulos.convenios import servicio as convenios_servicio
from sgda.modulos.convenios.modelos import (
    CambioConvenio,
    Convenio,
    CupoComida,
    FechaEspecial,
    Festivo,
    Medico,
    ServicioMedico,
)


def _sembrar_datos_t1(fabrica_sesion_pruebas, ids: dict) -> dict:
    franjas = ids["franjas"]
    with fabrica_sesion_pruebas() as db:
        s_endo = ServicioMedico(nombre="ENDOCRINOLOGÍA")
        s_ped = ServicioMedico(nombre="PEDIATRÍA")
        db.add_all([s_endo, s_ped])
        db.flush()

        m1 = Medico(documento="0010987654", nombre_completo="CARLOS ALBERTO GÓMEZ")
        m2 = Medico(documento="1020304050", nombre_completo="LAURA PATRICIA DÍAZ")
        db.add_all([m1, m2])
        db.flush()

        c1 = Convenio(
            medico_id=m1.id,
            mes=date(2026, 6, 1),
            servicio_medico_id=s_endo.id,
            tipo_menu="normal",
            observaciones="Turno diurno",
            estado="vigente",
        )
        c2 = Convenio(
            medico_id=m2.id,
            mes=date(2026, 6, 1),
            servicio_medico_id=s_ped.id,
            tipo_menu="vegetariano",
            observaciones=None,
            estado="terminado",
        )
        db.add_all([c1, c2])
        db.flush()

        db.add_all(
            [
                CupoComida(convenio_id=c1.id, franja_id=franjas["Desayuno"], cantidad=20),
                CupoComida(convenio_id=c1.id, franja_id=franjas["Almuerzo"], cantidad=20),
                CupoComida(convenio_id=c2.id, franja_id=franjas["Almuerzo"], cantidad=15),
                FechaEspecial(
                    convenio_id=c1.id, fecha=date(2026, 6, 6), franja_id=franjas["Almuerzo"]
                ),
                FechaEspecial(
                    convenio_id=c1.id, fecha=date(2026, 6, 8), franja_id=franjas["Almuerzo"]
                ),
            ]
        )

        ch1 = CambioConvenio(
            convenio_id=c1.id,
            en=datetime(2026, 6, 1, 14, 0, 0),
            cambio="creado",
            antes=None,
            despues={"estado": "vigente", "tipo_menu": "normal"},
            origen="excel",
            usuario_id=ids["docencia"],
            motivo=None,
        )
        ch2 = CambioConvenio(
            convenio_id=c2.id,
            en=datetime(2026, 6, 5, 16, 30, 0),
            cambio="terminado",
            antes={"estado": "vigente"},
            despues={"estado": "terminado"},
            origen="formulario",
            usuario_id=ids["docencia_lider"],
            motivo="Finalizó rotación",
        )
        db.add_all([ch1, ch2])

        db.add_all(
            [
                Festivo(
                    fecha=date(2026, 6, 8),
                    nombre="Corpus Christi",
                    activo=True,
                    registrado_por=ids["docencia_lider"],
                    registrado_en=datetime(2026, 1, 2, 12, 0, 0),
                ),
                Festivo(
                    fecha=date(2026, 6, 15),
                    nombre="Sagrado Corazón",
                    activo=True,
                    registrado_por=ids["docencia_lider"],
                    registrado_en=datetime(2026, 1, 2, 12, 0, 0),
                ),
                Festivo(
                    fecha=date(2026, 6, 22),
                    nombre="Festivo erróneo deshabilitado",
                    activo=False,
                    registrado_por=ids["docencia_lider"],
                    registrado_en=datetime(2026, 1, 2, 12, 0, 0),
                ),
            ]
        )
        db.commit()
        return {
            "s_endo": s_endo.id,
            "s_ped": s_ped.id,
            "m1": m1.id,
            "m2": m2.id,
            "c1": c1.id,
            "c2": c2.id,
        }


def test_listar_convenios_filtros_permisos_y_gancho_d1(
    app_convenios,
    fabrica_sesion_pruebas,
    cliente_docencia,
    cliente_hoteleria,
    cliente_nutricion,
):
    app, ids = app_convenios
    datos = _sembrar_datos_t1(fabrica_sesion_pruebas, ids)

    # Sin sesión -> 401
    anon = TestClient(app)
    assert anon.get("/api/v1/convenios?mes=2026-06").status_code == 401

    # Rol sin permiso (nutricion) -> 403
    assert cliente_nutricion.get("/api/v1/convenios?mes=2026-06").status_code == 403

    # Filtro desconocido -> 400 filtro_no_permitido
    r_bad = cliente_docencia.get("/api/v1/convenios?mes=2026-06&desconocido=1")
    assert r_bad.status_code == 400
    assert r_bad.json()["error"]["codigo"] == "filtro_no_permitido"

    # Mes inválido -> 400 datos_invalidos
    r_mes = cliente_docencia.get("/api/v1/convenios?mes=2026-99")
    assert r_mes.status_code == 400

    # Lectura válida por Docencia y Hotelería (por defecto usadas == 0 sin P7)
    r_doc = cliente_docencia.get("/api/v1/convenios?mes=2026-06")
    assert r_doc.status_code == 200
    cuerpo = r_doc.json()
    assert cuerpo["total"] == 2
    assert len(cuerpo["elementos"]) == 2
    primero = cuerpo["elementos"][0]
    assert primero["medico"]["documento"] == "0010987654"
    assert primero["servicio_medico"]["nombre"] == "ENDOCRINOLOGÍA"
    assert len(primero["fechas_especiales"]) == 2
    assert all(c["usadas"] == 0 for c in primero["cupos"])

    assert cliente_hoteleria.get("/api/v1/convenios?mes=2026-06").status_code == 200

    # Filtros válidos: estado, tipo_menu, servicio_medico_id, q por documento
    r_vig = cliente_docencia.get(
        f"/api/v1/convenios?mes=2026-06&estado=vigente&tipo_menu=normal&servicio_medico_id={datos['s_endo']}"
    )
    assert r_vig.status_code == 200
    assert r_vig.json()["total"] == 1

    # Filtro q según [API 1.5]: vacío se ignora; numérico es exacto; texto es prefijo
    assert cliente_docencia.get("/api/v1/convenios?mes=2026-06&q=%20%20%20").json()["total"] == 2

    r_q = cliente_docencia.get("/api/v1/convenios?mes=2026-06&q=0010987654")
    assert r_q.status_code == 200
    assert r_q.json()["total"] == 1
    assert r_q.json()["elementos"][0]["id"] == datos["c1"]
    assert cliente_docencia.get("/api/v1/convenios?mes=2026-06&q=10987").json()["total"] == 0

    assert cliente_docencia.get("/api/v1/convenios?mes=2026-06&q=CARLOS").json()["total"] == 1
    assert cliente_docencia.get("/api/v1/convenios?mes=2026-06&q=ALBERTO").json()["total"] == 0

    # Gancho D1 registrado por P7 devuelve las comidas usadas en lote.
    franja_almuerzo = ids["franjas"]["Almuerzo"]
    convenios_servicio.registrar_proveedor_uso_comidas(
        lambda db, mes, medico_ids: {datos["m1"]: {franja_almuerzo: 7}}
    )
    r_con_uso = cliente_docencia.get("/api/v1/convenios?mes=2026-06&estado=vigente")
    assert r_con_uso.status_code == 200
    cupos_c1 = {c["franja_id"]: c["usadas"] for c in r_con_uso.json()["elementos"][0]["cupos"]}
    assert cupos_c1[franja_almuerzo] == 7


def test_obtener_convenio_detalle_y_404(
    app_convenios,
    fabrica_sesion_pruebas,
    cliente_docencia,
    cliente_hoteleria,
    cliente_nutricion,
):
    _, ids = app_convenios
    datos = _sembrar_datos_t1(fabrica_sesion_pruebas, ids)

    assert cliente_nutricion.get(f"/api/v1/convenios/{datos['c1']}").status_code == 403
    assert cliente_docencia.get("/api/v1/convenios/999999").status_code == 404

    r = cliente_hoteleria.get(f"/api/v1/convenios/{datos['c1']}")
    assert r.status_code == 200
    detalle = r.json()
    assert detalle["id"] == datos["c1"]
    assert detalle["mes"] == "2026-06"
    assert len(detalle["cupos"]) == 2
    assert len(detalle["fechas_especiales"]) == 2
    assert len(detalle["cambios"]) == 1
    assert detalle["cambios"][0]["cambio"] == "creado"
    assert detalle["cambios"][0]["en"].endswith("Z")
    assert detalle["cambios"][0]["usuario_nombre"] == "Carlos Méndez"


def test_listar_cambios_solo_docencia_y_filtros(
    app_convenios,
    fabrica_sesion_pruebas,
    cliente_docencia,
    cliente_hoteleria,
    cliente_nutricion,
):
    _, ids = app_convenios
    _sembrar_datos_t1(fabrica_sesion_pruebas, ids)

    # Solo Docencia puede consultar /convenios/cambios [API 10]
    assert (
        cliente_hoteleria.get(
            "/api/v1/convenios/cambios?desde=2026-06-01&hasta=2026-06-10"
        ).status_code
        == 403
    )
    assert (
        cliente_nutricion.get(
            "/api/v1/convenios/cambios?desde=2026-06-01&hasta=2026-06-10"
        ).status_code
        == 403
    )

    # Filtro desconocido -> 400
    assert (
        cliente_docencia.get(
            "/api/v1/convenios/cambios?desde=2026-06-01&hasta=2026-06-10&extra=1"
        ).status_code
        == 400
    )

    # Rango mayor a 93 días -> 400 rango_invalido
    r_rango = cliente_docencia.get("/api/v1/convenios/cambios?desde=2026-01-01&hasta=2026-06-30")
    assert r_rango.status_code == 400
    assert r_rango.json()["error"]["codigo"] == "rango_invalido"

    r = cliente_docencia.get(
        "/api/v1/convenios/cambios?desde=2026-06-01&hasta=2026-06-10&origen=formulario&cambio=terminado&mes=2026-06&q=LAURA"
    )
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["total"] == 1
    assert cuerpo["elementos"][0]["motivo"] == "Finalizó rotación"
    assert cuerpo["elementos"][0]["medico"]["documento"] == "1020304050"


def test_servicios_medicos_y_festivos(
    app_convenios,
    fabrica_sesion_pruebas,
    cliente_docencia,
    cliente_hoteleria,
    cliente_nutricion,
):
    _, ids = app_convenios
    _sembrar_datos_t1(fabrica_sesion_pruebas, ids)

    assert cliente_nutricion.get("/api/v1/servicios-medicos").status_code == 403
    r_srv = cliente_hoteleria.get("/api/v1/servicios-medicos")
    assert r_srv.status_code == 200
    assert [s["nombre"] for s in r_srv.json()["elementos"]] == [
        "ENDOCRINOLOGÍA",
        "PEDIATRÍA",
    ]

    assert cliente_nutricion.get("/api/v1/festivos?anio=2026").status_code == 403
    assert cliente_docencia.get("/api/v1/festivos?anio=2026&otro=1").status_code == 400

    # Por defecto solo activos (D3: deshabilitados excluidos)
    r_fest = cliente_docencia.get("/api/v1/festivos?anio=2026")
    assert r_fest.status_code == 200
    assert [f["fecha"] for f in r_fest.json()["elementos"]] == ["2026-06-08", "2026-06-15"]
    assert all(f["activo"] is True for f in r_fest.json()["elementos"])

    # Con incluir_inactivos=true aparecen todos
    r_todos = cliente_hoteleria.get("/api/v1/festivos?anio=2026&incluir_inactivos=true")
    assert r_todos.status_code == 200
    assert len(r_todos.json()["elementos"]) == 3


def test_explain_indices_convenios(app_convenios, fabrica_sesion_pruebas):
    """Verifica con EXPLAIN en MySQL 8 que las consultas principales disponen de los
    índices definidos en [MD 10] (`mes_estado`, `fecha`, `convenio_en`)."""
    _, ids = app_convenios
    datos = _sembrar_datos_t1(fabrica_sesion_pruebas, ids)

    with fabrica_sesion_pruebas() as db:
        exp_conv = (
            db.execute(
                text("EXPLAIN SELECT * FROM convenio WHERE mes = :mes AND estado = 'vigente'"),
                {"mes": date(2026, 6, 1)},
            )
            .mappings()
            .all()
        )
        assert any("mes_estado" in (row["possible_keys"] or "") for row in exp_conv)

        exp_fe = (
            db.execute(
                text("EXPLAIN SELECT * FROM fecha_especial WHERE fecha = :fecha"),
                {"fecha": date(2026, 6, 6)},
            )
            .mappings()
            .all()
        )
        assert any("fecha" in (row["possible_keys"] or "") for row in exp_fe)

        exp_ch = (
            db.execute(
                text(
                    "EXPLAIN SELECT * FROM cambio_convenio "
                    "WHERE convenio_id = :cid ORDER BY en DESC"
                ),
                {"cid": datos["c1"]},
            )
            .mappings()
            .all()
        )
        assert any("convenio_en" in (row["possible_keys"] or "") for row in exp_ch)

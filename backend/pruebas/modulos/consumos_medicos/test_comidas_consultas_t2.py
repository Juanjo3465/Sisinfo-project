"""Pruebas de integración contra MySQL 8 para T2 de P7 [guía P7 T2], [API 11].

Cubre:
- `POST /comidas-medicos`: todos los `estado_convenio` (`dentro`, `sobre_limite`,
  `fuera_de_fecha`, `sin_convenio`), `liquidable` generado en MySQL al enlazar marcación
  previa (CL-02), `menu_de_convenio` (S-06, S-40), `400` franja de pacientes (S-08),
  `409 ya_existe` con registrador, `409 periodo_en_revision` / `periodo_aprobado` /
  `tarea_en_curso` (CL-08), idempotencia y evento `comida_registrada` sin PII.
- `PATCH /comidas-medicos/{id}`: `409 cambio_concurrente` por `version`, `cambio_comida`
  por campo, recálculo y reenlazado de marcación al cambiar fecha/franja (CL-09).
- `GET /medicos?q=`, `GET /comidas-medicos`, `GET /comidas-medicos/{id}`,
  `GET /medicos/{id}/comidas` (Hotelería y Docencia), `GET /marcaciones`,
  filtros desconocidos → `400 filtro_no_permitido`, permisos `403`, y `EXPLAIN` sobre
  los índices `(fecha, franja_id)`, `(medico_id, fecha)` y `(fecha, medico_id)`.
"""

from __future__ import annotations

from datetime import date, datetime

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from sgda.core.modelos import EventoPendiente
from sgda.modulos.cargas.modelos import Carga, FilaCarga
from sgda.modulos.consumos_medicos.modelos import CambioComida, Marcacion
from sgda.modulos.parametros.modelos import Periodo


def _crear_marcacion(
    fabrica,
    *,
    usuario_id: int,
    medico_id: int,
    marcada_en: datetime,
    fecha: date,
    franja_id: int | None,
) -> int:
    with fabrica() as db:
        carga = Carga(
            tipo="biometrico",
            estado="incluida",
            cargada_por=usuario_id,
            cargada_en=datetime(2026, 12, 1, 8, 0, 0),
            tardia=False,
            filas_leidas=1,
            filas_validas=1,
            filas_con_error=0,
            filas_novedad=0,
        )
        db.add(carga)
        db.flush()
        fila = FilaCarga(
            carga_id=carga.id,
            numero_fila=1,
            datos_originales={"documento": "0010987654"},
            estado="valida",
            medico_id=medico_id,
            fecha=fecha,
            franja_id=franja_id,
        )
        db.add(fila)
        db.flush()
        marc = Marcacion(
            medico_id=medico_id,
            marcada_en=marcada_en,
            fecha=fecha,
            franja_id=franja_id,
            fila_carga_id=fila.id,
        )
        db.add(marc)
        db.flush()
        marc_id = marc.id
        db.commit()
        return marc_id


def test_post_comidas_estados_convenio_liquidable_e_idempotencia(
    app_consumos_medicos, sesion_de_p7
):
    app, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    menus = ids["menus"]
    m1 = ids["medicos"]["m1"]
    m2 = ids["medicos"]["m2"]
    m3 = ids["medicos"]["m3"]

    # Marcación previa en BD para m1 el lunes 2026-12-07 Almuerzo (CL-02: biométrico primero).
    marc_id = _crear_marcacion(
        fabrica,
        usuario_id=ids["hoteleria"],
        medico_id=m1,
        marcada_en=datetime(2026, 12, 7, 17, 30, 0),
        fecha=date(2026, 12, 7),
        franja_id=franjas["Almuerzo"],
    )

    with TestClient(app) as cliente:
        headers = sesion_de_p7(cliente, ids["hoteleria"])

        # 1) Día hábil dentro de cupo + marcación previa → liquidable=True y menu_de_convenio=True
        r1 = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-07", "franja_id": franjas["Almuerzo"]},
            headers={**headers, "Idempotency-Key": "p7-t2-clave-01"},
        )
        assert r1.status_code == 201, r1.text
        d1 = r1.json()
        assert d1["estado_convenio"] == "dentro"
        assert d1["menu_dieta_id"] == menus["AM"]
        assert d1["menu_de_convenio"] is True
        assert d1["marcacion_id"] == marc_id
        assert d1["liquidable"] is True

        # Reintento con misma Idempotency-Key → misma respuesta (201)
        r1_dup = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-07", "franja_id": franjas["Almuerzo"]},
            headers={**headers, "Idempotency-Key": "p7-t2-clave-01"},
        )
        assert r1_dup.status_code == 201
        assert r1_dup.json()["id"] == d1["id"]

        # Misma clave (médico, fecha, franja) con otra clave idempotente → 409 ya_existe
        r_dup = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-07", "franja_id": franjas["Almuerzo"]},
            headers={**headers, "Idempotency-Key": "prueba-0002"},
        )
        assert r_dup.status_code == 409
        assert r_dup.json()["error"]["codigo"] == "ya_existe"
        assert "Luis Martínez" in r_dup.json()["error"]["mensaje"]

        # 2) Sábado con fecha especial (2026-12-05 Almuerzo) → dentro y NO consume cupo hábil (S-01)
        r_sab = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-05", "franja_id": franjas["Almuerzo"]},
            headers={**headers, "Idempotency-Key": "p7-t2-sab"},
        )
        assert r_sab.status_code == 201
        assert r_sab.json()["estado_convenio"] == "dentro"
        assert r_sab.json()["liquidable"] is False  # sin marcación

        # 3) Martes festivo sin fecha especial (2026-12-08) → fuera_de_fecha (S-07)
        r_fest = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-08", "franja_id": franjas["Almuerzo"]},
            headers={**headers, "Idempotency-Key": "p7-t2-fest"},
        )
        assert r_fest.status_code == 201
        assert r_fest.json()["estado_convenio"] == "fuera_de_fecha"

        # 4) Segundo y tercer día hábil (cupo=2): 2026-12-09 → dentro, 2026-12-10 → sobre_limite
        r_h2 = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-09", "franja_id": franjas["Almuerzo"]},
            headers={**headers, "Idempotency-Key": "p7-t2-h2"},
        )
        assert r_h2.status_code == 201
        assert r_h2.json()["estado_convenio"] == "dentro"

        r_h3 = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-10", "franja_id": franjas["Almuerzo"]},
            headers={**headers, "Idempotency-Key": "p7-t2-h3"},
        )
        assert r_h3.status_code == 201
        assert r_h3.json()["estado_convenio"] == "sobre_limite"

        # 5) Convenio vegetariano (m2) sin menu_dieta_id → selecciona AMV (S-06)
        r_veg = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m2, "fecha": "2026-12-07", "franja_id": franjas["Almuerzo"]},
            headers={**headers, "Idempotency-Key": "p7-t2-veg"},
        )
        assert r_veg.status_code == 201
        assert r_veg.json()["menu_dieta_id"] == menus["AMV"]
        assert r_veg.json()["menu_de_convenio"] is True

        # 6) Médico sin convenio (m3): omitir menú → 400 (S-40); con menú → 201 sin_convenio
        r_sin_menu = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m3, "fecha": "2026-12-07", "franja_id": franjas["Almuerzo"]},
            headers={**headers, "Idempotency-Key": "p7-t2-sin-menu"},
        )
        assert r_sin_menu.status_code == 400
        assert "menu_dieta_id" in r_sin_menu.json()["error"]["campos"]

        r_sin_conv = cliente.post(
            "/api/v1/comidas-medicos",
            json={
                "medico_id": m3,
                "fecha": "2026-12-07",
                "franja_id": franjas["Almuerzo"],
                "menu_dieta_id": menus["AM"],
            },
            headers={**headers, "Idempotency-Key": "p7-t2-sin-conv"},
        )
        assert r_sin_conv.status_code == 201
        assert r_sin_conv.json()["estado_convenio"] == "sin_convenio"
        assert r_sin_conv.json()["menu_de_convenio"] is False

        # 7) Franja de pacientes (Onces) o dieta de pacientes → 400 (CL-06, CL-07)
        r_pac = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-11", "franja_id": franjas["Onces"]},
            headers={**headers, "Idempotency-Key": "p7-t2-pac"},
        )
        assert r_pac.status_code == 400

        r_dieta = cliente.post(
            "/api/v1/comidas-medicos",
            json={
                "medico_id": m1,
                "fecha": "2026-12-11",
                "franja_id": franjas["Almuerzo"],
                "menu_dieta_id": menus["DN"],
            },
            headers={**headers, "Idempotency-Key": "p7-t2-dieta"},
        )
        assert r_dieta.status_code == 400

    # Verificar eventos publicados sin PII (ni documento ni nombre del médico)
    with fabrica() as db:
        evs = db.scalars(select(EventoPendiente)).all()
        assert any(e.nombre == "comida_registrada" for e in evs)
        for e in evs:
            texto = str(e.datos)
            assert "CARLOS" not in texto
            assert "0010987654" not in texto


def test_patch_comida_version_motivo_cambios_y_cl09(app_consumos_medicos, sesion_de_p7):
    app, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    menus = ids["menus"]
    m1 = ids["medicos"]["m1"]

    marc_10 = _crear_marcacion(
        fabrica,
        usuario_id=ids["hoteleria"],
        medico_id=m1,
        marcada_en=datetime(2026, 12, 10, 17, 15, 0),
        fecha=date(2026, 12, 10),
        franja_id=franjas["Almuerzo"],
    )

    with TestClient(app) as cliente:
        headers = sesion_de_p7(cliente, ids["hoteleria"])
        r_crear = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-07", "franja_id": franjas["Almuerzo"]},
            headers={**headers, "Idempotency-Key": "p7-patch-1"},
        )
        assert r_crear.status_code == 201
        creada = r_crear.json()
        assert creada["marcacion_id"] is None

        # Cambiar fecha al 2026-12-10 y menú a vegetariano → reenlaza marcación del 10
        r_patch = cliente.patch(
            f"/api/v1/comidas-medicos/{creada['id']}",
            json={
                "version": creada["version"],
                "fecha": "2026-12-10",
                "menu_dieta_id": menus["AMV"],
                "motivo": "Corrección de fecha y menú según soporte físico",
            },
            headers=headers,
        )
        assert r_patch.status_code == 200, r_patch.text
        editada = r_patch.json()
        assert editada["fecha"] == "2026-12-10"
        assert editada["menu_dieta_id"] == menus["AMV"]
        assert editada["menu_de_convenio"] is False
        assert editada["marcacion_id"] == marc_10
        assert editada["liquidable"] is True
        assert editada["version"] == creada["version"] + 1
        campos_cambiados = {c["campo"] for c in editada["cambios"]}
        assert {"fecha", "menu_dieta_id", "menu_de_convenio", "marcacion_id"}.issubset(
            campos_cambiados
        )

        # Concurrencia optimista: repetir PATCH con versión vieja → 409 cambio_concurrente
        r_stale = cliente.patch(
            f"/api/v1/comidas-medicos/{creada['id']}",
            json={
                "version": creada["version"],
                "menu_dieta_id": menus["AM"],
                "motivo": "Intento con versión vieja",
            },
            headers=headers,
        )
        assert r_stale.status_code == 409
        assert r_stale.json()["error"]["codigo"] == "cambio_concurrente"

    with fabrica() as db:
        cambios = db.scalars(
            select(CambioComida).where(CambioComida.comida_medico_id == creada["id"])
        ).all()
        assert len(cambios) >= 4


def test_cl08_periodo_en_revision_cerrando_y_aprobado_bloquean_escrituras(
    app_consumos_medicos, sesion_de_p7
):
    app, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    m1 = ids["medicos"]["m1"]

    for estado, codigo_esperado in [
        ("en_revision", "periodo_en_revision"),
        ("cerrando", "tarea_en_curso"),
        ("aprobado", "periodo_aprobado"),
    ]:
        with fabrica() as db:
            periodo = db.get(Periodo, ids["periodo_dic_id"])
            assert periodo is not None
            periodo.estado = estado
            db.commit()

        with TestClient(app) as cliente:
            headers = sesion_de_p7(cliente, ids["hoteleria"])
            r = cliente.post(
                "/api/v1/comidas-medicos",
                json={"medico_id": m1, "fecha": "2026-12-07", "franja_id": franjas["Almuerzo"]},
                headers={**headers, "Idempotency-Key": f"p7-cl08-{estado}"},
            )
            assert r.status_code == 409, r.text
            assert r.json()["error"]["codigo"] == codigo_esperado


def test_consultas_permisos_filtros_y_explain(app_consumos_medicos, sesion_de_p7):
    app, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    m1 = ids["medicos"]["m1"]

    _crear_marcacion(
        fabrica,
        usuario_id=ids["hoteleria"],
        medico_id=m1,
        marcada_en=datetime(2026, 12, 7, 17, 10, 0),
        fecha=date(2026, 12, 7),
        franja_id=franjas["Almuerzo"],
    )
    _crear_marcacion(
        fabrica,
        usuario_id=ids["hoteleria"],
        medico_id=m1,
        marcada_en=datetime(2026, 12, 7, 16, 40, 0),
        fecha=date(2026, 12, 7),
        franja_id=None,  # fuera de horario (CL-04)
    )

    with TestClient(app) as cliente:
        h_hot = sesion_de_p7(cliente, ids["hoteleria"])
        r_crear_q = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-07", "franja_id": franjas["Almuerzo"]},
            headers={**h_hot, "Idempotency-Key": "prueba-0099"},
        )
        assert r_crear_q.status_code == 201, r_crear_q.text

        # GET /medicos?q= con convenio y comidas usadas del mes
        r_med = cliente.get("/api/v1/medicos?q=0010987654&mes=2026-12")
        assert r_med.status_code == 200
        meds = r_med.json()["elementos"]
        assert len(meds) == 1
        cupo_alm = next(
            c for c in meds[0]["convenio"]["cupos"] if c["franja_id"] == franjas["Almuerzo"]
        )
        assert cupo_alm["usadas"] == 1
        assert cupo_alm["restantes"] == 1

        # GET /comidas-medicos con filtros válidos y filtro desconocido → 400 filtro_no_permitido
        r_list = cliente.get(
            "/api/v1/comidas-medicos?desde=2026-12-01&hasta=2026-12-31&liquidable=true"
        )
        assert r_list.status_code == 200
        assert r_list.json()["total"] == 1

        r_bad = cliente.get("/api/v1/comidas-medicos?filtro_inventado=1")
        assert r_bad.status_code == 400
        assert r_bad.json()["error"]["codigo"] == "filtro_no_permitido"

        # GET /marcaciones?con_comida=false devuelve solo la fuera de horario
        r_marc = cliente.get(
            "/api/v1/marcaciones?desde=2026-12-01&hasta=2026-12-31&con_comida=false"
        )
        assert r_marc.status_code == 200
        assert r_marc.json()["total"] == 1
        assert r_marc.json()["elementos"][0]["franja_id"] is None

        # Docencia lee /medicos?q= y /medicos/{id}/comidas, no /comidas-medicos ni /marcaciones
        sesion_de_p7(cliente, ids["docencia"])
        assert cliente.get("/api/v1/medicos?q=CARLOS&mes=2026-12").status_code == 200
        r_doc_hist = cliente.get(f"/api/v1/medicos/{m1}/comidas?desde=2026-12-01&hasta=2026-12-31")
        assert r_doc_hist.status_code == 200
        assert r_doc_hist.json()["total"] == 1
        assert (
            cliente.get("/api/v1/comidas-medicos?desde=2026-12-01&hasta=2026-12-31").status_code
            == 403
        )
        assert (
            cliente.get("/api/v1/marcaciones?desde=2026-12-01&hasta=2026-12-31").status_code == 403
        )

        # Nutrición recibe 403 en todo
        sesion_de_p7(cliente, ids["nutricion"])
        assert cliente.get("/api/v1/medicos?q=CARLOS").status_code == 403
        assert cliente.get(f"/api/v1/medicos/{m1}/comidas").status_code == 403

    # Verificación EXPLAIN sobre índices compuestos de MD 11
    with fabrica() as db:
        plan_ff = (
            db.execute(
                text(
                    "EXPLAIN SELECT id FROM comida_medico "
                    "WHERE fecha BETWEEN '2026-12-01' AND '2026-12-31' AND franja_id = :fid"
                ),
                {"fid": franjas["Almuerzo"]},
            )
            .mappings()
            .all()
        )
        assert any(
            row["possible_keys"] and "fecha_franja" in str(row["possible_keys"]) for row in plan_ff
        )

        plan_mf = (
            db.execute(
                text(
                    "EXPLAIN SELECT id FROM comida_medico "
                    "WHERE medico_id = :mid AND fecha BETWEEN '2026-12-01' AND '2026-12-31'"
                ),
                {"mid": m1},
            )
            .mappings()
            .all()
        )
        assert any(
            row["possible_keys"] and ("medico_fecha" in str(row["possible_keys"]))
            for row in plan_mf
        )

        plan_fm = (
            db.execute(
                text(
                    "EXPLAIN SELECT id FROM marcacion "
                    "WHERE fecha BETWEEN '2026-12-01' AND '2026-12-31' AND medico_id = :mid"
                ),
                {"mid": m1},
            )
            .mappings()
            .all()
        )
        assert any(
            row["possible_keys"] and "fecha_medico" in str(row["possible_keys"]) for row in plan_fm
        )


def test_insercion_retroactiva_nace_con_version_1(app_consumos_medicos, sesion_de_p7):
    """Al registrar una comida en fecha anterior a otra existente del mismo mes cuando el cupo
    estaba lleno, la nueva comida debe nacer con su estado definitivo (`dentro`) y `version = 1`,
    mientras la posterior pasa a `sobre_limite`."""
    app, ids, _ = app_consumos_medicos
    franjas = ids["franjas"]
    m1 = ids["medicos"]["m1"]  # m1 tiene cupo Desayuno = 1 en diciembre

    with TestClient(app) as cliente:
        headers = sesion_de_p7(cliente, ids["hoteleria"])

        # 1) Registrar primero el día 10 (consume el cupo único de Desayuno de m1)
        r_tarde = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-10", "franja_id": franjas["Desayuno"]},
            headers={**headers, "Idempotency-Key": "retro-0001"},
        )
        assert r_tarde.status_code == 201, r_tarde.text
        d_tarde = r_tarde.json()
        assert d_tarde["estado_convenio"] == "dentro"
        assert d_tarde["version"] == 1

        # 2) Registrar retroactivamente el día 7 -> debe nacer `dentro` con `version == 1`
        r_antes = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-07", "franja_id": franjas["Desayuno"]},
            headers={**headers, "Idempotency-Key": "retro-0002"},
        )
        assert r_antes.status_code == 201, r_antes.text
        d_antes = r_antes.json()
        assert d_antes["estado_convenio"] == "dentro"
        assert d_antes["version"] == 1

        # 3) La comida del día 10 debió desplazarse a `sobre_limite`
        r_check = cliente.get(f"/api/v1/comidas-medicos/{d_tarde['id']}", headers=headers)
        assert r_check.status_code == 200
        assert r_check.json()["estado_convenio"] == "sobre_limite"

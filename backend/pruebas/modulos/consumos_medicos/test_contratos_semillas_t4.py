"""Pruebas integradas contra MySQL 8 para T4 de P7 [guía P7 T4]:
- Gancho P6 (`registrar_proveedor_uso_comidas` → conteos reales en `convenios`).
- Contratos públicos para P8 (`crear_comida_contingencia`), P9 (`comidas_del_periodo_para_cruce`,
  `listar_marcaciones_libres_medico_fecha`, `aplicar_ajuste_comida` con invariante 1-a-1 `CL-12`)
  y P10 (`obtener_comida_para_liquidacion`).
- Semillas idempotentes (`sgda.semillas.consumos_medicos`).
- Pruebas de concurrencia (`dos_peticiones_a_la_vez` en POST y PATCH).
"""

from __future__ import annotations

from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from pruebas.concurrencia.ayudas import dos_peticiones_a_la_vez
from sgda.core.errores import Codigos, Conflicto
from sgda.core.seguridad import UsuarioActual, hash_contrasena
from sgda.modulos.cargas.modelos import Carga, FilaCarga
from sgda.modulos.consumos_medicos import manejadores as _manejadores  # noqa: F401
from sgda.modulos.consumos_medicos import servicio as consumos_servicio
from sgda.modulos.consumos_medicos.modelos import ComidaMedico, Marcacion
from sgda.modulos.convenios import servicio as convenios_servicio
from sgda.modulos.convenios.esquemas import FiltrosConvenios
from sgda.modulos.parametros.modelos import Periodo
from sgda.semillas import Contexto, aplicar


def _usuario_hot(usuario_id: int) -> UsuarioActual:
    return UsuarioActual(
        id=usuario_id,
        usuario="lmartinez",
        nombre="Luis Martínez",
        rol="hoteleria",
        rol_base="hoteleria",
        es_lider=True,
        permisos=frozenset({"comidas_medicos.registrar", "cargas.biometrico"}),
        sesion_id=1,
        ip="127.0.0.1",
    )


def _crear_fila_y_marcacion(
    db, *, usuario_id: int, medico_id: int, fecha: date, marcada_en: datetime, franja_id: int | None
) -> tuple[int, int]:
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
        estado="incluida",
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
    return fila.id, marc.id


def test_gancho_p6_convenios_refleja_uso_real_de_comidas_habiles(app_consumos_medicos):
    """P6 `listar_convenios` muestra `usadas` reales vía `registrar_proveedor_uso_comidas`."""
    _, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    m1 = ids["medicos"]["m1"]
    usuario = _usuario_hot(ids["hoteleria"])

    # Garantizar gancho conectado (igual que al arrancar la app).
    convenios_servicio.registrar_proveedor_uso_comidas(
        consumos_servicio.uso_comidas_mes_por_medicos
    )

    with fabrica() as db:
        # 1 comida hábil (lunes 2026-12-07) + 1 sábado con fecha especial (2026-12-05)
        consumos_servicio.registrar_comida(
            db,
            usuario,
            consumos_servicio.ComidaMedicoCrear(
                medico_id=m1, fecha=date(2026, 12, 7), franja_id=franjas["Almuerzo"]
            ),
        )
        consumos_servicio.registrar_comida(
            db,
            usuario,
            consumos_servicio.ComidaMedicoCrear(
                medico_id=m1, fecha=date(2026, 12, 5), franja_id=franjas["Almuerzo"]
            ),
        )
        db.commit()

    with fabrica() as db:
        lista = convenios_servicio.listar_convenios(db, usuario, FiltrosConvenios(mes="2026-12"))
        conv_m1 = next(c for c in lista["elementos"] if c["medico"]["id"] == m1)
        cupo_alm = next(c for c in conv_m1["cupos"] if c["franja_id"] == franjas["Almuerzo"])
        # S-01: solo cuenta el día hábil (1), no el sábado especial.
        assert cupo_alm["usadas"] == 1


def test_contratos_publicos_p8_p9_p10_y_enlace_1a1_fuera_de_franja(
    app_consumos_medicos, sesion_de_p7
):
    """Prueba el contrato completo expuesto a P8 (`crear_comida_contingencia`), P9
    (`comidas_del_periodo_para_cruce`, `listar_marcaciones_libres_medico_fecha`,
    `aplicar_ajuste_comida` con enlace 1-a-1 S-41) y P10 (`obtener_comida_para_liquidacion`)."""
    app, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    menus = ids["menus"]
    m1 = ids["medicos"]["m1"]
    usuario = _usuario_hot(ids["hoteleria"])

    with fabrica() as db:
        # Periodo pasa a `en_revision`: P8 contingencia PC-03 SÍ puede crear comidas.
        periodo = db.get(Periodo, ids["periodo_dic_id"])
        assert periodo is not None
        periodo.estado = "en_revision"

        fila_id, marc_fuera_id = _crear_fila_y_marcacion(
            db,
            usuario_id=ids["hoteleria"],
            medico_id=m1,
            fecha=date(2026, 12, 7),
            marcada_en=datetime(2026, 12, 7, 16, 45, 0),  # 11:45 Bogotá → fuera de franja
            franja_id=None,
        )

        # P8: crear 2 comidas el 2026-12-07 (Desayuno y Almuerzo), ambas sin marcación
        c_des = consumos_servicio.crear_comida_contingencia(
            db,
            usuario=usuario,
            medico_id=m1,
            fecha=date(2026, 12, 7),
            franja_id=franjas["Desayuno"],
            fila_carga_id=fila_id,
        )
        c_alm = consumos_servicio.crear_comida_contingencia(
            db,
            usuario=usuario,
            medico_id=m1,
            fecha=date(2026, 12, 7),
            franja_id=franjas["Almuerzo"],
            fila_carga_id=fila_id,
        )
        assert c_des["origen"] == "contingencia"
        assert c_alm["liquidable"] is False

        # P9: `comidas_del_periodo_para_cruce` entrega ambas comidas + la marcación huérfana
        cruce = consumos_servicio.comidas_del_periodo_para_cruce(
            db, date(2026, 12, 1), date(2026, 12, 31)
        )
        assert len(cruce["comidas"]) == 2
        assert len(cruce["marcaciones_sin_comida"]) == 1
        assert cruce["marcaciones_sin_comida"][0]["id"] == marc_fuera_id
        assert cruce["marcaciones_sin_comida"][0]["franja_id"] is None

        # P9: `listar_marcaciones_libres_medico_fecha` muestra la marcación disponible
        libres = consumos_servicio.listar_marcaciones_libres_medico_fecha(db, m1, date(2026, 12, 7))
        assert [m["id"] for m in libres] == [marc_fuera_id]

        # P9: líder enlaza explícitamente la marcación fuera de franja al Almuerzo (S-41 / CL-12)
        res_mod = consumos_servicio.aplicar_ajuste_comida(
            db,
            usuario=usuario,
            accion="modificar",
            comida_medico_id=c_alm["id"],
            marcacion_id=marc_fuera_id,
            motivo="Marcación de las 11:45 corresponde al almuerzo",
        )
        assert res_mod["liquidable"] is True

        # Invariante 1-a-1: intentar enlazar la MISMA marcación al Desayuno → 409 YA_EXISTE
        with pytest.raises(Conflicto) as exc_1a1:
            consumos_servicio.aplicar_ajuste_comida(
                db,
                usuario=usuario,
                accion="modificar",
                comida_medico_id=c_des["id"],
                marcacion_id=marc_fuera_id,
                motivo="Intento inválido de reutilizar marcación",
            )
        assert exc_1a1.value.codigo == Codigos.YA_EXISTE

        # Ya no quedan marcaciones libres ese día
        assert (
            consumos_servicio.listar_marcaciones_libres_medico_fecha(db, m1, date(2026, 12, 7))
            == []
        )

        # P10: `obtener_comida_para_liquidacion` refleja liquidable=True
        para_liq = consumos_servicio.obtener_comida_para_liquidacion(db, c_alm["id"])
        assert para_liq is not None
        assert para_liq["liquidable"] is True
        assert para_liq["menu_dieta_id"] == menus["AM"]

        # P9: `anular` marca `anulada=True`, saca la comida de liquidación sin DELETE y
        # garantiza que `CONVENIO_ACTUALIZADO` no la resucita ni cuenta en cupos ni en cruce P9.
        res_anul = consumos_servicio.aplicar_ajuste_comida(
            db,
            usuario=usuario,
            accion="anular",
            comida_medico_id=c_alm["id"],
            motivo="Anulada por duplicidad en soporte físico",
        )
        assert res_anul["liquidable"] is False
        assert res_anul["despues"]["anulada"] is True
        comida_bd = db.get(ComidaMedico, c_alm["id"])
        assert comida_bd is not None
        assert comida_bd.anulada is True

        # Recalcular por `CONVENIO_ACTUALIZADO` NO debe resucitar la comida anulada
        consumos_servicio.recalcular_comidas_mes(db, date(2026, 12, 1), medico_id=m1)
        db.refresh(comida_bd)
        assert comida_bd.anulada is True
        assert comida_bd.estado_convenio == "sin_convenio"
        assert comida_bd.liquidable is False

        # No cuenta en uso de cupos ni aparece en cruce P9
        uso_post = consumos_servicio.uso_comidas_mes_por_medicos(db, date(2026, 12, 1), [m1])
        assert uso_post.get(m1, {}).get(franjas["Almuerzo"], 0) == 0
        cruce_post = consumos_servicio.comidas_del_periodo_para_cruce(
            db, date(2026, 12, 1), date(2026, 12, 15)
        )
        assert all(c["id"] != c_alm["id"] for c in cruce_post["comidas"])

        # No admite modificación posterior ni edición vía PATCH /comidas-medicos/{id}
        with pytest.raises(Conflicto):
            consumos_servicio.aplicar_ajuste_comida(
                db,
                usuario=usuario,
                accion="modificar",
                comida_medico_id=c_alm["id"],
                menu_dieta_id=menus["AM"],
                motivo="Intento sobre anulada",
            )
        # Reabrir periodo para verificar que `PATCH /comidas-medicos/{id}` rechaza anulada
        periodo.estado = "abierto"
        db.commit()

    with TestClient(app) as cliente:
        headers = sesion_de_p7(cliente, ids["hoteleria"])
        r_det = cliente.get(f"/api/v1/comidas-medicos/{c_alm['id']}", headers=headers)
        assert r_det.status_code == 200
        assert r_det.json()["anulada"] is True
        r_edit = cliente.patch(
            f"/api/v1/comidas-medicos/{c_alm['id']}",
            json={
                "version": r_det.json()["version"],
                "motivo": "Intento editar anulada",
                "menu_dieta_id": menus["AM"],
            },
            headers=headers,
        )
        assert r_edit.status_code == 409
        assert r_edit.json()["error"]["codigo"] == "cambio_concurrente"


def test_semillas_consumos_medicos_idempotentes(fabrica_sesion_pruebas, esquema_creable):
    """Las semillas de `consumos_medicos` crean los 4 escenarios y son idempotentes."""
    clave_hash = hash_contrasena("ClaveSemilla#2026")
    with fabrica_sesion_pruebas() as db:
        ctx1 = Contexto(db=db, entorno="desarrollo", clave_hash=clave_hash)
        aplicar(ctx1, ["core", "acceso", "parametros", "convenios", "consumos_medicos"])
        assert ctx1.creados > 0

    with fabrica_sesion_pruebas() as db:
        comidas = db.scalars(select(ComidaMedico)).all()
        assert len(comidas) == 4
        assert any(c.liquidable for c in comidas)
        assert any(c.estado_convenio == "dentro" and c.marcacion_id is None for c in comidas)
        assert any(c.estado_convenio == "sin_convenio" for c in comidas)
        assert any(c.estado_convenio == "sobre_limite" for c in comidas)

        marcs = db.scalars(select(Marcacion)).all()
        assert len(marcs) == 2
        assert any(m.franja_id is None for m in marcs)

        # Segunda corrida: 0 filas creadas (idempotente)
        ctx2 = Contexto(db=db, entorno="desarrollo", clave_hash=clave_hash)
        aplicar(ctx2, ["consumos_medicos"])
        assert ctx2.creados == 0


@pytest.mark.concurrencia
def test_concurrencia_dos_post_simultaneos_misma_clave(app_consumos_medicos, sesion_de_p7):
    """Dos POST /comidas-medicos simultáneos para la misma clave → uno 201, otro 409 ya_existe."""
    app, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    m1 = ids["medicos"]["m1"]
    payload = {"medico_id": m1, "fecha": "2026-12-07", "franja_id": franjas["Almuerzo"]}

    def _post(usuario_id: int, clave_idem: str):
        with TestClient(app) as cliente:
            headers = sesion_de_p7(cliente, usuario_id)
            return cliente.post(
                "/api/v1/comidas-medicos",
                json=payload,
                headers={**headers, "Idempotency-Key": clave_idem},
            )

    r_a, r_b = dos_peticiones_a_la_vez(
        lambda: _post(ids["hoteleria"], "conc-post-0001"),
        lambda: _post(ids["hoteleria_2"], "conc-post-0002"),
    )
    codigos = sorted([r_a.status_code, r_b.status_code])
    assert codigos == [201, 409], (r_a.text, r_b.text)
    fallida = r_a if r_a.status_code == 409 else r_b
    assert fallida.json()["error"]["codigo"] == "ya_existe"

    with fabrica() as db:
        total = db.scalar(select(func.count(ComidaMedico.id)))
        assert total == 1


@pytest.mark.concurrencia
def test_concurrencia_dos_patch_misma_version(app_consumos_medicos, sesion_de_p7):
    """Dos PATCH /comidas-medicos/{id} simultáneos con misma `version` → uno 200, otro 409."""
    app, ids, _ = app_consumos_medicos
    franjas = ids["franjas"]
    menus = ids["menus"]
    m1 = ids["medicos"]["m1"]

    with TestClient(app) as cliente:
        headers = sesion_de_p7(cliente, ids["hoteleria"])
        r_crear = cliente.post(
            "/api/v1/comidas-medicos",
            json={"medico_id": m1, "fecha": "2026-12-07", "franja_id": franjas["Almuerzo"]},
            headers={**headers, "Idempotency-Key": "conc-patch-0001"},
        )
        assert r_crear.status_code == 201
        creada = r_crear.json()

    def _patch(usuario_id: int, menu_id: int, motivo: str):
        with TestClient(app) as cliente:
            headers = sesion_de_p7(cliente, usuario_id)
            return cliente.patch(
                f"/api/v1/comidas-medicos/{creada['id']}",
                json={"version": creada["version"], "menu_dieta_id": menu_id, "motivo": motivo},
                headers=headers,
            )

    r_a, r_b = dos_peticiones_a_la_vez(
        lambda: _patch(ids["hoteleria"], menus["AMV"], "Cambio concurrente A"),
        lambda: _patch(ids["hoteleria_2"], menus["AMV"], "Cambio concurrente B"),
    )
    codigos = sorted([r_a.status_code, r_b.status_code])
    assert codigos == [200, 409], (r_a.text, r_b.text)
    fallida = r_a if r_a.status_code == 409 else r_b
    assert fallida.json()["error"]["codigo"] == "cambio_concurrente"

"""Pruebas integradas contra MySQL 8 para T3 de P7 [guía P7 T3]:
lector del biométrico (`consumos_medicos/lector.py`, S-17) y manejador
`CONVENIO_ACTUALIZADO` (`consumos_medicos/manejadores.py`, CL-05).
"""

from __future__ import annotations

import io
from datetime import UTC, date, datetime

import openpyxl
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import EventoPendiente
from sgda.modulos.archivos import almacenamiento as archivos_almacenamiento
from sgda.modulos.cargas import servicio as cargas_servicio
from sgda.modulos.cargas import trabajos as cargas_trabajos
from sgda.modulos.cargas.api import router as router_cargas
from sgda.modulos.cargas.modelos import Carga, FilaCarga
from sgda.modulos.cargas.servicio import ArchivoIlegible, ContextoCarga, FilaLeida, FilaParaAplicar
from sgda.modulos.consumos_medicos import lector as _lector_mod  # noqa: F401
from sgda.modulos.consumos_medicos import manejadores
from sgda.modulos.consumos_medicos.modelos import ComidaMedico, Marcacion
from sgda.modulos.convenios.modelos import Convenio, CupoComida, Festivo
from sgda.modulos.parametros.modelos import Periodo


def _construir_excel_biometrico(filas: list[list[object]]) -> io.BytesIO:
    libro = openpyxl.Workbook()
    hoja = libro.active
    assert hoja is not None
    hoja.append(["Documento", "Fecha y hora", "Nombre"])
    for fila in filas:
        hoja.append(fila)
    buf = io.BytesIO()
    libro.save(buf)
    buf.seek(0)
    return buf


def _crear_carga_y_filas_bd(
    db, *, usuario_id: int, periodo_id: int | None, tardia: bool, filas_leidas, resultados
) -> tuple[int, list[FilaParaAplicar]]:
    carga = Carga(
        tipo="biometrico",
        estado="lista",
        cargada_por=usuario_id,
        cargada_en=datetime(2026, 12, 10, 12, 0, 0),
        periodo_id=periodo_id,
        tardia=tardia,
        filas_leidas=len(filas_leidas),
        filas_validas=sum(1 for r in resultados if r.estado_fila == "valida"),
        filas_con_error=sum(1 for r in resultados if r.estado_fila == "con_error"),
        filas_novedad=0,
    )
    db.add(carga)
    db.flush()

    para_aplicar: list[FilaParaAplicar] = []
    for fila_leida, res in zip(filas_leidas, resultados, strict=True):
        fc = FilaCarga(
            carga_id=carga.id,
            numero_fila=fila_leida.numero_fila,
            datos_originales=dict(fila_leida.datos),
            estado=res.estado_fila,
            medico_id=res.vinculos.get("medico_id"),
            fecha=res.vinculos.get("fecha"),
            franja_id=res.vinculos.get("franja_id"),
            resultado=res.resultado,
        )
        db.add(fc)
        db.flush()
        if res.estado_fila == "valida":
            para_aplicar.append(
                FilaParaAplicar(
                    id=fc.id,
                    numero_fila=fc.numero_fila,
                    datos=dict(fila_leida.datos),
                    vinculos=dict(res.vinculos),
                    resultado=res.resultado,
                )
            )
    return carga.id, para_aplicar


def test_s17_lector_biometrico_registrado_enlace_retroactivo_y_casos_limite(app_consumos_medicos):
    """S-17 + CL-02 + CL-03 + CL-04 + CL-10 + S-08 + S-41."""
    _, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    menus = ids["menus"]
    m1 = ids["medicos"]["m1"]

    lector = cargas_servicio.obtener_lector("biometrico")
    assert lector.tipo == "biometrico"
    assert lector.permiso_cargar(None) == "cargas.biometrico"

    # Comida previa sin marcación (CL-02: comida primero, biométrico después).
    with fabrica() as db:
        comida = ComidaMedico(
            medico_id=m1,
            fecha=date(2026, 12, 7),
            franja_id=franjas["Almuerzo"],
            menu_dieta_id=menus["AM"],
            menu_de_convenio=True,
            origen="sistema",
            convenio_id=ids["convenios"]["c1"],
            estado_convenio="dentro",
            marcacion_id=None,
            registrada_por=ids["hoteleria"],
            registrada_en=datetime(2026, 12, 7, 17, 0, 0),
            version=1,
        )
        db.add(comida)
        db.flush()
        db.refresh(comida)
        comida_id = comida.id
        assert comida.liquidable is False
        db.commit()

    excel = _construir_excel_biometrico(
        [
            ["0010987654", "2026-12-07 12:30:00", "CARLOS ALBERTO GÓMEZ"],  # Almuerzo (enlaza)
            ["0010987654", "2026-12-07 12:40:00", "CARLOS ALBERTO GÓMEZ"],  # 2da en Almuerzo CL-03
            ["0010987654", "2026-12-07 11:45:00", "CARLOS ALBERTO GÓMEZ"],  # Fuera de franja CL-04
            ["0010987654", "2026-12-07 20:30:00", "CARLOS ALBERTO GÓMEZ"],  # Refrigerio S-08
            ["9999999999", "2026-12-07 12:35:00", "INEXISTENTE"],  # No existe en medico CL-10
        ]
    )
    lectura = lector.leer(excel, "xlsx")
    filas_leidas = list(lectura.filas)
    assert len(filas_leidas) == 5

    with fabrica() as db:
        ctx = ContextoCarga(
            carga_id=101,
            tipo="biometrico",
            subtipo=None,
            cargada_por=ids["hoteleria"],
            periodo_id=ids["periodo_dic_id"],
            tardia=False,
        )
        resultados = [lector.validar(db, ctx, f) for f in filas_leidas]
        assert resultados[0].estado_fila == "valida"
        assert resultados[0].vinculos["franja_id"] == franjas["Almuerzo"]
        assert resultados[1].estado_fila == "valida"
        assert resultados[1].vinculos["franja_id"] == franjas["Almuerzo"]
        assert resultados[2].estado_fila == "valida"
        assert resultados[2].vinculos.get("franja_id") is None  # CL-04 / S-41
        assert resultados[3].estado_fila == "valida"
        assert resultados[3].vinculos["franja_id"] == franjas["Refrigerio"]  # S-08
        assert resultados[4].estado_fila == "con_error"
        assert resultados[4].observaciones[0].tipo == "inconsistencia"  # CL-10 / D2

        carga_id, para_aplicar = _crear_carga_y_filas_bd(
            db,
            usuario_id=ids["hoteleria"],
            periodo_id=ids["periodo_dic_id"],
            tardia=False,
            filas_leidas=filas_leidas,
            resultados=resultados,
        )
        ctx_real = ContextoCarga(
            carga_id=carga_id,
            tipo="biometrico",
            subtipo=None,
            cargada_por=ids["hoteleria"],
            periodo_id=ids["periodo_dic_id"],
            tardia=False,
        )
        res_apl = lector.aplicar(db, ctx_real, para_aplicar)
        assert res_apl.filas_aplicadas == 4
        assert res_apl.filas_omitidas == 0
        assert res_apl.detalle["marcaciones_creadas"] == 4
        assert res_apl.detalle["comidas_enlazadas"] == 1
        assert res_apl.detalle["fuera_de_franja"] == 1

        resumen = lector.resumen(db, carga_id)
        assert resumen["marcaciones_validas"] == 4
        assert resumen["fuera_de_franja"] == 1
        db.commit()

    # Verificar comida enlazada, liquidable=True en MySQL y evento COMIDA_MODIFICADA sin PII
    with fabrica() as db:
        comida_act = db.get(ComidaMedico, comida_id)
        assert comida_act is not None
        assert comida_act.marcacion_id is not None
        assert comida_act.liquidable is True

        marcs = db.scalars(select(Marcacion).order_by(Marcacion.marcada_en.asc())).all()
        assert len(marcs) == 4
        assert any(m.franja_id is None for m in marcs)

        evs = db.scalars(select(EventoPendiente)).all()
        assert any(e.nombre == "comida_modificada" for e in evs)
        for e in evs:
            assert "CARLOS" not in str(e.datos)
            assert "0010987654" not in str(e.datos)


def test_s17_carga_tardia_en_revision_ya_registrado_y_periodo_aprobado(app_consumos_medicos):
    """CL-08 + API 12.1: en `en_revision` admite nuevas y marca repetidas `ya_registrado`;
    en `aprobado` marca `fuera_del_periodo`."""
    _, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    menus = ids["menus"]
    m1 = ids["medicos"]["m1"]
    lector = cargas_servicio.obtener_lector("biometrico")

    # 1) Primera carga en periodo abierto (12:30).
    excel_1 = _construir_excel_biometrico([["0010987654", "2026-12-07 12:30:00", "CARLOS"]])
    filas_1 = list(lector.leer(excel_1, "xlsx").filas)
    with fabrica() as db:
        ctx1 = ContextoCarga(
            carga_id=201,
            tipo="biometrico",
            subtipo=None,
            cargada_por=ids["hoteleria"],
            periodo_id=ids["periodo_dic_id"],
            tardia=False,
        )
        res1 = [lector.validar(db, ctx1, f) for f in filas_1]
        cid1, apl1 = _crear_carga_y_filas_bd(
            db,
            usuario_id=ids["hoteleria"],
            periodo_id=ids["periodo_dic_id"],
            tardia=False,
            filas_leidas=filas_1,
            resultados=res1,
        )
        lector.aplicar(db, ctx1, apl1)

        # Comida pendiente el 2026-12-09 y periodo pasado a `en_revision`.
        comida_pend = ComidaMedico(
            medico_id=m1,
            fecha=date(2026, 12, 9),
            franja_id=franjas["Almuerzo"],
            menu_dieta_id=menus["AM"],
            menu_de_convenio=True,
            origen="sistema",
            convenio_id=ids["convenios"]["c1"],
            estado_convenio="dentro",
            marcacion_id=None,
            registrada_por=ids["hoteleria"],
            registrada_en=datetime(2026, 12, 9, 17, 0, 0),
            version=1,
        )
        db.add(comida_pend)
        periodo = db.get(Periodo, ids["periodo_dic_id"])
        assert periodo is not None
        periodo.estado = "en_revision"
        db.flush()
        comida_pend_id = comida_pend.id
        db.commit()

    # 2) Carga tardía en `en_revision`: 1 repetida (ya_registrado) + 1 nueva (2026-12-09 12:15)
    excel_2 = _construir_excel_biometrico(
        [
            ["0010987654", "2026-12-07 12:30:00", "CARLOS"],  # duplicada -> ya_registrado
            ["0010987654", "2026-12-09 12:15:00", "CARLOS"],  # nueva -> enlaza comida_pend
        ]
    )
    filas_2 = list(lector.leer(excel_2, "xlsx").filas)
    with fabrica() as db:
        ctx2 = ContextoCarga(
            carga_id=202,
            tipo="biometrico",
            subtipo=None,
            cargada_por=ids["hoteleria"],
            periodo_id=ids["periodo_dic_id"],
            tardia=True,
        )
        res2 = [lector.validar(db, ctx2, f) for f in filas_2]
        assert res2[0].estado_fila == "con_error"
        assert res2[0].observaciones[0].tipo == "ya_registrado"
        assert res2[1].estado_fila == "valida"

        _, apl2 = _crear_carga_y_filas_bd(
            db,
            usuario_id=ids["hoteleria"],
            periodo_id=ids["periodo_dic_id"],
            tardia=True,
            filas_leidas=filas_2,
            resultados=res2,
        )
        res_apl2 = lector.aplicar(db, ctx2, apl2)
        assert res_apl2.filas_aplicadas == 1
        assert res_apl2.detalle["comidas_enlazadas"] == 1
        db.commit()

    with fabrica() as db:
        c_pend = db.get(ComidaMedico, comida_pend_id)
        assert c_pend is not None
        assert c_pend.liquidable is True

        # 3) Pasar periodo a `aprobado` → nueva marcación recibe `fuera_del_periodo`.
        periodo = db.get(Periodo, ids["periodo_dic_id"])
        assert periodo is not None
        periodo.estado = "aprobado"
        db.commit()

    excel_3 = _construir_excel_biometrico([["0010987654", "2026-12-10 12:20:00", "CARLOS"]])
    filas_3 = list(lector.leer(excel_3, "xlsx").filas)
    with fabrica() as db:
        ctx3 = ContextoCarga(
            carga_id=203,
            tipo="biometrico",
            subtipo=None,
            cargada_por=ids["hoteleria"],
            periodo_id=ids["periodo_dic_id"],
            tardia=True,
        )
        res3 = lector.validar(db, ctx3, filas_3[0])
        assert res3.estado_fila == "con_error"
        assert res3.observaciones[0].tipo == "fuera_del_periodo"


def test_cl05_manejador_convenio_actualizado_idempotente_y_respeta_aprobados(
    app_consumos_medicos,
):
    """CL-05: `al_actualizar_convenio` recalcula en orden `(fecha ASC, id ASC)`, es
    idempotente, soporta cambios de festivo sin `medico_id` y NUNCA toca periodos aprobados."""
    _, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    menus = ids["menus"]
    m1 = ids["medicos"]["m1"]
    c1_id = ids["convenios"]["c1"]

    with fabrica() as db:
        # 3 comidas hábiles en dic 2026 (cupo inicial = 2 → 2 dentro, 1 sobre_limite)
        c_d1 = ComidaMedico(
            medico_id=m1,
            fecha=date(2026, 12, 1),
            franja_id=franjas["Almuerzo"],
            menu_dieta_id=menus["AM"],
            menu_de_convenio=True,
            origen="sistema",
            convenio_id=c1_id,
            estado_convenio="dentro",
            registrada_por=ids["hoteleria"],
            registrada_en=datetime(2026, 12, 1, 17, 0, 0),
            version=1,
        )
        c_d2 = ComidaMedico(
            medico_id=m1,
            fecha=date(2026, 12, 2),
            franja_id=franjas["Almuerzo"],
            menu_dieta_id=menus["AM"],
            menu_de_convenio=True,
            origen="sistema",
            convenio_id=c1_id,
            estado_convenio="dentro",
            registrada_por=ids["hoteleria"],
            registrada_en=datetime(2026, 12, 2, 17, 0, 0),
            version=1,
        )
        c_d3 = ComidaMedico(
            medico_id=m1,
            fecha=date(2026, 12, 3),
            franja_id=franjas["Almuerzo"],
            menu_dieta_id=menus["AM"],
            menu_de_convenio=True,
            origen="sistema",
            convenio_id=c1_id,
            estado_convenio="sobre_limite",
            registrada_por=ids["hoteleria"],
            registrada_en=datetime(2026, 12, 3, 17, 0, 0),
            version=1,
        )
        db.add_all([c_d1, c_d2, c_d3])
        db.flush()
        id1, id2, id3 = c_d1.id, c_d2.id, c_d3.id

        # Bajar cupo de 2 a 1
        cupo = db.scalar(
            select(CupoComida).where(
                CupoComida.convenio_id == c1_id,
                CupoComida.franja_id == franjas["Almuerzo"],
            )
        )
        assert cupo is not None
        cupo.cantidad = 1
        db.commit()

    # 1) Ejecutar manejador → solo c_d2 pasa a `sobre_limite` y publica 1 evento
    with fabrica() as db:
        manejadores.al_actualizar_convenio(db, {"medico_id": m1, "mes": "2026-12"})
        db.commit()

    with fabrica() as db:
        assert db.get(ComidaMedico, id1).estado_convenio == "dentro"
        assert db.get(ComidaMedico, id2).estado_convenio == "sobre_limite"
        assert db.get(ComidaMedico, id3).estado_convenio == "sobre_limite"
        evs_1 = db.scalars(
            select(EventoPendiente).where(EventoPendiente.nombre == "comida_modificada")
        ).all()
        assert len(evs_1) == 1
        assert evs_1[0].datos["comida_medico_id"] == id2

        # 2) Repetir el mismo evento → idempotente (0 eventos nuevos)
        manejadores.al_actualizar_convenio(db, {"medico_id": m1, "mes": "2026-12"})
        db.commit()

    with fabrica() as db:
        evs_2 = db.scalars(
            select(EventoPendiente).where(EventoPendiente.nombre == "comida_modificada")
        ).all()
        assert len(evs_2) == 1

        # 3) Nuevo festivo el 2026-12-01 (evento sin medico_id) → d1 pasa a fuera_de_fecha
        # y libera el cupo hábil para d2 (que vuelve a `dentro`).
        db.add(
            Festivo(
                fecha=date(2026, 12, 1),
                nombre="Festivo prueba",
                activo=True,
                registrado_por=ids["docencia"],
                registrado_en=datetime(2026, 12, 1, 10, 0, 0),
            )
        )
        db.flush()
        manejadores.al_actualizar_convenio(
            db, {"mes": "2026-12", "fecha": "2026-12-01", "es_festivo": True}
        )
        db.commit()

    with fabrica() as db:
        assert db.get(ComidaMedico, id1).estado_convenio == "fuera_de_fecha"
        assert db.get(ComidaMedico, id2).estado_convenio == "dentro"
        assert db.get(ComidaMedico, id3).estado_convenio == "sobre_limite"

        # 4) Periodo aprobado: terminar convenio NO puede modificar ninguna comida [CL-05].
        periodo = db.get(Periodo, ids["periodo_dic_id"])
        assert periodo is not None
        periodo.estado = "aprobado"
        conv = db.get(Convenio, c1_id)
        assert conv is not None
        conv.estado = "terminado"
        db.flush()
        evs_antes = len(db.scalars(select(EventoPendiente)).all())

        manejadores.al_actualizar_convenio(db, {"medico_id": m1, "mes": "2026-12"})
        db.commit()

    with fabrica() as db:
        assert db.get(ComidaMedico, id1).estado_convenio == "fuera_de_fecha"
        assert db.get(ComidaMedico, id2).estado_convenio == "dentro"
        assert db.get(ComidaMedico, id3).estado_convenio == "sobre_limite"
        assert len(db.scalars(select(EventoPendiente)).all()) == evs_antes


# --- Endurecimiento T3: CSV, Fecha+Hora, AM/PM, .xls, periodo None, mezcla y E2E B2 ---


def test_s17_csv_delimitadores_fecha_hora_separadas_am_pm_y_rechazo_xls():
    lector = cargas_servicio.obtener_lector("biometrico")

    # 1) CSV con punto y coma, columnas separadas Fecha + Hora (12h AM/PM español) y Nombre
    csv_semi = io.BytesIO(
        (
            "Documento;Fecha;Hora;Nombre\n"
            "0010987654;07/12/2026;12:30 p. m.;CARLOS ALBERTO GÓMEZ\n"
            "1020304050;2026-12-07;08:15 AM;LAURA PATRICIA DÍAZ\n"
        ).encode("utf-8-sig")
    )
    filas_semi = list(lector.leer(csv_semi, "csv").filas)
    assert len(filas_semi) == 2
    assert filas_semi[0].datos["documento"] == "0010987654"
    assert filas_semi[0].datos["fecha"] == "2026-12-07"
    assert filas_semi[0].datos["hora"] == "12:30:00"
    assert "fecha_hora" not in filas_semi[0].datos
    assert filas_semi[0].datos["nombre"] == "CARLOS ALBERTO GÓMEZ"
    assert filas_semi[1].datos["fecha"] == "2026-12-07"
    assert filas_semi[1].datos["hora"] == "08:15:00"

    # 2) CSV con coma y timestamp ISO con zona UTC (17:30Z == 12:30 Bogotá)
    csv_coma = io.BytesIO(b"Documento,Fecha y hora\n0010987654,2026-12-07T17:30:00Z\n")
    filas_coma = list(lector.leer(csv_coma, "csv").filas)
    assert filas_coma[0].datos["fecha_hora"] == "2026-12-07T12:30:00"

    # 3) Rechazo explícito de .xls antiguo
    with pytest.raises(ArchivoIlegible, match=r"\.xls"):
        lector.leer(io.BytesIO(b"contenido-xls"), "xls")

    # 4) _parsear_fecha_hora_local con datetime aware en UTC
    dt_local = _lector_mod._parsear_fecha_hora_local(datetime(2026, 12, 7, 17, 45, tzinfo=UTC))
    assert dt_local == datetime(2026, 12, 7, 12, 45)


def test_s17_periodo_none_mezcla_periodos_correccion_hora_y_revalidacion_aplicar(
    app_consumos_medicos,
):
    _, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    lector = cargas_servicio.obtener_lector("biometrico")

    with fabrica() as db:
        # Segundo periodo (enero 2027) para probar mezcla de periodos
        p_ene = Periodo(
            contrato_id=ids["contrato_id"],
            nombre="Enero 2027",
            tipo="mensual",
            desde=date(2027, 1, 1),
            hasta=date(2027, 1, 31),
            estado="abierto",
            version=1,
        )
        db.add(p_ene)
        db.flush()

        # Crear carga real en BD y guardar 1ra fila en dic 2026
        carga = Carga(
            tipo="biometrico",
            estado="validando",
            cargada_por=ids["hoteleria"],
            cargada_en=datetime(2026, 12, 10, 12, 0, 0),
            periodo_id=None,
            tardia=False,
            filas_leidas=3,
            filas_validas=0,
            filas_con_error=0,
            filas_novedad=0,
        )
        db.add(carga)
        db.flush()

        ctx = ContextoCarga(
            carga_id=carga.id,
            tipo="biometrico",
            subtipo=None,
            cargada_por=ids["hoteleria"],
            periodo_id=None,
            tardia=False,
        )

        # Fila 1: fecha válida en dic 2026 → válida; la guardamos en BD como hace B2
        f1 = _lector_mod.FilaLeida(
            numero_fila=2,
            datos={"documento": "0010987654", "fecha_hora": "2026-12-07T11:45:00"},
        )
        r1 = lector.validar(db, ctx, f1)
        assert r1.estado_fila == "valida"
        fc1 = FilaCarga(
            carga_id=carga.id,
            numero_fila=2,
            datos_originales=dict(f1.datos),
            estado="valida",
            medico_id=r1.vinculos["medico_id"],
            fecha=r1.vinculos["fecha"],
            franja_id=None,
            resultado="nuevo",
        )
        db.add(fc1)
        db.flush()

        # Fila 2: fecha sin periodo (2026-11-15) → fuera_del_periodo
        f_sin_p = _lector_mod.FilaLeida(
            numero_fila=3,
            datos={"documento": "0010987654", "fecha_hora": "2026-11-15T12:30:00"},
        )
        r_sin_p = lector.validar(db, ctx, f_sin_p)
        assert r_sin_p.estado_fila == "con_error"
        assert r_sin_p.observaciones[0].tipo == "fuera_del_periodo"

        # Fila 3: fecha en ene 2027 (mezcla con dic 2026 ya en BD) → fuera_del_periodo
        f_mezcla = _lector_mod.FilaLeida(
            numero_fila=4,
            datos={"documento": "0010987654", "fecha_hora": "2027-01-05T12:30:00"},
        )
        r_mezcla = lector.validar(db, ctx, f_mezcla)
        assert r_mezcla.estado_fila == "con_error"
        assert r_mezcla.observaciones[0].tipo == "fuera_del_periodo"

        # Aplicar fila 1 con corrección de `hora` (de 11:45 fuera de franja a 12:30 Almuerzo)
        fila_corr = FilaParaAplicar(
            id=fc1.id,
            numero_fila=2,
            datos={"documento": "0010987654", "fecha": "2026-12-07", "hora": "11:45:00"},
            vinculos={"medico_id": r1.vinculos["medico_id"], "fecha": date(2026, 12, 7)},
            resultado="nuevo",
            correcciones={"hora": "12:30:00"},
        )
        res_corr = lector.aplicar(db, ctx, [fila_corr])
        assert res_corr.filas_aplicadas == 1
        marc_creada = db.scalar(select(Marcacion).where(Marcacion.fila_carga_id == fc1.id))
        assert marc_creada is not None
        assert marc_creada.franja_id == franjas["Almuerzo"]

        # Revalidación en `aplicar`: si el periodo pasa a `cerrando`, omite la fila
        periodo_dic = db.get(Periodo, ids["periodo_dic_id"])
        assert periodo_dic is not None
        periodo_dic.estado = "cerrando"
        db.flush()

        fila_cerrando = FilaParaAplicar(
            id=fc1.id,
            numero_fila=5,
            datos={"documento": "0010987654", "fecha_hora": "2026-12-09T12:30:00"},
            vinculos={
                "medico_id": r1.vinculos["medico_id"],
                "fecha": date(2026, 12, 9),
                "franja_id": franjas["Almuerzo"],
            },
            resultado="nuevo",
        )
        res_cerr = lector.aplicar(db, ctx, [fila_cerrando])
        assert res_cerr.filas_aplicadas == 0
        assert res_cerr.filas_omitidas == 1
        db.commit()


def test_s17_e2e_post_cargas_biometrico_b2(app_consumos_medicos, sesion_de_p7, monkeypatch):
    """Flujo E2E completo sobre B2 (`POST /api/v1/cargas` con `tipo=biometrico`, trabajo
    `validar_carga` y trabajo `aplicar_carga`) usando un almacén S3 en memoria."""
    _, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    menus = ids["menus"]
    m1 = ids["medicos"]["m1"]

    almacen_mem: dict[str, bytes] = {}

    class _AlmacenMemoria:
        def comprobar_bucket(self) -> bool:
            return True

        def subir_objeto(
            self, sha256_hex: str, flujo: io.BytesIO, tamano: int, content_type: str
        ) -> None:
            almacen_mem[sha256_hex] = flujo.read()

        def descargar_a(self, sha256_hex: str, destino: io.BytesIO) -> None:
            destino.write(almacen_mem[sha256_hex])

        def iterar_objeto(self, sha256_hex: str, tamano_bloque: int = 64 * 1024):
            yield almacen_mem[sha256_hex]

        def eliminar_objeto(self, sha256_hex: str) -> None:
            almacen_mem.pop(sha256_hex, None)

    monkeypatch.setattr(archivos_almacenamiento, "_almacen", _AlmacenMemoria())
    monkeypatch.setattr("sgda.core.trabajos.FabricaSesion", fabrica)

    with fabrica() as db:
        comida = ComidaMedico(
            medico_id=m1,
            fecha=date(2026, 12, 7),
            franja_id=franjas["Almuerzo"],
            menu_dieta_id=menus["AM"],
            menu_de_convenio=True,
            origen="sistema",
            convenio_id=ids["convenios"]["c1"],
            estado_convenio="dentro",
            marcacion_id=None,
            registrada_por=ids["hoteleria"],
            registrada_en=datetime(2026, 12, 7, 17, 0, 0),
            version=1,
        )
        db.add(comida)
        db.flush()
        comida_id = comida.id
        db.commit()

    app_b2 = FastAPI()
    registrar_manejadores_error(app_b2)
    app_b2.include_router(router_cargas, prefix="/api/v1")

    def _sesion():
        with fabrica() as db:
            yield db

    app_b2.dependency_overrides[sesion_bd] = _sesion

    excel = _construir_excel_biometrico([["0010987654", "2026-12-07 12:30:00", "CARLOS"]])
    with TestClient(app_b2) as cliente:
        headers = sesion_de_p7(cliente, ids["hoteleria"])
        r_post = cliente.post(
            "/api/v1/cargas",
            data={"tipo": "biometrico"},
            files={
                "archivo": (
                    "biometrico_dic.xlsx",
                    excel.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            headers={**headers, "Idempotency-Key": "e2e-bio-0001"},
        )
        assert r_post.status_code == 202, r_post.text
        carga_id = int(r_post.json()["recurso"].rsplit("/", 1)[-1])

    # Ejecutar trabajos B2 (validar y aplicar) vía el ciclo real de core.trabajos
    from sgda.core import trabajos as core_trabajos

    assert cargas_trabajos is not None  # asegura registro de manejadores B2
    assert core_trabajos.procesar_uno("worker-test") is True

    with fabrica() as db:
        carga = db.get(Carga, carga_id)
        assert carga is not None
        assert carga.estado == "lista"

    with TestClient(app_b2) as cliente:
        headers = sesion_de_p7(cliente, ids["hoteleria"])
        r_apl = cliente.post(
            f"/api/v1/cargas/{carga_id}/aplicar",
            headers={**headers, "Idempotency-Key": "e2e-bio-0002"},
        )
        assert r_apl.status_code == 202, r_apl.text

    assert core_trabajos.procesar_uno("worker-test") is True

    with fabrica() as db:
        carga_fin = db.get(Carga, carga_id)
        assert carga_fin is not None
        assert carga_fin.estado == "incluida"
        comida_act = db.get(ComidaMedico, comida_id)
        assert comida_act is not None
        assert comida_act.liquidable is True


def test_s17_correccion_solo_hora_am_pm_pegado_y_volumen_lineal(app_consumos_medicos):
    """Verifica:
    1. AM/PM pegado al dígito (`12:30p.m.`, `08:00AM`).
    2. Corrección solo de `hora` en B2 manteniendo `fecha_hora` viejo: `validar()` recompone
       desde `fecha + hora` y recalcula `franja_id`.
    3. Carga de volumen moderado (40 filas) mantiene consultas SQL lineales O(N) sin
       explosión O(N^2).
    """
    from sqlalchemy import event

    _, ids, fabrica = app_consumos_medicos
    franjas = ids["franjas"]
    lector = cargas_servicio.obtener_lector("biometrico")

    # 1) AM/PM pegado al dígito
    csv_pegado = io.BytesIO(
        b"Documento,Fecha y hora\n0010987654,2026-12-07 12:30p.m.\n0010987654,2026-12-07 08:00AM\n"
    )
    lectura = lector.leer(csv_pegado, "csv")
    assert len(lectura.filas) == 2
    assert lectura.filas[0].datos["fecha_hora"] == "2026-12-07T12:30:00"
    assert lectura.filas[1].datos["fecha_hora"] == "2026-12-07T08:00:00"

    # 2) Corrección solo de `hora` en B2 con `fecha_hora` obsoleto (fuera de franja -> Almuerzo)
    with fabrica() as db:
        carga_1 = Carga(
            tipo="biometrico",
            estado="por_corregir",
            cargada_por=ids["hoteleria"],
            cargada_en=datetime(2026, 12, 10, 12, 0, 0),
            periodo_id=None,
            tardia=False,
            filas_leidas=0,
            filas_validas=0,
            filas_con_error=0,
            filas_novedad=0,
        )
        db.add(carga_1)
        db.flush()
        ctx = ContextoCarga(carga_id=carga_1.id, tipo="biometrico", subtipo=None, cargada_por=1)
        res_hora = lector.validar(
            db,
            ctx,
            FilaLeida(
                numero_fila=2,
                datos={
                    "documento": "0010987654",
                    "fecha_hora": "2026-12-07T15:30:00",  # obsoleto (fuera de franja)
                    "fecha": "2026-12-07",
                    "hora": "12:30:00",  # corregido en B2 -> Almuerzo
                },
            ),
        )
        assert not res_hora.observaciones
        assert res_hora.vinculos["franja_id"] == franjas["Almuerzo"]
        db.commit()

    # 3) Volumen moderado (40 filas distintas en la misma carga): crecimiento lineal O(N).
    # Medimos las primeras 20 filas vs las siguientes 20: con O(N^2) la segunda mitad ~3x la
    # primera; con O(N) ambas mitades hacen prácticamente el mismo número de consultas.
    n_filas = 40
    mitad = n_filas // 2
    conteo_sql = {"primera_mitad": 0, "segunda_mitad": 0}
    fase = {"actual": "primera_mitad"}

    def _contar_sql(_conn, _cursor, _stmt, _params, _ctx, _executemany):
        conteo_sql[fase["actual"]] += 1

    with fabrica() as db:
        carga_vol = Carga(
            tipo="biometrico",
            estado="validando",
            cargada_por=ids["hoteleria"],
            cargada_en=datetime(2026, 12, 10, 12, 0, 0),
            periodo_id=None,
            tardia=False,
            filas_leidas=0,
            filas_validas=0,
            filas_con_error=0,
            filas_novedad=0,
        )
        db.add(carga_vol)
        db.flush()
        ctx_vol = ContextoCarga(
            carga_id=carga_vol.id, tipo="biometrico", subtipo=None, cargada_por=1
        )
        motor = db.get_bind()
        event.listen(motor, "before_cursor_execute", _contar_sql)
        try:
            for i in range(n_filas):
                if i == mitad:
                    fase["actual"] = "segunda_mitad"
                # Distintas horas en el mismo periodo abierto (2026-12-01..15)
                dia = 1 + (i % 14)
                minuto = i % 60
                fh = f"2026-12-{dia:02d}T12:{minuto:02d}:00"
                fila = FilaLeida(
                    numero_fila=i + 2,
                    datos={
                        "documento": "0010987654",
                        "fecha_hora": fh,
                        "fecha": f"2026-12-{dia:02d}",
                        "hora": f"12:{minuto:02d}:00",
                    },
                )
                res = lector.validar(db, ctx_vol, fila)
                assert not res.observaciones
                db.add(
                    FilaCarga(
                        carga_id=carga_vol.id,
                        numero_fila=fila.numero_fila,
                        datos_originales=fila.datos,
                        medico_id=res.vinculos.get("medico_id"),
                        fecha=res.vinculos.get("fecha"),
                        franja_id=res.vinculos.get("franja_id"),
                        resultado=res.resultado,
                        estado=res.estado_fila,
                    )
                )
                db.flush()
            db.commit()
        finally:
            event.remove(motor, "before_cursor_execute", _contar_sql)

    assert conteo_sql["primera_mitad"] > 0
    limite = int(conteo_sql["primera_mitad"] * 1.25)
    assert conteo_sql["segunda_mitad"] <= limite, f"Posible regresión O(N^2): {conteo_sql}"

    # 4) Archivo con columna combinada `Fecha y hora`: no duplica `fecha`/`hora` en `datos`,
    # de modo que una corrección de `fecha_hora` en B2 no es sobrescrita por valores viejos.
    assert "fecha" not in lectura.filas[0].datos
    assert "hora" not in lectura.filas[0].datos
    with fabrica() as db:
        datos_corregidos = {**lectura.filas[0].datos, "fecha_hora": "2026-12-07T07:30:00"}
        res_fh = lector.validar(
            db,
            ctx_vol,
            FilaLeida(numero_fila=999, datos=datos_corregidos),
        )
        assert not res_fh.observaciones
        assert res_fh.vinculos["franja_id"] == franjas["Desayuno"]

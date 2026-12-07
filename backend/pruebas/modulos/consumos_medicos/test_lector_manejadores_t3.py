"""Pruebas integradas contra MySQL 8 para T3 de P7 [guía P7 T3]:
lector del biométrico (`consumos_medicos/lector.py`, S-17) y manejador
`CONVENIO_ACTUALIZADO` (`consumos_medicos/manejadores.py`, CL-05).
"""

from __future__ import annotations

import io
from datetime import date, datetime

import openpyxl
from sqlalchemy import select

from sgda.core.modelos import EventoPendiente
from sgda.modulos.cargas import servicio as cargas_servicio
from sgda.modulos.cargas.modelos import Carga, FilaCarga
from sgda.modulos.cargas.servicio import ContextoCarga, FilaParaAplicar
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

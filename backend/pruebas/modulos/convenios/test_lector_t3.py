"""Pruebas de T3 de P6: `LectorConvenios` con ambos formatos Excel de Docencia
(«Listado del mes» y «Novedad del mes») en modos `novedades` y `reemplazar`,
integrado con el contrato de B2 (`cargas.servicio`) [guía P6 T3], [SUP S-02, S-03, S-05]."""

from __future__ import annotations

import io
from datetime import date, datetime

import openpyxl
import pytest
from sqlalchemy import select

from sgda.core.modelos import EventoPendiente
from sgda.modulos.cargas import servicio as cargas_servicio
from sgda.modulos.cargas.modelos import Carga, FilaCarga
from sgda.modulos.cargas.servicio import ArchivoIlegible, ContextoCarga, FilaLeida
from sgda.modulos.convenios import lector as lector_modulo
from sgda.modulos.convenios.lector import LectorConvenios
from sgda.modulos.convenios.modelos import (
    CambioConvenio,
    Convenio,
    CupoComida,
    FechaEspecial,
    Festivo,
    Medico,
)


def _crear_excel_listado(filas: list[list]) -> io.BytesIO:
    """Genera un .xlsx sintético con estructura «Listado del mes» (filas 1-3 combinadas)
    incluyendo la variante real «Típo de Menú» con tilde y columna «No.» [MD 10.1]."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "JUNIO 2026"

    # Fila 1: encabezados combinados
    ws["A1"] = "No."
    ws["B1"] = "Documento de Identidad"
    ws["C1"] = "Nombres y Apellidos"
    ws["D1"] = "Servicio"
    ws["E1"] = "Típo de Menú"
    ws["F1"] = "Alimentación"
    ws["J1"] = "Observaciones"

    ws.merge_cells("A1:A3")
    ws.merge_cells("B1:B3")
    ws.merge_cells("C1:C3")
    ws.merge_cells("D1:D3")
    ws.merge_cells("E1:E3")
    ws.merge_cells("F1:I1")
    ws.merge_cells("J1:J3")

    # Fila 2-3: subcolumnas de Alimentación
    ws["F2"] = "Desayuno"
    ws["G2"] = "Almuerzo"
    ws["H2"] = "Cena"
    ws["I2"] = "Refrigerio"
    ws.merge_cells("F2:F3")
    ws.merge_cells("G2:G3")
    ws.merge_cells("H2:H3")
    ws.merge_cells("I2:I3")

    for idx, fila in enumerate(filas, start=4):
        for col_idx, val in enumerate(fila, start=1):
            celda = ws.cell(idx, col_idx, val)
            if col_idx == 2 and isinstance(val, str):
                celda.number_format = "@"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _crear_excel_novedad(
    filas: list[list],
    dias_columnas: list[tuple[str, int]],
) -> io.BytesIO:
    """Genera un .xlsx sintético con estructura «Novedad del mes»: SIN columna Servicio,
    CON bloque «Fechas Sábados y Domingos Turnos Diurnos» (letra en fila 2, número en fila 3)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Novedad Junio 2026"

    ws["A1"] = "No."
    ws["B1"] = "Documento de Identidad"
    ws["C1"] = "Nombres y Apellidos"
    ws["D1"] = "Tipo de Menú"
    ws["E1"] = "Alimentación"
    ws["I1"] = "Observaciones"

    ws.merge_cells("A1:A3")
    ws.merge_cells("B1:B3")
    ws.merge_cells("C1:C3")
    ws.merge_cells("D1:D3")
    ws.merge_cells("E1:H1")
    ws.merge_cells("I1:I3")

    ws["E2"] = "Desayuno"
    ws["F2"] = "Almuerzo"
    ws["G2"] = "Cena"
    ws["H2"] = "Refrigerio"
    ws.merge_cells("E2:E3")
    ws.merge_cells("F2:F3")
    ws.merge_cells("G2:G3")
    ws.merge_cells("H2:H3")

    col_inicio_fechas = 10  # J
    if dias_columnas:
        col_fin = col_inicio_fechas + len(dias_columnas) - 1
        ws.cell(1, col_inicio_fechas, "Fechas Sábados y Domingos Turnos Diurnos")
        if col_fin > col_inicio_fechas:
            ws.merge_cells(
                start_row=1, start_column=col_inicio_fechas, end_row=1, end_column=col_fin
            )
        for offset, (letra, dia_num) in enumerate(dias_columnas):
            c = col_inicio_fechas + offset
            ws.cell(2, c, letra)
            ws.cell(3, c, dia_num)

    for idx, fila in enumerate(filas, start=4):
        for col_idx, val in enumerate(fila, start=1):
            celda = ws.cell(idx, col_idx, val)
            if col_idx == 2 and isinstance(val, str):
                celda.number_format = "@"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _crear_carga_y_validar(
    db, lector: LectorConvenios, usuario_id: int, flujo: io.BytesIO, mes: date, modo: str
) -> tuple[int, ContextoCarga, list[FilaCarga]]:
    """Simula el flujo de B2 (`leer` -> `validar` -> persistir `carga` y `fila_carga`)."""
    carga = Carga(
        tipo="convenios",
        cargada_por=usuario_id,
        cargada_en=datetime(2026, 6, 1, 12, 0, 0),
        tardia=False,
        campos={"mes": mes.isoformat(), "modo": modo},
        filas_leidas=0,
        filas_validas=0,
        filas_con_error=0,
        filas_novedad=0,
        estado="lista",
    )
    db.add(carga)
    db.flush()

    contexto = ContextoCarga(
        carga_id=carga.id,
        tipo="convenios",
        subtipo=None,
        cargada_por=usuario_id,
        campos={"mes": mes, "modo": modo},
    )
    lectura = lector.leer(flujo, "xlsx")
    guardadas: list[FilaCarga] = []
    for fila_leida in lectura.filas:
        res = lector.validar(db, contexto, fila_leida)
        fc = FilaCarga(
            carga_id=carga.id,
            numero_fila=fila_leida.numero_fila,
            datos_originales=dict(fila_leida.datos),
            medico_id=res.vinculos.get("medico_id"),
            fecha=res.vinculos.get("fecha"),
            cantidad=res.vinculos.get("cantidad"),
            resultado=res.resultado,
            estado=res.estado_fila,
        )
        db.add(fc)
        guardadas.append(fc)
    db.flush()
    return carga.id, contexto, guardadas


def test_registro_lector_en_cargas():
    lector_modulo.registrar()
    lector = cargas_servicio.obtener_lector("convenios")
    assert isinstance(lector, LectorConvenios)
    assert lector.permiso_cargar(None) == "convenios.cargar"
    assert lector.campos_requeridos == ("mes", "modo")


def test_archivo_invalido_y_errores_de_validacion(app_convenios, fabrica_sesion_pruebas):
    _, ids = app_convenios
    lector = LectorConvenios()

    # Formato no xlsx -> ArchivoIlegible
    with pytest.raises(ArchivoIlegible):
        lector.leer(io.BytesIO(b"a,b,c"), "csv")

    # Archivo sin columnas obligatorias -> ArchivoIlegible
    wb = openpyxl.Workbook()
    wb.active["A1"] = "Otra Columna"
    buf_mal = io.BytesIO()
    wb.save(buf_mal)
    buf_mal.seek(0)
    with pytest.raises(ArchivoIlegible):
        lector.leer(buf_mal, "xlsx")

    # Errores por fila: documento vacío, menú desconocido, cantidad no numérica, día 31 en junio
    buf_err = _crear_excel_novedad(
        filas=[
            [1, "", "Sin Doc", "Alimentación Normal", 20, 20, 0, 0, "", ""],
            [2, "0010111222", "Menú Malo", "Keto", 20, "abc", -1, 0, "", "SI"],
        ],
        dias_columnas=[("M", 31)],  # junio tiene 30 días
    )
    lectura = lector.leer(buf_err, "xlsx")
    filas = list(lectura.filas)
    assert len(filas) == 2

    with fabrica_sesion_pruebas() as db:
        ctx = ContextoCarga(
            carga_id=1,
            tipo="convenios",
            subtipo=None,
            cargada_por=ids["docencia"],
            campos={"mes": date(2026, 6, 1), "modo": "novedades"},
        )
        r1 = lector.validar(db, ctx, filas[0])
        assert r1.estado_fila == "con_error"
        assert any(o.campo == "documento" for o in r1.observaciones)

        r2 = lector.validar(db, ctx, filas[1])
        assert r2.estado_fila == "con_error"
        campos_err = {o.campo for o in r2.observaciones}
        assert {"tipo_menu", "almuerzo", "cena", "fechas_especiales"} <= campos_err


def test_s02_s03_s05_listado_y_novedad_modo_novedades_conserva_servicio_y_ceros(
    app_convenios, fabrica_sesion_pruebas
):
    _, ids = app_convenios
    franja_des = ids["franjas"]["Desayuno"]
    franja_alm = ids["franjas"]["Almuerzo"]
    lector = LectorConvenios()
    mes = date(2026, 6, 1)

    with fabrica_sesion_pruebas() as db:
        # Festivo lunes 8 de junio 2026 (Corpus Christi) para probar S-03
        db.add(
            Festivo(
                fecha=date(2026, 6, 8),
                nombre="Corpus Christi",
                activo=True,
                registrado_por=ids["docencia_lider"],
                registrado_en=datetime(2026, 1, 2, 12, 0, 0),
            )
        )
        db.commit()

        # 1) Cargar «Listado del mes» con 2 médicos (incluye ceros a la izquierda)
        buf_listado = _crear_excel_listado(
            [
                [
                    1,
                    "0010987654",
                    "Ana María Torres",
                    "ENDOCRINOLOGÍA",
                    "Alimentación Normal",
                    20,
                    20,
                    0,
                    0,
                    "Base junio",
                ],
                [
                    2,
                    1020304050,
                    "Luis Carlos Mejía",
                    "PEDIATRÍA",
                    "Alimentación Vegetariana",
                    0,
                    18,
                    18,
                    0,
                    "",
                ],
            ]
        )
        carga1_id, ctx1, _ = _crear_carga_y_validar(
            db, lector, ids["docencia"], buf_listado, mes, "novedades"
        )
        assert lector.resumen(db, carga1_id) == {
            "nuevos": 2,
            "modificados": 0,
            "sin_cambios": 0,
            "a_terminar": 0,
        }
        filas1 = cargas_servicio.listar_filas_validas(db, carga1_id)
        res1 = lector.aplicar(db, ctx1, filas1)
        assert res1.detalle["convenios_creados"] == 2
        db.commit()

        # Documento preservado como texto con ceros iniciales
        med1 = db.scalars(select(Medico).where(Medico.documento == "0010987654")).first()
        assert med1 is not None
        assert med1.nombre_completo == "ANA MARÍA TORRES"
        conv1 = db.scalars(
            select(Convenio).where(Convenio.medico_id == med1.id, Convenio.mes == mes)
        ).first()
        assert conv1 is not None
        srv_inicial_id = conv1.servicio_medico_id
        assert srv_inicial_id is not None

        # 2) Cargar «Novedad del mes» (SIN Servicio, Desayuno vacío -> 0, S-02/S-03 fechas 6 y 8)
        buf_novedad = _crear_excel_novedad(
            filas=[
                [
                    1,
                    "0010987654",
                    "Ana María Torres",
                    "Alimentación Normal",
                    "",  # S-05: celda vacía en columna presente -> 0
                    18,
                    0,
                    0,
                    "Con turnos fin de semana",
                    "SI",  # sábado 6
                    "SI",  # lunes festivo 8 (S-03: solo importa el número del día 8)
                ]
            ],
            dias_columnas=[("S", 6), ("F", 8)],
        )
        carga2_id, ctx2, _ = _crear_carga_y_validar(
            db, lector, ids["docencia"], buf_novedad, mes, "novedades"
        )
        assert lector.resumen(db, carga2_id) == {
            "nuevos": 0,
            "modificados": 1,
            "sin_cambios": 0,
            "a_terminar": 0,
        }
        filas2 = cargas_servicio.listar_filas_validas(db, carga2_id)
        res2 = lector.aplicar(db, ctx2, filas2)
        assert res2.detalle["convenios_modificados"] == 1
        db.commit()

        # Verificar S-05: Servicio conservado, Desayuno -> 0, Almuerzo -> 18
        db.refresh(conv1)
        assert conv1.servicio_medico_id == srv_inicial_id
        cupos1 = {
            c.franja_id: c.cantidad
            for c in db.scalars(select(CupoComida).where(CupoComida.convenio_id == conv1.id)).all()
        }
        assert cupos1[franja_des] == 0
        assert cupos1[franja_alm] == 18

        # Verificar S-02 y S-03: fechas especiales 6 y 8 en franja Almuerzo
        fes1 = db.scalars(
            select(FechaEspecial)
            .where(FechaEspecial.convenio_id == conv1.id)
            .order_by(FechaEspecial.fecha.asc())
        ).all()
        assert [(fe.fecha, fe.franja_id) for fe in fes1] == [
            (date(2026, 6, 6), franja_alm),
            (date(2026, 6, 8), franja_alm),
        ]

        # El segundo médico (ausente en modo novedades) sigue vigente
        med2 = db.scalars(select(Medico).where(Medico.documento == "1020304050")).first()
        conv2 = db.scalars(
            select(Convenio).where(Convenio.medico_id == med2.id, Convenio.mes == mes)
        ).first()
        assert conv2 is not None and conv2.estado == "vigente"

        # Cambios en cambio_convenio con origen='excel' y fila_carga_id, y eventos sin PII
        cambios_excel = db.scalars(
            select(CambioConvenio).where(
                CambioConvenio.convenio_id == conv1.id, CambioConvenio.origen == "excel"
            )
        ).all()
        assert len(cambios_excel) >= 2
        assert all(ch.fila_carga_id is not None for ch in cambios_excel)

        evs = db.scalars(
            select(EventoPendiente).where(EventoPendiente.nombre == "convenio_actualizado")
        ).all()
        assert len(evs) == 3  # 2 creados + 1 modificado
        assert all("0010987654" not in str(e.datos) for e in evs)


def test_modo_reemplazar_resumen_y_termina_ausentes(app_convenios, fabrica_sesion_pruebas):
    _, ids = app_convenios
    lector = LectorConvenios()
    mes = date(2026, 6, 1)

    with fabrica_sesion_pruebas() as db:
        # Carga inicial con 2 médicos
        buf1 = _crear_excel_listado(
            [
                [1, "0010987654", "Ana María Torres", "ENDOCRINOLOGÍA", "Normal", 20, 20, 0, 0, ""],
                [2, "1020304050", "Luis Carlos Mejía", "PEDIATRÍA", "Normal", 0, 20, 0, 0, ""],
            ]
        )
        c1_id, ctx1, _ = _crear_carga_y_validar(db, lector, ids["docencia"], buf1, mes, "novedades")
        lector.aplicar(db, ctx1, cargas_servicio.listar_filas_validas(db, c1_id))
        db.commit()

        # Segunda carga en modo `reemplazar` solo con el primer médico (sin cambios)
        buf2 = _crear_excel_listado(
            [
                [1, "0010987654", "Ana María Torres", "ENDOCRINOLOGÍA", "Normal", 20, 20, 0, 0, ""],
            ]
        )
        c2_id, ctx2, _ = _crear_carga_y_validar(
            db, lector, ids["docencia"], buf2, mes, "reemplazar"
        )
        assert lector.resumen(db, c2_id) == {
            "nuevos": 0,
            "modificados": 0,
            "sin_cambios": 1,
            "a_terminar": 1,
        }
        res2 = lector.aplicar(db, ctx2, cargas_servicio.listar_filas_validas(db, c2_id))
        assert res2.detalle["convenios_sin_cambios"] == 1
        assert res2.detalle["convenios_terminados"] == 1
        db.commit()

        med2 = db.scalars(select(Medico).where(Medico.documento == "1020304050")).first()
        conv2 = db.scalars(
            select(Convenio).where(Convenio.medico_id == med2.id, Convenio.mes == mes)
        ).first()
        assert conv2 is not None
        assert conv2.estado == "terminado"
        ch_term = db.scalars(
            select(CambioConvenio).where(
                CambioConvenio.convenio_id == conv2.id, CambioConvenio.cambio == "terminado"
            )
        ).first()
        assert ch_term is not None
        assert ch_term.origen == "excel"


def test_alias_comida_cena_duplicado_en_archivo_bitacora_y_reemplazar_multilote(
    app_convenios, fabrica_sesion_pruebas
):
    """Verifica:
    1) Alias obligatorio 'Cena' (Excel) <-> 'Comida' (franja médica en P2).
    2) Modo `reemplazar` reanudable entre lotes sin estado en RAM (instancia nueva de lector).
    3) Documento duplicado en el mismo archivo produce observación `ya_registrado`.
    4) `aplicar` registra entrada en `bitacora`.
    """
    from sgda.modulos.auditoria.modelos import Bitacora
    from sgda.modulos.parametros.modelos import Franja

    _, ids = app_convenios
    mes = date(2026, 6, 1)

    with fabrica_sesion_pruebas() as db:
        # Renombrar la franja "Cena" a "Comida" como en las semillas reales de P2
        f_cena = db.get(Franja, ids["franjas"]["Cena"])
        assert f_cena is not None
        f_cena.nombre = "Comida"
        db.commit()

        # 1) Validar documento duplicado dentro del mismo archivo
        buf_dup = _crear_excel_listado(
            [
                [
                    1,
                    "0010987654",
                    "Ana María Torres",
                    "ENDOCRINOLOGÍA",
                    "Normal",
                    20,
                    20,
                    12,
                    0,
                    "",
                ],
                [
                    2,
                    "0010987654",
                    "Ana María Torres",
                    "ENDOCRINOLOGÍA",
                    "Normal",
                    20,
                    20,
                    12,
                    0,
                    "",
                ],
            ]
        )
        lector_val = LectorConvenios()
        _, _, filas_dup = _crear_carga_y_validar(
            db, lector_val, ids["docencia"], buf_dup, mes, "novedades"
        )
        assert filas_dup[0].estado == "valida"
        assert filas_dup[1].estado == "con_error"

        # 2) Carga inicial con 3 médicos y columna "Cena" mapeada a franja "Comida"
        buf_ini = _crear_excel_listado(
            [
                [
                    1,
                    "0010987654",
                    "Ana María Torres",
                    "ENDOCRINOLOGÍA",
                    "Normal",
                    20,
                    20,
                    12,
                    0,
                    "",
                ],
                [2, "1020304050", "Luis Carlos Mejía", "PEDIATRÍA", "Normal", 0, 20, 14, 0, ""],
                [3, "1030405060", "Pedro Ausente", "ORTOPEDIA", "Normal", 0, 10, 5, 0, ""],
            ]
        )
        c_ini, ctx_ini, _ = _crear_carga_y_validar(
            db, LectorConvenios(), ids["docencia"], buf_ini, mes, "novedades"
        )
        LectorConvenios().aplicar(db, ctx_ini, cargas_servicio.listar_filas_validas(db, c_ini))
        db.commit()

        # Verificar que "Cena" (12) quedó guardada en cupo_comida bajo la franja "Comida"
        med1 = db.scalars(select(Medico).where(Medico.documento == "0010987654")).one()
        conv1 = db.scalars(
            select(Convenio).where(Convenio.medico_id == med1.id, Convenio.mes == mes)
        ).one()
        cupos1 = {
            c.franja_id: c.cantidad
            for c in db.scalars(select(CupoComida).where(CupoComida.convenio_id == conv1.id)).all()
        }
        assert cupos1[f_cena.id] == 12

        # Bitácora registrada al aplicar carga
        bits = db.scalars(
            select(Bitacora).where(Bitacora.tabla == "convenio", Bitacora.accion == "aplicar_carga")
        ).all()
        assert len(bits) == 1

        # 3) Modo `reemplazar` en 2 lotes con instancias distintas de LectorConvenios (sin RAM)
        buf_rep = _crear_excel_listado(
            [
                [
                    1,
                    "0010987654",
                    "Ana María Torres",
                    "ENDOCRINOLOGÍA",
                    "Normal",
                    20,
                    20,
                    12,
                    0,
                    "",
                ],
                [2, "1020304050", "Luis Carlos Mejía", "PEDIATRÍA", "Normal", 0, 20, 14, 0, ""],
            ]
        )
        c_rep, ctx_rep, filas_rep_orm = _crear_carga_y_validar(
            db, LectorConvenios(), ids["docencia"], buf_rep, mes, "reemplazar"
        )
        todas_rep = cargas_servicio.listar_filas_validas(db, c_rep)
        assert len(todas_rep) == 2

        # Lote 1 (solo fila 1), marcar fila 1 como `incluida` como hace `cargas/trabajos.py`
        res_lote1 = LectorConvenios().aplicar(db, ctx_rep, [todas_rep[0]])
        assert res_lote1.detalle["convenios_terminados"] == 0
        filas_rep_orm[0].estado = "incluida"
        db.commit()

        # Lote 2 con una NUEVA instancia de LectorConvenios (cero memoria compartida):
        # debe conservar a med1 (de lote 1) y med2 (de lote 2) y terminar solo a med3.
        res_lote2 = LectorConvenios().aplicar(db, ctx_rep, [todas_rep[1]])
        assert res_lote2.detalle["convenios_terminados"] == 1
        db.commit()

        med2 = db.scalars(select(Medico).where(Medico.documento == "1020304050")).one()
        med3 = db.scalars(select(Medico).where(Medico.documento == "1030405060")).one()
        estados = {
            c.medico_id: c.estado
            for c in db.scalars(select(Convenio).where(Convenio.mes == mes)).all()
        }
        assert estados[med1.id] == "vigente"
        assert estados[med2.id] == "vigente"
        assert estados[med3.id] == "terminado"


def test_revalidar_fila_corregida_misma_carga_no_marca_duplicado(
    app_convenios, fabrica_sesion_pruebas
):
    """Re-validar la misma fila (mismo `numero_fila`) en la misma `carga_id` tras una
    corrección en B2 no debe disparar `ya_registrado`, mientras que una fila distinta
    con el mismo documento sí debe marcarse duplicada. Además la caché vive en `db.info`
    (no en la instancia singleton del lector)."""
    _, ids = app_convenios
    lector = LectorConvenios()
    mes = date(2026, 6, 1)

    with fabrica_sesion_pruebas() as db:
        buf = _crear_excel_listado(
            [
                [1, "0010987654", "Ana María Torres", "ENDOCRINOLOGÍA", "Keto", 20, 20, 0, 0, ""],
            ]
        )
        c_id, ctx, filas_orm = _crear_carga_y_validar(
            db, lector, ids["docencia"], buf, mes, "novedades"
        )
        assert len(filas_orm) == 1
        assert filas_orm[0].estado == "con_error"
        assert not hasattr(lector, "_cache_validacion")
        assert ("convenios_val", c_id, mes) in db.info

        # Corregir `tipo_menu` y re-validar la misma fila (`numero_fila` igual) en la misma sesión
        datos_corregidos = dict(filas_orm[0].datos_originales)
        datos_corregidos["tipo_menu"] = "Normal"
        res_reval = lector.validar(
            db,
            ctx,
            FilaLeida(numero_fila=filas_orm[0].numero_fila, datos=datos_corregidos),
        )
        assert not res_reval.observaciones
        assert res_reval.resultado == "nuevo"

        # Otra fila (numero_fila distinto) con el mismo documento en la misma carga SÍ es duplicado
        res_dup = lector.validar(
            db,
            ctx,
            FilaLeida(numero_fila=filas_orm[0].numero_fila + 1, datos=datos_corregidos),
        )
        assert any(
            o.tipo == "ya_registrado" and o.campo == "documento" for o in res_dup.observaciones
        )

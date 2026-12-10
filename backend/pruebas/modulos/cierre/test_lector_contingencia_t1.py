from __future__ import annotations

import io
from datetime import UTC, date, datetime, time

import openpyxl
import pytest
from sqlalchemy import select

from pruebas.modulos.programacion.test_consultas_t5 import publicada
from pruebas.modulos.programacion.test_servicios_dietas_t6 import _envio
from pruebas.modulos.programacion.test_versiones_t4 import FECHA, _carga, base
from sgda.core.errores import DatosInvalidos, SinPermiso
from sgda.core.seguridad import UsuarioActual
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.cargas.modelos import FilaCarga
from sgda.modulos.cierre import lector as modulo_lector
from sgda.modulos.cierre.lector import LECTOR
from sgda.modulos.consumos_medicos.modelos import ComidaMedico
from sgda.modulos.convenios.modelos import Medico
from sgda.modulos.envios.modelos import Envio
from sgda.modulos.parametros.modelos import (
    Contrato,
    Franja,
    HorarioFranja,
    MenuDieta,
    MenuFranja,
    Periodo,
)
from sgda.modulos.programacion.modelos import DietaProgramada, Seccion

assert base
assert publicada


def _xlsx(filas: list[list[object]]) -> bytes:
    libro = openpyxl.Workbook()
    hoja = libro.active
    for fila in filas:
        hoja.append(fila)
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def _periodo(fabrica, desde: date, hasta: date, estado: str) -> int:
    with fabrica() as db, db.begin():
        contrato = db.scalars(select(Contrato)).first()
        periodo = Periodo(
            contrato_id=contrato.id,
            nombre=f"{desde.isoformat()} a {hasta.isoformat()}",
            tipo="mensual",
            desde=desde,
            hasta=hasta,
            estado=estado,
        )
        db.add(periodo)
        db.flush()
        return periodo.id


def _medico(fabrica, documento: str, nombre: str) -> int:
    with fabrica() as db, db.begin():
        medico = Medico(documento=documento, nombre_completo=nombre)
        db.add(medico)
        db.flush()
        return medico.id


def _menu_medicos(fabrica, base) -> int:
    with fabrica() as db, db.begin():
        contrato = db.scalars(select(Contrato)).first()
        item = MenuDieta(
            contrato_id=contrato.id,
            categoria="menu_medico",
            nombre="Almuerzo de médicos",
            codigo="AM",
            sin_servicio=False,
            disponible_desde=date(2026, 1, 1),
            motivo="semilla",
        )
        db.add(item)
        db.flush()
        db.add(MenuFranja(menu_dieta_id=item.id, franja_id=base["almuerzo"]))
        return item.id


def _cargar(fabrica, datos, subtipo, contenido, *, periodo_id=None, tardia=False, fecha=FECHA):
    with fabrica() as db, db.begin():
        carga = _carga(
            db,
            datos["usuario"],
            "contingencia",
            subtipo=subtipo,
            fecha_servicio=fecha,
            franja_id=datos["almuerzo"],
            periodo_id=periodo_id,
        )
        carga.tardia = tardia
        contexto = cargas.ContextoCarga(
            carga_id=carga.id,
            tipo="contingencia",
            subtipo=subtipo,
            cargada_por=datos["usuario"],
            periodo_id=periodo_id,
            fecha_servicio=fecha,
            franja_id=datos["almuerzo"],
            tardia=tardia,
        )
        resultados = []
        for fila in LECTOR.leer(io.BytesIO(contenido), "xlsx").filas:
            resultado = LECTOR.validar(db, contexto, fila)
            db.add(
                FilaCarga(
                    carga_id=carga.id,
                    numero_fila=fila.numero_fila,
                    datos_originales=dict(fila.datos),
                    estado=resultado.estado_fila,
                    **resultado.vinculos,
                )
            )
            db.flush()
            resultados.append(resultado)
        return contexto, resultados


def _aplicar(fabrica, contexto, correcciones=None):
    with fabrica() as db, db.begin():
        filas = [
            cargas.FilaParaAplicar(
                id=f.id,
                numero_fila=f.numero_fila,
                datos=f.datos_originales,
                vinculos={},
                resultado="nuevo",
                correcciones=(correcciones or {}).get(f.numero_fila, {}),
            )
            for f in db.scalars(
                select(FilaCarga)
                .where(FilaCarga.carga_id == contexto.carga_id)
                .order_by(FilaCarga.numero_fila)
            )
            if f.estado == "valida" or (correcciones or {}).get(f.numero_fila)
        ]
        return LECTOR.aplicar(db, contexto, filas)


def _tipos(resultado) -> list[str]:
    return [o.tipo for o in resultado.observaciones]


PC01 = ["Historia clínica", "Sección", "Cama", "Dieta", "Observaciones"]


def test_el_lector_queda_registrado_en_b2():
    assert cargas.obtener_lector("contingencia") is LECTOR
    assert LECTOR.subtipos == ("pc01", "pc02", "pc03")
    assert LECTOR.campos_requeridos == ("fecha_servicio", "franja_id", "motivo")


def test_cl01_permiso_por_subtipo():
    assert LECTOR.permiso_cargar("pc01") == "cargas.contingencia_hoteleria"
    assert LECTOR.permiso_cargar("pc03") == "cargas.contingencia_hoteleria"
    assert LECTOR.permiso_cargar("pc02") == "cargas.contingencia_envios"


def _usuario(permisos: frozenset[str]) -> UsuarioActual:
    return UsuarioActual(
        id=1,
        usuario="u",
        nombre="U",
        rol="hoteleria",
        rol_base="hoteleria",
        es_lider=False,
        permisos=permisos,
        sesion_id=1,
    )


def test_cl01_subtipo_desconocido_y_rol_equivocado(fabrica_sesion_pruebas, base):
    campos = {"fecha_servicio": "2026-12-20", "franja_id": str(base["almuerzo"]), "motivo": "x"}
    hoteleria = _usuario(frozenset({"cargas.contingencia_hoteleria"}))
    contratista = _usuario(frozenset({"cargas.contingencia_envios"}))
    with fabrica_sesion_pruebas() as db:
        with pytest.raises(DatosInvalidos):
            cargas.crear_carga(
                db,
                hoteleria,
                tipo="contingencia",
                nombre_archivo="a.xlsx",
                flujo=io.BytesIO(b""),
                subtipo="pc04",
                campos_crudos=campos,
            )
        with pytest.raises(SinPermiso):
            cargas.crear_carga(
                db,
                hoteleria,
                tipo="contingencia",
                nombre_archivo="a.xlsx",
                flujo=io.BytesIO(b""),
                subtipo="pc02",
                campos_crudos=campos,
            )
        for subtipo in ("pc01", "pc03"):
            with pytest.raises(SinPermiso):
                cargas.crear_carga(
                    db,
                    contratista,
                    tipo="contingencia",
                    nombre_archivo="a.xlsx",
                    flujo=io.BytesIO(b""),
                    subtipo=subtipo,
                    campos_crudos=campos,
                )


def test_campos_del_formulario(fabrica_sesion_pruebas, base):
    with fabrica_sesion_pruebas() as db:
        assert (
            LECTOR.validar_campos(
                db, {"fecha_servicio": FECHA, "franja_id": base["almuerzo"], "motivo": "Sin red"}
            )
            == {}
        )
        errores = LECTOR.validar_campos(
            db, {"fecha_servicio": FECHA, "franja_id": 999999, "motivo": "  "}
        )
    assert set(errores) == {"franja_id", "motivo"}


def test_s17_pc01_crea_dietas_de_contingencia(fabrica_sesion_pruebas, base):
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto")
    contenido = _xlsx(
        [
            ["FORMATO PC-01 · DIETAS DE CONTINGENCIA"],
            [],
            PC01,
            ["1000000001", "05C", "50501", "BLANDA", "Sin sal"],
            ["9999999999", "05C", "", "BLANDA", ""],
            ["1000000003", "12S", "", "DIETA INVENTADA", ""],
            ["1000000002", "", "", str(base["HIPOGLUCIDA"]), ""],
        ]
    )
    contexto, resultados = _cargar(fabrica_sesion_pruebas, base, "pc01", contenido)
    assert [r.estado_fila for r in resultados] == ["valida", "con_error", "con_error", "valida"]
    assert resultados[0].vinculos["paciente_id"] == base["ana"]
    assert resultados[0].vinculos["menu_dieta_id"] == base["BLANDA"]
    assert resultados[1].observaciones[0].campo == "historia_clinica"
    assert resultados[2].observaciones[0].campo == "dieta"
    aplicada = _aplicar(fabrica_sesion_pruebas, contexto)
    assert (aplicada.filas_aplicadas, aplicada.filas_omitidas) == (2, 0)
    with fabrica_sesion_pruebas() as db:
        dietas = db.scalars(
            select(DietaProgramada).where(DietaProgramada.fila_carga_id.is_not(None))
        ).all()
        por_paciente = {d.paciente_id: d for d in dietas}
        assert set(por_paciente) == {base["ana"], base["luis"]}
        assert por_paciente[base["ana"]].menu_dieta_id == base["BLANDA"]
        assert por_paciente[base["ana"]].observaciones == "Sin sal"
        assert por_paciente[base["luis"]].menu_dieta_id == base["HIPOGLUCIDA"]
        assert {d.fecha for d in dietas} == {FECHA}


def test_s17_pc01_correccion_se_aplica(fabrica_sesion_pruebas, base):
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto")
    contenido = _xlsx([PC01, ["1000000003", "12S", "", "DIETA INVENTADA", ""]])
    contexto, resultados = _cargar(fabrica_sesion_pruebas, base, "pc01", contenido)
    assert resultados[0].estado_fila == "con_error"
    aplicada = _aplicar(fabrica_sesion_pruebas, contexto, {2: {"dieta": "BLANDA"}})
    assert aplicada.filas_aplicadas == 1
    with fabrica_sesion_pruebas() as db:
        dieta = db.scalars(
            select(DietaProgramada).where(DietaProgramada.paciente_id == base["sofia"])
        ).one()
        assert dieta.menu_dieta_id == base["BLANDA"]


def test_s17_pc01_seccion_ya_enviada(fabrica_sesion_pruebas, publicada):
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "en_revision")
    envio_id = _envio(fabrica_sesion_pruebas, publicada)
    with fabrica_sesion_pruebas() as db, db.begin():
        db.get(DietaProgramada, publicada["dietas"][publicada["ana"]]).envio_id = envio_id
    contenido = _xlsx(
        [
            PC01,
            ["1000000002", "", "", "BLANDA", ""],
            ["1000000003", "", "", "BLANDA", ""],
        ]
    )
    contexto, resultados = _cargar(
        fabrica_sesion_pruebas, publicada, "pc01", contenido, tardia=True
    )
    assert _tipos(resultados[0]) == ["seccion_ya_enviada"]
    assert _tipos(resultados[1]) == []
    aplicada = _aplicar(fabrica_sesion_pruebas, contexto, {2: {"dieta": "BLANDA"}})
    assert (aplicada.filas_aplicadas, aplicada.filas_omitidas) == (1, 1)


def test_s17_periodo_aprobado_queda_fuera(fabrica_sesion_pruebas, base):
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "aprobado")
    contenido = _xlsx([PC01, ["1000000001", "", "", "BLANDA", ""]])
    contexto, resultados = _cargar(fabrica_sesion_pruebas, base, "pc01", contenido)
    assert _tipos(resultados[0]) == ["fuera_del_periodo"]
    assert "aprobado" in resultados[0].observaciones[0].que_corregir
    aplicada = _aplicar(fabrica_sesion_pruebas, contexto, {2: {"observaciones": "nota"}})
    assert aplicada.filas_aplicadas == 0


def test_s17_sin_periodo_queda_fuera(fabrica_sesion_pruebas, base):
    contenido = _xlsx([PC01, ["1000000001", "", "", "BLANDA", ""]])
    _, resultados = _cargar(fabrica_sesion_pruebas, base, "pc01", contenido)
    assert _tipos(resultados[0]) == ["fuera_del_periodo"]


def test_cl02_fechas_de_otro_periodo(fabrica_sesion_pruebas, base):
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 15), "en_revision")
    abierto = _periodo(fabrica_sesion_pruebas, date(2026, 12, 16), date(2026, 12, 31), "abierto")
    _medico(fabrica_sesion_pruebas, "0010987654", "CARLOS PRUEBA")
    _menu_medicos(fabrica_sesion_pruebas, base)
    contenido = _xlsx(
        [
            ["Documento", "Nombre", "Fecha", "Franja", "Menú"],
            ["0010987654", "CARLOS PRUEBA", "10/12/2026", "Almuerzo", "AM"],
            ["0010987654", "CARLOS PRUEBA", "2026-12-20", "Almuerzo", "AM"],
        ]
    )
    _, resultados = _cargar(fabrica_sesion_pruebas, base, "pc03", contenido, periodo_id=abierto)
    assert _tipos(resultados[0]) == ["fuera_del_periodo"]
    assert resultados[0].observaciones[0].que_corregir == (
        "Sube por separado lo del 20 dic y lo del 10 dic."
    )
    assert _tipos(resultados[1]) == []


def test_s17_pc03_comidas_de_medicos(fabrica_sesion_pruebas, base):
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto")
    medico = _medico(fabrica_sesion_pruebas, "0010987654", "CARLOS PRUEBA")
    _medico(fabrica_sesion_pruebas, "1020304050", "LAURA PRUEBA")
    menu = _menu_medicos(fabrica_sesion_pruebas, base)
    contenido = _xlsx(
        [
            ["Documento", "Nombre", "Fecha", "Franja", "Menú"],
            ["0010987654", "CARLOS PRUEBA", "2026-12-20", "almuerzo", "almuerzo de medicos"],
            ["0010987654", "CARLOS PRUEBA", "2026-12-20", "Almuerzo", "AM"],
            ["5555555555", "NADIE", "2026-12-20", "Almuerzo", "AM"],
            ["0010987654", "CARLOS PRUEBA", "2026-12-20", "Desayuno de prueba", "AM"],
            ["1020304050", "LAURA PRUEBA", "2026-12-20", "Almuerzo", ""],
            ["1020304050", "LAURA PRUEBA", "2026-12-21", "Almuerzo", "SOPA"],
        ]
    )
    contexto, resultados = _cargar(fabrica_sesion_pruebas, base, "pc03", contenido)
    assert _tipos(resultados[0]) == []
    assert resultados[0].vinculos["medico_id"] == medico
    assert resultados[0].vinculos["menu_dieta_id"] == menu
    assert _tipos(resultados[1]) == ["ya_registrado"]
    assert "fila 2" in resultados[1].observaciones[0].que_corregir
    assert resultados[2].observaciones[0].campo == "documento"
    assert resultados[3].observaciones[0].campo == "franja"
    assert resultados[4].observaciones[0].que_corregir == (
        "El médico no tiene convenio vigente ese mes: escribe el menú."
    )
    assert resultados[5].observaciones[0].campo == "menu"
    aplicada = _aplicar(fabrica_sesion_pruebas, contexto)
    assert aplicada.filas_aplicadas == 1
    with fabrica_sesion_pruebas() as db:
        comida = db.scalars(select(ComidaMedico)).one()
        assert (comida.medico_id, comida.fecha, comida.origen) == (medico, FECHA, "contingencia")
        assert comida.menu_dieta_id == menu
        # Bitácora del módulo dueño: quien subió la carga, sin un rol inventado.
        fila = db.scalars(
            select(Bitacora).where(
                Bitacora.tabla == "comida_medico", Bitacora.registro_id == comida.id
            )
        ).one()
        assert (fila.usuario_id, fila.rol) == (base["usuario"], None)
    _, otra = _cargar(
        fabrica_sesion_pruebas,
        base,
        "pc03",
        _xlsx([["Documento", "Fecha", "Menú"], ["0010987654", "2026-12-20", "AM"]]),
    )
    assert _tipos(otra[0]) == ["ya_registrado"]
    assert otra[0].observaciones[0].que_corregir == "Esa comida ya está registrada en el sistema."


def _codigo_seccion_de_ana(fabrica, datos) -> tuple[int, str]:
    with fabrica() as db:
        dieta = db.get(DietaProgramada, datos["dietas"][datos["ana"]])
        return dieta.seccion_id, db.get(Seccion, dieta.seccion_id).codigo


def test_s17_pc02_crea_envio_de_contingencia_en_p5(fabrica_sesion_pruebas, publicada):
    """PC-02 con P5 real [API 12.1]: el envío nace `origen=contingencia`, `tardio`, con su
    fila de carga, y marca enviadas las dietas pendientes de la sección (CL-04)."""
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "en_revision")
    seccion_id, codigo = _codigo_seccion_de_ana(fabrica_sesion_pruebas, publicada)
    contenido = _xlsx(
        [
            ["Fecha", "Franja", "Sección", "Hora de envío"],
            ["2026-12-20", "Almuerzo", codigo.lower(), time(12, 40)],
            ["2026-12-20", "Almuerzo", "99Z", "25:00"],
        ]
    )
    contexto, resultados = _cargar(
        fabrica_sesion_pruebas, publicada, "pc02", contenido, tardia=True
    )
    assert _tipos(resultados[0]) == []
    assert {o.campo for o in resultados[1].observaciones} == {"seccion", "hora"}
    aplicada = _aplicar(fabrica_sesion_pruebas, contexto)
    assert (aplicada.filas_aplicadas, aplicada.filas_omitidas) == (1, 0)
    with fabrica_sesion_pruebas() as db:
        envio = db.scalars(select(Envio).where(Envio.origen == "contingencia")).one()
        assert (envio.fecha, envio.franja_id, envio.seccion_id) == (
            FECHA,
            publicada["almuerzo"],
            seccion_id,
        )
        assert envio.tardio is True
        assert envio.fila_carga_id is not None
        assert envio.confirmado_en == datetime(2026, 12, 20, 17, 40)
        dieta = db.get(DietaProgramada, publicada["dietas"][publicada["ana"]])
        assert dieta.envio_id == envio.id


def test_s17_pc02_ya_registrado_con_envio_real(fabrica_sesion_pruebas, publicada):
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "en_revision")
    _envio(fabrica_sesion_pruebas, publicada)
    _, codigo = _codigo_seccion_de_ana(fabrica_sesion_pruebas, publicada)
    contenido = _xlsx([["Sección", "Hora de envío"], [codigo, "1:05 pm"]])
    _, resultados = _cargar(fabrica_sesion_pruebas, publicada, "pc02", contenido, tardia=True)
    assert _tipos(resultados[0]) == ["ya_registrado"]


def test_s17_aplicar_cuenta_el_motivo_de_las_filas_omitidas(fabrica_sesion_pruebas, publicada):
    """Si el periodo se aprueba entre validar y aplicar, la fila no entra y el resultado
    dice por qué (solo conteos, sin datos de la fila)."""
    periodo_id = _periodo(
        fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "en_revision"
    )
    _, codigo = _codigo_seccion_de_ana(fabrica_sesion_pruebas, publicada)
    contenido = _xlsx([["Sección", "Hora de envío"], [codigo, "12:40"]])
    contexto, resultados = _cargar(
        fabrica_sesion_pruebas, publicada, "pc02", contenido, tardia=True
    )
    assert _tipos(resultados[0]) == []
    with fabrica_sesion_pruebas() as db, db.begin():
        db.get(Periodo, periodo_id).estado = "aprobado"
    aplicada = _aplicar(fabrica_sesion_pruebas, contexto)
    assert (aplicada.filas_aplicadas, aplicada.filas_omitidas) == (0, 1)
    assert aplicada.detalle == {"pc02": 0, "omitidas_con_observacion": 1}
    with fabrica_sesion_pruebas() as db:
        assert db.scalars(select(Envio)).first() is None


def test_cl08_encabezados_con_tildes_espacios_y_columna_faltante(fabrica_sesion_pruebas, base):
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto")
    contenido = _xlsx(
        [
            ["Hospital Militar"],
            ["  HISTORIA   CLÍNICA ", "Sección:", "Observación"],
            ["1000000001", "05C", "x"],
        ]
    )
    _, resultados = _cargar(fabrica_sesion_pruebas, base, "pc01", contenido)
    assert resultados[0].observaciones[0].que_corregir == (
        "Falta la columna «Dieta» del formato PC-01."
    )
    with pytest.raises(cargas.ArchivoIlegible):
        LECTOR.leer(io.BytesIO(_xlsx([["Nada", "que ver"], ["1", "2"]])), "xlsx")


def test_lee_csv_con_punto_y_coma():
    contenido = "Historia clínica;Dieta\n1000000001;BLANDA\n;\n".encode()
    filas = list(LECTOR.leer(io.BytesIO(contenido), "csv").filas)
    assert [(f.numero_fila, dict(f.datos)) for f in filas] == [
        (2, {"historia_clinica": "1000000001", "dieta": "BLANDA"})
    ]


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("12:40", time(12, 40)),
        ("9:05", time(9, 5)),
        ("1:05 pm", time(13, 5)),
        ("12:10 a. m.", time(0, 10)),
        ("12:00 m.", time(12, 0)),
        ("14:00 hrs", time(14, 0)),
        ("2026-12-20T14:30", time(14, 30)),
        ("25:00", None),
        ("", None),
    ],
)
def test_horas(texto, esperado):
    assert modulo_lector.hora_de_texto(texto) == esperado


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("2026-12-20", date(2026, 12, 20)),
        ("20/12/2026", date(2026, 12, 20)),
        ("20-12-2026", date(2026, 12, 20)),
        ("31/02/2026", None),
    ],
)
def test_fechas(texto, esperado):
    assert modulo_lector.fecha_de_texto(texto) == esperado


def test_enviado_en_en_utc():
    local = datetime.combine(date(2026, 12, 20), time(12, 40), tzinfo=modulo_lector.ZONA_LOCAL)
    assert local.astimezone(UTC).replace(tzinfo=None) == datetime(2026, 12, 20, 17, 40)


def test_celda_de_solo_hora_a_medianoche_sigue_siendo_hora():
    """En `.xls`, 00:00 llega como la fecha base de Excel; no debe leerse como una fecha."""
    assert modulo_lector._texto_celda(datetime(1899, 12, 31, 0, 0)) == "00:00"
    assert modulo_lector._texto_celda(datetime(1899, 12, 30, 23, 15)) == "23:15"
    assert modulo_lector._texto_celda(datetime(2026, 12, 20, 0, 0)) == "2026-12-20"


def test_s17_csv_de_excel_en_espanol_cp1252():
    contenido = "Historia clínica;Sección;Dieta\n1000000001;05C;BLANDA\n".encode("cp1252")
    matriz = modulo_lector.matriz_desde_bytes(contenido, "csv")
    (fila,) = modulo_lector.filas_desde_matriz(matriz)
    assert fila.datos == {"historia_clinica": "1000000001", "seccion": "05C", "dieta": "BLANDA"}


def test_s17_pc03_comida_repetida_en_el_archivo_entra_una_vez(fabrica_sesion_pruebas, base):
    """La fila corregida y su copia posterior: entra la primera y la otra queda fuera. Antes
    cada una veía a la otra como «la copia» y no entraba ninguna."""
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto")
    medico = _medico(fabrica_sesion_pruebas, "0010987654", "CARLOS PRUEBA")
    _menu_medicos(fabrica_sesion_pruebas, base)
    contenido = _xlsx(
        [
            ["Documento", "Fecha", "Franja", "Menú"],
            ["0010987654", "2026-12-20", "Almuerzo", "SOPA"],
            ["0010987654", "2026-12-20", "Almuerzo", "AM"],
        ]
    )
    contexto, resultados = _cargar(fabrica_sesion_pruebas, base, "pc03", contenido)
    assert resultados[0].observaciones[0].campo == "menu"
    assert _tipos(resultados[1]) == []
    with fabrica_sesion_pruebas() as db, db.begin():
        fila = db.scalars(
            select(FilaCarga).where(
                FilaCarga.carga_id == contexto.carga_id, FilaCarga.numero_fila == 2
            )
        ).one()
        fila.estado = "corregida"
        fila.medico_id = medico
    aplicada = _aplicar(fabrica_sesion_pruebas, contexto, {2: {"menu": "AM"}})
    assert (aplicada.filas_aplicadas, aplicada.filas_omitidas) == (1, 1)
    with fabrica_sesion_pruebas() as db:
        assert len(db.scalars(select(ComidaMedico)).all()) == 1


def _franja_cena(fabrica, datos, aplica_a: str, orden: int) -> int:
    with fabrica() as db, db.begin():
        contrato = db.scalars(select(Contrato)).first()
        franja = Franja(
            contrato_id=contrato.id,
            tipo="normal",
            nombre="Cena",
            orden=orden,
            aplica_a=aplica_a,
            activa=True,
        )
        db.add(franja)
        db.flush()
        db.add(
            HorarioFranja(
                franja_id=franja.id,
                desde=time(18, 0),
                hasta=time(19, 30),
                vigente_desde=date(2026, 1, 1),
                motivo="semilla",
                registrado_por=datos["usuario"],
                registrado_en=datetime(2026, 1, 1, 12, 0),
            )
        )
        return franja.id


def test_s17_franja_con_el_mismo_nombre_para_pacientes_y_medicos(fabrica_sesion_pruebas, base):
    """El contrato tiene «Cena» de pacientes y «Cena» de médicos: PC-03 toma la de médicos
    y PC-01 la de pacientes (antes tomaba la primera y PC-03 fallaba)."""
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto")
    pacientes = _franja_cena(fabrica_sesion_pruebas, base, "pacientes", 4)
    medicos = _franja_cena(fabrica_sesion_pruebas, base, "medicos", 5)
    _medico(fabrica_sesion_pruebas, "0010987654", "CARLOS PRUEBA")
    _, comidas = _cargar(
        fabrica_sesion_pruebas,
        base,
        "pc03",
        _xlsx([["Documento", "Fecha", "Franja", "Menú"], ["0010987654", "2026-12-20", "Cena", ""]]),
    )
    assert comidas[0].vinculos["franja_id"] == medicos
    assert all(o.campo != "franja" for o in comidas[0].observaciones)
    _, dietas = _cargar(
        fabrica_sesion_pruebas,
        base,
        "pc01",
        _xlsx(
            [
                ["Historia clínica", "Fecha", "Franja", "Dieta"],
                ["1000000001", "2026-12-20", "Cena", "BLANDA"],
            ]
        ),
    )
    assert dietas[0].vinculos["franja_id"] == pacientes


def test_cl02_fila_fuera_del_periodo_no_bloquea_la_carga(fabrica_sesion_pruebas, base):
    """Una fila de otro periodo solo lleva `fuera_del_periodo` (se acepta con nota): sin
    errores del formato que impidan aplicar las demás filas. Hallazgo de la prueba e2e."""
    # B2 asigna a la carga el periodo de su fecha de servicio (diciembre, en revisión).
    diciembre = _periodo(
        fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "en_revision"
    )
    _periodo(fabrica_sesion_pruebas, date(2027, 1, 1), date(2027, 1, 31), "abierto")
    _medico(fabrica_sesion_pruebas, "0010987654", "CARLOS PRUEBA")
    _menu_medicos(fabrica_sesion_pruebas, base)
    contenido = _xlsx(
        [
            ["Documento", "Fecha", "Franja", "Menú"],
            ["0010987654", "2026-12-20", "Almuerzo", "AM"],
            # Enero: sin menú y sin convenio vigente; antes sumaba un error bloqueante.
            ["0010987654", "2027-01-05", "Almuerzo", ""],
            ["5555555555", "2027-01-06", "Almuerzo", ""],
        ]
    )
    contexto, resultados = _cargar(
        fabrica_sesion_pruebas, base, "pc03", contenido, periodo_id=diciembre, tardia=True
    )
    assert _tipos(resultados[0]) == []
    assert _tipos(resultados[1]) == ["fuera_del_periodo"]
    assert _tipos(resultados[2]) == ["fuera_del_periodo"]
    # `fuera_del_periodo` se acepta con nota (B2); ningún error del formato se suma.
    aplicada = _aplicar(fabrica_sesion_pruebas, contexto)
    assert aplicada.filas_aplicadas == 1

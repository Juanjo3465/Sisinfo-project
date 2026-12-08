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
from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.cargas.modelos import FilaCarga
from sgda.modulos.cierre import contingencia_envios
from sgda.modulos.cierre import lector as modulo_lector
from sgda.modulos.cierre.lector import LECTOR
from sgda.modulos.consumos_medicos.modelos import ComidaMedico
from sgda.modulos.convenios.modelos import Medico
from sgda.modulos.parametros.modelos import Contrato, MenuDieta, MenuFranja, Periodo
from sgda.modulos.programacion.modelos import DietaProgramada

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
    _, otra = _cargar(
        fabrica_sesion_pruebas,
        base,
        "pc03",
        _xlsx([["Documento", "Fecha", "Menú"], ["0010987654", "2026-12-20", "AM"]]),
    )
    assert _tipos(otra[0]) == ["ya_registrado"]
    assert otra[0].observaciones[0].que_corregir == "Esa comida ya está registrada en el sistema."


class _EnviosFalsos:
    def __init__(self, registrados=()):
        self.registrados = set(registrados)
        self.creados: list[dict] = []

    def envio_registrado(self, db, *, fecha, franja_id, seccion_id, paciente_id):
        return (fecha, franja_id, seccion_id) in self.registrados

    def crear_envio_contingencia(self, db, **datos):
        self.creados.append(datos)
        return len(self.creados)


@pytest.fixture
def envios_falsos():
    falsos = _EnviosFalsos()
    contingencia_envios.usar_envios(falsos)
    yield falsos
    contingencia_envios.usar_envios(None)


def test_s17_pc02_sin_modulo_de_envios(fabrica_sesion_pruebas, base):
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto")
    contenido = _xlsx([["Sección", "Hora de envío"], ["05C", "12:40"]])
    _, resultados = _cargar(fabrica_sesion_pruebas, base, "pc02", contenido)
    assert resultados[0].estado_fila == "con_error"
    assert "envíos" in resultados[0].observaciones[0].que_corregir


def test_s17_pc02_envios_de_contingencia(fabrica_sesion_pruebas, base, envios_falsos):
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "en_revision")
    with fabrica_sesion_pruebas() as db:
        seccion_12s = modulo_lector.programacion.seccion_por_codigo(db, "12S")
    envios_falsos.registrados.add((FECHA, base["almuerzo"], seccion_12s))
    contenido = _xlsx(
        [
            ["Fecha", "Franja", "Sección", "Hora de envío"],
            ["2026-12-20", "Almuerzo", "05c", time(12, 40)],
            ["2026-12-20", "Almuerzo", "12S", "1:05 pm"],
            ["2026-12-20", "Almuerzo", "99Z", "25:00"],
        ]
    )
    contexto, resultados = _cargar(fabrica_sesion_pruebas, base, "pc02", contenido, tardia=True)
    assert _tipos(resultados[0]) == []
    assert _tipos(resultados[1]) == ["ya_registrado"]
    assert {o.campo for o in resultados[2].observaciones} == {"seccion", "hora"}
    aplicada = _aplicar(fabrica_sesion_pruebas, contexto)
    assert aplicada.filas_aplicadas == 1
    (creado,) = envios_falsos.creados
    assert creado["fecha"] == FECHA
    assert creado["franja_id"] == base["almuerzo"]
    assert creado["enviado_en"] == datetime(2026, 12, 20, 17, 40)
    assert creado["usuario_id"] == base["usuario"]
    assert creado["paciente_id"] is None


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

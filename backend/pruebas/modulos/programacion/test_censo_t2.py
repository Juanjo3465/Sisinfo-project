from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import openpyxl
import pytest
from sqlalchemy import func, select

from sgda.core.errores import DatosInvalidos
from sgda.modulos.acceso.modelos import Rol, Usuario
from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.cargas.modelos import Carga, FilaCarga
from sgda.modulos.programacion import dominio
from sgda.modulos.programacion import servicio as servicio_programacion
from sgda.modulos.programacion.lector import LECTORES_CENSO, LectorCenso, leer_censo
from sgda.modulos.programacion.modelos import (
    Area,
    Cama,
    CriterioPrioridad,
    Especialidad,
    Paciente,
    RegistroCenso,
    Seccion,
    Servicio,
)

MUESTRA_XLS = Path(__file__).parent / "muestras" / "censo_hospitalizacion.xls"
COLUMNAS = [
    "CAMA",
    "INGRESO",
    "HISTORIA",
    "NOMBRE DEL PACIENTE",
    None,
    "EDAD",
    "CAT",
    "GRAD",
    "FUERZA",
    "FECHA/ING",
    "DIAS",
    "ESPECIALIDAD",
    "COD DIAG",
    "DIAGNOSTICO",
]
CAMPOS_GUARDADOS = {
    "cama",
    "numero_ingreso",
    "historia_clinica",
    "nombre",
    "edad",
    "fecha_ingreso",
    "especialidad",
    "numero_fila",
    "seccion_codigo",
    "seccion_nombre",
    "generado_en",
}


def _censo_xlsx(
    ruta: Path,
    secciones: list[tuple[str, list[tuple], int | None]],
    generado: str | None = "Generado: 04/12/2026 13:00",
    total: int | None = None,
    columnas: list[str | None] = COLUMNAS,
) -> Path:
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.append(["CENSO POR TRIANGULO"])
    hoja.append([generado])
    hoja.append([])
    hoja.append(columnas)
    if "NOMBRE DEL PACIENTE" in columnas:
        j = columnas.index("NOMBRE DEL PACIENTE") + 1
        hoja.merge_cells(start_row=4, start_column=j, end_row=4, end_column=j + 1)
    leidos = 0
    for titulo, pacientes, declarado in secciones:
        hoja.append([titulo])
        hoja.merge_cells(
            start_row=hoja.max_row, start_column=1, end_row=hoja.max_row, end_column=14
        )
        for cama, ingreso, historia, nombre, edad, fecha, especialidad in pacientes:
            hoja.append(
                [
                    cama,
                    ingreso,
                    historia,
                    nombre,
                    None,
                    edad,
                    "OF",
                    "CT",
                    "EJC",
                    fecha,
                    2,
                    especialidad,
                    "Z000",
                    "DIAGNOSTICO DE PRUEBA",
                ]
            )
        hoja.append(["CANTIDAD PACIENTES", None, None, titulo.split(" ", 1)[1], None, declarado])
        leidos += len(pacientes)
    hoja.append([])
    hoja.append(["CANTIDAD PACIENTES HOSPITALIZADOS", None, None, None, None, total or leidos])
    libro.save(ruta)
    return ruta


def _p(cama, ingreso, historia, nombre, edad=40, fecha="01/12/2026 08:00", esp="MEDICINA"):
    return (cama, ingreso, historia, nombre, edad, fecha, esp)


def test_lee_el_xls_de_muestra():
    censo = leer_censo(MUESTRA_XLS)
    assert censo.generado_en == datetime(2026, 12, 4, 5, 30)
    assert [(s.codigo, s.nombre, s.declarados) for s in censo.secciones] == [
        ("02C", "UCI POS QUIRURGICA", 2),
        ("12S", "DOCE SUR", 3),
    ]
    filas = censo.filas()
    assert len(filas) == 5
    assert filas[0]["nombre"] == "ANA PRUEBA UNO"
    assert filas[0]["fecha_ingreso"] == "2026-12-01T08:15"
    assert filas[0]["generado_en"] == "2026-12-04T05:30"
    assert filas[2]["edad"] == "0"


def test_s18_cama_ingreso_e_historia_se_leen_como_texto():
    filas = leer_censo(MUESTRA_XLS).filas()
    bebe = filas[2]
    assert bebe["cama"] == "122701"
    assert bebe["numero_ingreso"] == "9001003"
    assert bebe["historia_clinica"] == "1000000003"
    assert filas[4]["cama"] == "122703"


def test_columnas_de_datos_militares_y_de_salud_nunca_salen_del_lector():
    for fila in leer_censo(MUESTRA_XLS).filas():
        assert set(fila) == CAMPOS_GUARDADOS
        valores = " ".join(str(v) for v in fila.values())
        for prohibido in ("DIAGNOSTICO DE PRUEBA", "Z000", "EJC"):
            assert prohibido not in valores


def test_lee_xlsx_con_columnas_en_otro_orden(tmp_path):
    columnas = ["HISTORIA", "CAMA", "INGRESO", "NOMBRE DEL PACIENTE", None, "EDAD"]
    columnas += ["CAT", "GRAD", "FUERZA", "FECHA/ING", "DIAS", "ESPECIALIDAD"]
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.append(["Censo generado el 04/12/2026 13:00"])
    hoja.append(columnas)
    hoja.append(["05N QUINTO NORTE"])
    hoja.append(
        ["777", "50501", "1", "PACIENTE ORDEN", None, 33, None, None, None, None, None, "X"]
    )
    hoja.append(["CANTIDAD PACIENTES", "QUINTO NORTE", 1])
    hoja.append(["CANTIDAD PACIENTES HOSPITALIZADOS 1"])
    ruta = tmp_path / "orden.xlsx"
    libro.save(ruta)

    fila = leer_censo(ruta).filas()[0]
    assert (fila["historia_clinica"], fila["cama"], fila["numero_ingreso"]) == ("777", "50501", "1")


def test_s11_seccion_que_no_cuadra_rechaza_el_censo(tmp_path):
    ruta = _censo_xlsx(
        tmp_path / "c.xlsx",
        [("02C UCI POS QUIRURGICA", [_p("CIPO1", "1", "11", "A"), _p("CIPO2", "2", "12", "B")], 3)],
        total=3,
    )
    with pytest.raises(DatosInvalidos) as error:
        leer_censo(ruta)
    assert error.value.mensaje == "El censo dice 3 pacientes en UCI POS QUIRURGICA y se leyeron 2."


def test_s11_total_que_no_cuadra_rechaza_el_censo(tmp_path):
    ruta = _censo_xlsx(
        tmp_path / "c.xlsx", [("12S DOCE SUR", [_p("1201", "1", "11", "A")], 1)], total=4
    )
    with pytest.raises(DatosInvalidos) as error:
        leer_censo(ruta)
    assert error.value.mensaje == "El censo dice 4 pacientes en total y se leyeron 1."


def test_falta_una_columna(tmp_path):
    columnas = [c if c != "EDAD" else "OTRA" for c in COLUMNAS]
    ruta = _censo_xlsx(
        tmp_path / "sin_edad.xlsx",
        [("12S DOCE SUR", [_p("1201", "1", "11", "A")], 1)],
        columnas=columnas,
    )
    with pytest.raises(DatosInvalidos) as error:
        leer_censo(ruta)
    assert error.value.mensaje == "No se pudo leer «sin_edad.xlsx»: falta la columna «EDAD»."


def test_sin_fecha_de_generacion(tmp_path):
    ruta = _censo_xlsx(
        tmp_path / "c.xlsx", [("12S DOCE SUR", [_p("1201", "1", "11", "A")], 1)], generado=None
    )
    with pytest.raises(DatosInvalidos) as error:
        leer_censo(ruta)
    assert "fecha y hora del censo" in error.value.mensaje


def test_archivo_que_no_es_excel(tmp_path):
    ruta = tmp_path / "foto.xls"
    ruta.write_bytes(b"\x89PNG\xff\xfe\x00datos")
    with pytest.raises(DatosInvalidos) as error:
        leer_censo(ruta)
    assert "No se pudo leer «foto.xls»" in error.value.mensaje


def test_falta_la_cantidad_de_una_seccion(tmp_path):
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.append(["Generado: 04/12/2026 13:00"])
    hoja.append(COLUMNAS)
    hoja.append(["02C UCI POS QUIRURGICA"])
    hoja.append(["CIPO1", "1", "11", "A", None, 30])
    hoja.append(["12S DOCE SUR"])
    ruta = tmp_path / "c.xlsx"
    libro.save(ruta)
    with pytest.raises(DatosInvalidos) as error:
        leer_censo(ruta)
    assert "Falta la fila «CANTIDAD PACIENTES» de la sección UCI POS QUIRURGICA" in (
        error.value.mensaje
    )


def test_paciente_antes_de_cualquier_seccion(tmp_path):
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.append(["Generado: 04/12/2026 13:00"])
    hoja.append(COLUMNAS)
    hoja.append(["CIPO1", "1", "11", "A", None, 30])
    ruta = tmp_path / "c.xlsx"
    libro.save(ruta)
    with pytest.raises(DatosInvalidos) as error:
        leer_censo(ruta)
    assert "no está debajo de ninguna sección" in error.value.mensaje


def test_validar_fila():
    buena = leer_censo(MUESTRA_XLS).filas()[0]
    assert dominio.validar_fila_censo(buena) == []
    mala = {**buena, "nombre": "", "edad": "abc", "fecha_ingreso": "31/02/2026"}
    campos = {o["campo"] for o in dominio.validar_fila_censo(mala)}
    assert campos == {"nombre", "edad", "fecha_ingreso"}
    assert {o["campo"] for o in dominio.validar_fila_censo({**buena, "edad": "200"})} == {"edad"}


def _leer(lector: LectorCenso, ruta: Path) -> cargas.Lectura:
    with ruta.open("rb") as flujo:
        return lector.leer(flujo, ruta.suffix.lstrip("."))


def _datos(lector: LectorCenso, ruta: Path) -> list[dict]:
    return [dict(f.datos) for f in _leer(lector, ruta).filas]


def test_los_lectores_de_censo_quedan_conectados_a_cargas():
    assert cargas.obtener_lector("censo_hospitalizacion") is LECTORES_CENSO[0]
    assert cargas.obtener_lector("censo_urgencias") is LECTORES_CENSO[1]
    for lector in LECTORES_CENSO:
        assert isinstance(lector, cargas.Lector)
        assert lector.permiso_cargar(None) == "programacion.cargar"


def test_leer_entrega_filas_con_seccion_y_hora_en_utc():
    lectura = _leer(LECTORES_CENSO[0], MUESTRA_XLS)
    assert lectura.generado_en == datetime(2026, 12, 4, 10, 30)
    filas = list(lectura.filas)
    assert [f.numero_fila for f in filas] == [6, 7, 10, 11, 12]
    assert filas[0].seccion == "02C UCI POS QUIRURGICA"
    assert filas[0].datos["historia_clinica"] == "1000000001"


def test_archivo_ilegible_se_avisa_a_cargas(tmp_path):
    ruta = _censo_xlsx(
        tmp_path / "c.xlsx", [("12S DOCE SUR", [_p("1201", "1", "11", "A")], 1)], total=4
    )
    with pytest.raises(cargas.ArchivoIlegible) as error:
        _leer(LECTORES_CENSO[0], ruta)
    assert error.value.mensaje == "El censo dice 4 pacientes en total y se leyeron 1."
    roto = tmp_path / "roto.xls"
    roto.write_bytes(b"\xd0\xcf\x11\xe0basura")
    with pytest.raises(cargas.ArchivoIlegible) as error:
        _leer(LECTORES_CENSO[0], roto)
    assert error.value.mensaje.startswith("No se pudo leer el archivo")


def test_s09_urgencias_usa_el_mismo_lector():
    tipos = {lector.tipo: lector.area for lector in LECTORES_CENSO}
    assert tipos == {"censo_hospitalizacion": "hospitalizacion", "censo_urgencias": "urgencias"}
    urgencias = next(lector for lector in LECTORES_CENSO if lector.area == "urgencias")
    assert len(_datos(urgencias, MUESTRA_XLS)) == 5


@pytest.mark.parametrize(
    ("anterior", "hay_anterior", "esperado"),
    [
        (None, False, "sin_cambios"),
        (None, True, "ingreso"),
        ({"numero_ingreso": "1", "cama_id": 5}, True, "sin_cambios"),
        ({"numero_ingreso": "1", "cama_id": 6}, True, "traslado"),
        ({"numero_ingreso": "0", "cama_id": 5}, True, "ingreso"),
    ],
)
def test_evento_frente_al_censo_anterior(anterior, hay_anterior, esperado):
    actual = {"numero_ingreso": "1", "cama_id": 5}
    assert dominio.evento_censo(anterior, hay_anterior, actual) == esperado


@pytest.fixture
def base(fabrica_sesion_pruebas, esquema_creable):
    with fabrica_sesion_pruebas() as db:
        rol = Rol(
            codigo="nutricion",
            nombre="Nutrición",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/",
        )
        db.add(rol)
        db.flush()
        ahora = datetime(2026, 12, 4, 12, 0)
        usuario = Usuario(
            usuario="nutri",
            nombre_completo="nutri",
            documento="9001",
            correo="nutri@example.test",
            rol_id=rol.id,
            estado="activo",
            acceso_desde=date(2020, 1, 1),
            contrasena_hash="-",
            contrasena_cambiada_en=ahora,
            debe_cambiar_contrasena=False,
            creado_en=ahora,
            version=1,
        )
        uci = CriterioPrioridad(
            codigo="uci", nombre="UCI", tipo="seccion", patron_nombre="UCI%", orden=4, activo=True
        )
        db.add_all([usuario, uci])
        db.commit()
        return {"usuario": usuario.id, "uci": uci.id}


def _aplicar(fabrica_sesion_pruebas, base, lector: LectorCenso, filas: list[dict]) -> list[int]:
    with fabrica_sesion_pruebas() as db, db.begin():
        carga = Carga(
            tipo=lector.tipo,
            cargada_por=base["usuario"],
            cargada_en=datetime(2026, 12, 4, 12, 0),
            tardia=False,
            filas_leidas=len(filas),
            filas_validas=len(filas),
            filas_con_error=0,
            filas_novedad=0,
            estado="lista",
        )
        db.add(carga)
        db.flush()
        ids = []
        for fila in filas:
            fila_carga = FilaCarga(
                carga_id=carga.id,
                numero_fila=fila["numero_fila"],
                datos_originales=fila,
                estado="valida",
            )
            db.add(fila_carga)
            db.flush()
            ids.append(fila_carga.id)
        assert servicio_programacion.registrar_censo_de_carga(db, carga.id, lector.area) == len(
            filas
        )
        assert servicio_programacion.registrar_censo_de_carga(db, carga.id, lector.area) == 0
        return ids


def _contexto(lector: LectorCenso, base: dict) -> cargas.ContextoCarga:
    return cargas.ContextoCarga(
        carga_id=1, tipo=lector.tipo, subtipo=None, cargada_por=base["usuario"]
    )


def test_validar_sin_datos_previos_y_con_errores(fabrica_sesion_pruebas, base):
    lector = _hospitalizacion()
    primera = next(iter(_leer(lector, MUESTRA_XLS).filas))
    with fabrica_sesion_pruebas() as db:
        nueva = lector.validar(db, _contexto(lector, base), primera)
        assert nueva.vinculos == {"fecha": date(2026, 12, 4)}
        assert nueva.estado_fila == "valida"
        mala = cargas.FilaLeida(
            numero_fila=primera.numero_fila,
            datos={**primera.datos, "edad": "abc"},
            seccion=primera.seccion,
        )
        resultado = lector.validar(db, _contexto(lector, base), mala)
    assert resultado.estado_fila == "con_error"
    assert [(o.tipo, o.campo, o.valor_archivo) for o in resultado.observaciones] == [
        ("error", "edad", "abc")
    ]


def _hospitalizacion() -> LectorCenso:
    return next(lector for lector in LECTORES_CENSO if lector.area == "hospitalizacion")


def test_aplicar_crea_lugares_pacientes_y_registros(fabrica_sesion_pruebas, base):
    lector = _hospitalizacion()
    _aplicar(fabrica_sesion_pruebas, base, lector, _datos(lector, MUESTRA_XLS))

    with fabrica_sesion_pruebas() as db:
        area = db.scalar(select(Area))
        assert area.codigo == "hospitalizacion"
        pisos = db.scalars(select(Servicio.piso).order_by(Servicio.piso)).all()
        assert pisos == [2, 12]
        secciones = {s.codigo: s for s in db.scalars(select(Seccion))}
        assert secciones["02C"].criterio_prioridad_id == base["uci"]
        assert secciones["02C"].asignada_a_mano is False
        assert secciones["12S"].criterio_prioridad_id is None
        assert db.scalar(select(func.count()).select_from(Cama)) == 5
        assert db.scalar(select(func.count()).select_from(Paciente)) == 5
        assert db.scalar(select(func.count()).select_from(Especialidad)) == 4

        registros = db.scalars(select(RegistroCenso).order_by(RegistroCenso.id)).all()
        assert len(registros) == 5
        assert {r.evento for r in registros} == {"sin_cambios"}
        assert registros[0].generado_en == datetime(2026, 12, 4, 10, 30)
        assert registros[0].fecha == date(2026, 12, 4)
        assert registros[0].fecha_ingreso == datetime(2026, 12, 1, 13, 15)
        assert registros[2].edad == 0

        primera = next(iter(_leer(lector, MUESTRA_XLS).filas))
        resultado = lector.validar(db, _contexto(lector, base), primera)
        assert resultado.vinculos == {
            "fecha": date(2026, 12, 4),
            "seccion_id": secciones["02C"].id,
            "cama_id": registros[0].cama_id,
            "paciente_id": registros[0].paciente_id,
        }
        assert resultado.estado_fila == "valida"


def test_segundo_censo_marca_ingresos_traslados_y_altas(fabrica_sesion_pruebas, base, tmp_path):
    lector = _hospitalizacion()
    _aplicar(fabrica_sesion_pruebas, base, lector, _datos(lector, MUESTRA_XLS))

    segundo = _censo_xlsx(
        tmp_path / "mediodia.xlsx",
        [
            (
                "02C UCI POS QUIRURGICA",
                [
                    _p("CIPO16", "9001001", "1000000001", "ANA PRUEBA UNO", 45),
                    _p("CIPO18", "9001002", "1000000002", "LUIS PRUEBA DOS", 72),
                ],
                2,
            ),
            (
                "12S DOCE SUR",
                [
                    _p("122702", "9001099", "1000000004", "MARIO PRUEBA CUATRO", 31),
                    _p("122703", "9001005", "1000000005", "LAURA PRUEBA CINCO", 61),
                    _p("122704", "9001006", "1000000006", "PEDRO PRUEBA SEIS", 8),
                ],
                3,
            ),
        ],
    )
    _aplicar(fabrica_sesion_pruebas, base, lector, _datos(lector, segundo))

    with fabrica_sesion_pruebas() as db:
        eventos = {
            p.nombre: r.evento
            for r, p in db.execute(
                select(RegistroCenso, Paciente)
                .join(Paciente, Paciente.id == RegistroCenso.paciente_id)
                .where(RegistroCenso.generado_en == datetime(2026, 12, 4, 18, 0))
            )
        }
        assert eventos == {
            "ANA PRUEBA UNO": "sin_cambios",
            "LUIS PRUEBA DOS": "traslado",
            "MARIO PRUEBA CUATRO": "ingreso",
            "LAURA PRUEBA CINCO": "sin_cambios",
            "PEDRO PRUEBA SEIS": "ingreso",
        }
        mario = db.scalar(select(Paciente).where(Paciente.historia_clinica == "1000000004"))
        assert mario.edad == 31

        altas = servicio_programacion.altas_del_censo(
            db, "hospitalizacion", datetime(2026, 12, 4, 13, 0)
        )
        assert [(a["nombre"], a["seccion"], a["cama"]) for a in altas] == [
            ("SOFIA PRUEBA TRES", "12S", "122701")
        ]
        assert (
            servicio_programacion.altas_del_censo(
                db, "hospitalizacion", datetime(2026, 12, 4, 5, 30)
            )
            == []
        )


def test_seccion_existente_no_cambia_su_prioridad(fabrica_sesion_pruebas, base):
    with fabrica_sesion_pruebas() as db, db.begin():
        area = Area(codigo="hospitalizacion", nombre="Hospitalización")
        db.add(area)
        db.flush()
        piso = Servicio(area_id=area.id, piso=2, nombre="Piso 2")
        db.add(piso)
        db.flush()
        db.add(
            Seccion(
                servicio_id=piso.id,
                codigo="02C",
                nombre="UCI POS QUIRURGICA",
                criterio_prioridad_id=None,
                asignada_a_mano=True,
            )
        )
    lector = _hospitalizacion()
    _aplicar(fabrica_sesion_pruebas, base, lector, _datos(lector, MUESTRA_XLS))
    with fabrica_sesion_pruebas() as db:
        seccion = db.scalar(select(Seccion).where(Seccion.codigo == "02C"))
        assert seccion.criterio_prioridad_id is None
        assert db.scalar(select(func.count()).select_from(Area)) == 1


def test_urgencias_crea_su_area_y_secciones_sin_piso(fabrica_sesion_pruebas, base, tmp_path):
    ruta = _censo_xlsx(
        tmp_path / "urg.xlsx",
        [("U1 URGENCIAS ADULTOS", [_p("U101", "8001", "2000000001", "CARLOS URG", 50)], 1)],
    )
    urgencias = next(lector for lector in LECTORES_CENSO if lector.area == "urgencias")
    _aplicar(fabrica_sesion_pruebas, base, urgencias, _datos(urgencias, ruta))
    with fabrica_sesion_pruebas() as db:
        area = db.scalar(select(Area))
        assert area.codigo == "urgencias"
        servicio_urg = db.scalar(select(Servicio))
        assert (servicio_urg.piso, servicio_urg.nombre) == (0, "Sin piso")

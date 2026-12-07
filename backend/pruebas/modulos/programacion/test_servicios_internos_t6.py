from __future__ import annotations

from datetime import date, datetime

import pytest
from sqlalchemy import select

from sgda.core.errores import NoEncontrado
from sgda.modulos.acceso.modelos import Rol, Usuario
from sgda.modulos.cargas.modelos import Carga, FilaCarga
from sgda.modulos.programacion import servicio
from sgda.modulos.programacion.modelos import CriterioPrioridad, Paciente, Seccion, Servicio


def _paciente(seccion: str, nombre_seccion: str, cama: str, historia: str, nombre: str, edad: int):
    return {
        "seccion_codigo": seccion,
        "seccion_nombre": nombre_seccion,
        "cama": cama,
        "numero_ingreso": f"9{historia[-4:]}",
        "historia_clinica": historia,
        "nombre": nombre,
        "edad": str(edad),
        "fecha_ingreso": "",
        "especialidad": "",
    }


ANA = _paciente("02C", "UCI POS QUIRURGICA", "CIPO16", "1000000001", "ANA PRUEBA UNO", 45)
LUIS = _paciente("12S", "DOCE SUR", "122701", "1000000002", "LUIS PRUEBA DOS", 72)
SOFIA = _paciente("12S", "DOCE SUR", "122702", "1000000003", "SOFIA PRUEBA TRES", 0)
PEDRO = _paciente("12N", "DOCE NORTE", "1201", "1000000004", "PEDRO JOSE PRUEBA", 30)
CARLOS = _paciente("U1", "URGENCIAS ADULTOS", "U101", "2000000001", "CARLOS PRUEBA URG", 50)


def _censo(db, usuario_id: int, tipo: str, area: str, generado: str, pacientes: list[dict]):
    carga = Carga(
        tipo=tipo,
        cargada_por=usuario_id,
        cargada_en=datetime(2026, 12, 4, 12, 0),
        tardia=False,
        filas_leidas=len(pacientes),
        filas_validas=len(pacientes),
        filas_con_error=0,
        filas_novedad=0,
        estado="lista",
    )
    db.add(carga)
    db.flush()
    for numero, datos in enumerate(pacientes, start=1):
        fila = FilaCarga(
            carga_id=carga.id,
            numero_fila=numero,
            datos_originales={**datos, "generado_en": generado},
            estado="valida",
        )
        db.add(fila)
        db.flush()
        servicio.registrar_fila_censo(db, area, {**datos, "generado_en": generado}, fila.id)


@pytest.fixture
def ids(fabrica_sesion_pruebas, esquema_creable):
    with fabrica_sesion_pruebas() as db, db.begin():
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
            documento="9101",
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
        db.add(usuario)
        db.add_all(
            [
                CriterioPrioridad(
                    codigo="ninos",
                    nombre="Niños",
                    tipo="edad",
                    edad_menor_que=18,
                    orden=1,
                    activo=True,
                ),
                CriterioPrioridad(
                    codigo="adultos_mayores",
                    nombre="Adultos mayores",
                    tipo="edad",
                    edad_desde=60,
                    orden=2,
                    activo=True,
                ),
                CriterioPrioridad(
                    codigo="uci",
                    nombre="UCI",
                    tipo="seccion",
                    patron_nombre="UCI%",
                    orden=4,
                    activo=True,
                ),
            ]
        )
        db.flush()
        hosp, urg = "censo_hospitalizacion", "censo_urgencias"
        _censo(
            db, usuario.id, hosp, "hospitalizacion", "2026-12-04T05:30", [ANA, LUIS, SOFIA, PEDRO]
        )
        luis_trasladado = {**LUIS, "cama": "122703"}
        _censo(
            db,
            usuario.id,
            hosp,
            "hospitalizacion",
            "2026-12-04T13:00",
            [ANA, luis_trasladado, PEDRO],
        )
        _censo(db, usuario.id, urg, "urgencias", "2026-12-04T06:00", [CARLOS])

        pacientes = {p.historia_clinica: p.id for p in db.scalars(select(Paciente))}
        secciones = {s.codigo: s.id for s in db.scalars(select(Seccion))}
        pisos = {s.piso: s.id for s in db.scalars(select(Servicio))}
    return {
        "ana": pacientes["1000000001"],
        "luis": pacientes["1000000002"],
        "sofia": pacientes["1000000003"],
        "pedro": pacientes["1000000004"],
        "carlos": pacientes["2000000001"],
        "secciones": secciones,
        "pisos": pisos,
    }


def test_ubicacion_actual_sale_del_ultimo_censo(fabrica_sesion_pruebas, ids):
    with fabrica_sesion_pruebas() as db:
        luis = servicio.ubicacion_actual(db, ids["luis"])
    assert luis.area_codigo == "hospitalizacion"
    assert (luis.piso, luis.seccion_codigo, luis.cama_codigo) == (12, "12S", "122703")
    assert luis.seccion_nombre == "DOCE SUR"
    assert luis.edad == 72
    assert luis.generado_en == datetime(2026, 12, 4, 18, 0)


def test_ubicacion_de_urgencias(fabrica_sesion_pruebas, ids):
    with fabrica_sesion_pruebas() as db:
        carlos = servicio.ubicacion_actual(db, ids["carlos"])
    assert (carlos.area_codigo, carlos.piso, carlos.cama_codigo) == ("urgencias", 0, "U101")


def test_paciente_dado_de_alta_no_tiene_ubicacion(fabrica_sesion_pruebas, ids):
    with fabrica_sesion_pruebas() as db:
        with pytest.raises(NoEncontrado):
            servicio.ubicacion_actual(db, ids["sofia"])
        with pytest.raises(NoEncontrado):
            servicio.ubicacion_actual(db, 999999)


def test_prioridad_de_un_paciente(fabrica_sesion_pruebas, ids):
    with fabrica_sesion_pruebas() as db:
        uci = db.scalar(select(CriterioPrioridad).where(CriterioPrioridad.codigo == "uci"))
        adultos = db.scalar(
            select(CriterioPrioridad).where(CriterioPrioridad.codigo == "adultos_mayores")
        )
        assert servicio.prioridad_de(db, ids["ana"]) == (4, uci.id)
        assert servicio.prioridad_de(db, ids["luis"]) == (2, adultos.id)
        assert servicio.prioridad_de(db, ids["pedro"]) is None
        with pytest.raises(NoEncontrado):
            servicio.prioridad_de(db, ids["sofia"])


@pytest.mark.parametrize(
    ("q", "esperados"),
    [
        ("luis", ["luis"]),
        ("prueba", ["ana", "carlos", "luis", "pedro"]),
        ("josé", ["pedro"]),
        ("10000000", ["ana", "luis", "pedro"]),
        ("1227", ["luis"]),
        ("cipo", ["ana"]),
        ("sofia", []),
        ("%", []),
        ("   ", []),
    ],
)
def test_pacientes_que_coinciden(fabrica_sesion_pruebas, ids, q, esperados):
    with fabrica_sesion_pruebas() as db:
        assert servicio.pacientes_que_coinciden(db, q) == [ids[n] for n in esperados]


def test_pacientes_que_coinciden_con_filtros(fabrica_sesion_pruebas, ids):
    with fabrica_sesion_pruebas() as db:
        piso_12 = servicio.pacientes_que_coinciden(db, "prueba", servicio_id=ids["pisos"][12])
        doce_sur = servicio.pacientes_que_coinciden(
            db, "prueba", seccion_id=ids["secciones"]["12S"]
        )
        dos = servicio.pacientes_que_coinciden(db, "prueba", limite=2)
    assert piso_12 == [ids["luis"], ids["pedro"]]
    assert doce_sur == [ids["luis"]]
    assert dos == [ids["ana"], ids["carlos"]]


def test_sin_censos_no_hay_coincidencias(fabrica_sesion_pruebas, esquema_creable):
    with fabrica_sesion_pruebas() as db:
        assert servicio.pacientes_que_coinciden(db, "ana") == []


def test_ganchos_de_otros_paquetes(monkeypatch):
    monkeypatch.setattr(servicio, "_ganchos", {})

    def enriquecer(db, dietas):
        return {}

    def otro(db, dietas):
        return {}

    servicio.registrar_enriquecedor_peticiones(enriquecer)
    servicio.registrar_enriquecedor_peticiones(enriquecer)
    with pytest.raises(ValueError):
        servicio.registrar_enriquecedor_peticiones(otro)
    servicio.registrar_enriquecedor_envios(otro)
    servicio.registrar_proveedor_consumos_peticiones(enriquecer)
    assert servicio.gancho("enriquecedor_peticiones") is enriquecer
    assert servicio.gancho("enriquecedor_envios") is otro
    assert servicio.gancho("proveedor_consumos_peticiones") is enriquecer
    assert servicio.gancho("inexistente") is None

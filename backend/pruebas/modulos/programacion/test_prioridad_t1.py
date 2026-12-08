from __future__ import annotations

from datetime import date, datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, DatosInvalidos, registrar_manejadores_error
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.acceso.modelos import Rol, Usuario
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.programacion import dominio
from sgda.modulos.programacion import servicio as servicio_programacion
from sgda.modulos.programacion.api import router
from sgda.modulos.programacion.modelos import (
    Area,
    CambioPrioridad,
    CriterioPrioridad,
    Seccion,
    Servicio,
)

PERMISOS_LIDER = frozenset({"prioridad.configurar"})


def _criterio(id_, tipo, orden, activo=True, menor=None, desde=None, patron=None):
    return SimpleNamespace(
        id=id_,
        tipo=tipo,
        orden=orden,
        activo=activo,
        edad_menor_que=menor,
        edad_desde=desde,
        patron_nombre=patron,
    )


CRITERIOS_SEMILLA = [
    _criterio(1, "edad", 1, menor=18),
    _criterio(2, "edad", 2, desde=60),
    _criterio(3, "seccion", 3, patron="Cuarto Sur%"),
    _criterio(4, "seccion", 4, patron="UCI%"),
    _criterio(5, "seccion", 5, patron="URG%"),
]


@pytest.mark.parametrize(
    ("codigo", "piso"),
    [("02C", 2), ("12S", 12), ("04S", 4), (" 10N ", 10), ("URG1", None), ("CICO", None)],
)
def test_s10_piso_sale_de_los_digitos_del_codigo(codigo, piso):
    assert dominio.piso_desde_codigo(codigo) == piso


@pytest.mark.parametrize(
    ("patron", "nombre", "esperado"),
    [
        ("UCI%", "UCI POS QUIRURGICA", True),
        ("UCI%", "uci médica", True),
        ("UCI%", "NEONATOS UCI", False),
        ("Cuarto Sur%", "CUARTO SUR", True),
        ("Cuarto Sur%", "CUARTO  SUR GINECO", True),
        ("URG%", "URGENCIAS ADULTOS", True),
        ("%NEO%", "UCI NEONATOS", True),
        ("UC_ %", "UCI POS", True),
        ("ONCO", "08N ONCOLOGIA", True),
    ],
)
def test_patron_de_nombre(patron, nombre, esperado):
    assert dominio.patron_coincide(patron, nombre) is esperado


def test_seccion_nueva_toma_el_primer_criterio_cuyo_patron_cumple():
    assert dominio.criterio_para_seccion_nueva("UCI POS QUIRURGICA", CRITERIOS_SEMILLA) == 4
    assert dominio.criterio_para_seccion_nueva("CUARTO SUR", CRITERIOS_SEMILLA) == 3
    assert dominio.criterio_para_seccion_nueva("DOCE SUR", CRITERIOS_SEMILLA) is None


def test_seccion_nueva_ignora_criterios_inactivos():
    criterios = [_criterio(4, "seccion", 4, activo=False, patron="UCI%")]
    assert dominio.criterio_para_seccion_nueva("UCI POS QUIRURGICA", criterios) is None


@pytest.mark.parametrize(
    ("edad", "seccion", "esperado"),
    [
        (8, 4, (1, 1)),
        (70, 4, (2, 2)),
        (35, 4, (4, 4)),
        (35, 3, (3, 3)),
        (35, None, None),
        (None, 5, (5, 5)),
        (17, None, (1, 1)),
        (18, None, None),
        (59, None, None),
        (60, None, (2, 2)),
        (0, 3, (1, 1)),
    ],
)
def test_gana_el_criterio_activo_de_menor_orden(edad, seccion, esperado):
    assert dominio.criterio_aplicable(edad, seccion, CRITERIOS_SEMILLA) == esperado


def test_un_criterio_inactivo_no_cuenta_y_pasa_al_siguiente():
    criterios = [
        _criterio(1, "edad", 1, activo=False, menor=18),
        _criterio(4, "seccion", 2, patron="UCI%"),
    ]
    assert dominio.criterio_aplicable(8, 4, criterios) == (2, 4)


@pytest.mark.parametrize(
    ("edad", "desde", "menor", "esperado"),
    [
        (17, 18, 60, False),
        (18, 18, 60, True),
        (40, 18, 60, True),
        (59, 18, 60, True),
        (60, 18, 60, False),
        (30, None, None, False),
        (None, 18, 60, False),
    ],
)
def test_aplica_por_edad_con_ambos_limites_y_sin_limites(edad, desde, menor, esperado):
    criterio = _criterio(10, "edad", 1, menor=menor, desde=desde)
    assert dominio._aplica_por_edad(criterio, edad) is esperado


def test_el_nuevo_orden_cambia_quien_gana():
    criterios = [
        _criterio(1, "edad", 2, menor=18),
        _criterio(4, "seccion", 1, patron="UCI%"),
    ]
    assert dominio.criterio_aplicable(8, 4, criterios) == (1, 4)


def test_s34_el_area_de_servicio_no_da_prioridad():
    assert dominio.criterio_aplicable(40, None, CRITERIOS_SEMILLA) is None
    assert dominio.criterio_aplicable(40, 3, CRITERIOS_SEMILLA) == (3, 3)


def test_codigo_para_criterio():
    assert dominio.codigo_para_criterio("Pacientes Renales", set()) == "pacientes_renales"
    assert dominio.codigo_para_criterio("Niños", {"ninos"}) == "ninos_2"
    assert dominio.codigo_para_criterio("Niños", {"ninos", "ninos_2"}) == "ninos_3"
    assert dominio.codigo_para_criterio("¡¡!!", set()) == "criterio"
    assert len(dominio.codigo_para_criterio("x" * 80, set())) == 30


def test_orden_con_repetidos_es_invalido():
    with pytest.raises(DatosInvalidos):
        dominio.validar_nuevo_orden([1, 2, 2])


@pytest.fixture
def datos(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    import sgda.modulos.auditoria.manejadores  # noqa: F401

    ahora = datetime(2026, 11, 1, 12, 0)
    with fabrica_sesion_pruebas() as db:
        rol = Rol(
            codigo="nutricion",
            nombre="Nutrición",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/nutricion/programacion",
        )
        db.add(rol)
        db.flush()
        usuarios = [
            Usuario(
                usuario=nombre,
                nombre_completo=nombre,
                documento=documento,
                correo=f"{nombre}@example.test",
                rol_id=rol.id,
                estado="activo",
                acceso_desde=date(2020, 1, 1),
                contrasena_hash="-",
                contrasena_cambiada_en=ahora,
                debe_cambiar_contrasena=False,
                creado_en=ahora,
                version=1,
            )
            for nombre, documento in (("lider", "8001"), ("nutri", "8002"))
        ]
        db.add_all(usuarios)
        criterios = [
            CriterioPrioridad(
                codigo="ninos", nombre="Niños", tipo="edad", edad_menor_que=18, orden=1, activo=True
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
                codigo="maternidad",
                nombre="Maternidad",
                tipo="seccion",
                patron_nombre="Cuarto Sur%",
                orden=3,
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
        db.add_all(criterios)
        area = Area(codigo="hospitalizacion", nombre="Hospitalización")
        db.add(area)
        db.flush()
        piso4 = Servicio(area_id=area.id, piso=4, nombre="Piso 4")
        piso2 = Servicio(area_id=area.id, piso=2, nombre="Piso 2")
        db.add_all([piso4, piso2])
        db.flush()
        cuarto_sur = Seccion(
            servicio_id=piso4.id,
            codigo="04S",
            nombre="CUARTO SUR",
            criterio_prioridad_id=criterios[2].id,
            asignada_a_mano=False,
        )
        uci = Seccion(
            servicio_id=piso2.id,
            codigo="02C",
            nombre="UCI POS QUIRURGICA",
            criterio_prioridad_id=criterios[3].id,
            asignada_a_mano=False,
        )
        cuarto_norte = Seccion(
            servicio_id=piso4.id, codigo="04N", nombre="CUARTO NORTE", asignada_a_mano=False
        )
        db.add_all([cuarto_sur, uci, cuarto_norte])
        db.commit()
        return {
            "lider": usuarios[0].id,
            "nutri": usuarios[1].id,
            "ninos": criterios[0].id,
            "adultos": criterios[1].id,
            "maternidad": criterios[2].id,
            "uci": criterios[3].id,
            "04S": cuarto_sur.id,
            "02C": uci.id,
            "04N": cuarto_norte.id,
        }


def _cliente(fabrica_sesion_pruebas, usuario_id: int, permisos: frozenset[str]) -> TestClient:
    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router)

    def _db():
        with fabrica_sesion_pruebas() as s:
            yield s

    app.dependency_overrides[sesion_bd] = _db
    app.dependency_overrides[usuario_actual] = lambda: UsuarioActual(
        id=usuario_id,
        usuario="u",
        nombre="U",
        rol="nutricion",
        rol_base=None,
        es_lider=bool(permisos),
        permisos=permisos,
        sesion_id=1,
    )
    return TestClient(app)


@pytest.fixture
def lider(datos, fabrica_sesion_pruebas):
    return _cliente(fabrica_sesion_pruebas, datos["lider"], PERMISOS_LIDER)


@pytest.fixture
def nutri(datos, fabrica_sesion_pruebas):
    return _cliente(fabrica_sesion_pruebas, datos["nutri"], frozenset({"programacion.cargar"}))


def _cambios(fabrica_sesion_pruebas) -> list[CambioPrioridad]:
    with fabrica_sesion_pruebas() as db:
        return list(db.scalars(select(CambioPrioridad).order_by(CambioPrioridad.id)))


def test_todos_ven_los_criterios_en_orden_con_sus_secciones(nutri, datos):
    r = nutri.get("/criterios-prioridad")
    assert r.status_code == 200
    criterios = r.json()["criterios"]
    assert [c["codigo"] for c in criterios] == ["ninos", "adultos_mayores", "maternidad", "uci"]
    assert criterios[0]["edad_menor_que"] == 18
    assert criterios[0]["secciones"] == []
    assert [s["codigo"] for s in criterios[2]["secciones"]] == ["04S"]
    assert [s["codigo"] for s in criterios[3]["secciones"]] == ["02C"]
    assert criterios[3]["secciones"][0]["version"] == 1


def test_lider_crea_criterio_de_secciones_al_final(lider, datos, fabrica_sesion_pruebas):
    r = lider.post(
        "/criterios-prioridad",
        json={"nombre": "Renales", "patron_nombre": "RENAL%", "motivo": "Pedido de la jefatura"},
        headers={"Idempotency-Key": "crit-renal-01"},
    )
    assert r.status_code == 201, r.text
    creado = r.json()
    assert creado["codigo"] == "renales"
    assert creado["tipo"] == "seccion"
    assert creado["orden"] == 5
    assert creado["activo"] is True
    assert creado["version"] == 1

    cambios = _cambios(fabrica_sesion_pruebas)
    assert len(cambios) == 1
    assert cambios[0].detalle["accion"] == "crear_criterio"
    assert cambios[0].motivo == "Pedido de la jefatura"
    assert cambios[0].usuario_id == datos["lider"]
    with fabrica_sesion_pruebas() as db:
        fila = db.scalar(select(Bitacora).where(Bitacora.tabla == "criterio_prioridad"))
        assert fila.accion == "crear"
        assert fila.registro_id == creado["id"]


def test_crear_con_la_misma_clave_no_duplica(lider, datos, fabrica_sesion_pruebas):
    cuerpo = {"nombre": "Renales", "motivo": "Pedido de la jefatura"}
    primera = lider.post(
        "/criterios-prioridad", json=cuerpo, headers={"Idempotency-Key": "crit-dup-001"}
    )
    segunda = lider.post(
        "/criterios-prioridad", json=cuerpo, headers={"Idempotency-Key": "crit-dup-001"}
    )
    assert primera.json() == segunda.json()
    assert len(_cambios(fabrica_sesion_pruebas)) == 1


def test_crear_no_acepta_criterios_de_edad(lider, datos):
    r = lider.post(
        "/criterios-prioridad",
        json={"nombre": "Bebés", "edad_menor_que": 2, "motivo": "Prueba de edad"},
        headers={"Idempotency-Key": "crit-edad-01"},
    )
    assert r.status_code == 400


def test_nutricionista_no_lider_no_configura_prioridad(nutri, datos):
    r_crear = nutri.post(
        "/criterios-prioridad",
        json={"nombre": "Renales", "motivo": "Sin permiso"},
        headers={"Idempotency-Key": "crit-sinp-01"},
    )
    assert r_crear.status_code == 403
    r_editar = nutri.patch(
        f"/criterios-prioridad/{datos['uci']}",
        json={"activo": False, "motivo": "Sin permiso", "version": 1},
    )
    assert r_editar.status_code == 403
    r_orden = nutri.post(
        "/criterios-prioridad/orden",
        json={"ids": [datos["uci"]], "motivo": "Sin permiso"},
        headers={"Idempotency-Key": "crit-sinp-02"},
    )
    assert r_orden.status_code == 403
    r_seccion = nutri.patch(
        f"/secciones/{datos['04N']}",
        json={"criterio_prioridad_id": datos["uci"], "motivo": "Sin permiso", "version": 1},
    )
    assert r_seccion.status_code == 403


def test_lider_cambia_nombre_patron_y_desactiva(lider, datos, fabrica_sesion_pruebas):
    r = lider.patch(
        f"/criterios-prioridad/{datos['uci']}",
        json={
            "nombre": "Cuidados intensivos",
            "patron_nombre": "UC%",
            "activo": False,
            "motivo": "Se unifican las UCI",
            "version": 1,
        },
    )
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["nombre"] == "Cuidados intensivos"
    assert cuerpo["patron_nombre"] == "UC%"
    assert cuerpo["activo"] is False
    assert cuerpo["version"] == 2
    assert [s["codigo"] for s in cuerpo["secciones"]] == ["02C"]

    cambio = _cambios(fabrica_sesion_pruebas)[0]
    assert cambio.detalle["accion"] == "editar_criterio"
    assert cambio.detalle["antes"]["activo"] is True
    assert cambio.detalle["despues"]["activo"] is False


def test_lider_puede_quitar_el_patron(lider, datos):
    r = lider.patch(
        f"/criterios-prioridad/{datos['uci']}",
        json={"patron_nombre": None, "motivo": "Se asignan a mano", "version": 1},
    )
    assert r.status_code == 200
    assert r.json()["patron_nombre"] is None


def test_las_edades_no_se_editan(lider, datos):
    r = lider.patch(
        f"/criterios-prioridad/{datos['ninos']}",
        json={"edad_menor_que": 15, "motivo": "Cambiar edad", "version": 1},
    )
    assert r.status_code == 400
    r_patron = lider.patch(
        f"/criterios-prioridad/{datos['ninos']}",
        json={"patron_nombre": "NEO%", "motivo": "Poner patrón", "version": 1},
    )
    assert r_patron.status_code == 400
    assert "patron_nombre" in r_patron.json()["error"]["campos"]


def test_el_nombre_de_un_criterio_de_edad_si_se_edita(lider, datos):
    r = lider.patch(
        f"/criterios-prioridad/{datos['ninos']}",
        json={"nombre": "Menores de edad", "motivo": "Nombre más claro", "version": 1},
    )
    assert r.status_code == 200
    assert r.json()["edad_menor_que"] == 18


def test_editar_criterio_con_version_vieja_es_409(lider, datos):
    lider.patch(
        f"/criterios-prioridad/{datos['uci']}",
        json={"activo": False, "motivo": "Primero", "version": 1},
    )
    r = lider.patch(
        f"/criterios-prioridad/{datos['uci']}",
        json={"activo": True, "motivo": "Segundo", "version": 1},
    )
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == Codigos.CAMBIO_CONCURRENTE


def test_editar_criterio_inexistente_es_404(lider, datos):
    r = lider.patch(
        "/criterios-prioridad/9999", json={"activo": False, "motivo": "Nada", "version": 1}
    )
    assert r.status_code == 404


def test_lider_cambia_el_orden(lider, datos, fabrica_sesion_pruebas):
    nuevo = [datos["uci"], datos["ninos"], datos["adultos"], datos["maternidad"]]
    r = lider.post(
        "/criterios-prioridad/orden",
        json={"ids": nuevo, "motivo": "La UCI primero"},
        headers={"Idempotency-Key": "orden-0000001"},
    )
    assert r.status_code == 200, r.text
    criterios = r.json()["criterios"]
    assert [c["id"] for c in criterios] == nuevo
    assert [c["orden"] for c in criterios] == [1, 2, 3, 4]
    assert all(c["version"] == 2 for c in criterios)

    cambio = _cambios(fabrica_sesion_pruebas)[0]
    assert cambio.detalle["accion"] == "ordenar"
    assert cambio.detalle["despues"] == nuevo
    assert cambio.motivo == "La UCI primero"

    with fabrica_sesion_pruebas() as db:
        assert servicio_programacion.prioridad_para(db, 8, datos["02C"]) == (1, datos["uci"])


def test_orden_sin_cambios_no_deja_registro(lider, datos, fabrica_sesion_pruebas):
    actual = [datos["ninos"], datos["adultos"], datos["maternidad"], datos["uci"]]
    r = lider.post(
        "/criterios-prioridad/orden",
        json={"ids": actual, "motivo": "Igual"},
        headers={"Idempotency-Key": "orden-0000002"},
    )
    assert r.status_code == 200
    assert _cambios(fabrica_sesion_pruebas) == []


def test_orden_con_repetidos_es_400(lider, datos):
    r = lider.post(
        "/criterios-prioridad/orden",
        json={
            "ids": [datos["uci"], datos["uci"], datos["ninos"], datos["adultos"]],
            "motivo": "x y",
        },
        headers={"Idempotency-Key": "orden-0000003"},
    )
    assert r.status_code == 400


def test_orden_que_no_trae_todos_los_criterios_es_409(lider, datos):
    r = lider.post(
        "/criterios-prioridad/orden",
        json={"ids": [datos["uci"], datos["ninos"]], "motivo": "Incompleto"},
        headers={"Idempotency-Key": "orden-0000004"},
    )
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == Codigos.CAMBIO_CONCURRENTE


def test_lider_asigna_una_seccion_a_mano(lider, datos, fabrica_sesion_pruebas):
    r = lider.patch(
        f"/secciones/{datos['04N']}",
        json={
            "criterio_prioridad_id": datos["maternidad"],
            "motivo": "También recibe maternas",
            "version": 1,
        },
    )
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["prioridad"]["codigo"] == "maternidad"
    assert cuerpo["asignada_a_mano"] is True
    assert cuerpo["version"] == 2

    cambio = _cambios(fabrica_sesion_pruebas)[0]
    assert cambio.detalle["accion"] == "asignar_seccion"
    assert cambio.detalle["despues"]["seccion"] == "04N"
    with fabrica_sesion_pruebas() as db:
        fila = db.scalar(select(Bitacora).where(Bitacora.tabla == "seccion"))
        assert fila.registro_id == datos["04N"]


def test_lider_quita_la_prioridad_de_una_seccion(lider, datos, fabrica_sesion_pruebas):
    r = lider.patch(
        f"/secciones/{datos['02C']}",
        json={"criterio_prioridad_id": None, "motivo": "Ya no es UCI", "version": 1},
    )
    assert r.status_code == 200
    assert r.json()["prioridad"] is None
    assert r.json()["asignada_a_mano"] is True
    with fabrica_sesion_pruebas() as db:
        assert servicio_programacion.prioridad_para(db, 35, datos["02C"]) is None


def test_seccion_solo_va_a_criterios_de_secciones(lider, datos):
    r = lider.patch(
        f"/secciones/{datos['04N']}",
        json={"criterio_prioridad_id": datos["ninos"], "motivo": "Equivocado", "version": 1},
    )
    assert r.status_code == 400
    r_no_existe = lider.patch(
        f"/secciones/{datos['04N']}",
        json={"criterio_prioridad_id": 9999, "motivo": "No existe", "version": 1},
    )
    assert r_no_existe.status_code == 400


def test_seccion_sin_campo_criterio_es_400(lider, datos):
    r = lider.patch(f"/secciones/{datos['04N']}", json={"motivo": "Falta", "version": 1})
    assert r.status_code == 400


def test_seccion_con_version_vieja_es_409_y_inexistente_404(lider, datos):
    lider.patch(
        f"/secciones/{datos['04N']}",
        json={"criterio_prioridad_id": datos["uci"], "motivo": "Primero", "version": 1},
    )
    r = lider.patch(
        f"/secciones/{datos['04N']}",
        json={"criterio_prioridad_id": None, "motivo": "Segundo", "version": 1},
    )
    assert r.status_code == 409
    r_404 = lider.patch(
        "/secciones/9999", json={"criterio_prioridad_id": None, "motivo": "Nada", "version": 1}
    )
    assert r_404.status_code == 404


def test_seccion_nueva_se_asigna_sola_por_patron(datos, fabrica_sesion_pruebas):
    with fabrica_sesion_pruebas() as db:
        assert servicio_programacion.criterio_para_seccion_nueva(db, "UCI MEDICA") == datos["uci"]
        assert servicio_programacion.criterio_para_seccion_nueva(db, "DOCE SUR") is None


def test_prioridad_para_un_paciente(datos, fabrica_sesion_pruebas):
    with fabrica_sesion_pruebas() as db:
        assert servicio_programacion.prioridad_para(db, 8, datos["02C"]) == (1, datos["ninos"])
        assert servicio_programacion.prioridad_para(db, 35, datos["04S"]) == (
            3,
            datos["maternidad"],
        )
        assert servicio_programacion.prioridad_para(db, 35, datos["04N"]) is None
        assert servicio_programacion.prioridad_para(db, 72, None) == (2, datos["adultos"])

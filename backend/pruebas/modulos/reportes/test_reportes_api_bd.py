"""`GET /reportes/desempeno|consumo|presupuesto` contra MySQL 8 [guía P11 T2], [API 14].

Los puertos (P2, P3, P4, P5, P7, P9, P10) van con dobles en memoria; la base aporta
la sesión y el parámetro `peticiones_plazo_entrega_min` (S-16), que se lee en cada
consulta. Requiere `SGDA_TEST_BD_URL`; sin ella se omite. Datos sintéticos.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import update

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import ParametroSistema
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.reportes import puertos, servicio
from sgda.modulos.reportes.api import router
from sgda.modulos.reportes.puertos import (
    ConteoEntrega,
    ConteoEspecialidad,
    ContratoPresupuesto,
    EnvioReporte,
    LiquidacionPeriodo,
    PeriodoReporte,
    PeticionReporte,
    ResumenComidasMedicos,
    ValorServido,
    VigenciaPresupuestal,
)

from .dobles import todos_los_dobles

PREFIJO = "/api/v1"
RUTAS = ("/reportes/desempeno", "/reportes/consumo", "/reportes/presupuesto")
NOV = date(2026, 11, 1)
FIN_NOV = date(2026, 11, 30)
T0 = datetime(2026, 11, 10, 17, 0)  # UTC sin zona
D = Decimal


def _usuario(rol: str, permisos: set[str], id_: int = 900) -> UsuarioActual:
    return UsuarioActual(
        id=id_,
        usuario=f"u{rol}",
        nombre="Usuario Sintético",
        rol=rol,
        rol_base=None,
        es_lider=rol.endswith("_lider"),
        permisos=frozenset(permisos),
        sesion_id=1,
    )


HOTELERIA = _usuario("hoteleria", {servicio.PERMISO_CONSULTAR})
HOTELERIA_LIDER = _usuario("hoteleria_lider", {servicio.PERMISO_CONSULTAR}, 901)
ENFERMERIA = _usuario("enfermeria", {"peticiones.consultar", "dietas.consultar"}, 902)


@pytest.fixture
def dobles():
    """Dobles vacíos conectados; se desconectan al final."""
    puertos.limpiar_puertos()
    todos = todos_los_dobles()
    for nombre, doble in todos.items():
        puertos.registrar_puerto(nombre, doble)
    yield todos
    puertos.limpiar_puertos()


@pytest.fixture
def cliente(fabrica_sesion_pruebas, esquema_creable, dobles):
    with fabrica_sesion_pruebas() as db, db.begin():
        db.add(
            ParametroSistema(
                clave="peticiones_plazo_entrega_min",
                valor="30",
                tipo="entero",
                permiso_edicion="configuracion.editar_hoteleria",
            )
        )
    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router, prefix=PREFIJO)

    def abrir():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = abrir
    app.dependency_overrides[usuario_actual] = lambda: HOTELERIA
    cliente = TestClient(app)
    cliente.app_pruebas = app
    return cliente


def _como(cliente, usuario: UsuarioActual) -> None:
    cliente.app_pruebas.dependency_overrides[usuario_actual] = lambda: usuario


def _get(cliente, ruta: str, **params):
    return cliente.get(PREFIJO + ruta, params=params)


def _peticion(id_, servicio_id, minutos, envio_id):
    return PeticionReporte(
        id=id_,
        fecha=date(2026, 11, 10),
        franja_id=3,
        servicio_id=servicio_id,
        menu_dieta_id=7,
        cantidad=1,
        entrega_tipo="ahora",
        registrada_en=T0,
        hora_entrega=T0,
        estado="enviada",
        envio_id=envio_id,
    ), EnvioReporte(
        envio_id, date(2026, 11, 10), 3, servicio_id, T0, T0 + timedelta(minutes=minutos)
    )


def _llenar_operacion(dobles) -> None:
    """Dos servicios distintos (4 y 9): Hotelería debe ver los dos."""
    p1, e1 = _peticion(1, 4, 20, 10)  # a tiempo con 30 min
    p2, e2 = _peticion(2, 9, 40, 11)  # tarde con 30, a tiempo con 45
    dobles["peticiones"].peticiones = [p1, p2]
    dobles["envios"].envios = [e1, e2]
    dobles["envios"].fallidas = [ConteoEntrega(date(2026, 11, 10), 3, 9, "no_elaborada", 1)]
    dobles["programacion"].especialidades = [ConteoEspecialidad("QX-SINTETICA", 3)]
    dobles["cierre"].novedades = {"no_entregada": 2}
    dobles["medicos"].resumen = ResumenComidasMedicos(5, 1, 0)


# --- Permisos: 403 antes que cualquier otra cosa ---------------------------------


@pytest.mark.parametrize("ruta", RUTAS)
def test_sin_permiso_reportes_responde_403(cliente, ruta):
    _como(cliente, ENFERMERIA)
    respuesta = _get(cliente, ruta, periodo_id=999)  # ni siquiera revela si existe
    assert respuesta.status_code == 403
    assert respuesta.json()["error"]["codigo"] == "sin_permiso"


@pytest.mark.parametrize("usuario", [HOTELERIA, HOTELERIA_LIDER])
def test_d5_hoteleria_y_su_lider_consultan(cliente, usuario):
    _como(cliente, usuario)
    for ruta in RUTAS:
        assert _get(cliente, ruta, desde="2026-11-01", hasta="2026-11-30").status_code == 200


def test_d5_semilla_da_reportes_consultar_solo_a_hoteleria():
    from sgda.semillas.acceso import _ACCIONES_PERMISO, _ASIGNACIONES, _PERMISOS

    assert _ASIGNACIONES["reportes.consultar"] == ("hoteleria", "hoteleria_lider")
    assert ("reportes.consultar", False, False, None) in _PERMISOS
    assert "reportes.consultar" in _ACCIONES_PERMISO


def test_hoteleria_no_tiene_alcance_por_servicio_y_ve_todo_el_hospital(cliente, dobles):
    _llenar_operacion(dobles)
    cuerpo = _get(cliente, "/reportes/desempeno", desde="2026-11-01", hasta="2026-11-30").json()
    assert {f["servicio_id"] for f in cuerpo["envios"]} == {4, 9}
    assert {f["servicio_id"] for f in cuerpo["peticiones_por_servicio_y_producto"]} == {4, 9}


# --- Rango: periodo o fechas -----------------------------------------------------


@pytest.mark.parametrize("ruta", RUTAS)
def test_cl07_rango_mayor_a_366_dias_responde_400_rango_invalido(cliente, ruta):
    respuesta = _get(cliente, ruta, desde="2025-01-01", hasta="2026-01-02")
    assert respuesta.status_code == 400
    assert respuesta.json()["error"]["codigo"] == "rango_invalido"


@pytest.mark.parametrize("ruta", RUTAS)
def test_cl07_rango_de_exactamente_366_dias_se_acepta(cliente, ruta):
    assert _get(cliente, ruta, desde="2024-01-01", hasta="2024-12-31").status_code == 200


@pytest.mark.parametrize("ruta", RUTAS)
@pytest.mark.parametrize("extra", [{"desde": "2026-11-01"}, {"hasta": "2026-11-30"}])
def test_cl07_periodo_id_con_fechas_responde_400_datos_invalidos(cliente, ruta, extra):
    respuesta = _get(cliente, ruta, periodo_id=1, **extra)
    assert respuesta.status_code == 400
    assert respuesta.json()["error"]["codigo"] == "datos_invalidos"


@pytest.mark.parametrize("ruta", RUTAS)
def test_filtro_no_declarado_responde_400(cliente, ruta):
    respuesta = _get(cliente, ruta, servicio_id=4)
    assert respuesta.status_code == 400
    assert respuesta.json()["error"]["codigo"] == "filtro_no_permitido"


@pytest.mark.parametrize("ruta", RUTAS)
def test_desde_posterior_a_hasta_responde_400(cliente, ruta):
    assert _get(cliente, ruta, desde="2026-11-02", hasta="2026-11-01").status_code == 400


@pytest.mark.parametrize("ruta", RUTAS)
def test_periodo_inexistente_responde_404(cliente, ruta):
    assert _get(cliente, ruta, periodo_id=999).status_code == 404


@pytest.mark.parametrize("ruta", RUTAS)
def test_con_periodo_id_usa_el_rango_del_periodo(cliente, dobles, ruta):
    dobles["parametros"].periodos[7] = PeriodoReporte(7, NOV, FIN_NOV, "en_revision")
    cuerpo = _get(cliente, ruta, periodo_id=7).json()
    assert (cuerpo["periodo_id"], cuerpo["periodo_estado"]) == (7, "en_revision")
    assert (cuerpo["desde"], cuerpo["hasta"], cuerpo["dias"]) == ("2026-11-01", "2026-11-30", 30)


@pytest.mark.parametrize("ruta", RUTAS)
def test_rango_de_una_sola_fecha(cliente, ruta):
    cuerpo = _get(cliente, ruta, desde="2026-11-10", hasta="2026-11-10").json()
    assert (cuerpo["desde"], cuerpo["hasta"], cuerpo["dias"]) == ("2026-11-10", "2026-11-10", 1)
    assert cuerpo["periodo_id"] is None


# --- Periodo sin datos y puertos sin conectar ------------------------------------


def test_periodo_sin_datos_responde_ceros_y_vacios_sin_dividir_por_cero(cliente, dobles):
    # En revisión: no escribe foto (el periodo abierto con foto va en test_fotos_bd.py).
    dobles["parametros"].periodos[7] = PeriodoReporte(7, NOV, FIN_NOV, "en_revision")
    desempeno = _get(cliente, "/reportes/desempeno", periodo_id=7).json()
    assert desempeno["fuentes_pendientes"] == []
    assert desempeno["envios"] == []
    assert desempeno["entregas_fallidas"] == {"no_elaborada": 0, "no_entregada": 0}
    assert desempeno["oportunidad_peticiones"]["registradas"] == 0
    assert desempeno["oportunidad_peticiones"]["porcentaje"] is None

    consumo = _get(cliente, "/reportes/consumo", periodo_id=7).json()
    assert consumo["totales_diarios"] == []
    assert len(consumo["racion_paciente_dia"]) == 30
    assert all(
        f["costo"] is None and f["camas_ocupadas"] == 0 for f in consumo["racion_paciente_dia"]
    )
    assert consumo["proyeccion_mes"]["proyeccion_mes"] == "0.00"

    presupuesto = _get(cliente, "/reportes/presupuesto", periodo_id=7).json()
    assert presupuesto["contrato"] is None and presupuesto["vigencias"] is None


def test_sin_puertos_conectados_responde_200_con_fuentes_pendientes(cliente):
    puertos.limpiar_puertos()
    desempeno = _get(cliente, "/reportes/desempeno", desde="2026-11-01", hasta="2026-11-30")
    assert desempeno.status_code == 200
    assert set(desempeno.json()["fuentes_pendientes"]) == {
        "programacion",
        "envios",
        "peticiones",
        "cierre",
        "medicos",
    }
    assert desempeno.json()["oportunidad_peticiones"] is None
    consumo = _get(cliente, "/reportes/consumo", desde="2026-11-01", hasta="2026-11-30").json()
    assert consumo["racion_paciente_dia"] is None and consumo["proyeccion_mes"] is None
    presupuesto = _get(cliente, "/reportes/presupuesto").json()
    assert set(presupuesto["fuentes_pendientes"]) == {"parametros", "liquidacion"}


# --- Contenido ----------------------------------------------------------------------


def test_s16_cl04_desempeno_lee_el_plazo_en_cada_consulta(cliente, dobles, fabrica_sesion_pruebas):
    _llenar_operacion(dobles)
    params = {"desde": "2026-11-01", "hasta": "2026-11-30"}
    antes = _get(cliente, "/reportes/desempeno", **params).json()["oportunidad_peticiones"]
    assert (antes["plazo_min"], antes["a_tiempo"], antes["porcentaje"]) == (30, 1, "50.00")

    with fabrica_sesion_pruebas() as db, db.begin():
        db.execute(
            update(ParametroSistema)
            .where(ParametroSistema.clave == "peticiones_plazo_entrega_min")
            .values(valor="45")
        )
    despues = _get(cliente, "/reportes/desempeno", **params).json()["oportunidad_peticiones"]
    assert (despues["plazo_min"], despues["a_tiempo"], despues["porcentaje"]) == (45, 2, "100.00")


def test_desempeno_trae_todas_sus_secciones(cliente, dobles):
    _llenar_operacion(dobles)
    cuerpo = _get(cliente, "/reportes/desempeno", desde="2026-11-01", hasta="2026-11-30").json()
    assert cuerpo["dietas_por_especialidad"] == [{"especialidad": "QX-SINTETICA", "cantidad": 3}]
    assert cuerpo["entregas_fallidas"] == {"no_elaborada": 1, "no_entregada": 0}
    assert cuerpo["novedades_por_tipo"] == {"no_entregada": 2}
    assert cuerpo["comidas_medicos"] == {
        "dentro_convenio": 5,
        "fuera_convenio": 1,
        "sin_marcacion": 0,
    }
    servicio_9 = next(f for f in cuerpo["envios"] if f["servicio_id"] == 9)
    assert servicio_9["tardanza_promedio_min"] == "40.00"


def test_consumo_montos_exactos_como_texto(cliente, dobles, monkeypatch):
    monkeypatch.setattr(servicio, "_hoy", lambda: date(2026, 11, 3))
    dobles["programacion"].camas = {date(2026, 11, 1): 3, date(2026, 11, 2): 0}
    dobles["liquidacion"].valores = [
        ValorServido(
            date(2026, 11, 1), 1, 4, "hospitalizacion", "dieta", 1, D("0.10"), D("0"), D("0.10")
        ),
        ValorServido(
            date(2026, 11, 1), 1, 4, "hospitalizacion", "dieta", 1, D("0.20"), D("0"), D("0.20")
        ),
        ValorServido(
            date(2026, 11, 2), 2, 9, "urgencias", "dieta", 1, D("100.005"), D("0"), D("100.005")
        ),
    ]
    cuerpo = _get(cliente, "/reportes/consumo", desde="2026-11-01", hasta="2026-11-30").json()
    assert cuerpo["totales_diarios"][0]["valor"] == "0.30"  # float daría 0.30000000000000004
    racion = {f["fecha"]: f for f in cuerpo["racion_paciente_dia"]}
    assert racion["2026-11-01"]["costo"] == "0.10"
    assert racion["2026-11-02"]["costo"] is None  # 0 camas
    assert racion["2026-11-03"]["costo"] is None  # sin censo
    proyeccion = cuerpo["proyeccion_mes"]
    assert proyeccion["total_a_la_fecha"] == "100.31"  # 100.305 → mitad hacia arriba
    assert (proyeccion["dias_transcurridos"], proyeccion["dias_del_mes"]) == (3, 30)
    assert proyeccion["promedio_por_dia"] == "33.44"  # 33.435
    assert proyeccion["proyeccion_mes"] == "1003.05"  # 100.305 / 3 × 30
    assert {f["area"] for f in cuerpo["por_area"]} == {"hospitalizacion", "urgencias"}


def test_s47_cl05_presupuesto_por_vigencia_sin_doble_conteo(cliente, dobles):
    dobles["parametros"].contrato = ContratoPresupuesto(
        3,
        D("1500000.00"),
        (VigenciaPresupuestal(2026, D("1000000.00")), VigenciaPresupuestal(2027, D("500000.00"))),
    )
    dobles["liquidacion"].liquidaciones = [
        LiquidacionPeriodo(1, 2026, NOV, FIN_NOV, "provisional", D("90000.00")),
        LiquidacionPeriodo(1, 2026, NOV, FIN_NOV, "final", D("100000.50")),
        LiquidacionPeriodo(
            2, 2026, date(2026, 12, 1), date(2026, 12, 31), "provisional", D("0.495")
        ),
    ]
    cuerpo = _get(cliente, "/reportes/presupuesto", desde="2026-12-01", hasta="2026-12-01").json()
    assert cuerpo["contrato"] == {"contrato_id": 3, "valor_total": "1500000.00"}
    v2026, v2027 = cuerpo["vigencias"]
    assert (v2026["ejecutado"], v2026["saldo"]) == ("100001.00", "899999.01")  # 100000.995
    assert v2026["porcentaje_ejecutado"] == "10.00"
    assert (v2027["ejecutado"], v2027["saldo"]) == ("0.00", "500000.00")

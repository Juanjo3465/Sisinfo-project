from __future__ import annotations

from datetime import date, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from pruebas.modulos.cierre.test_lector_contingencia_t1 import _medico, _menu_medicos, _periodo
from pruebas.modulos.programacion.test_consultas_t5 import publicada
from pruebas.modulos.programacion.test_servicios_dietas_t6 import _envio
from pruebas.modulos.programacion.test_versiones_t4 import FECHA, _carga, base
from sgda import main
from sgda.core.db import sesion_bd
from sgda.core.errores import NoEncontrado, SinPermiso, registrar_manejadores_error
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.cargas.modelos import FilaCarga
from sgda.modulos.cierre import api, registros
from sgda.modulos.cierre.modelos import Ajuste, AjusteDetalle, Novedad
from sgda.modulos.consumos_medicos.modelos import ComidaMedico, Marcacion
from sgda.modulos.peticiones.modelos import PeticionExtra
from sgda.modulos.programacion.modelos import DietaProgramada

assert base
assert publicada

HOTELERIA = frozenset(
    {
        "dietas.consultar",
        "peticiones.consultar",
        "envios.consultar",
        "cargas.consultar_todas",
        "comidas_medicos.registrar",
    }
)
CLINICOS = {"dieta_texto", "observaciones", "observaciones_texto", "restricciones"}
AHORA = datetime(2026, 12, 20, 15, 0)


def _usuario(datos, rol: str = "hoteleria", rol_base: str | None = None) -> UsuarioActual:
    return UsuarioActual(
        id=datos["usuario"],
        usuario="hotel",
        nombre="Hotel",
        rol=rol,
        rol_base=rol_base,
        es_lider=False,
        permisos=HOTELERIA,
        sesion_id=1,
    )


def _claves(valor) -> set[str]:
    if isinstance(valor, dict):
        return set(valor) | {k for v in valor.values() for k in _claves(v)}
    if isinstance(valor, list):
        return {k for v in valor for k in _claves(v)}
    return set()


@pytest.fixture
def datos(fabrica_sesion_pruebas, publicada):
    periodo_id = _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto")
    otro_id = _periodo(fabrica_sesion_pruebas, date(2026, 11, 1), date(2026, 11, 30), "abierto")
    menu_id = _menu_medicos(fabrica_sesion_pruebas, publicada)
    medico_id = _medico(fabrica_sesion_pruebas, "80123", "Laura Gómez")
    with fabrica_sesion_pruebas() as db, db.begin():
        ana = db.scalars(
            select(DietaProgramada).where(
                DietaProgramada.version_id == publicada["version"],
                DietaProgramada.restricciones.is_not(None),
            )
        ).one()
        carga = _carga(
            db,
            publicada["usuario"],
            "contingencia",
            subtipo="pc03",
            fecha_servicio=FECHA,
            franja_id=publicada["almuerzo"],
            periodo_id=periodo_id,
        )
        fila = FilaCarga(
            carga_id=carga.id,
            numero_fila=4,
            datos_originales={"documento": "80123"},
            estado="incluida",
        )
        db.add(fila)
        db.flush()
        marcacion = Marcacion(
            medico_id=medico_id,
            marcada_en=datetime(2026, 12, 20, 17, 5),
            fecha=FECHA,
            franja_id=publicada["almuerzo"],
            fila_carga_id=fila.id,
        )
        libre = Marcacion(
            medico_id=medico_id,
            marcada_en=datetime(2026, 12, 21, 17, 10),
            fecha=date(2026, 12, 21),
            franja_id=publicada["almuerzo"],
            fila_carga_id=fila.id,
        )
        db.add_all([marcacion, libre])
        db.flush()
        comida = ComidaMedico(
            medico_id=medico_id,
            fecha=FECHA,
            franja_id=publicada["almuerzo"],
            menu_dieta_id=menu_id,
            menu_de_convenio=False,
            origen="contingencia",
            fila_carga_id=fila.id,
            estado_convenio="sin_convenio",
            marcacion_id=marcacion.id,
            registrada_por=publicada["usuario"],
            registrada_en=AHORA,
        )
        db.add(comida)
        db.flush()
        novedad = Novedad(
            periodo_id=periodo_id,
            tipo="cambio_dieta_enviada",
            momento="operativa",
            clave=f"cambio:{ana.id}",
            origen="pacientes",
            fecha_servicio=FECHA,
            dieta_programada_id=ana.id,
            que_paso="Cambio de dieta después del envío",
            registros_afectados=1,
            valor_en_juego=0,
            estado="resuelta_se_paga",
            resuelta_por=publicada["usuario"],
            resuelta_en=AHORA,
            detectada_en=AHORA,
        )
        db.add(novedad)
        db.flush()
        ajuste = Ajuste(
            periodo_id=periodo_id,
            novedad_id=novedad.id,
            accion="modificar",
            concepto="dieta",
            observacion="Se corrige la dieta",
            registros=1,
            valor=0,
            registrado_por=publicada["usuario"],
            registrado_en=AHORA,
        )
        db.add(ajuste)
        db.flush()
        db.add(
            AjusteDetalle(
                ajuste_id=ajuste.id,
                tabla="dieta_programada",
                registro_id=ana.id,
                antes={"estado": "programada", "dieta_texto": "BLANDA"},
                despues={"estado": "programada", "restricciones": "NO LACTEOS"},
            )
        )
        return {
            **publicada,
            "periodo": periodo_id,
            "otro_periodo": otro_id,
            "ana": ana.id,
            "carga": carga.id,
            "fila": fila.id,
            "marcacion": marcacion.id,
            "libre": libre.id,
            "comida": comida.id,
            "medico": medico_id,
            "ajuste": ajuste.id,
            "novedad": novedad.id,
        }


@pytest.fixture
def cliente(fabrica_sesion_pruebas, datos):
    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(api.router)

    def _db():
        with fabrica_sesion_pruebas() as s:
            yield s

    app.dependency_overrides[sesion_bd] = _db
    app.dependency_overrides[usuario_actual] = lambda: _usuario(datos)
    cliente = TestClient(app)
    cliente.app = app
    return cliente


def _url(datos, periodo: str = "periodo") -> str:
    return f"/periodos/{datos[periodo]}/registros"


def test_programacion_del_periodo_sin_textos_clinicos(cliente, datos):
    r = cliente.get(_url(datos), params={"fuente": "programacion"})
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["fuente"] == "programacion"
    assert cuerpo["periodo"]["desde"] == "2026-12-01"
    assert cuerpo["total"] == 3
    assert not _claves(cuerpo) & CLINICOS


def test_filtros_del_dueno_y_rango_dentro_del_periodo(cliente, datos):
    r = cliente.get(
        _url(datos),
        params={"fuente": "programacion", "desde": "2026-12-21", "hasta": "2026-12-31"},
    )
    assert r.json()["total"] == 0
    r = cliente.get(_url(datos), params={"fuente": "programacion", "q": "sofia"})
    assert [d["paciente"]["nombre"] for d in r.json()["elementos"]] == ["SOFIA PRUEBA TRES"]
    r = cliente.get(_url(datos), params={"fuente": "programacion", "desde": "2026-11-30"})
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == "rango_invalido"


def test_comidas_y_marcaciones_del_periodo(cliente, datos):
    comidas = cliente.get(_url(datos), params={"fuente": "comidas"}).json()
    assert [c["id"] for c in comidas["elementos"]] == [datos["comida"]]
    marcaciones = cliente.get(_url(datos), params={"fuente": "marcaciones"}).json()
    assert sorted(m["id"] for m in marcaciones["elementos"]) == sorted(
        [datos["marcacion"], datos["libre"]]
    )
    solo_libres = cliente.get(
        _url(datos), params={"fuente": "marcaciones", "con_comida": "false"}
    ).json()
    assert [m["id"] for m in solo_libres["elementos"]] == [datos["libre"]]
    otro = cliente.get(_url(datos, "otro_periodo"), params={"fuente": "comidas"}).json()
    assert otro["total"] == 0


def _envio_de_ana(fabrica, datos) -> int:
    with fabrica() as db:
        paciente_id = db.get(DietaProgramada, datos["ana"]).paciente_id
    return _envio(fabrica, {**datos, "ana": paciente_id})


def _peticion(fabrica, datos, fecha: date, **extra) -> int:
    with fabrica() as db, db.begin():
        dieta = db.get(DietaProgramada, datos["ana"])
        peticion = PeticionExtra(
            paciente_id=dieta.paciente_id,
            servicio_id=dieta.servicio_id,
            seccion_id=dieta.seccion_id,
            cama_id=dieta.cama_id,
            menu_dieta_id=datos["PALETA DE AGUA"],
            es_dieta=False,
            cantidad=1,
            fecha=fecha,
            entrega_tipo="franja",
            hora_entrega=datetime.combine(fecha, datetime.min.time()).replace(hour=17),
            franja_id=datos["almuerzo"],
            registrada_por=datos["usuario"],
            registrada_en=AHORA,
            **{"estado": "registrada", **extra},
        )
        db.add(peticion)
        db.flush()
        return peticion.id


def test_peticiones_del_periodo_con_p4_real(cliente, datos, fabrica_sesion_pruebas):
    """La pestaña de peticiones delega en `peticiones.listar` (P4) acotada al periodo, y la
    trazabilidad trae la fila de carga y el envío de origen (`trazabilidad_peticion`)."""
    envio_id = _envio_de_ana(fabrica_sesion_pruebas, datos)
    peticion_id = _peticion(
        fabrica_sesion_pruebas,
        datos,
        FECHA,
        estado="enviada",
        envio_id=envio_id,
        fila_carga_id=datos["fila"],
    )
    noviembre = _peticion(fabrica_sesion_pruebas, datos, date(2026, 11, 15))
    cuerpo = cliente.get(_url(datos), params={"fuente": "peticiones", "es_dieta": "false"}).json()
    assert [p["id"] for p in cuerpo["elementos"]] == [peticion_id]
    assert not _claves(cuerpo) & CLINICOS
    traza = cliente.get(f"{_url(datos)}/peticiones/{peticion_id}")
    assert traza.status_code == 200, traza.text
    traza = traza.json()
    assert traza["envio"] == {"id": envio_id}
    assert [c["id"] for c in traza["cargas"]] == [datos["carga"]]
    assert traza["cargas"][0]["numero_fila"] == 4
    assert cliente.get(f"{_url(datos)}/peticiones/{noviembre}").status_code == 404


def test_envios_del_periodo_con_p5_real(cliente, datos, fabrica_sesion_pruebas):
    envio_id = _envio_de_ana(fabrica_sesion_pruebas, datos)
    cuerpo = cliente.get(_url(datos), params={"fuente": "envios", "origen": "sistema"}).json()
    assert [e["id"] for e in cuerpo["elementos"]] == [envio_id]
    assert (
        cliente.get(_url(datos), params={"fuente": "envios", "tardio": "true"}).json()["total"] == 0
    )
    traza = cliente.get(f"{_url(datos)}/envios/{envio_id}").json()
    assert traza["registro"]["id"] == envio_id
    assert traza["cargas"] == []
    assert [u["id"] for u in traza["usuarios"]] == [datos["usuario"]]


def test_cl05_fuente_o_filtro_fuera_de_la_lista_blanca(cliente, datos):
    r = cliente.get(_url(datos), params={"fuente": "facturas"})
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == "filtro_no_permitido"
    r = cliente.get(_url(datos), params={"fuente": "comidas", "inventado": "1"})
    assert r.json()["error"]["codigo"] == "filtro_no_permitido"
    r = cliente.get(_url(datos), params={"fuente": "marcaciones", "seccion_id": 1})
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == "filtro_no_permitido"
    assert "seccion_id" in r.json()["error"]["campos"]
    assert cliente.get(_url(datos)).status_code == 400


def test_periodo_inexistente_404(cliente, datos):
    assert (
        cliente.get("/periodos/999999/registros", params={"fuente": "comidas"}).status_code == 404
    )
    assert cliente.get(f"/periodos/999999/registros/comidas/{datos['comida']}").status_code == 404


def test_solo_hoteleria(cliente, datos):
    cliente.app.dependency_overrides[usuario_actual] = lambda: _usuario(datos, rol="nutricion")
    assert cliente.get(_url(datos), params={"fuente": "comidas"}).status_code == 403
    assert cliente.get(f"{_url(datos)}/comidas/{datos['comida']}").status_code == 403
    cliente.app.dependency_overrides[usuario_actual] = lambda: _usuario(
        datos, rol="hoteleria_lider", rol_base="hoteleria"
    )
    assert cliente.get(_url(datos), params={"fuente": "comidas"}).status_code == 200
    with pytest.raises(SinPermiso):
        registros.exigir_hoteleria(_usuario(datos, rol="contratista"))


def test_trazabilidad_de_una_dieta(cliente, datos):
    r = cliente.get(f"{_url(datos)}/programacion/{datos['ana']}")
    assert r.status_code == 200, r.text
    traza = r.json()
    assert traza["registro"]["id"] == datos["ana"]
    assert traza["version"]["id"] == datos["version"]
    assert traza["version"]["publicada_en"]
    assert [c["tipo"] for c in traza["cargas"]] == ["dinamica_hospitalizacion"]
    assert [n["id"] for n in traza["novedades"]] == [datos["novedad"]]
    ajuste = traza["ajustes"][0]
    assert ajuste["id"] == datos["ajuste"]
    assert ajuste["antes"] == {"estado": "programada"}
    assert ajuste["despues"] == {"estado": "programada"}
    assert [u["nombre"] for u in traza["usuarios"]] == ["Nutri"]
    assert not _claves(traza) & CLINICOS


def test_trazabilidad_de_una_comida_y_su_marcacion(cliente, datos):
    comida = cliente.get(f"{_url(datos)}/comidas/{datos['comida']}").json()
    assert comida["registro"]["origen"] == "contingencia"
    assert comida["marcacion"]["id"] == datos["marcacion"]
    carga = comida["cargas"][0]
    assert (carga["id"], carga["subtipo"], carga["numero_fila"]) == (datos["carga"], "pc03", 4)
    assert comida["novedades"] == []

    marcacion = cliente.get(f"{_url(datos)}/marcaciones/{datos['marcacion']}").json()
    assert marcacion["registro"]["id"] == datos["marcacion"]
    assert marcacion["comida_medico_id"] == datos["comida"]
    assert marcacion["cargas"][0]["id"] == datos["carga"]

    libre = cliente.get(f"{_url(datos)}/marcaciones/{datos['libre']}").json()
    assert libre["comida_medico_id"] is None


def test_cl06_registro_fuera_del_periodo_404(cliente, datos):
    otro = _url(datos, "otro_periodo")
    for fuente, clave in (
        ("programacion", "ana"),
        ("comidas", "comida"),
        ("marcaciones", "marcacion"),
    ):
        r = cliente.get(f"{otro}/{fuente}/{datos[clave]}")
        assert r.status_code == 404, fuente
    assert cliente.get(f"{_url(datos)}/comidas/999999").status_code == 404
    assert cliente.get(f"{_url(datos)}/marcaciones/999999").status_code == 404
    assert cliente.get(f"{_url(datos)}/facturas/1").status_code == 404
    assert cliente.get(f"{_url(datos)}/envios/1").status_code == 404


def test_periodo_se_busca_en_varias_paginas(fabrica_sesion_pruebas, datos, monkeypatch):
    monkeypatch.setattr(registros, "TAMANO_MAXIMO", 1)
    with fabrica_sesion_pruebas() as db:
        periodo = registros.obtener_periodo(db, _usuario(datos), datos["periodo"])
        assert (periodo.desde, periodo.hasta) == (date(2026, 12, 1), date(2026, 12, 31))
        with pytest.raises(NoEncontrado):
            registros.obtener_periodo(db, _usuario(datos), 999999)


def test_la_aplicacion_declara_y_protege_las_rutas():
    app = main.crear_app()
    rutas = {p for p, _ in app.state.rutas_sgda}
    assert "/api/v1/periodos/{periodo_id}/registros" in rutas
    assert "/api/v1/periodos/{periodo_id}/registros/{fuente}/{registro_id}" in rutas
    r = TestClient(app).get("/api/v1/periodos/1/registros?fuente=comidas")
    assert r.status_code == 401


def _novedad(fabrica, datos, tipo: str, clave: str, **campos) -> int:
    with fabrica() as db, db.begin():
        base = {
            "periodo_id": datos["periodo"],
            "tipo": tipo,
            "momento": "operativa",
            "clave": clave,
            "origen": "pacientes",
            "fecha_servicio": FECHA,
            "que_paso": "Novedad de prueba",
            "registros_afectados": 1,
            "valor_en_juego": 0,
            "estado": "abierta",
            "detectada_en": AHORA,
        }
        novedad = Novedad(**{**base, **campos})
        db.add(novedad)
        db.flush()
        return novedad.id


def test_trazabilidad_de_un_envio_trae_su_envio_sin_confirmar(
    cliente, datos, fabrica_sesion_pruebas
):
    """`envio_sin_confirmar` no tiene columna del envío: se busca por fecha, franja y sección."""
    envio_id = _envio_de_ana(fabrica_sesion_pruebas, datos)
    with fabrica_sesion_pruebas() as db:
        dieta = db.get(DietaProgramada, datos["ana"])
        seccion_id, servicio_id = dieta.seccion_id, dieta.servicio_id
    propia = _novedad(
        fabrica_sesion_pruebas,
        datos,
        "envio_sin_confirmar",
        "envio:propia",
        franja_id=datos["almuerzo"],
        servicio_id=servicio_id,
        seccion_id=seccion_id,
    )
    _novedad(
        fabrica_sesion_pruebas,
        datos,
        "envio_sin_confirmar",
        "envio:otro-dia",
        fecha_servicio=date(2026, 12, 21),
        franja_id=datos["almuerzo"],
        seccion_id=seccion_id,
    )
    traza = cliente.get(f"{_url(datos)}/envios/{envio_id}").json()
    assert [n["id"] for n in traza["novedades"]] == [propia]


def test_trazabilidad_de_una_marcacion_trae_las_novedades_de_su_comida(
    cliente, datos, fabrica_sesion_pruebas
):
    novedad = _novedad(
        fabrica_sesion_pruebas,
        datos,
        "diferencia_biometrico",
        "biometrico:comida",
        comida_medico_id=datos["comida"],
        medico_id=datos["medico"],
    )
    marcacion = cliente.get(f"{_url(datos)}/marcaciones/{datos['marcacion']}").json()
    assert [n["id"] for n in marcacion["novedades"]] == [novedad]
    libre = cliente.get(f"{_url(datos)}/marcaciones/{datos['libre']}").json()
    assert libre["novedades"] == []


def test_rango_con_tope_de_dias_en_un_periodo_largo(cliente, datos, fabrica_sesion_pruebas):
    """Un periodo largo no manda a los módulos dueños más de `TOPE_DIAS` [API 1.5]."""
    largo = _periodo(fabrica_sesion_pruebas, date(2026, 1, 1), date(2026, 6, 30), "abierto")
    r = cliente.get(f"/periodos/{largo}/registros", params={"fuente": "comidas"})
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == "rango_invalido"
    r = cliente.get(
        f"/periodos/{largo}/registros",
        params={"fuente": "comidas", "desde": "2026-02-01", "hasta": "2026-02-28"},
    )
    assert r.status_code == 200, r.text

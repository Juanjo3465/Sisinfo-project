from __future__ import annotations

from datetime import date, datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from pruebas.modulos.cierre.test_lector_contingencia_t1 import _medico, _menu_medicos, _periodo
from pruebas.modulos.programacion.test_consultas_t5 import publicada
from pruebas.modulos.programacion.test_versiones_t4 import FECHA, _carga, base
from sgda import main
from sgda.core.db import sesion_bd
from sgda.core.errores import NoEncontrado, SinPermiso, registrar_manejadores_error
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.cargas.modelos import FilaCarga
from sgda.modulos.cierre import api, registros
from sgda.modulos.cierre.modelos import Ajuste, AjusteDetalle, Novedad
from sgda.modulos.consumos_medicos.modelos import ComidaMedico, Marcacion
from sgda.modulos.programacion.modelos import DietaProgramada

assert base
assert publicada

HOTELERIA = frozenset(
    {
        "dietas.consultar",
        "peticiones.consultar",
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


@pytest.fixture
def sin_modulos_futuros(monkeypatch):
    monkeypatch.setattr(registros, "peticiones", lambda: None)
    monkeypatch.setattr(registros, "envios", lambda: None)


def _url(datos, periodo: str = "periodo") -> str:
    return f"/periodos/{datos[periodo]}/registros"


def test_programacion_del_periodo_sin_textos_clinicos(cliente, datos, sin_modulos_futuros):
    r = cliente.get(_url(datos), params={"fuente": "programacion"})
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["fuente"] == "programacion"
    assert cuerpo["disponible"] is True
    assert cuerpo["periodo"]["desde"] == "2026-12-01"
    assert cuerpo["total"] == 3
    assert not _claves(cuerpo) & CLINICOS


def test_filtros_del_dueno_y_rango_dentro_del_periodo(cliente, datos, sin_modulos_futuros):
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


def test_comidas_y_marcaciones_del_periodo(cliente, datos, sin_modulos_futuros):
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


def test_peticiones_y_envios_sin_modulo_devuelven_lista_vacia(cliente, datos, sin_modulos_futuros):
    for fuente in ("peticiones", "envios"):
        cuerpo = cliente.get(_url(datos), params={"fuente": fuente}).json()
        assert cuerpo["disponible"] is False
        assert cuerpo["elementos"] == []
        assert cuerpo["total"] == 0


def test_peticiones_y_envios_delegan_en_su_modulo(cliente, datos, monkeypatch):
    recibidos = {}

    def listar(db, usuario, filtros):
        recibidos["filtros"] = filtros
        return {
            "elementos": [{"id": 7, "fecha": "2026-12-20", "observaciones": "x"}],
            "total": 1,
            "pagina": filtros.pagina,
            "tamano": filtros.tamano,
        }

    def detalle(db, usuario, registro_id):
        fecha = "2026-12-20" if registro_id == 7 else "2026-11-15"
        return {"id": registro_id, "fecha": fecha, "envio_id": 3, "seguimiento": []}

    falso = SimpleNamespace(listar=listar, detalle=detalle)
    monkeypatch.setattr(registros, "peticiones", lambda: falso)
    monkeypatch.setattr(registros, "envios", lambda: falso)
    r = cliente.get(
        _url(datos), params={"fuente": "peticiones", "es_dieta": "true", "seccion_id": 4}
    )
    cuerpo = r.json()
    assert cuerpo["disponible"] is True
    assert cuerpo["elementos"] == [{"id": 7, "fecha": "2026-12-20"}]
    filtros = recibidos["filtros"]
    assert (filtros.desde, filtros.hasta) == (date(2026, 12, 1), date(2026, 12, 31))
    assert (filtros.es_dieta, filtros.seccion_id, filtros.modo) == (True, 4, None)
    assert (
        cliente.get(_url(datos), params={"fuente": "envios", "tardio": "true"}).json()["total"] == 1
    )

    traza = cliente.get(f"{_url(datos)}/peticiones/7").json()
    assert traza["envio"] == {"id": 3}
    assert cliente.get(f"{_url(datos)}/peticiones/8").status_code == 404


def test_cl05_fuente_o_filtro_fuera_de_la_lista_blanca(cliente, datos, sin_modulos_futuros):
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


def test_trazabilidad_de_una_dieta(cliente, datos, sin_modulos_futuros):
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


def test_trazabilidad_de_una_comida_y_su_marcacion(cliente, datos, sin_modulos_futuros):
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


def test_cl06_registro_fuera_del_periodo_404(cliente, datos, sin_modulos_futuros):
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

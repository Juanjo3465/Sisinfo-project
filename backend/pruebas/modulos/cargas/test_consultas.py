"""`GET /cargas`, `GET /cargas/{id}` y `GET /cargas/{id}/observaciones` [guía B2 T5].

Contra MySQL 8 + S3, con lectores falsos. Requieren `SGDA_TEST_BD_URL` y
`SGDA_TEST_S3_*`, y `python-multipart` instalado."""

from __future__ import annotations

import io
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sgda.core import trabajos
from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.seguridad import usuario_actual
from sgda.modulos.cargas import servicio
from sgda.modulos.cargas.api import router
from sgda.modulos.cargas.modelos import Carga

from .lector_falso import LectorFalso, csv_de

TODOS = frozenset(
    {
        "cargas.consultar",
        "cargas.consultar_todas",
        "convenios.cargar",
        "cargas.biometrico",
        "cargas.contingencia_hoteleria",
        "cargas.contingencia_envios",
        "programacion.cargar",
    }
)
CONVENIOS = {"mes": "2026-11", "modo": "novedades"}


@pytest.fixture(autouse=True)
def _entorno(trabajos_en_pruebas, almacen_s3, lector):
    biometrico = LectorFalso("biometrico", "cargas.biometrico")
    contingencia = LectorFalso("contingencia", "cargas.contingencia_hoteleria", ("pc01", "pc02"))
    contingencia.permisos_por_subtipo = {"pc02": "cargas.contingencia_envios"}
    servicio.registrar_lector(biometrico)
    servicio.registrar_lector(contingencia)


@pytest.fixture
def todos(quien_carga):
    return replace(quien_carga[0], permisos=TODOS)


def _con(usuario, *permisos):
    return replace(usuario, permisos=frozenset(permisos))


def _subir(fabrica, usuario, *, tipo="convenios", subtipo=None, nombre="lista.csv", contenido=None):
    campos = CONVENIOS if tipo == "convenios" else {}
    with fabrica() as db:
        return servicio.crear_carga(
            db,
            usuario,
            tipo=tipo,
            nombre_archivo=nombre,
            flujo=io.BytesIO(contenido or csv_de([("101", "NORMAL")])),
            subtipo=subtipo,
            campos_crudos=campos,
        ).carga_id


def _fechar(fabrica, carga_id, **cambios):
    with fabrica() as db, db.begin():
        carga = db.get(Carga, carga_id)
        for campo, valor in cambios.items():
            setattr(carga, campo, valor)


@pytest.fixture
def cliente(fabrica_sesion_pruebas):
    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router, prefix="/api/v1")

    def abrir():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = abrir

    def como(usuario):
        app.dependency_overrides[usuario_actual] = lambda: usuario
        return TestClient(app, raise_server_exceptions=False)

    return como


def _ids(respuesta) -> list[int]:
    return [e["id"] for e in respuesta.json()["elementos"]]


# --- Lista ------------------------------------------------------------------------


def test_lista_lo_mas_reciente_primero_con_archivo_y_persona(
    cliente, fabrica_sesion_pruebas, todos
):
    primera = _subir(fabrica_sesion_pruebas, todos, nombre="primera.csv")
    segunda = _subir(fabrica_sesion_pruebas, todos, nombre="segunda.csv")

    r = cliente(todos).get("/api/v1/cargas")

    assert r.status_code == 200
    cuerpo = r.json()
    assert _ids(r) == [segunda, primera]
    assert (cuerpo["total"], cuerpo["pagina"], cuerpo["tamano"]) == (2, 1, 50)
    item = cuerpo["elementos"][0]
    assert item["archivo"]["nombre"] == "segunda.csv"
    assert item["cargada_por"]["id"] == todos.id
    assert item["cargada_por"]["nombre"]  # resuelto por `acceso`
    assert item["cargada_en"].endswith("Z")
    assert item["estado"] == "validando"


def test_filtros_por_tipo_estado_y_tardia(cliente, fabrica_sesion_pruebas, todos):
    convenio = _subir(fabrica_sesion_pruebas, todos)
    biometrico = _subir(fabrica_sesion_pruebas, todos, tipo="biometrico")
    _fechar(fabrica_sesion_pruebas, biometrico, estado="lista", tardia=True)
    http = cliente(todos)

    assert _ids(http.get("/api/v1/cargas", params={"tipo": "convenios"})) == [convenio]
    assert _ids(http.get("/api/v1/cargas", params={"estado": "lista"})) == [biometrico]
    assert _ids(http.get("/api/v1/cargas", params={"tardia": "true"})) == [biometrico]
    assert _ids(http.get("/api/v1/cargas", params={"tardia": "false"})) == [convenio]


def test_sin_rango_solo_los_ultimos_15_dias_salvo_que_se_filtre_por_fecha_servicio(
    cliente, fabrica_sesion_pruebas, todos
):
    vieja = _subir(fabrica_sesion_pruebas, todos, tipo="biometrico")
    reciente = _subir(fabrica_sesion_pruebas, todos, tipo="biometrico")
    hace_30 = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=30)
    _fechar(fabrica_sesion_pruebas, vieja, cargada_en=hace_30, fecha_servicio=date(2026, 10, 1))
    http = cliente(todos)

    assert _ids(http.get("/api/v1/cargas")) == [reciente]
    por_fecha = http.get("/api/v1/cargas", params={"fecha_servicio": "2026-10-01"})
    assert _ids(por_fecha) == [vieja]  # una carga tardía de fecha vieja sí aparece


def test_rango_explicito_de_fechas_de_carga(cliente, fabrica_sesion_pruebas, todos):
    carga = _subir(fabrica_sesion_pruebas, todos, tipo="biometrico")
    _fechar(fabrica_sesion_pruebas, carga, cargada_en=datetime(2026, 9, 10, 12, 0))
    http = cliente(todos)

    dentro = http.get("/api/v1/cargas", params={"desde": "2026-09-10", "hasta": "2026-09-10"})
    fuera = http.get("/api/v1/cargas", params={"desde": "2026-09-11", "hasta": "2026-09-12"})
    assert _ids(dentro) == [carga]
    assert _ids(fuera) == []


def test_busqueda_q_por_nombre_de_archivo_y_por_persona(cliente, fabrica_sesion_pruebas, todos):
    lista = _subir(fabrica_sesion_pruebas, todos, nombre="Convenios noviembre.csv")
    _subir(fabrica_sesion_pruebas, todos, nombre="otro.csv")
    http = cliente(todos)

    assert _ids(http.get("/api/v1/cargas", params={"q": "Convenios"})) == [lista]
    assert _ids(http.get("/api/v1/cargas", params={"q": "zzz"})) == []
    assert len(_ids(http.get("/api/v1/cargas", params={"q": "100%_"}))) == 0  # sin comodines


def test_paginacion(cliente, fabrica_sesion_pruebas, todos):
    ids = [_subir(fabrica_sesion_pruebas, todos) for _ in range(3)]
    r = cliente(todos).get("/api/v1/cargas", params={"tamano": 2, "pagina": 2})
    assert _ids(r) == [ids[0]]
    assert r.json()["total"] == 3


@pytest.mark.parametrize(
    ("parametros", "codigo"),
    [
        ({"inventado": "1"}, "filtro_no_permitido"),
        ({"desde": "2026-01-01", "hasta": "2026-12-31"}, "rango_invalido"),
        ({"desde": "2026-05-02", "hasta": "2026-05-01"}, "rango_invalido"),
        ({"tipo": "otro"}, "datos_invalidos"),
        ({"tamano": "500"}, "datos_invalidos"),
    ],
)
def test_filtros_invalidos_dan_400(cliente, todos, parametros, codigo):
    r = cliente(todos).get("/api/v1/cargas", params=parametros)
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == codigo


# --- Alcance por rol --------------------------------------------------------------


def test_cada_rol_ve_solo_sus_tipos(cliente, fabrica_sesion_pruebas, todos):
    convenio = _subir(fabrica_sesion_pruebas, todos)
    biometrico = _subir(fabrica_sesion_pruebas, todos, tipo="biometrico")
    pc01 = _subir(fabrica_sesion_pruebas, todos, tipo="contingencia", subtipo="pc01")
    pc02 = _subir(fabrica_sesion_pruebas, todos, tipo="contingencia", subtipo="pc02")

    docencia = _con(todos, "cargas.consultar", "convenios.cargar")
    contratista = _con(todos, "cargas.consultar", "cargas.contingencia_envios")
    hoteleria = _con(todos, "cargas.consultar", "cargas.consultar_todas", "cargas.biometrico")

    assert _ids(cliente(docencia).get("/api/v1/cargas")) == [convenio]
    assert _ids(cliente(contratista).get("/api/v1/cargas")) == [pc02]
    assert set(_ids(cliente(hoteleria).get("/api/v1/cargas"))) == {
        convenio,
        biometrico,
        pc01,
        pc02,
    }


def test_sin_cargas_consultar_da_403(cliente, todos, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.notificar_evento_seguridad", lambda *a, **k: None)
    sin = _con(todos, "convenios.cargar")
    assert cliente(sin).get("/api/v1/cargas").status_code == 403
    assert cliente(sin).get("/api/v1/cargas/1").status_code == 403
    assert cliente(sin).get("/api/v1/cargas/1/observaciones").status_code == 403


def test_una_carga_fuera_del_alcance_da_404_igual_que_una_inexistente(
    cliente, fabrica_sesion_pruebas, todos
):
    biometrico = _subir(fabrica_sesion_pruebas, todos, tipo="biometrico")
    docencia = _con(todos, "cargas.consultar", "convenios.cargar")
    http = cliente(docencia)

    ajena = http.get(f"/api/v1/cargas/{biometrico}")
    inexistente = http.get("/api/v1/cargas/987654")
    assert ajena.status_code == inexistente.status_code == 404
    assert ajena.json()["error"]["mensaje"] == inexistente.json()["error"]["mensaje"]
    assert http.get(f"/api/v1/cargas/{biometrico}/observaciones").status_code == 404


# --- Detalle ----------------------------------------------------------------------


def test_detalle_trae_archivo_contadores_y_resumen_del_lector(
    cliente, fabrica_sesion_pruebas, todos
):
    carga = _subir(fabrica_sesion_pruebas, todos, nombre="datos.csv")
    assert trabajos.procesar_uno("t", None)

    r = cliente(todos).get(f"/api/v1/cargas/{carga}")

    assert r.status_code == 200
    d = r.json()
    assert (d["id"], d["tipo"], d["estado"]) == (carga, "convenios", "lista")
    assert d["archivo"]["nombre"] == "datos.csv"
    assert d["archivo"]["filas"] == 1
    assert (d["filas_leidas"], d["filas_validas"]) == (1, 1)
    assert d["resumen"] == {"propio_del_tipo": "convenios"}
    assert d["secciones"] == []
    assert d["generado_en"] is None


def test_los_resolutores_ponen_los_nombres_y_sin_ellos_solo_queda_el_id(fabrica_sesion_pruebas):
    assert servicio._resolver(None, "franja", {1, 2}) == {}  # sin resolutor registrado
    servicio.registrar_resolutor("franja", lambda db, ids: {i: {"nombre": f"F{i}"} for i in ids})
    assert servicio._resolver(None, "franja", {1, 2, None}) == {
        1: {"nombre": "F1"},
        2: {"nombre": "F2"},
    }
    assert servicio._resolver(None, "franja", {None}) == {}


def test_resolutor_duplicado_o_clase_desconocida_es_error():
    servicio.registrar_resolutor("seccion", lambda db, ids: {})
    with pytest.raises(ValueError, match="Ya hay"):
        servicio.registrar_resolutor("seccion", lambda db, ids: {})
    with pytest.raises(ValueError, match="desconocida"):
        servicio.registrar_resolutor("cama", lambda db, ids: {})


def test_id_invalido_da_400(cliente, todos):
    assert cliente(todos).get("/api/v1/cargas/0").status_code == 400


# --- Observaciones ----------------------------------------------------------------


def _carga_con_observaciones(fabrica, usuario):
    filas = [("101", "NORMAL"), ("102", "RARA"), ("", "NADA"), ("104", "RARA")]
    carga = _subir(fabrica, usuario, contenido=csv_de(filas))
    assert trabajos.procesar_uno("t", None)
    return carga


def test_observaciones_por_fila_en_el_orden_del_archivo(cliente, fabrica_sesion_pruebas, todos):
    carga = _carga_con_observaciones(fabrica_sesion_pruebas, todos)

    r = cliente(todos).get(f"/api/v1/cargas/{carga}/observaciones")

    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["total"] == 4  # RARA (fila 3), error y aviso (fila 4), RARA (fila 5)
    filas = [e["fila"]["numero_fila"] for e in cuerpo["elementos"]]
    assert filas == sorted(filas)
    primera = cuerpo["elementos"][0]
    assert (primera["tipo"], primera["campo"], primera["estado"]) == (
        "dieta_no_reconocida",
        "dieta",
        "por_corregir",
    )
    assert primera["bloquea"] is True
    assert primera["corregida_por"] is None


def test_observaciones_filtradas_y_paginadas(cliente, fabrica_sesion_pruebas, todos):
    carga = _carga_con_observaciones(fabrica_sesion_pruebas, todos)
    http = cliente(todos)

    raras = http.get(
        f"/api/v1/cargas/{carga}/observaciones", params={"tipo": "dieta_no_reconocida"}
    )
    assert raras.json()["total"] == 2
    aviso = http.get(
        f"/api/v1/cargas/{carga}/observaciones", params={"tipo": "aviso_nada_via_oral"}
    )
    assert [e["bloquea"] for e in aviso.json()["elementos"]] == [False]
    corregidas = http.get(f"/api/v1/cargas/{carga}/observaciones", params={"estado": "corregida"})
    assert corregidas.json()["total"] == 0
    pagina = http.get(f"/api/v1/cargas/{carga}/observaciones", params={"tamano": 2, "pagina": 2})
    assert len(pagina.json()["elementos"]) == 2


def test_observaciones_no_aceptan_otros_filtros(cliente, fabrica_sesion_pruebas, todos):
    carga = _carga_con_observaciones(fabrica_sesion_pruebas, todos)
    r = cliente(todos).get(f"/api/v1/cargas/{carga}/observaciones", params={"q": "x"})
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == "filtro_no_permitido"


def test_filtro_q_no_pierde_cargas_antiguas_por_archivos_mas_recientes(
    cliente, fabrica_sesion_pruebas, todos
):
    from sgda.modulos.archivos.modelos import Archivo

    vieja = _subir(fabrica_sesion_pruebas, todos, nombre="censo_antiguo.csv")
    with fabrica_sesion_pruebas() as db, db.begin():
        for i in range(205):
            db.add(
                Archivo(
                    nombre_original=f"censo_nuevo_{i}.csv",
                    clase="carga",
                    tipo_mime="text/csv",
                    tamano_bytes=10,
                    sha256=bytes([i % 256]) * 32,
                    filas=1,
                    subido_por=todos.id,
                    subido_en=datetime.now(UTC).replace(tzinfo=None),
                    expira_en=None,
                )
            )

    r = cliente(todos).get("/api/v1/cargas", params={"q": "censo"})
    assert r.status_code == 200
    ids = [item["id"] for item in r.json()["elementos"]]
    assert vieja.carga_id in ids


def test_filtro_tipos_multiple_filtra_y_rechaza_invalido(cliente, fabrica_sesion_pruebas, todos):
    from sgda.modulos.cargas import servicio as cargas_srv

    from .lector_falso import LectorFalso

    cargas_srv.registrar_lector(LectorFalso("biometrico", "cargas.biometrico"))
    cargas_srv.registrar_lector(LectorFalso("contingencia", "cargas.contingencia_hoteleria"))

    bio = _subir(fabrica_sesion_pruebas, todos, tipo="biometrico")
    conv = _subir(fabrica_sesion_pruebas, todos, tipo="convenios")

    http = cliente(todos)
    r = http.get("/api/v1/cargas", params={"tipos": "biometrico,contingencia"})
    assert r.status_code == 200
    ids = {item["id"] for item in r.json()["elementos"]}
    assert bio.carga_id in ids
    assert conv.carga_id not in ids

    invalido = http.get("/api/v1/cargas", params={"tipos": "biometrico,inventado"})
    assert invalido.status_code == 400

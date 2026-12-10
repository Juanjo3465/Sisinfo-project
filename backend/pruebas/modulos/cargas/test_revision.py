"""Corregir, aceptar sugerencias y descartar [guía B2 T6].

Contra MySQL 8 + S3, con lectores falsos. Requieren `SGDA_TEST_BD_URL` y
`SGDA_TEST_S3_*`, y `python-multipart` instalado."""

from __future__ import annotations

import io
from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from sgda.core import trabajos
from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.seguridad import usuario_actual
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.cargas import manejadores as _manejadores  # noqa: F401
from sgda.modulos.cargas import servicio
from sgda.modulos.cargas.api import router
from sgda.modulos.cargas.modelos import Carga, FilaCarga, ObservacionCarga

from .lector_falso import LectorFalso, csv_de

YO = "trabajador-de-prueba"
PERMISOS = frozenset(
    {"cargas.consultar", "cargas.consultar_todas", "convenios.cargar", "programacion.cargar"}
)
CAMPOS = {"mes": "2026-11", "modo": "novedades"}


class LectorCorrector(LectorFalso):
    """Lector que guarda las equivalencias que le avisan (decisión D2)."""

    def __init__(self, tipo, permiso):
        super().__init__(tipo, permiso)
        self.avisos: list = []

    def al_corregir_observacion(self, db, observacion):
        self.avisos.append(observacion)


@pytest.fixture(autouse=True)
def _entorno(trabajos_en_pruebas, almacen_s3, lector, monkeypatch):
    servicio._lectores.clear()
    monkeypatch.setattr(servicio, "_resolutores", {})
    servicio.registrar_lector(_CORRECTOR)
    servicio.registrar_lector(LectorFalso("dinamica_hospitalizacion", "programacion.cargar"))
    _CORRECTOR.avisos.clear()
    return None


_CORRECTOR = LectorCorrector("convenios", "convenios.cargar")


@pytest.fixture
def operador(quien_carga):
    return replace(quien_carga[0], permisos=PERMISOS)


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


def _carga_validada(fabrica, usuario, filas, *, tipo="convenios"):
    with fabrica() as db:
        creada = servicio.crear_carga(
            db,
            usuario,
            tipo=tipo,
            nombre_archivo="datos.csv",
            flujo=io.BytesIO(csv_de(filas)),
            campos_crudos=CAMPOS if tipo == "convenios" else {},
        )
    assert trabajos.procesar_uno(YO, None)
    return creada.carga_id


def _observaciones(fabrica, carga_id) -> list[ObservacionCarga]:
    with fabrica() as db:
        return list(
            db.scalars(
                select(ObservacionCarga)
                .join(FilaCarga, FilaCarga.id == ObservacionCarga.fila_carga_id)
                .where(FilaCarga.carga_id == carga_id)
                .order_by(ObservacionCarga.id)
            )
        )


def _estado(fabrica, carga_id) -> str:
    with fabrica() as db:
        return db.get(Carga, carga_id).estado


def _fechar(fabrica, carga_id, **cambios):
    """Cambia columnas de la carga. Apaga las claves foráneas solo en esta conexión para
    poder poner una `franja_id` sin sembrar contratos y franjas."""
    with fabrica() as db, db.begin():
        db.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        carga = db.get(Carga, carga_id)
        for campo, valor in cambios.items():
            setattr(carga, campo, valor)
        db.flush()
        db.execute(text("SET FOREIGN_KEY_CHECKS=1"))


def _error(r) -> str:
    return r.json()["error"]["codigo"]


def _url(carga_id, observacion_id=None):
    base = f"/api/v1/cargas/{carga_id}"
    return f"{base}/observaciones/{observacion_id}" if observacion_id else base


def _clave(n: int) -> dict[str, str]:
    return {"Idempotency-Key": f"aaaaaaaa-1111-2222-3333-{n:012d}"}


# --- PATCH /observaciones/{id} ----------------------------------------------------


def test_corregir_la_ultima_bloqueante_deja_la_carga_lista(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "RARA"), ("102", "RARA")])
    primera, segunda = _observaciones(fabrica_sesion_pruebas, carga_id)
    http = cliente(operador)

    r1 = http.patch(_url(carga_id, primera.id), json={"accion": "corregir", "correccion": "NORMAL"})
    assert r1.status_code == 200
    assert r1.json()["carga"]["estado"] == "por_corregir"
    assert r1.json()["carga"]["observaciones_abiertas"] == 1
    assert r1.json()["observacion"]["estado"] == "corregida"

    r2 = http.patch(_url(carga_id, segunda.id), json={"accion": "corregir", "correccion": "NORMAL"})
    assert r2.status_code == 200
    assert r2.json()["carga"]["estado"] == "lista"
    assert r2.json()["carga"]["observaciones_abiertas"] == 0
    assert r2.json()["carga"]["filas_validas"] == 2
    assert r2.json()["carga"]["filas_con_error"] == 0
    assert _estado(fabrica_sesion_pruebas, carga_id) == "lista"


def test_corregir_deja_quien_y_cuando_y_la_bitacora(cliente, fabrica_sesion_pruebas, operador):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "RARA")])
    (obs,) = _observaciones(fabrica_sesion_pruebas, carga_id)

    r = cliente(operador).patch(
        _url(carga_id, obs.id), json={"accion": "corregir", "correccion": "NORMAL"}
    )

    assert r.status_code == 200
    (despues,) = _observaciones(fabrica_sesion_pruebas, carga_id)
    assert (despues.estado, despues.correccion) == ("corregida", "NORMAL")
    assert despues.corregida_por == operador.id
    assert despues.corregida_en is not None
    with fabrica_sesion_pruebas() as db:
        acciones = set(
            db.scalars(select(Bitacora.accion).where(Bitacora.tabla == "observacion_carga"))
        )
    assert "corregir" in acciones


def test_aceptar_con_nota_resuelve_sin_correccion(cliente, fabrica_sesion_pruebas, operador):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "RARA")])
    (obs,) = _observaciones(fabrica_sesion_pruebas, carga_id)

    r = cliente(operador).patch(
        _url(carga_id, obs.id), json={"accion": "aceptar", "nota": "Así lo pidió enfermería"}
    )

    assert r.status_code == 200
    assert r.json()["observacion"]["estado"] == "aceptada"
    assert r.json()["carga"]["estado"] == "lista"


@pytest.mark.parametrize(
    ("cuerpo", "campo"),
    [
        ({"accion": "corregir"}, "correccion"),
        ({"accion": "corregir", "correccion": "  "}, "correccion"),
        ({"accion": "aceptar"}, "nota"),
        ({"accion": "aceptar", "nota": "x", "correccion": "y"}, "correccion"),
        ({"accion": "corregir", "correccion": "x", "guardar_equivalencia": True}, None),
        ({"accion": "borrar"}, "accion"),
        ({"accion": "corregir", "correccion": "x" * 256}, "correccion"),
        ({"accion": "corregir", "correccion": "x", "otro": 1}, None),
    ],
)
def test_cuerpo_invalido_da_400(cliente, fabrica_sesion_pruebas, operador, cuerpo, campo):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("", "")])
    (obs,) = _observaciones(fabrica_sesion_pruebas, carga_id)  # tipo `error`

    r = cliente(operador).patch(_url(carga_id, obs.id), json=cuerpo)

    assert r.status_code == 400
    assert _error(r) == "datos_invalidos"
    if campo:
        assert campo in r.json()["error"]["campos"]
    assert _observaciones(fabrica_sesion_pruebas, carga_id)[0].estado == "por_corregir"


def test_guardar_equivalencia_avisa_al_lector_en_la_misma_transaccion(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "RARA")])
    (obs,) = _observaciones(fabrica_sesion_pruebas, carga_id)

    r = cliente(operador).patch(
        _url(carga_id, obs.id),
        json={"accion": "corregir", "correccion": "NORMAL", "guardar_equivalencia": True},
    )

    assert r.status_code == 200
    (aviso,) = _CORRECTOR.avisos
    assert (aviso.valor_archivo, aviso.correccion, aviso.guardar_equivalencia) == (
        "RARA",
        "NORMAL",
        True,
    )
    assert aviso.carga_id == carga_id
    assert aviso.corregida_por == operador.id


def test_sin_guardar_equivalencia_el_lector_no_se_entera(cliente, fabrica_sesion_pruebas, operador):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "RARA")])
    (obs,) = _observaciones(fabrica_sesion_pruebas, carga_id)

    cliente(operador).patch(
        _url(carga_id, obs.id), json={"accion": "corregir", "correccion": "NORMAL"}
    )

    assert _CORRECTOR.avisos == []


def test_resolver_dos_veces_la_misma_observacion_da_409(cliente, fabrica_sesion_pruebas, operador):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "RARA"), ("102", "RARA")])
    primera, _ = _observaciones(fabrica_sesion_pruebas, carga_id)
    http = cliente(operador)
    cuerpo = {"accion": "corregir", "correccion": "NORMAL"}

    assert http.patch(_url(carga_id, primera.id), json=cuerpo).status_code == 200
    segunda_vez = http.patch(_url(carga_id, primera.id), json=cuerpo)

    assert segunda_vez.status_code == 409
    assert _error(segunda_vez) == "cambio_concurrente"


@pytest.mark.parametrize("estado", ["validando", "aplicando", "incluida", "descartada"])
def test_carga_que_ya_no_admite_correcciones_da_409(
    cliente, fabrica_sesion_pruebas, operador, estado
):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "RARA")])
    (obs,) = _observaciones(fabrica_sesion_pruebas, carga_id)
    _fechar(fabrica_sesion_pruebas, carga_id, estado=estado)

    r = cliente(operador).patch(
        _url(carga_id, obs.id), json={"accion": "corregir", "correccion": "NORMAL"}
    )

    assert r.status_code == 409
    assert _error(r) == "cambio_concurrente"


def test_observacion_de_otra_carga_o_inexistente_da_404(cliente, fabrica_sesion_pruebas, operador):
    una = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "RARA")])
    otra = _carga_validada(fabrica_sesion_pruebas, operador, [("201", "RARA")])
    (obs_de_otra,) = _observaciones(fabrica_sesion_pruebas, otra)
    http = cliente(operador)
    cuerpo = {"accion": "corregir", "correccion": "NORMAL"}

    assert http.patch(_url(una, obs_de_otra.id), json=cuerpo).status_code == 404
    assert http.patch(_url(una, 999999), json=cuerpo).status_code == 404
    assert http.patch(_url(999999, obs_de_otra.id), json=cuerpo).status_code == 404


def test_quien_solo_puede_leer_recibe_403_y_quien_no_ve_la_carga_404(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "RARA")])
    (obs,) = _observaciones(fabrica_sesion_pruebas, carga_id)
    cuerpo = {"accion": "corregir", "correccion": "NORMAL"}
    solo_lee = replace(operador, permisos=frozenset({"cargas.consultar", "cargas.consultar_todas"}))
    sin_alcance = replace(operador, permisos=frozenset({"cargas.consultar"}))

    assert cliente(solo_lee).patch(_url(carga_id, obs.id), json=cuerpo).status_code == 403
    assert cliente(sin_alcance).patch(_url(carga_id, obs.id), json=cuerpo).status_code == 404
    assert _observaciones(fabrica_sesion_pruebas, carga_id)[0].estado == "por_corregir"


# --- POST /sugerencias ------------------------------------------------------------


def test_aceptar_sugerencias_resuelve_solo_las_que_traen_sugerencia(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _carga_validada(
        fabrica_sesion_pruebas,
        operador,
        [("101", "SUGERIDA"), ("102", "RARA"), ("103", "SUGERIDA")],
    )

    r = cliente(operador).post(_url(carga_id) + "/sugerencias", headers=_clave(1))

    assert r.status_code == 200
    assert r.json()["aceptadas"] == 2
    assert r.json()["carga"]["estado"] == "por_corregir"
    assert r.json()["carga"]["observaciones_abiertas"] == 1
    estados = [(o.estado, o.correccion) for o in _observaciones(fabrica_sesion_pruebas, carga_id)]
    assert estados == [("aceptada", "NORMAL"), ("por_corregir", None), ("aceptada", "NORMAL")]


def test_aceptar_sugerencias_de_todas_deja_la_carga_lista(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "SUGERIDA")])

    r = cliente(operador).post(_url(carga_id) + "/sugerencias", headers=_clave(2))

    assert r.json()["carga"]["estado"] == "lista"
    assert _estado(fabrica_sesion_pruebas, carga_id) == "lista"


def test_aceptar_sugerencias_sin_ninguna_no_cambia_nada(cliente, fabrica_sesion_pruebas, operador):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "RARA")])

    r = cliente(operador).post(_url(carga_id) + "/sugerencias", headers=_clave(3))

    assert r.status_code == 200
    assert r.json()["aceptadas"] == 0
    assert _observaciones(fabrica_sesion_pruebas, carga_id)[0].estado == "por_corregir"


def test_aceptar_sugerencias_con_la_misma_clave_responde_lo_mismo(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "SUGERIDA")])
    http = cliente(operador)

    primera = http.post(_url(carga_id) + "/sugerencias", headers=_clave(4))
    repetida = http.post(_url(carga_id) + "/sugerencias", headers=_clave(4))

    assert (primera.status_code, repetida.status_code) == (200, 200)
    assert repetida.json() == primera.json()


def test_aceptar_sugerencias_exige_idempotency_key(cliente, fabrica_sesion_pruebas, operador):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "SUGERIDA")])

    r = cliente(operador).post(_url(carga_id) + "/sugerencias")

    assert r.status_code == 400


def test_aceptar_sugerencias_sin_permiso_de_operar(cliente, fabrica_sesion_pruebas, operador):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "SUGERIDA")])
    solo_lee = replace(operador, permisos=frozenset({"cargas.consultar", "cargas.consultar_todas"}))

    r = cliente(solo_lee).post(_url(carga_id) + "/sugerencias", headers=_clave(5))

    assert r.status_code == 403


# --- POST /descartar --------------------------------------------------------------


@pytest.fixture
def corte():
    """Verificador de corte controlable: `corte["pasado"] = True` simula que ya pasó."""
    estado = {"pasado": False}
    servicio.registrar_verificador_corte(lambda db, fecha, franja, ahora: estado["pasado"])
    return estado


def _dinamica(fabrica, usuario, *, estado="lista", tardia=False):
    from datetime import date

    carga_id = _carga_validada(
        fabrica, usuario, [("101", "NORMAL"), ("102", "NORMAL")], tipo="dinamica_hospitalizacion"
    )
    _fechar(
        fabrica,
        carga_id,
        estado=estado,
        tardia=tardia,
        fecha_servicio=date(2026, 12, 10),
        franja_id=1,
    )
    return carga_id


def test_descartar_una_dinamica_antes_del_corte(cliente, fabrica_sesion_pruebas, operador, corte):
    carga_id = _dinamica(fabrica_sesion_pruebas, operador)

    r = cliente(operador).post(_url(carga_id) + "/descartar", headers=_clave(10))

    assert r.status_code == 200
    cuerpo = r.json()
    assert (cuerpo["id"], cuerpo["estado"]) == (carga_id, "descartada")
    assert cuerpo["descartada_por"]["id"] == operador.id
    assert cuerpo["descartada_en"].endswith("Z")
    with fabrica_sesion_pruebas() as db:
        carga = db.get(Carga, carga_id)
        assert carga.descartada_por == operador.id
        estados = set(db.scalars(select(FilaCarga.estado).where(FilaCarga.carga_id == carga_id)))
        assert estados == {"descartada"}  # las filas se conservan (RNF-07)
        acciones = set(db.scalars(select(Bitacora.accion).where(Bitacora.tabla == "carga")))
    assert "descartar" in acciones


def test_descartar_despues_del_corte_da_409_corte_pasado(
    cliente, fabrica_sesion_pruebas, operador, corte
):
    carga_id = _dinamica(fabrica_sesion_pruebas, operador)
    corte["pasado"] = True

    r = cliente(operador).post(_url(carga_id) + "/descartar", headers=_clave(11))

    assert r.status_code == 409
    assert _error(r) == "corte_pasado"
    assert _estado(fabrica_sesion_pruebas, carga_id) == "lista"


def test_una_carga_tardia_se_descarta_aunque_haya_pasado_el_corte(
    cliente, fabrica_sesion_pruebas, operador, corte
):
    carga_id = _dinamica(fabrica_sesion_pruebas, operador, tardia=True)
    corte["pasado"] = True

    r = cliente(operador).post(_url(carga_id) + "/descartar", headers=_clave(12))

    assert r.status_code == 200
    assert r.json()["estado"] == "descartada"


def test_descartar_una_publicada_da_409_ya_enviado(
    cliente, fabrica_sesion_pruebas, operador, corte
):
    carga_id = _dinamica(fabrica_sesion_pruebas, operador, estado="publicada")

    r = cliente(operador).post(_url(carga_id) + "/descartar", headers=_clave(13))

    assert r.status_code == 409
    assert _error(r) == "ya_enviado"


def test_descartar_una_ya_descartada_da_409(cliente, fabrica_sesion_pruebas, operador, corte):
    carga_id = _dinamica(fabrica_sesion_pruebas, operador)
    http = cliente(operador)

    assert http.post(_url(carga_id) + "/descartar", headers=_clave(14)).status_code == 200
    segunda = http.post(_url(carga_id) + "/descartar", headers=_clave(15))

    assert segunda.status_code == 409
    assert _error(segunda) == "cambio_concurrente"


def test_los_tipos_que_se_aplican_no_se_descartan(cliente, fabrica_sesion_pruebas, operador, corte):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("101", "NORMAL")])

    r = cliente(operador).post(_url(carga_id) + "/descartar", headers=_clave(16))

    assert r.status_code == 409
    assert _error(r) == "cambio_concurrente"
    assert _estado(fabrica_sesion_pruebas, carga_id) == "lista"


def test_descartar_sin_permiso_de_operar_y_sin_ver(
    cliente, fabrica_sesion_pruebas, operador, corte
):
    carga_id = _dinamica(fabrica_sesion_pruebas, operador)
    solo_lee = replace(operador, permisos=frozenset({"cargas.consultar", "cargas.consultar_todas"}))
    sin_alcance = replace(operador, permisos=frozenset({"cargas.consultar"}))

    assert (
        cliente(solo_lee).post(_url(carga_id) + "/descartar", headers=_clave(17)).status_code == 403
    )
    assert (
        cliente(sin_alcance).post(_url(carga_id) + "/descartar", headers=_clave(18)).status_code
        == 404
    )
    assert _estado(fabrica_sesion_pruebas, carga_id) == "lista"


def test_aceptar_solo_aceptar_reclasifica_fila_como_descartada(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _carga_validada(
        fabrica_sesion_pruebas, operador, [("101", "NORMAL"), ("102", "RARA")]
    )
    with fabrica_sesion_pruebas() as db, db.begin():
        obs = db.scalars(
            select(ObservacionCarga)
            .join(FilaCarga, FilaCarga.id == ObservacionCarga.fila_carga_id)
            .where(FilaCarga.carga_id == carga_id)
        ).one()
        obs.tipo = "fuera_del_periodo"
        obs_id = obs.id
        fila_id = obs.fila_carga_id

    r = cliente(operador).patch(
        _url(carga_id) + f"/observaciones/{obs_id}",
        json={"accion": "aceptar", "nota": "confirmado fuera de periodo"},
        headers=_clave(19),
    )

    assert r.status_code == 200
    assert _estado(fabrica_sesion_pruebas, carga_id) == "lista"
    with fabrica_sesion_pruebas() as db:
        fila = db.get(FilaCarga, fila_id)
        carga = db.get(Carga, carga_id)
        assert fila.estado == "descartada"
        assert carga.filas_validas == 1


def test_sugerencias_excluye_tipos_solo_aceptar(cliente, fabrica_sesion_pruebas, operador):
    carga_id = _carga_validada(fabrica_sesion_pruebas, operador, [("102", "RARA")])
    with fabrica_sesion_pruebas() as db, db.begin():
        obs = db.scalars(
            select(ObservacionCarga)
            .join(FilaCarga, FilaCarga.id == ObservacionCarga.fila_carga_id)
            .where(FilaCarga.carga_id == carga_id)
        ).one()
        obs.tipo = "fuera_del_periodo"
        obs.sugerencia = "VALOR_IGNORADO"
        obs_id = obs.id

    r = cliente(operador).post(_url(carga_id) + "/sugerencias", headers=_clave(20))

    assert r.status_code == 200
    assert r.json()["aceptadas"] == 0
    with fabrica_sesion_pruebas() as db:
        assert db.get(ObservacionCarga, obs_id).estado == "por_corregir"

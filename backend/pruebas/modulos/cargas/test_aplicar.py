"""`POST /cargas/{id}/aplicar`, el trabajo `aplicar_carga` y las funciones que `cargas`
publica para `programacion` y `cierre` [guía B2 T7].

Contra MySQL 8 + S3, con lectores falsos. Requieren `SGDA_TEST_BD_URL` y
`SGDA_TEST_S3_*`, y `python-multipart` instalado."""

from __future__ import annotations

import io
import threading
from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from sgda.core import trabajos
from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import EventoPendiente, Trabajo
from sgda.core.seguridad import usuario_actual
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.cargas import dominio, servicio
from sgda.modulos.cargas import trabajos as trabajos_cargas
from sgda.modulos.cargas.api import router
from sgda.modulos.cargas.modelos import Carga, FilaCarga

from .lector_falso import csv_de

YO = "trabajador-de-prueba"
PERMISOS = frozenset({"cargas.consultar", "convenios.cargar", "programacion.cargar"})
CAMPOS = {"mes": "2026-11", "modo": "reemplazar"}


@pytest.fixture(autouse=True)
def _entorno(trabajos_en_pruebas, almacen_s3, lector):
    return None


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


def _lista(fabrica, usuario, filas=None, *, tipo="convenios"):
    """Una carga ya validada y en `lista` (sin observaciones)."""
    with fabrica() as db:
        creada = servicio.crear_carga(
            db,
            usuario,
            tipo=tipo,
            nombre_archivo="datos.csv",
            flujo=io.BytesIO(csv_de(filas or [("101", "NORMAL"), ("102", "NUEVO")])),
            campos_crudos=CAMPOS if tipo == "convenios" else {},
        )
    assert trabajos.procesar_uno(YO, None)
    return creada.carga_id


def _cargar(fabrica, carga_id) -> Carga:
    with fabrica() as db:
        return db.get(Carga, carga_id)


def _fechar(fabrica, carga_id, **cambios):
    with fabrica() as db, db.begin():
        db.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        carga = db.get(Carga, carga_id)
        for campo, valor in cambios.items():
            setattr(carga, campo, valor)
        db.flush()
        db.execute(text("SET FOREIGN_KEY_CHECKS=1"))


def _periodo(fabrica) -> int:
    """Un periodo real: la FK `carga.periodo_id` se vuelve a comprobar al actualizar la carga."""
    from datetime import date

    from sgda.modulos.parametros.modelos import Contrato, Periodo

    with fabrica() as db, db.begin():
        contrato = Contrato(
            numero="C-APLICAR",
            contratista="Contratista de prueba",
            nombre="Contrato de prueba",
            vigente_desde=date(2026, 1, 1),
            vigente_hasta=date(2026, 12, 31),
            valor_total=1,
        )
        db.add(contrato)
        db.flush()
        periodo = Periodo(
            contrato_id=contrato.id,
            nombre="Noviembre 2026",
            tipo="mensual",
            desde=date(2026, 11, 1),
            hasta=date(2026, 11, 30),
            estado="en_revision",
        )
        db.add(periodo)
        db.flush()
        return periodo.id


def _estados_filas(fabrica, carga_id) -> list[str]:
    with fabrica() as db:
        return list(
            db.scalars(
                select(FilaCarga.estado)
                .where(FilaCarga.carga_id == carga_id)
                .order_by(FilaCarga.numero_fila)
            )
        )


def _eventos(fabrica) -> list[tuple[str, dict]]:
    with fabrica() as db:
        return [(e.nombre, e.datos) for e in db.scalars(select(EventoPendiente))]


def _clave(n: int) -> dict[str, str]:
    return {"Idempotency-Key": f"bbbbbbbb-1111-2222-3333-{n:012d}"}


def _aplicar(http, carga_id, n=1):
    return http.post(f"/api/v1/cargas/{carga_id}/aplicar", headers=_clave(n))


def _error(r) -> str:
    return r.json()["error"]["codigo"]


# --- POST /aplicar ----------------------------------------------------------------


def test_aplicar_responde_202_deja_la_carga_aplicando_y_encola_el_trabajo(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _lista(fabrica_sesion_pruebas, operador)

    r = _aplicar(cliente(operador), carga_id)

    assert r.status_code == 202
    cuerpo = r.json()
    assert cuerpo["trabajo"]["tipo"] == "aplicar_carga"
    assert cuerpo["recurso"] == f"/api/v1/cargas/{carga_id}"
    assert _cargar(fabrica_sesion_pruebas, carga_id).estado == "aplicando"
    with fabrica_sesion_pruebas() as db:
        trabajo = db.get(Trabajo, cuerpo["trabajo"]["id"])
        assert trabajo.datos == {"carga_id": carga_id}
        acciones = set(db.scalars(select(Bitacora.accion).where(Bitacora.tabla == "carga")))
    assert "aplicar" in acciones


def test_aplicar_con_la_misma_clave_no_encola_dos_veces(cliente, fabrica_sesion_pruebas, operador):
    carga_id = _lista(fabrica_sesion_pruebas, operador)
    http = cliente(operador)

    primera = _aplicar(http, carga_id, 1)
    repetida = _aplicar(http, carga_id, 1)

    assert (primera.status_code, repetida.status_code) == (202, 202)
    assert repetida.json() == primera.json()
    with fabrica_sesion_pruebas() as db:
        n = len(list(db.scalars(select(Trabajo.id).where(Trabajo.tipo == "aplicar_carga"))))
    assert n == 1


def test_aplicar_sin_clave_da_400(cliente, fabrica_sesion_pruebas, operador):
    carga_id = _lista(fabrica_sesion_pruebas, operador)

    r = cliente(operador).post(f"/api/v1/cargas/{carga_id}/aplicar")

    assert r.status_code == 400


def test_aplicar_otra_vez_con_otra_clave_da_409_tarea_en_curso(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _lista(fabrica_sesion_pruebas, operador)
    http = cliente(operador)

    assert _aplicar(http, carga_id, 1).status_code == 202
    segunda = _aplicar(http, carga_id, 2)

    assert segunda.status_code == 409
    assert _error(segunda) == "tarea_en_curso"


def test_aplicar_con_observaciones_abiertas_da_409(cliente, fabrica_sesion_pruebas, operador):
    carga_id = _lista(fabrica_sesion_pruebas, operador, [("101", "RARA")])
    assert _cargar(fabrica_sesion_pruebas, carga_id).estado == "por_corregir"

    r = _aplicar(cliente(operador), carga_id)

    assert r.status_code == 409
    assert _error(r) == "observaciones_abiertas"


def test_aplicar_un_tipo_que_no_se_aplica_da_409(cliente, fabrica_sesion_pruebas, operador):
    from sgda.modulos.cargas import servicio as cargas

    from .lector_falso import LectorFalso

    cargas.registrar_lector(LectorFalso("dinamica_hospitalizacion", "programacion.cargar"))
    carga_id = _lista(fabrica_sesion_pruebas, operador, tipo="dinamica_hospitalizacion")

    r = _aplicar(cliente(operador), carga_id)

    assert r.status_code == 409
    assert _cargar(fabrica_sesion_pruebas, carga_id).estado == "lista"


def test_aplicar_sin_permiso_403_y_sin_ver_404(cliente, fabrica_sesion_pruebas, operador):
    carga_id = _lista(fabrica_sesion_pruebas, operador)
    solo_lee = replace(operador, permisos=frozenset({"cargas.consultar", "cargas.consultar_todas"}))
    sin_alcance = replace(operador, permisos=frozenset({"cargas.consultar"}))

    assert _aplicar(cliente(solo_lee), carga_id, 1).status_code == 403
    assert _aplicar(cliente(sin_alcance), carga_id, 2).status_code == 404
    assert _aplicar(cliente(operador), 999999, 3).status_code == 404
    assert _cargar(fabrica_sesion_pruebas, carga_id).estado == "lista"


def test_dos_peticiones_a_la_vez_una_da_202_y_la_otra_409(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _lista(fabrica_sesion_pruebas, operador)
    http = cliente(operador)
    barrera = threading.Barrier(2)
    resultados: list = []

    def lanzar(n):
        barrera.wait()
        resultados.append(_aplicar(http, carga_id, n))

    hilos = [threading.Thread(target=lanzar, args=(n,)) for n in (1, 2)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()

    assert sorted(r.status_code for r in resultados) == [202, 409]
    perdedora = next(r for r in resultados if r.status_code == 409)
    assert _error(perdedora) == "tarea_en_curso"
    with fabrica_sesion_pruebas() as db:
        n = len(list(db.scalars(select(Trabajo.id).where(Trabajo.tipo == "aplicar_carga"))))
    assert n == 1


# --- Trabajo aplicar_carga --------------------------------------------------------


def _aplicar_y_correr(http, fabrica, carga_id):
    assert _aplicar(http, carga_id).status_code == 202
    assert trabajos.procesar_uno(YO, None)


def test_el_trabajo_aplica_las_filas_deja_la_carga_incluida_y_publica_el_evento(
    cliente, fabrica_sesion_pruebas, operador, lector
):
    carga_id = _lista(fabrica_sesion_pruebas, operador)

    _aplicar_y_correr(cliente(operador), fabrica_sesion_pruebas, carga_id)

    assert _cargar(fabrica_sesion_pruebas, carga_id).estado == "incluida"
    assert _estados_filas(fabrica_sesion_pruebas, carga_id) == ["incluida", "incluida"]
    assert [len(lote) for lote in lector.lotes] == [2]
    assert _eventos(fabrica_sesion_pruebas) == [
        ("carga_aplicada", {"carga_id": carga_id, "tardia": False})
    ]
    with fabrica_sesion_pruebas() as db:
        trabajo = db.scalars(select(Trabajo).where(Trabajo.tipo == "aplicar_carga")).one()
        assert trabajo.estado == "terminado"
        assert trabajo.resultado["estado"] == "incluida"
        assert trabajo.resultado["convenios_creados"] == 2


def test_el_lector_recibe_los_campos_del_formulario_guardados_en_la_carga(
    cliente, fabrica_sesion_pruebas, operador, lector
):
    carga_id = _lista(fabrica_sesion_pruebas, operador)

    _aplicar_y_correr(cliente(operador), fabrica_sesion_pruebas, carga_id)

    (contexto,) = lector.contextos
    assert contexto.carga_id == carga_id
    assert contexto.campos["modo"] == "reemplazar"
    assert str(contexto.campos["mes"]).startswith("2026-11")


def test_aplica_por_lotes_con_punto_de_control(
    cliente, fabrica_sesion_pruebas, operador, lector, monkeypatch
):
    monkeypatch.setattr(trabajos_cargas, "LOTE", 2)
    filas = [(str(100 + i), "NORMAL") for i in range(5)]
    carga_id = _lista(fabrica_sesion_pruebas, operador, filas)

    _aplicar_y_correr(cliente(operador), fabrica_sesion_pruebas, carga_id)

    assert [len(lote) for lote in lector.lotes] == [2, 2, 1]
    assert set(_estados_filas(fabrica_sesion_pruebas, carga_id)) == {"incluida"}
    with fabrica_sesion_pruebas() as db:
        trabajo = db.scalars(select(Trabajo).where(Trabajo.tipo == "aplicar_carga")).one()
        assert trabajo.punto_control == 6  # número de la última fila del archivo


def test_solo_se_aplican_filas_validas_corregidas_o_de_novedad(
    cliente, fabrica_sesion_pruebas, operador, lector
):
    carga_id = _lista(fabrica_sesion_pruebas, operador, [("101", "NORMAL"), ("102", "NADA")])
    with fabrica_sesion_pruebas() as db, db.begin():
        fila = db.scalars(select(FilaCarga).where(FilaCarga.numero_fila == 3)).one()
        fila.estado = "descartada"

    _aplicar_y_correr(cliente(operador), fabrica_sesion_pruebas, carga_id)

    assert [len(lote) for lote in lector.lotes] == [1]
    assert _estados_filas(fabrica_sesion_pruebas, carga_id) == ["incluida", "descartada"]


def test_un_reintento_retoma_sin_repetir_filas(
    cliente, fabrica_sesion_pruebas, operador, lector, monkeypatch
):
    monkeypatch.setattr(trabajos_cargas, "LOTE", 1)
    carga_id = _lista(fabrica_sesion_pruebas, operador, [("101", "NORMAL"), ("102", "NORMAL")])
    original = lector.aplicar
    llamadas = {"n": 0}

    def falla_en_el_segundo(db, carga, filas):
        llamadas["n"] += 1
        if llamadas["n"] == 2:
            raise RuntimeError("fallo simulado del lector")
        return original(db, carga, filas)

    monkeypatch.setattr(lector, "aplicar", falla_en_el_segundo)
    http = cliente(operador)
    assert _aplicar(http, carga_id).status_code == 202

    assert trabajos.procesar_uno(YO, None)  # el primer lote queda; el segundo falla
    assert _estados_filas(fabrica_sesion_pruebas, carga_id) == ["incluida", "valida"]
    assert _cargar(fabrica_sesion_pruebas, carga_id).estado == "aplicando"

    from datetime import UTC, datetime, timedelta

    assert trabajos.procesar_uno(YO, datetime.now(UTC) + timedelta(hours=1))  # reintento
    assert _cargar(fabrica_sesion_pruebas, carga_id).estado == "incluida"
    assert [len(lote) for lote in lector.lotes] == [1, 1]  # cada fila se aplicó una vez


def test_una_carga_tardia_publica_tambien_datos_tardios_incluidos(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _lista(fabrica_sesion_pruebas, operador)
    periodo_id = _periodo(fabrica_sesion_pruebas)
    _fechar(fabrica_sesion_pruebas, carga_id, tardia=True, periodo_id=periodo_id)

    _aplicar_y_correr(cliente(operador), fabrica_sesion_pruebas, carga_id)

    nombres = [n for n, _ in _eventos(fabrica_sesion_pruebas)]
    assert sorted(nombres) == ["carga_aplicada", "datos_tardios_incluidos"]
    for _, datos in _eventos(fabrica_sesion_pruebas):
        assert set(datos) <= {"carga_id", "periodo_id", "tardia"}  # sin datos personales


def test_un_trabajo_repetido_sobre_una_carga_ya_incluida_no_hace_nada(
    cliente, fabrica_sesion_pruebas, operador, lector
):
    carga_id = _lista(fabrica_sesion_pruebas, operador)
    _aplicar_y_correr(cliente(operador), fabrica_sesion_pruebas, carga_id)
    with fabrica_sesion_pruebas() as db:
        tomado = trabajos.TrabajoTomado(
            id=0,
            tipo="aplicar_carga",
            datos={"carga_id": carga_id},
            punto_control=None,
            intentos=1,
            max_intentos=5,
        )
        assert trabajos_cargas.aplicar_carga(db, tomado, YO) == {"estado": "incluida"}
    assert len(lector.lotes) == 1
    assert len(_eventos(fabrica_sesion_pruebas)) == 1


# --- Lo que `cargas` publica [guía B2 §6] -----------------------------------------


def test_hay_cargas_aplicando_mientras_dura_la_aplicacion(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _lista(fabrica_sesion_pruebas, operador)
    with fabrica_sesion_pruebas() as db:
        assert servicio.hay_cargas_aplicando(db) is False

    assert _aplicar(cliente(operador), carga_id).status_code == 202
    with fabrica_sesion_pruebas() as db:
        assert servicio.hay_cargas_aplicando(db) is True
        assert servicio.hay_cargas_aplicando(db, periodo_id=999999) is False

    assert trabajos.procesar_uno(YO, None)
    with fabrica_sesion_pruebas() as db:
        assert servicio.hay_cargas_aplicando(db) is False


def test_listar_filas_validas_trae_lo_corregido_y_pagina(fabrica_sesion_pruebas, operador):
    carga_id = _lista(
        fabrica_sesion_pruebas,
        operador,
        [("101", "RARA"), ("102", "NORMAL"), ("103", "NADA")],
    )
    from sgda.modulos.cargas import revision
    from sgda.modulos.cargas.esquemas import RevisionObservacion
    from sgda.modulos.cargas.modelos import ObservacionCarga

    with fabrica_sesion_pruebas() as db:
        obs_id = db.scalars(
            select(ObservacionCarga.id).where(ObservacionCarga.tipo == "dieta_no_reconocida")
        ).one()
    with fabrica_sesion_pruebas() as db:  # sesión nueva: el caso de uso abre su transacción
        revision.resolver_observacion(
            db,
            operador,
            carga_id,
            obs_id,
            RevisionObservacion(accion="corregir", correccion="NORMAL"),
        )

    with fabrica_sesion_pruebas() as db:
        todas = servicio.listar_filas_validas(db, carga_id)
        assert [f.numero_fila for f in todas] == [2, 3, 4]
        assert todas[0].correcciones == {"dieta": "NORMAL"}
        assert todas[1].correcciones == {}
        assert todas[0].datos["cama"] == "101"
        siguiente = servicio.listar_filas_validas(db, carga_id, despues_de_id=todas[0].id, limite=1)
        assert [f.numero_fila for f in siguiente] == [3]


def test_marcar_publicadas_cambia_el_estado_y_es_idempotente(
    fabrica_sesion_pruebas, operador, monkeypatch
):
    from .lector_falso import LectorFalso

    servicio.registrar_lector(LectorFalso("dinamica_hospitalizacion", "programacion.cargar"))
    una = _lista(fabrica_sesion_pruebas, operador, tipo="dinamica_hospitalizacion")
    otra = _lista(fabrica_sesion_pruebas, operador, tipo="dinamica_hospitalizacion")

    with fabrica_sesion_pruebas() as db, db.begin():
        assert servicio.marcar_publicadas(db, operador, [una, otra]) == 2
    with fabrica_sesion_pruebas() as db, db.begin():
        assert servicio.marcar_publicadas(db, operador, [una, otra]) == 0  # ya publicadas

    assert _cargar(fabrica_sesion_pruebas, una).estado == "publicada"
    assert _cargar(fabrica_sesion_pruebas, otra).estado == "publicada"


def test_marcar_publicadas_rechaza_lo_que_no_puede_publicarse(fabrica_sesion_pruebas, operador):
    convenio = _lista(fabrica_sesion_pruebas, operador)  # tipo que se aplica, no se publica
    with fabrica_sesion_pruebas() as db, db.begin():
        with pytest.raises(dominio.TransicionInvalida):
            servicio.marcar_publicadas(db, operador, [convenio])
        with pytest.raises(ValueError, match="inexistentes"):
            servicio.marcar_publicadas(db, operador, [999999])
    assert _cargar(fabrica_sesion_pruebas, convenio).estado == "lista"


def test_aplicar_carga_al_fallar_definitivo_vuelve_a_lista_y_deja_bitacora(
    cliente, fabrica_sesion_pruebas, operador, lector, monkeypatch
):
    from sgda.modulos.auditoria.modelos import Bitacora

    carga_id = _lista(fabrica_sesion_pruebas, operador)
    assert _aplicar(cliente(operador), carga_id).status_code == 202

    with fabrica_sesion_pruebas() as db, db.begin():
        trabajo = db.scalars(select(Trabajo).where(Trabajo.tipo == "aplicar_carga")).one()
        trabajo.max_intentos = 1

    def _fallar_aplicar(db, contexto, filas):
        raise RuntimeError("fallo aplicando lote")

    monkeypatch.setattr(lector, "aplicar", _fallar_aplicar)
    assert trabajos.procesar_uno(YO, None)

    assert _cargar(fabrica_sesion_pruebas, carga_id).estado == "lista"
    with fabrica_sesion_pruebas() as db:
        acciones = list(
            db.scalars(
                select(Bitacora.accion).where(
                    Bitacora.tabla == "carga", Bitacora.registro_id == carga_id
                )
            )
        )
    assert "fallo_aplicacion" in acciones


def test_aplicar_no_entrega_filas_descartadas(cliente, fabrica_sesion_pruebas, operador, lector):
    from sgda.modulos.cargas.modelos import ObservacionCarga

    with fabrica_sesion_pruebas() as db:
        creada = servicio.crear_carga(
            db,
            operador,
            tipo="convenios",
            nombre_archivo="c.csv",
            flujo=io.BytesIO(csv_de([("101", "NORMAL"), ("102", "RARA")])),
            campos_crudos={"mes": "2026-11", "modo": "reemplazar"},
        )
    assert trabajos.procesar_uno(YO, None)
    carga_id = creada.carga_id

    with fabrica_sesion_pruebas() as db, db.begin():
        obs = db.scalars(
            select(ObservacionCarga)
            .join(FilaCarga, FilaCarga.id == ObservacionCarga.fila_carga_id)
            .where(FilaCarga.carga_id == carga_id)
        ).one()
        obs.tipo = "ya_registrado"
        obs_id = obs.id

    r = cliente(operador).patch(
        f"/api/v1/cargas/{carga_id}/observaciones/{obs_id}",
        json={"accion": "aceptar", "nota": "ya existía"},
    )
    assert r.status_code == 200

    _aplicar_y_correr(cliente(operador), fabrica_sesion_pruebas, carga_id)
    assert len(lector.lotes) == 1
    assert [f.datos["cama"] for f in lector.lotes[0]] == ["101"]


def test_aplicar_carga_ya_incluida_da_409_cambio_concurrente(
    cliente, fabrica_sesion_pruebas, operador
):
    carga_id = _lista(fabrica_sesion_pruebas, operador)
    _aplicar_y_correr(cliente(operador), fabrica_sesion_pruebas, carga_id)
    assert _cargar(fabrica_sesion_pruebas, carga_id).estado == "incluida"

    r = _aplicar(cliente(operador), carga_id, 77)
    assert r.status_code == 409
    assert _error(r) == "cambio_concurrente"


def test_aplicar_con_periodo_aprobado_da_409(
    cliente, fabrica_sesion_pruebas, operador, monkeypatch
):
    periodo_id = _periodo(fabrica_sesion_pruebas)
    carga_id = _lista(fabrica_sesion_pruebas, operador)
    with fabrica_sesion_pruebas() as db, db.begin():
        carga = db.get(Carga, carga_id)
        carga.periodo_id = periodo_id
    monkeypatch.setattr(
        servicio,
        "_resolutores",
        {"periodo": lambda db, ids: {periodo_id: {"nombre": "2026-11", "estado": "aprobado"}}},
    )

    r = _aplicar(cliente(operador), carga_id, 78)
    assert r.status_code == 409
    assert _error(r) == "periodo_aprobado"


def test_datos_tardios_solo_se_publica_si_periodo_sigue_en_revision(
    cliente, fabrica_sesion_pruebas, operador, monkeypatch
):
    periodo_id = _periodo(fabrica_sesion_pruebas)
    carga_id = _lista(fabrica_sesion_pruebas, operador)
    with fabrica_sesion_pruebas() as db, db.begin():
        carga = db.get(Carga, carga_id)
        carga.tardia = True
        carga.periodo_id = periodo_id
    monkeypatch.setattr(
        servicio,
        "_resolutores",
        {"periodo": lambda db, ids: {periodo_id: {"nombre": "2026-11", "estado": "abierto"}}},
    )

    _aplicar_y_correr(cliente(operador), fabrica_sesion_pruebas, carga_id)
    nombres = [nombre for nombre, _ in _eventos(fabrica_sesion_pruebas)]
    assert "carga_aplicada" in nombres
    assert "datos_tardios_incluidos" not in nombres

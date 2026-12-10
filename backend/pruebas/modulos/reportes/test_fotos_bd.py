"""Fotos de desempeño, historial, detalle, exportación y semillas contra MySQL 8
[guía P11 T3], CL-06, CL-07, D6, D8.

`reporte` tiene FK a `periodo` y a `usuario`: aquí se crean filas reales (contrato,
periodo, rol y usuario sintéticos). El resto de lecturas va por los dobles de los
puertos. Requiere `SGDA_TEST_BD_URL`; sin ella se omite.
"""

from __future__ import annotations

import io
import threading
from datetime import date, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import func, select

from sgda.core import eventos
from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import EventoPendiente, ParametroSistema
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.acceso.modelos import Rol, Usuario
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.parametros.modelos import Contrato, Periodo
from sgda.modulos.reportes import dominio, manejadores, puertos, servicio
from sgda.modulos.reportes.api import router
from sgda.modulos.reportes.modelos import Reporte
from sgda.modulos.reportes.puertos import ConteoEspecialidad, PeriodoReporte
from sgda.semillas import Contexto
from sgda.semillas import reportes as semilla_reportes

from .dobles import todos_los_dobles

PREFIJO = "/api/v1"


@pytest.fixture
def base(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    """Contrato, dos periodos (noviembre abierto, octubre en revisión), un usuario de
    Hotelería y dobles conectados que conocen esos periodos."""
    monkeypatch.setattr(
        "sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas, raising=False
    )
    from sgda.modulos.auditoria import manejadores as _auditoria  # noqa: F401

    with fabrica_sesion_pruebas() as db, db.begin():
        db.add(
            ParametroSistema(
                clave="peticiones_plazo_entrega_min",
                valor="30",
                tipo="entero",
                permiso_edicion="configuracion.editar_hoteleria",
            )
        )
        contrato = Contrato(
            numero="C-SINT-01",
            contratista="Contratista Sintético",
            nombre="Contrato sintético",
            vigente_desde=date(2026, 1, 1),
            vigente_hasta=date(2027, 12, 31),
            valor_total=1000000,
            version=1,
        )
        db.add(contrato)
        db.flush()
        periodos = {}
        for clave, desde, hasta, estado in (
            ("nov", date(2026, 11, 1), date(2026, 11, 30), "abierto"),
            ("oct", date(2026, 10, 1), date(2026, 10, 31), "en_revision"),
            ("dic", date(2026, 12, 1), date(2026, 12, 31), "abierto"),
        ):
            p = Periodo(
                contrato_id=contrato.id,
                nombre=f"Periodo {clave}",
                tipo="mensual",
                desde=desde,
                hasta=hasta,
                estado=estado,
                version=1,
            )
            db.add(p)
            db.flush()
            periodos[clave] = PeriodoReporte(p.id, desde, hasta, estado)
        rol = Rol(
            codigo="hoteleria",
            nombre="Hotelería",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/inicio",
        )
        db.add(rol)
        db.flush()
        fila = Usuario(
            usuario="uhoteleria",
            nombre_completo="Usuario Hotelería",
            documento="D-900",
            correo="uhoteleria@example.test",
            rol_id=rol.id,
            estado="activo",
            acceso_desde=date(2020, 1, 1),
            contrasena_hash="no-se-usa",
            contrasena_cambiada_en=datetime(2026, 1, 1),
            debe_cambiar_contrasena=False,
            creado_en=datetime(2026, 1, 1),
            version=1,
        )
        db.add(fila)
        db.flush()
        usuario = UsuarioActual(
            id=fila.id,
            usuario=fila.usuario,
            nombre=fila.nombre_completo,
            rol="hoteleria",
            rol_base=None,
            es_lider=False,
            permisos=frozenset({servicio.PERMISO_CONSULTAR}),
            sesion_id=1,
        )

    puertos.limpiar_puertos()
    dobles = todos_los_dobles()
    dobles["parametros"].periodos = {p.id: p for p in periodos.values()}
    for nombre, doble in dobles.items():
        puertos.registrar_puerto(nombre, doble)

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router, prefix=PREFIJO)

    def abrir():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = abrir
    app.dependency_overrides[usuario_actual] = lambda: usuario
    yield {
        "cliente": TestClient(app),
        "app": app,
        "periodos": periodos,
        "dobles": dobles,
        "usuario": usuario,
        "fabrica": fabrica_sesion_pruebas,
    }
    puertos.limpiar_puertos()


def _fotos(fabrica, periodo_id: int | None = None) -> list[Reporte]:
    with fabrica() as db:
        consulta = select(Reporte).order_by(Reporte.id)
        if periodo_id is not None:
            consulta = consulta.where(Reporte.periodo_id == periodo_id)
        return list(db.scalars(consulta))


def _evento(fabrica, manejador, periodo_id: int) -> None:
    with fabrica() as db, db.begin():
        manejador(db, {"periodo_id": periodo_id})


def _vigentes(fotos) -> list[str]:
    return [f.datos["momento"] for f in fotos if f.vigente]


# --- CL-06: fotos por evento ------------------------------------------------------


def test_cl06_cerrar_y_aprobar_dejan_una_sola_vigente_e_idempotentes(base):
    fabrica, oct_ = base["fabrica"], base["periodos"]["oct"].id

    _evento(fabrica, manejadores.foto_al_cerrar_periodo, oct_)
    _evento(fabrica, manejadores.foto_al_cerrar_periodo, oct_)  # re-entrega
    fotos = _fotos(fabrica, oct_)
    assert [f.datos["momento"] for f in fotos] == ["cierre"]
    assert fotos[0].vigente and fotos[0].generado_por is None  # la generó el sistema
    assert (fotos[0].desde, fotos[0].hasta) == (date(2026, 10, 1), date(2026, 10, 31))

    _evento(fabrica, manejadores.foto_al_aprobar_periodo, oct_)
    _evento(fabrica, manejadores.foto_al_aprobar_periodo, oct_)  # re-entrega
    fotos = _fotos(fabrica, oct_)
    assert [f.datos["momento"] for f in fotos] == ["cierre", "aprobacion"]
    assert _vigentes(fotos) == ["aprobacion"]


def test_cl06_foto_aprobada_es_inmutable(base):
    fabrica, oct_ = base["fabrica"], base["periodos"]["oct"].id
    _evento(fabrica, manejadores.foto_al_aprobar_periodo, oct_)
    final = _fotos(fabrica, oct_)[0]
    assert final.datos["dietas_por_especialidad"] == []

    # Cambian los datos de origen y llegan otra vez los dos eventos: nada cambia.
    base["dobles"]["programacion"].especialidades = [ConteoEspecialidad("QX-SINTETICA", 9)]
    _evento(fabrica, manejadores.foto_al_cerrar_periodo, oct_)
    _evento(fabrica, manejadores.foto_al_aprobar_periodo, oct_)
    fotos = _fotos(fabrica, oct_)
    assert len(fotos) == 1
    assert fotos[0].datos == final.datos and fotos[0].generado_en == final.generado_en


def test_cl06_de_punta_a_punta_por_la_cola_de_eventos(base, monkeypatch):
    fabrica, oct_ = base["fabrica"], base["periodos"]["oct"].id
    monkeypatch.setattr(eventos, "FabricaSesion", fabrica)
    with fabrica() as db, db.begin():
        eventos.publicar(db, eventos.Evento.PERIODO_CERRADO, {"periodo_id": oct_})
        eventos.publicar(db, eventos.Evento.PERIODO_APROBADO, {"periodo_id": oct_})
    eventos.procesar_pendientes("trabajador-pruebas-p11")

    with fabrica() as db:
        estados = set(db.scalars(select(EventoPendiente.estado)))
    assert estados == {"terminado"}
    # Sin orden garantizado entre eventos: haya llegado primero el que sea, la
    # aprobada queda como única vigente.
    assert _vigentes(_fotos(fabrica, oct_)) == ["aprobacion"]


def test_evento_sin_puerto_de_p2_falla_para_reintentarse(base):
    puertos.limpiar_puertos()
    with pytest.raises(RuntimeError, match="parametros"):
        _evento(base["fabrica"], manejadores.foto_al_cerrar_periodo, base["periodos"]["oct"].id)
    assert _fotos(base["fabrica"]) == []


def test_evento_de_periodo_desconocido_falla_sin_guardar(base):
    with pytest.raises(RuntimeError, match="no encontrado"):
        _evento(base["fabrica"], manejadores.foto_al_cerrar_periodo, 999999)
    assert _fotos(base["fabrica"]) == []


# --- D6: foto «actual» al consultar el periodo abierto ---------------------------


def test_d6_consultar_periodo_abierto_guarda_y_refresca_una_sola_foto_actual(base):
    cliente, fabrica, nov = base["cliente"], base["fabrica"], base["periodos"]["nov"].id

    assert (
        cliente.get(f"{PREFIJO}/reportes/desempeno", params={"periodo_id": nov}).status_code == 200
    )
    primera = _fotos(fabrica, nov)
    assert len(primera) == 1
    assert primera[0].datos["momento"] == "actual" and primera[0].vigente
    assert primera[0].generado_por == base["usuario"].id

    base["dobles"]["programacion"].especialidades = [ConteoEspecialidad("QX-SINTETICA", 4)]
    cliente.get(f"{PREFIJO}/reportes/desempeno", params={"periodo_id": nov})
    fotos = _fotos(fabrica, nov)
    assert [f.id for f in fotos] == [primera[0].id]  # se actualiza, no crece
    assert fotos[0].datos["dietas_por_especialidad"] == [
        {"especialidad": "QX-SINTETICA", "cantidad": 4}
    ]


def test_d6_tras_el_cierre_la_consulta_ya_no_toca_las_fotos(base):
    cliente, fabrica, nov = base["cliente"], base["fabrica"], base["periodos"]["nov"].id
    cliente.get(f"{PREFIJO}/reportes/desempeno", params={"periodo_id": nov})
    _evento(fabrica, manejadores.foto_al_cerrar_periodo, nov)
    assert _vigentes(_fotos(fabrica, nov)) == ["cierre"]

    # El doble sigue diciendo «abierto» (p. ej. evento llegado antes de releer): aun
    # así la consulta no vuelve a crear ni a activar la foto actual.
    assert (
        cliente.get(f"{PREFIJO}/reportes/desempeno", params={"periodo_id": nov}).status_code == 200
    )
    fotos = _fotos(fabrica, nov)
    assert [(f.datos["momento"], f.vigente) for f in fotos] == [("actual", False), ("cierre", True)]


def test_d6_periodo_en_revision_y_consumo_no_guardan_foto(base):
    cliente, fabrica = base["cliente"], base["fabrica"]
    oct_, nov = base["periodos"]["oct"].id, base["periodos"]["nov"].id
    assert (
        cliente.get(f"{PREFIJO}/reportes/desempeno", params={"periodo_id": oct_}).status_code == 200
    )
    assert cliente.get(f"{PREFIJO}/reportes/consumo", params={"periodo_id": nov}).status_code == 200
    assert _fotos(fabrica) == []


def test_cl07_rango_libre_se_calcula_al_vuelo_y_no_se_guarda(base):
    respuesta = base["cliente"].get(
        f"{PREFIJO}/reportes/desempeno", params={"desde": "2026-11-01", "hasta": "2026-11-30"}
    )
    assert respuesta.status_code == 200
    assert _fotos(base["fabrica"]) == []


def test_d6_periodo_abierto_sin_datos_guarda_la_foto_con_ceros(base):
    nov = base["periodos"]["nov"].id
    cuerpo = base["cliente"].get(f"{PREFIJO}/reportes/desempeno", params={"periodo_id": nov}).json()
    foto = _fotos(base["fabrica"], nov)[0]
    assert foto.datos == cuerpo | {"momento": "actual"}
    assert foto.datos["oportunidad_peticiones"]["porcentaje"] is None


def test_d6_sin_permiso_no_guarda_foto(base):
    otro = UsuarioActual(
        id=base["usuario"].id,
        usuario="x",
        nombre="x",
        rol="enfermeria",
        rol_base=None,
        es_lider=False,
        permisos=frozenset(),
        sesion_id=1,
    )
    base["app"].dependency_overrides[usuario_actual] = lambda: otro
    nov = base["periodos"]["nov"].id
    assert (
        base["cliente"].get(f"{PREFIJO}/reportes/desempeno", params={"periodo_id": nov}).status_code
        == 403
    )
    assert _fotos(base["fabrica"]) == []


# --- D8: bloqueo al guardar ----------------------------------------------------------


def test_d8_dos_guardados_concurrentes_se_serializan_con_for_update(base):
    """A guarda la foto de cierre y no confirma; B intenta lo mismo y queda esperando
    el bloqueo. Cuando A confirma, B ve la foto de A y no inserta otra."""
    fabrica, oct_ = base["fabrica"], base["periodos"]["oct"].id
    resultado_b: list[str] = []
    errores: list[BaseException] = []

    def guardar_b() -> None:
        try:
            with fabrica() as db, db.begin():
                resultado_b.append(
                    servicio.guardar_foto_de_periodo(db, oct_, dominio.MOMENTO_CIERRE)
                )
        except BaseException as error:  # noqa: BLE001 - se revisa en el hilo principal
            errores.append(error)

    with fabrica() as db_a:
        with db_a.begin():
            assert (
                servicio.guardar_foto_de_periodo(db_a, oct_, dominio.MOMENTO_CIERRE) == "insertar"
            )
            hilo = threading.Thread(target=guardar_b)
            hilo.start()
            hilo.join(timeout=1.0)
            assert hilo.is_alive(), "B debía quedar esperando el FOR UPDATE de A"
        hilo.join(timeout=30)

    assert not errores, errores
    assert resultado_b == ["omitir"]
    fotos = _fotos(fabrica, oct_)
    assert len(fotos) == 1 and _vigentes(fotos) == ["cierre"]


# --- GET /reportes y GET /reportes/{id} ----------------------------------------------


def _sembrar_historial(base) -> dict[str, int]:
    fabrica = base["fabrica"]
    oct_, nov = base["periodos"]["oct"].id, base["periodos"]["nov"].id
    _evento(fabrica, manejadores.foto_al_cerrar_periodo, oct_)
    _evento(fabrica, manejadores.foto_al_aprobar_periodo, oct_)
    base["cliente"].get(f"{PREFIJO}/reportes/desempeno", params={"periodo_id": nov})
    return {"oct": oct_, "nov": nov}


def test_historial_filtra_por_periodo_tipo_y_rango_sin_cifras(base):
    ids = _sembrar_historial(base)
    cliente = base["cliente"]

    por_periodo = cliente.get(f"{PREFIJO}/reportes", params={"periodo_id": ids["oct"]}).json()
    assert por_periodo["total"] == 2
    assert {e["momento"] for e in por_periodo["elementos"]} == {"cierre", "aprobacion"}
    assert all("datos" not in e for e in por_periodo["elementos"])

    noviembre = cliente.get(
        f"{PREFIJO}/reportes",
        params={"tipo": "desempeno", "desde": "2026-11-15", "hasta": "2026-11-15"},
    ).json()
    assert [e["periodo_id"] for e in noviembre["elementos"]] == [ids["nov"]]

    liquidacion = cliente.get(
        f"{PREFIJO}/reportes",
        params={"tipo": "liquidacion", "desde": "2026-10-01", "hasta": "2026-11-30"},
    ).json()
    assert liquidacion["total"] == 0


def test_historial_pagina_de_mas_reciente_a_mas_antigua(base):
    ids = _sembrar_historial(base)
    pagina = (
        base["cliente"]
        .get(
            f"{PREFIJO}/reportes",
            params={"desde": "2026-10-01", "hasta": "2026-11-30", "tamano": 2, "pagina": 1},
        )
        .json()
    )
    assert (pagina["total"], len(pagina["elementos"]), pagina["tamano"]) == (3, 2, 2)
    assert pagina["elementos"][0]["periodo_id"] == ids["nov"]  # la última generada
    segunda = (
        base["cliente"]
        .get(
            f"{PREFIJO}/reportes",
            params={"desde": "2026-10-01", "hasta": "2026-11-30", "tamano": 2, "pagina": 2},
        )
        .json()
    )
    assert len(segunda["elementos"]) == 1


@pytest.mark.parametrize(
    ("params", "codigo"),
    [
        ({"periodo_id": 1, "desde": "2026-11-01"}, "datos_invalidos"),
        ({"q": "texto"}, "filtro_no_permitido"),
        ({"tipo": "consumo"}, "datos_invalidos"),
        ({"desde": "2025-01-01", "hasta": "2026-01-02"}, "rango_invalido"),
        ({"tamano": 201}, "datos_invalidos"),
    ],
)
def test_historial_rechaza_filtros_invalidos(base, params, codigo):
    respuesta = base["cliente"].get(f"{PREFIJO}/reportes", params=params)
    assert respuesta.status_code == 400
    assert respuesta.json()["error"]["codigo"] == codigo


def test_detalle_devuelve_la_foto_con_sus_cifras(base):
    ids = _sembrar_historial(base)
    final = next(
        f for f in _fotos(base["fabrica"], ids["oct"]) if f.datos["momento"] == "aprobacion"
    )
    cuerpo = base["cliente"].get(f"{PREFIJO}/reportes/{final.id}").json()
    assert cuerpo["id"] == final.id and cuerpo["vigente"] is True
    assert cuerpo["datos"] == final.datos
    assert cuerpo["generado_por"] is None


def test_detalle_inexistente_404_y_texto_no_casa_la_ruta(base):
    assert base["cliente"].get(f"{PREFIJO}/reportes/999999").status_code == 404
    assert base["cliente"].get(f"{PREFIJO}/reportes/historial").status_code == 404


@pytest.mark.parametrize("ruta", ["/reportes", "/reportes/1"])
def test_historial_y_detalle_sin_permiso_403(base, ruta):
    sin = UsuarioActual(
        id=base["usuario"].id,
        usuario="x",
        nombre="x",
        rol="nutricion",
        rol_base=None,
        es_lider=False,
        permisos=frozenset({"dietas.consultar"}),
        sesion_id=1,
    )
    base["app"].dependency_overrides[usuario_actual] = lambda: sin
    assert base["cliente"].get(PREFIJO + ruta).status_code == 403


# --- GET /reportes/desempeno/exportar --------------------------------------------------


def test_exportar_desempeno_xlsx_200_con_bitacora(base):
    base["dobles"]["programacion"].especialidades = [ConteoEspecialidad("=CMD|' /C calc'!A0", 2)]
    oct_ = base["periodos"]["oct"].id
    respuesta = base["cliente"].get(
        f"{PREFIJO}/reportes/desempeno/exportar", params={"formato": "xlsx", "periodo_id": oct_}
    )
    assert respuesta.status_code == 200
    assert "reporte-desempeno-" in respuesta.headers["content-disposition"]
    hoja = load_workbook(io.BytesIO(respuesta.content)).active
    filas = list(hoja.iter_rows(values_only=True))
    assert filas[0] == ("Sección", "Concepto", "Indicador", "Valor")
    assert any(f[0] == "Dietas por especialidad" and f[3] == 2 for f in filas)
    celda = next(c for c in hoja["B"] if c.value and "CMD" in str(c.value))
    assert celda.data_type == "s"  # CL-02: texto, no fórmula
    with base["fabrica"]() as db:
        bitacora = db.scalars(select(Bitacora).where(Bitacora.accion == "exportar")).one()
    assert bitacora.despues["fuente"] == servicio.FUENTE_DESEMPENO
    assert bitacora.despues["filtros"] == {"periodo_id": oct_}
    assert _fotos(base["fabrica"]) == []  # exportar no guarda fotos


def test_exportar_desempeno_rango_y_secciones_sin_fuente(base):
    puertos.limpiar_puertos()
    respuesta = base["cliente"].get(
        f"{PREFIJO}/reportes/desempeno/exportar",
        params={"formato": "xlsx", "desde": "2026-11-10", "hasta": "2026-11-10"},
    )
    assert respuesta.status_code == 200
    filas = list(load_workbook(io.BytesIO(respuesta.content)).active.iter_rows(values_only=True))
    assert ("Envíos", None, None, "Sin datos") in filas or ("Envíos", "", "", "Sin datos") in filas


@pytest.mark.parametrize(
    ("params", "estado"),
    [
        ({"formato": "csv"}, 400),
        ({}, 400),
        ({"formato": "xlsx", "periodo_id": 1, "desde": "2026-11-01"}, 400),
        ({"formato": "xlsx", "desde": "2025-01-01", "hasta": "2026-01-02"}, 400),
    ],
)
def test_exportar_desempeno_valida_formato_y_filtros(base, params, estado):
    respuesta = base["cliente"].get(f"{PREFIJO}/reportes/desempeno/exportar", params=params)
    assert respuesta.status_code == estado


def test_exportar_desempeno_sin_permiso_403_sin_bitacora(base):
    sin = UsuarioActual(
        id=base["usuario"].id,
        usuario="x",
        nombre="x",
        rol="contratista",
        rol_base=None,
        es_lider=False,
        permisos=frozenset(),
        sesion_id=1,
    )
    base["app"].dependency_overrides[usuario_actual] = lambda: sin
    respuesta = base["cliente"].get(
        f"{PREFIJO}/reportes/desempeno/exportar", params={"formato": "xlsx"}
    )
    assert respuesta.status_code == 403
    with base["fabrica"]() as db:
        assert (
            db.scalar(
                select(func.count()).select_from(Bitacora).where(Bitacora.accion == "exportar")
            )
            == 0
        )


# --- Semillas ----------------------------------------------------------------------------


def _contexto(db, entorno: str) -> Contexto:
    return Contexto(db=db, entorno=entorno, clave_hash="")


def test_semilla_reportes_idempotente_fuera_de_produccion(base, monkeypatch):
    monkeypatch.setattr("sgda.modulos.parametros.servicio.fecha_hoy", lambda: date(2026, 12, 8))
    fabrica, dic = base["fabrica"], base["periodos"]["dic"].id
    for _ in range(2):
        with fabrica() as db, db.begin():
            semilla_reportes.sembrar(_contexto(db, "desarrollo"))
    fotos = _fotos(fabrica)
    assert [(f.periodo_id, f.datos["momento"], f.vigente) for f in fotos] == [(dic, "actual", True)]
    assert fotos[0].generado_por is None


def test_semilla_reportes_no_crea_nada_en_produccion(base, monkeypatch):
    monkeypatch.setattr("sgda.modulos.parametros.servicio.fecha_hoy", lambda: date(2026, 12, 8))
    with base["fabrica"]() as db, db.begin():
        semilla_reportes.sembrar(_contexto(db, "produccion"))
    assert _fotos(base["fabrica"]) == []


def test_semilla_reportes_sin_periodo_abierto_no_hace_nada(base, monkeypatch):
    monkeypatch.setattr("sgda.modulos.parametros.servicio.fecha_hoy", lambda: date(2030, 1, 1))
    with base["fabrica"]() as db, db.begin():
        semilla_reportes.sembrar(_contexto(db, "desarrollo"))
    assert _fotos(base["fabrica"]) == []


def test_exportar_desempeno_muestra_nombres_no_ids(base):
    from sgda.modulos.reportes.puertos import EnvioReporte, PeticionReporte

    t0 = datetime(2026, 10, 10, 17, 0)
    base["dobles"]["envios"].envios = [
        EnvioReporte(10, date(2026, 10, 10), 3, 4, t0, t0, "Piso Sintético 4", "Almuerzo")
    ]
    base["dobles"]["peticiones"].peticiones = [
        PeticionReporte(
            id=1,
            fecha=date(2026, 10, 10),
            franja_id=3,
            servicio_id=4,
            menu_dieta_id=7,
            cantidad=2,
            entrega_tipo="ahora",
            registrada_en=t0,
            hora_entrega=t0,
            estado="enviada",
            envio_id=10,
            servicio_nombre="Piso Sintético 4",
            producto_nombre="Jugo sintético",
        )
    ]
    respuesta = base["cliente"].get(
        f"{PREFIJO}/reportes/desempeno/exportar",
        params={"formato": "xlsx", "periodo_id": base["periodos"]["oct"].id},
    )
    conceptos = {
        f[1]
        for f in load_workbook(io.BytesIO(respuesta.content)).active.iter_rows(values_only=True)
    }
    assert "Piso Sintético 4 · Almuerzo" in conceptos
    assert "Piso Sintético 4 · Jugo sintético" in conceptos
    assert not any(str(c).startswith(("Servicio ", "Producto ", "Franja ")) for c in conceptos if c)

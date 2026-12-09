"""`PATCH /peticiones-extra/{id}` y `POST /peticiones-extra/{id}/cancelar` contra MySQL 8
[guía P4 T3], [API 8]: CL-12 a CL-15, CL-17, D1 (S-42) y S-13 de punta a punta."""

from __future__ import annotations

from datetime import date

import pytest

from sgda.core.errores import Codigos

from .ayudas import (
    accion,
    bitacora,
    crear,
    cuerpo,
    error,
    eventos,
    forzar,
    insertar_dieta,
    leer,
    patch,
    periodo,
)
from .conftest import bog, iso

# --- PATCH ----------------------------------------


def test_modificar_cantidad(entorno):
    p = crear(entorno)  # almuerzo, editable hasta 11:30
    r = patch(entorno, "npardo", p["id"], {"version": 1, "cantidad": 2})
    assert r.status_code == 200, r.text
    assert (r.json()["cantidad"], r.json()["version"]) == (2, 2)
    fila = bitacora(entorno, p["id"], "modificar")[0]
    assert (fila.antes, fila.despues) == ({"cantidad": 1}, {"cantidad": 2})
    assert fila.usuario_id is not None
    assert leer(entorno, p["id"]).modificada_en is not None
    evento = eventos(entorno, "peticion_modificada")[0]
    assert evento["peticion_id"] == p["id"] and evento["franja_anterior_id"] == p["franja"]["id"]


def test_modificar_con_version_vieja_responde_cambio_concurrente(entorno):
    p = crear(entorno)
    assert patch(entorno, "dsuarez", p["id"], {"version": 1, "cantidad": 2}).status_code == 200
    r = patch(entorno, "npardo", p["id"], {"version": 1, "cantidad": 1})
    assert r.status_code == 409
    assert error(r)["codigo"] == Codigos.CAMBIO_CONCURRENTE
    assert leer(entorno, p["id"]).cantidad == 2


def test_cl15_peticion_ahora_no_se_modifica(entorno):
    p = crear(entorno, tipo="ahora")
    r = patch(entorno, "dsuarez", p["id"], {"version": 1, "cantidad": 2})
    assert r.status_code == 409
    assert error(r)["codigo"] == Codigos.EDICION_VENCIDA


def test_cl13_adicional_cambia_de_franja_y_recalcula(entorno):
    p = crear(entorno)
    r = patch(
        entorno,
        "dsuarez",
        p["id"],
        {"version": 1, "entrega_tipo": "franja", "franja_id": entorno.franjas["Comida"]},
    )
    assert r.status_code == 200, r.text
    nueva = r.json()
    assert nueva["franja"]["id"] == entorno.franjas["Comida"]
    assert (nueva["hora_entrega"], nueva["editable_hasta"]) == (iso(bog(17, 30)), iso(bog(17)))
    assert eventos(entorno, "peticion_modificada")[0]["franja_id"] == entorno.franjas["Comida"]


def test_cl13_adicional_cambia_a_otra_fecha_con_periodo_abierto(entorno):
    p = crear(entorno)
    manana = bog(10, dia=date(2026, 12, 10))
    r = patch(
        entorno,
        "dsuarez",
        p["id"],
        {"version": 1, "entrega_tipo": "hora", "hora_entrega": iso(manana)},
    )
    assert r.status_code == 200, r.text
    assert r.json()["fecha"] == "2026-12-10"


def test_cl17_cambiar_a_una_fecha_de_periodo_aprobado_responde_409(entorno):
    periodo(entorno, date(2027, 1, 1), date(2027, 1, 31), "aprobado")
    p = crear(entorno)
    destino = bog(12, dia=date(2027, 1, 15))
    r = patch(
        entorno,
        "dsuarez",
        p["id"],
        {"version": 1, "entrega_tipo": "hora", "hora_entrega": iso(destino)},
    )
    assert r.status_code == 409
    assert error(r)["codigo"] == Codigos.PERIODO_APROBADO
    assert leer(entorno, p["id"]).fecha.isoformat() == "2026-12-09"


def test_cl13_edicion_sin_margen_se_guarda_y_bloquea_las_siguientes(entorno):
    p = crear(entorno)
    # 09:00: entrega a las 09:20 → editable_hasta 08:50, ya pasado: se guarda igual.
    r = patch(
        entorno,
        "dsuarez",
        p["id"],
        {"version": 1, "entrega_tipo": "hora", "hora_entrega": iso(bog(9, 20))},
    )
    assert r.status_code == 200, r.text
    assert r.json()["editable_hasta"] == iso(bog(8, 50))
    r2 = patch(entorno, "dsuarez", p["id"], {"version": 2, "cantidad": 2})
    assert error(r2)["codigo"] == Codigos.EDICION_VENCIDA
    assert (
        error(accion(entorno, "dsuarez", p["id"], "cancelar"))["codigo"] == Codigos.EDICION_VENCIDA
    )


def test_cl13_dieta_no_cambia_de_franja(entorno):
    pid = insertar_dieta(entorno)
    r = patch(
        entorno,
        "dsuarez",
        pid,
        {"version": 1, "entrega_tipo": "franja", "franja_id": entorno.franjas["Comida"]},
    )
    assert r.status_code == 400
    assert "franja_id" in error(r)["campos"]


def test_hd_editar_la_entrega_de_una_dieta_revalida_la_ventana(entorno):
    # H-d: mover la entrega de una dieta revalida su ventana (CL-08). Con una editable_hasta
    # holgada (atípica, para aislar la regla), editar en la misma franja mucho después de
    # fin + ventana_dietas del almuerzo responde 409 fuera_de_ventana.
    pid = insertar_dieta(entorno, editable_hasta=bog(23))
    entorno.reloj.ahora = bog(20)
    r = patch(
        entorno,
        "dsuarez",
        pid,
        {"version": 1, "entrega_tipo": "franja", "franja_id": entorno.franjas["Almuerzo"]},
    )
    assert r.status_code == 409
    assert error(r)["codigo"] == Codigos.FUERA_DE_VENTANA


def test_cl13_cambiar_a_una_franja_donde_ya_esta_el_producto_responde_ya_existe(entorno):
    p = crear(entorno)
    crear(entorno, franja="Comida")
    r = patch(
        entorno,
        "npardo",
        p["id"],
        {"version": 1, "entrega_tipo": "franja", "franja_id": entorno.franjas["Comida"]},
    )
    assert r.status_code == 409
    assert error(r)["codigo"] == Codigos.YA_EXISTE
    assert "Diana Suárez" in error(r)["mensaje"]


def test_modificar_tras_editable_hasta_responde_edicion_vencida(entorno):
    p = crear(entorno)
    entorno.reloj.ahora = bog(11, 31)
    r = patch(entorno, "dsuarez", p["id"], {"version": 1, "cantidad": 2})
    assert error(r)["codigo"] == Codigos.EDICION_VENCIDA


def test_modificar_justo_en_editable_hasta_se_admite(entorno):
    p = crear(entorno)
    entorno.reloj.ahora = bog(11, 30)
    assert patch(entorno, "dsuarez", p["id"], {"version": 1, "cantidad": 2}).status_code == 200


def test_modificar_cantidad_mayor_al_maximo_responde_400(entorno):
    p = crear(entorno)
    r = patch(entorno, "dsuarez", p["id"], {"version": 1, "cantidad": 3})
    assert r.status_code == 400
    assert error(r)["campos"] == {"cantidad": "Máximo 2 por petición."}


@pytest.mark.parametrize(
    ("datos", "campo"),
    [
        ({"version": 1}, "cantidad"),
        ({"version": 1, "franja_id": 1}, "entrega_tipo"),
        ({"version": 1, "entrega_tipo": "hora"}, "hora_entrega"),
    ],
)
def test_modificar_sin_cambios_validos_responde_400(entorno, datos, campo):
    p = crear(entorno)
    r = patch(entorno, "dsuarez", p["id"], datos)
    assert r.status_code == 400
    assert campo in error(r)["campos"]


def test_modificar_sin_version_responde_400(entorno):
    p = crear(entorno)
    assert patch(entorno, "dsuarez", p["id"], {"cantidad": 2}).status_code == 400


def test_modificar_inexistente_responde_404(entorno):
    assert patch(entorno, "dsuarez", 999999, {"version": 1, "cantidad": 2}).status_code == 404


@pytest.mark.parametrize("usuario", ["jrios.ext", "lmartinez"])
def test_modificar_sin_permiso_responde_403(entorno, usuario):
    p = crear(entorno)
    assert patch(entorno, usuario, p["id"], {"version": 1, "cantidad": 2}).status_code == 403


def test_modificar_sin_cambios_no_escribe(entorno):
    p = crear(entorno)
    r = patch(entorno, "dsuarez", p["id"], {"version": 1, "cantidad": 1})
    assert r.status_code == 200 and r.json()["version"] == 1
    assert bitacora(entorno, p["id"], "modificar") == []


# --- CL-14 y CL-17 en PATCH y cancelar ------------------------------------------


@pytest.mark.parametrize("estado", ["cancelada", "no_elaborada", "no_entregada"])
@pytest.mark.parametrize("operacion", ["patch", "cancelar"])
def test_cl14_estados_finales_responden_operacion_no_permitida(entorno, estado, operacion):
    p = crear(entorno)
    forzar(entorno, p["id"], estado=estado)
    r = (
        patch(entorno, "dsuarez", p["id"], {"version": 2, "cantidad": 2})
        if operacion == "patch"
        else accion(entorno, "dsuarez", p["id"], "cancelar")
    )
    assert r.status_code == 409
    assert error(r)["codigo"] == Codigos.OPERACION_NO_PERMITIDA


@pytest.mark.parametrize("operacion", ["patch", "cancelar"])
def test_cl14_enviada_responde_ya_enviado(entorno, operacion):
    p = crear(entorno)
    forzar(entorno, p["id"], estado="enviada")
    r = (
        patch(entorno, "dsuarez", p["id"], {"version": 2, "cantidad": 2})
        if operacion == "patch"
        else accion(entorno, "dsuarez", p["id"], "cancelar")
    )
    assert r.status_code == 409
    assert error(r)["codigo"] == Codigos.YA_ENVIADO


@pytest.mark.parametrize(
    ("estado", "codigo"),
    [
        ("cerrando", Codigos.TAREA_EN_CURSO),
        ("en_revision", Codigos.PERIODO_EN_REVISION),
        ("aprobado", Codigos.PERIODO_APROBADO),
    ],
)
@pytest.mark.parametrize("operacion", ["patch", "cancelar"])
def test_cl17_periodo_no_abierto_en_edicion_y_cancelacion(entorno, estado, codigo, operacion):
    p = crear(entorno)
    entorno.fijar_estado_periodo(estado)
    r = (
        patch(entorno, "dsuarez", p["id"], {"version": 1, "cantidad": 2})
        if operacion == "patch"
        else accion(entorno, "dsuarez", p["id"], "cancelar")
    )
    assert r.status_code == 409
    assert error(r)["codigo"] == codigo


# --- Cancelar ----------------------------------------


def test_cancelar(entorno):
    p = crear(entorno)
    r = accion(entorno, "npardo", p["id"], "cancelar")
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "cancelada"
    fila = leer(entorno, p["id"])
    assert (fila.motivo_cancelacion, fila.cancelada_en is not None) == ("usuario", True)
    assert bitacora(entorno, p["id"], "cancelar")[0].despues["estado"] == "cancelada"
    assert eventos(entorno, "peticion_cancelada")[0]["peticion_id"] == p["id"]


def test_s42_peticion_ahora_se_cancela_mientras_siga_registrada(entorno):
    p = crear(entorno, tipo="ahora")
    entorno.reloj.ahora = bog(9, 40)
    assert accion(entorno, "dsuarez", p["id"], "cancelar").status_code == 200


def test_cancelar_tras_editable_hasta_responde_edicion_vencida(entorno):
    p = crear(entorno)
    entorno.reloj.ahora = bog(11, 31)
    r = accion(entorno, "dsuarez", p["id"], "cancelar")
    assert error(r)["codigo"] == Codigos.EDICION_VENCIDA


def test_cl12_cancelar_y_volver_a_pedir_el_mismo_producto(entorno):
    p = crear(entorno)
    assert accion(entorno, "dsuarez", p["id"], "cancelar").status_code == 200
    assert entorno.post("dsuarez", cuerpo(entorno)).status_code == 201


def test_cancelar_dos_veces_con_la_misma_clave_devuelve_lo_mismo(entorno):
    p = crear(entorno)
    sesion = entorno.cliente("dsuarez")
    r1 = accion(entorno, sesion, p["id"], "cancelar", llave="clave-cancelar-01")
    r2 = accion(entorno, sesion, p["id"], "cancelar", llave="clave-cancelar-01")
    assert (r1.status_code, r2.status_code) == (200, 200) and r1.json() == r2.json()
    assert len(bitacora(entorno, p["id"], "cancelar")) == 1


def test_cancelar_sin_idempotency_key_responde_400(entorno):
    p = crear(entorno)
    assert accion(entorno, "dsuarez", p["id"], "cancelar", llave=None).status_code == 400


@pytest.mark.parametrize("usuario", ["jrios.ext", "lmartinez"])
def test_cancelar_sin_permiso_responde_403(entorno, usuario):
    p = crear(entorno)
    assert accion(entorno, usuario, p["id"], "cancelar").status_code == 403


def test_cancelar_inexistente_responde_404(entorno):
    assert accion(entorno, "dsuarez", 999999, "cancelar").status_code == 404


# --- S-13: cancelar no arrastra lo demás del paciente en la franja ------------------------------


def test_s13_cancelar_una_peticion_no_cancela_las_demas_del_paciente(entorno):
    gelatina = crear(entorno, item="GEL")
    yogur = crear(entorno, item="YOG")
    assert accion(entorno, "dsuarez", gelatina["id"], "cancelar").status_code == 200
    assert leer(entorno, yogur["id"]).estado == "registrada"
    assert patch(entorno, "dsuarez", yogur["id"], {"version": 1, "cantidad": 2}).status_code == 200


def test_s13_cancelar_un_adicional_no_toca_la_peticion_de_dieta(entorno):
    dieta = insertar_dieta(entorno)
    gelatina = crear(entorno, item="GEL")
    assert accion(entorno, "dsuarez", gelatina["id"], "cancelar").status_code == 200
    assert leer(entorno, dieta).estado == "registrada"


def test_s44_cancelar_una_peticion_de_dieta_responde_operacion_no_permitida(entorno):
    # F1/M1 (provisional, S-44): una petición de dieta reemplazó la lista; cancelarla dejaría
    # al paciente sin dieta, así que se bloquea con 409 hasta que el cliente defina la regla.
    dieta = insertar_dieta(entorno)
    r = accion(entorno, "dsuarez", dieta, "cancelar")
    assert r.status_code == 409
    assert error(r)["codigo"] == Codigos.OPERACION_NO_PERMITIDA
    assert leer(entorno, dieta).estado == "registrada"

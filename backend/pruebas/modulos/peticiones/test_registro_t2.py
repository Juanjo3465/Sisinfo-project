"""`POST /peticiones-extra` para adicionales contra MySQL 8 [guía P4 T2], [API 8].

La petición de dieta (reemplazo de la lista, `requiere_confirmacion`) es la segunda
parte de T2 y se prueba contra P3 real.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from sgda.core.errores import Codigos
from sgda.core.modelos import EventoPendiente
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.peticiones import repositorio, servicio
from sgda.modulos.peticiones.modelos import PeticionExtra

from .conftest import DIA, bog, iso


def cuerpo(e, item="GEL", tipo="ahora", **extra) -> dict:
    datos = {
        "paciente_id": e.paciente_id,
        "menu_dieta_id": e.items[item],
        "cantidad": 1,
        "entrega_tipo": tipo,
    }
    datos.update(extra)
    return datos


def error(r) -> dict:
    return r.json()["error"]


# --- Registro feliz: ahora, franja y hora -------------------------------------------------


def test_registra_adicional_ahora(entorno):
    r = entorno.post("dsuarez", cuerpo(entorno))
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["estado"] == "registrada"
    assert p["entrega_tipo"] == "ahora"
    assert p["hora_entrega"] == iso(bog(9))
    assert p["registrada_en"] == iso(bog(9))
    assert p["editable_hasta"] is None  # CL-15
    assert p["fecha"] == "2026-12-09"
    assert p["franja"]["tipo"] == "intermedia"  # 09:00 entre desayuno y nueves
    assert p["producto"] == {
        "id": entorno.items["GEL"],
        "nombre": "Gelatina sin azúcar",
        "categoria": "adicional",
    }
    assert p["es_dieta"] is False and p["cantidad"] == 1
    assert p["servicio"] == {"id": entorno.servicio_id, "nombre": "Piso 12"}
    assert p["seccion"] == {"id": entorno.seccion_id, "codigo": "12S", "nombre": "DOCE SUR"}
    assert p["cama"] == {"id": entorno.cama_id, "codigo": "122701"}
    assert p["prioridad"] == {
        "orden": 2,
        "criterio_id": entorno.criterio_id,
        "criterio": "Adultos mayores",
    }
    assert p["registrada_por"]["nombre"] == "Diana Suárez"
    assert p["vista_por_cocina_en"] is None
    assert p["novedad_creada"] is False and p["version"] == 1


def test_registra_adicional_en_franja_futura(entorno):
    r = entorno.post(
        "npardo", cuerpo(entorno, tipo="franja", franja_id=entorno.franjas["Almuerzo"])
    )
    assert r.status_code == 201, r.text
    p = r.json()
    assert (p["franja"]["id"], p["franja"]["tipo"]) == (entorno.franjas["Almuerzo"], "normal")
    assert p["hora_entrega"] == iso(bog(12))
    assert p["editable_hasta"] == iso(bog(11, 30))  # S-16: 30 min de antelación


def test_registra_adicional_a_una_hora(entorno):
    r = entorno.post("dsuarez", cuerpo(entorno, tipo="hora", hora_entrega=iso(bog(19, 45))))
    assert r.status_code == 201, r.text
    assert r.json()["franja"]["id"] == entorno.franjas["Refrigerio"]


def test_paciente_sin_prioridad(entorno):
    # Con P3 real toda fila del censo trae cama.
    r = entorno.post(
        "dsuarez", {**cuerpo(entorno), "paciente_id": entorno.paciente_sin_prioridad_id}
    )
    assert r.status_code == 201, r.text
    assert r.json()["cama"]["codigo"] == "122702" and r.json()["prioridad"] is None


def test_cl11_paciente_fuera_del_ultimo_censo_responde_404(entorno):
    r = entorno.post("dsuarez", {**cuerpo(entorno), "paciente_id": 999999})
    assert r.status_code == 404


def test_bitacora_y_evento_sin_datos_personales(entorno):
    r = entorno.post("dsuarez", cuerpo(entorno, justificacion="Pedido por el turno de la tarde"))
    pid = r.json()["id"]
    with entorno.fabrica() as db:
        fila = db.scalars(
            select(Bitacora).where(Bitacora.tabla == "peticion_extra", Bitacora.registro_id == pid)
        ).one()
        evento = db.scalars(
            select(EventoPendiente).where(EventoPendiente.nombre == "peticion_registrada")
        ).one()
    assert fila.accion == "crear"
    assert "justificacion" not in fila.despues
    assert evento.datos == {
        "peticion_id": pid,
        "paciente_id": entorno.paciente_id,
        "fecha": "2026-12-09",
        "franja_id": r.json()["franja"]["id"],
        "es_dieta": False,
        "cambio_dieta_enviada": False,
    }


# --- CL-01 · Medianoche Bogotá vs UTC ------------------------------------------------------


def test_cl01_peticion_a_las_2030_es_del_dia_local(entorno):
    entorno.reloj.ahora = bog(20, 30)  # 01:30 UTC del 10 de diciembre
    r = entorno.post("dsuarez", cuerpo(entorno))
    assert r.status_code == 201, r.text
    assert r.json()["fecha"] == DIA.isoformat()
    assert r.json()["hora_entrega"].startswith("2026-12-10T01:30")


# --- 400 ----------------------------------------------------------------------------------------


def test_cl04_hora_pasada_responde_400(entorno):
    r = entorno.post("dsuarez", cuerpo(entorno, tipo="hora", hora_entrega=iso(bog(8, 59))))
    assert r.status_code == 400
    assert set(error(r)["campos"]) == {"hora_entrega"}


def test_cl03_franja_en_curso_responde_400(entorno):
    entorno.reloj.ahora = bog(12, 15)
    r = entorno.post(
        "dsuarez", cuerpo(entorno, tipo="franja", franja_id=entorno.franjas["Almuerzo"])
    )
    assert r.status_code == 400
    assert "ya empezó" in error(r)["campos"]["franja_id"]


def test_cl03_franja_terminada_responde_400(entorno):
    r = entorno.post(
        "dsuarez", cuerpo(entorno, tipo="franja", franja_id=entorno.franjas["Desayuno"])
    )
    assert r.status_code == 400
    assert error(r)["campos"] == {"franja_id": "La franja ya terminó."}


def test_cantidad_mayor_al_maximo_responde_400(entorno):
    r = entorno.post("dsuarez", cuerpo(entorno, cantidad=3))
    assert r.status_code == 400
    assert error(r)["campos"] == {"cantidad": "Máximo 2 por petición."}


def test_menu_de_medico_responde_400(entorno):
    r = entorno.post("dsuarez", cuerpo(entorno, item="menu_medico"))
    assert r.status_code == 400
    assert "menu_dieta_id" in error(r)["campos"]


@pytest.mark.parametrize(
    ("extra", "campo"),
    [
        ({"entrega_tipo": "franja"}, "franja_id"),
        ({"entrega_tipo": "hora"}, "hora_entrega"),
        ({"franja_id": 1}, "franja_id"),
    ],
)
def test_datos_de_entrega_incoherentes_responden_400_con_el_campo(entorno, extra, campo):
    r = entorno.post("dsuarez", {**cuerpo(entorno), **extra})
    assert r.status_code == 400
    assert campo in error(r)["campos"]


def test_campo_desconocido_responde_400(entorno):
    r = entorno.post("dsuarez", {**cuerpo(entorno), "servicio_id": 1})
    assert r.status_code == 400


def test_hora_sin_zona_responde_400(entorno):
    r = entorno.post("dsuarez", cuerpo(entorno, tipo="hora", hora_entrega="2026-12-09T19:45:00"))
    assert r.status_code == 400
    assert "hora_entrega" in error(r)["campos"]


# --- 404 ----------------------------------------------------------------------------------------


def test_cl11_paciente_fuera_del_censo_responde_404(entorno):
    r = entorno.post("dsuarez", {**cuerpo(entorno), "paciente_id": 999999})
    assert r.status_code == 404


def test_producto_inexistente_responde_404(entorno):
    r = entorno.post("dsuarez", {**cuerpo(entorno), "menu_dieta_id": 999999})
    assert r.status_code == 404


# --- 403 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("usuario", ["jrios.ext", "lmartinez", "cmendez"])
def test_sin_permiso_registrar_responde_403(entorno, usuario):
    r = entorno.post(usuario, cuerpo(entorno))
    assert r.status_code == 403


@pytest.mark.parametrize("usuario", ["dsuarez", "npardo"])
def test_s20_enfermeria_y_nutricion_registran_a_cualquier_hora(entorno, usuario):
    entorno.reloj.ahora = bog(3)
    assert entorno.post(usuario, cuerpo(entorno)).status_code == 201


# --- 409 ----------------------------------------------------------------------------------------


def test_misma_peticion_dos_veces_responde_ya_existe_con_quien_la_registro(entorno):
    assert entorno.post("dsuarez", cuerpo(entorno)).status_code == 201
    entorno.reloj.ahora = bog(9, 5)
    r = entorno.post("npardo", cuerpo(entorno))
    assert r.status_code == 409
    assert error(r)["codigo"] == Codigos.YA_EXISTE
    assert error(r)["mensaje"] == "Esta petición ya fue registrada por Diana Suárez a las 09:00."


def test_otro_producto_en_la_misma_franja_se_admite(entorno):
    assert entorno.post("dsuarez", cuerpo(entorno)).status_code == 201
    assert entorno.post("dsuarez", cuerpo(entorno, item="YOG")).status_code == 201


def test_cl12_cancelada_no_impide_volver_a_pedir(entorno):
    pid = entorno.post("dsuarez", cuerpo(entorno)).json()["id"]
    with entorno.fabrica() as db:  # la cancelación por API es T3
        db.get(PeticionExtra, pid).estado = "cancelada"
        db.commit()
    assert entorno.post("dsuarez", cuerpo(entorno)).status_code == 201


@pytest.mark.parametrize(
    ("estado", "codigo"),
    [
        ("cerrando", Codigos.TAREA_EN_CURSO),
        ("en_revision", Codigos.PERIODO_EN_REVISION),
        ("aprobado", Codigos.PERIODO_APROBADO),
    ],
)
def test_cl17_periodo_no_abierto_responde_409(entorno, estado, codigo):
    entorno.fijar_estado_periodo(estado)
    r = entorno.post("dsuarez", cuerpo(entorno))
    assert r.status_code == 409
    assert error(r)["codigo"] == codigo


def test_s14_novedad_al_llegar_a_tres_productos_distintos(entorno):
    novedades = [
        entorno.post("dsuarez", cuerpo(entorno, item=item)).json()["novedad_creada"]
        for item in ("GEL", "YOG", "CALDO", "ARO")
    ]
    assert novedades == [False, False, True, False]


def test_s14_canceladas_no_cuentan(entorno):
    pid = entorno.post("dsuarez", cuerpo(entorno, item="GEL")).json()["id"]
    with entorno.fabrica() as db:
        db.get(PeticionExtra, pid).estado = "cancelada"
        db.commit()
    entorno.post("dsuarez", cuerpo(entorno, item="YOG"))
    assert entorno.post("dsuarez", cuerpo(entorno, item="CALDO")).json()["novedad_creada"] is False


def test_s27_umbral_configurable(entorno):
    entorno.fijar_parametro("muchas_peticiones_umbral", "2")
    entorno.post("dsuarez", cuerpo(entorno, item="GEL"))
    assert entorno.post("dsuarez", cuerpo(entorno, item="YOG")).json()["novedad_creada"] is True


def test_s16_antelacion_configurable(entorno):
    entorno.fijar_parametro("peticiones_antelacion_min", "45")
    r = entorno.post(
        "dsuarez", cuerpo(entorno, tipo="franja", franja_id=entorno.franjas["Almuerzo"])
    )
    assert r.json()["editable_hasta"] == iso(bog(11, 15))


@pytest.mark.parametrize("franja", ["Desayuno", "Almuerzo", "Comida", "Refrigerio"])
def test_s43_adicional_sin_franjas_se_ofrece_en_todas_las_normales(entorno, franja):
    entorno.reloj.ahora = bog(5)
    r = entorno.post("dsuarez", cuerpo(entorno, tipo="franja", franja_id=entorno.franjas[franja]))
    assert r.status_code == 201, r.text


# --- Idempotencia -------------------------------------------------------------------------------


def test_misma_clave_devuelve_la_misma_respuesta_sin_duplicar(entorno):
    sesion = entorno.cliente("dsuarez")
    r1 = entorno.post(sesion, cuerpo(entorno), clave="clave-repetida-01")
    r2 = entorno.post(sesion, cuerpo(entorno), clave="clave-repetida-01")
    assert (r1.status_code, r2.status_code) == (201, 201)
    assert r1.json() == r2.json()
    with entorno.fabrica() as db:
        assert len(db.scalars(select(PeticionExtra)).all()) == 1


def test_sin_idempotency_key_responde_400(entorno):
    r = entorno.post("dsuarez", cuerpo(entorno), clave=None)
    assert r.status_code == 400
    assert "Idempotency-Key" in error(r)["campos"]


def test_clave_liberada_tras_un_409_permite_reintentar(entorno):
    sesion = entorno.cliente("dsuarez")
    pid = entorno.post(sesion, cuerpo(entorno)).json()["id"]
    r = entorno.post(sesion, cuerpo(entorno), clave="clave-reintento-01")
    assert r.status_code == 409
    with entorno.fabrica() as db:
        db.get(PeticionExtra, pid).estado = "cancelada"
        db.commit()
    assert entorno.post(sesion, cuerpo(entorno), clave="clave-reintento-01").status_code == 201


# --- D2 · Toda consulta por franja filtra por `franja_id` ----------------------------------------


def _insertar(e, db, *, franja_id, hora, es_dieta, item):
    p = PeticionExtra(
        paciente_id=e.paciente_id, servicio_id=e.servicio_id, seccion_id=e.seccion_id,
        cama_id=e.cama_id, menu_dieta_id=e.items[item], es_dieta=es_dieta, cantidad=1,
        fecha=DIA, entrega_tipo="franja", hora_entrega=hora.replace(tzinfo=None),
        franja_id=franja_id, estado="registrada", registrada_por=1,
        registrada_en=bog(9).replace(tzinfo=None),
    )  # fmt: skip
    db.add(p)
    db.flush()
    return p


# Cada consulta «por franja» de P4 (repositorio y servicio público para P5).
CONSULTAS_POR_FRANJA = {
    "peticiones_activas_paciente_franja": lambda db, e, franja_id: [
        p.id
        for p in repositorio.peticiones_activas_paciente_franja(db, e.paciente_id, DIA, franja_id)
    ],
    "peticiones_pendientes_de_envio": lambda db, e, franja_id: [
        p["id"] for p in servicio.peticiones_pendientes_de_envio(db, DIA, franja_id)
    ],
}


@pytest.mark.parametrize("consulta", sorted(CONSULTAS_POR_FRANJA))
def test_d2_consultas_por_franja_filtran_por_franja_id_y_no_por_hora_entrega(entorno, consulta):
    almuerzo = entorno.franjas["Almuerzo"]
    with entorno.fabrica() as db:
        intermedia = next(
            fid for nombre, fid in entorno.franjas.items() if nombre not in
            ("Desayuno", "Nueves", "Almuerzo", "Onces", "Comida", "Refrigerio")
            and fid != almuerzo
        )  # fmt: skip
        # Dieta del almuerzo pedida en la ventana: entrega 14:00, fuera de [12:00, 13:30).
        dieta = _insertar(
            entorno, db, franja_id=almuerzo, hora=bog(14), es_dieta=True, item="dieta"
        )
        # Adicional de una intermedia con entrega dentro del horario del almuerzo.
        otra = _insertar(
            entorno, db, franja_id=intermedia, hora=bog(12, 30), es_dieta=False, item="GEL"
        )
        db.flush()
        obtener = CONSULTAS_POR_FRANJA[consulta]
        assert obtener(db, entorno, almuerzo) == [dieta.id]
        assert obtener(db, entorno, intermedia) == [otra.id]
        db.rollback()


def test_d2_productos_distintos_cuenta_por_franja_id(entorno):
    almuerzo = entorno.franjas["Almuerzo"]
    with entorno.fabrica() as db:
        _insertar(entorno, db, franja_id=almuerzo, hora=bog(14), es_dieta=False, item="GEL")
        _insertar(entorno, db, franja_id=almuerzo, hora=bog(14), es_dieta=True, item="dieta")
        assert repositorio.productos_distintos(db, entorno.paciente_id, DIA, almuerzo) == 1
        db.rollback()

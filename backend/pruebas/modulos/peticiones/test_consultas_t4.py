"""`GET /peticiones-extra`, `GET /peticiones-extra/{id}` y `POST /{id}/vista` contra
MySQL 8 [guía P4 T4], [API 8]: filtros, roles, seguimiento (D7), D3 y CL-18."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from sgda.core.errores import Codigos
from sgda.modulos.peticiones import repositorio
from sgda.modulos.peticiones.esquemas import FiltrosPeticiones

from .ayudas import (
    accion,
    bitacora,
    crear,
    error,
    forzar,
    get,
    insertar_dieta,
    insertar_volumen,
    patch,
)
from .conftest import DIA, bog, iso

RANGO = {"desde": DIA.isoformat(), "hasta": DIA.isoformat()}


def ids(r) -> list[int]:
    assert r.status_code == 200, r.text
    return [p["id"] for p in r.json()["elementos"]]


# --- Lista ------------------------------------------------------------------------------------


@pytest.mark.parametrize("usuario", ["dsuarez", "npardo", "jrios.ext", "lmartinez"])
def test_cuatro_roles_consultan_la_lista(entorno, usuario):
    p = crear(entorno)
    r = get(entorno, usuario, **RANGO)
    assert ids(r) == [p["id"]]
    fila = r.json()["elementos"][0]
    assert fila["producto"]["nombre"] == "Gelatina sin azúcar"
    assert fila["franja"] == {
        "id": entorno.franjas["Almuerzo"],
        "nombre": "Almuerzo",
        "tipo": "normal",
    }
    assert fila["registrada_por"] == {"id": p["registrada_por"]["id"], "nombre": "Diana Suárez"}


def test_docencia_no_consulta_peticiones(entorno):
    assert get(entorno, "cmendez", **RANGO).status_code == 403


def test_filtros(entorno):
    almuerzo = crear(entorno)
    comida = crear(entorno, item="YOG", franja="Comida")
    ahora = crear(entorno, item="CALDO", tipo="ahora")
    dieta = insertar_dieta(entorno, franja="Onces")
    forzar(entorno, comida["id"], estado="cancelada")
    consulta = {**RANGO}
    assert ids(get(entorno, "npardo", **consulta, franja_id=entorno.franjas["Almuerzo"])) == [
        almuerzo["id"]
    ]
    assert ids(get(entorno, "npardo", **consulta, estado="cancelada")) == [comida["id"]]
    assert ids(get(entorno, "npardo", **consulta, entrega_tipo="ahora")) == [ahora["id"]]
    assert ids(get(entorno, "npardo", **consulta, es_dieta="true")) == [dieta]
    assert len(ids(get(entorno, "npardo", **consulta, servicio_id=entorno.servicio_id))) == 4
    assert len(ids(get(entorno, "npardo", **consulta, seccion_id=entorno.seccion_id))) == 4
    assert ids(get(entorno, "npardo", **consulta, servicio_id=999)) == []


def test_filtro_por_rango_de_fechas(entorno):
    crear(entorno)
    assert ids(get(entorno, "npardo", desde="2026-12-10", hasta="2026-12-11")) == []


def test_q_busca_pacientes_con_programacion(entorno):
    """`q` se resuelve con `programacion.pacientes_que_coinciden` (P3 real): cama,
    historia o nombre del último censo."""
    p = crear(entorno)
    otro = crear(entorno, paciente_id=entorno.paciente_sin_prioridad_id)
    assert ids(get(entorno, "npardo", **RANGO, q="122701")) == [p["id"]]
    assert ids(get(entorno, "npardo", **RANGO, q="sintético dos")) == [otro["id"]]
    assert ids(get(entorno, "npardo", **RANGO, q="otra")) == []


@pytest.mark.parametrize("usuario", ["dsuarez", "npardo", "jrios.ext"])
def test_mb_identidad_visible_con_permiso_de_salud(entorno, usuario):
    """M-b: nutrición, enfermería y contratista (ven datos de salud) reciben nombre,
    historia y código de cama del paciente en lista y detalle [API 8], [LT 11.5]."""
    p = crear(entorno)
    fila = get(entorno, usuario, **RANGO).json()["elementos"][0]
    assert fila["paciente"] == {
        "id": entorno.paciente_id,
        "nombre": "Paciente Sintético Uno",
        "historia_clinica": "9000000001",
    }
    assert fila["cama"] == {"id": entorno.cama_id, "codigo": "122701"}
    detalle = get(entorno, usuario, ruta=f"/{p['id']}").json()
    assert detalle["paciente"]["nombre"] == "Paciente Sintético Uno"
    assert detalle["paciente"]["historia_clinica"] == "9000000001"
    assert detalle["cama"]["codigo"] == "122701"


def test_mb_hoteleria_no_ve_identidad_del_paciente(entorno):
    """M-b/LT 11.5: hotelería consulta peticiones pero no tiene permiso de datos de salud;
    nombre, historia y código de cama llegan en `null` (sin fuga de identidad)."""
    p = crear(entorno)
    fila = get(entorno, "lmartinez", **RANGO).json()["elementos"][0]
    assert fila["paciente"] == {"id": entorno.paciente_id, "nombre": None, "historia_clinica": None}
    assert fila["cama"] == {"id": entorno.cama_id, "codigo": None}
    detalle = get(entorno, "lmartinez", ruta=f"/{p['id']}").json()
    assert detalle["paciente"]["nombre"] is None
    assert detalle["paciente"]["historia_clinica"] is None
    assert detalle["cama"]["codigo"] is None


def test_hc_q_busca_por_nombre_o_codigo_de_producto(entorno):
    # H-c: `q` también coincide por nombre o código de producto (P2), no solo por paciente
    # (P3). La petición entra si coincide por paciente o por producto.
    gel = crear(entorno, item="GEL")
    crear(entorno, item="YOG")
    assert ids(get(entorno, "npardo", **RANGO, q="gelat")) == [gel["id"]]  # por nombre
    assert ids(get(entorno, "npardo", **RANGO, q="gel")) == [gel["id"]]  # por código


def test_paginacion_orden_estable(entorno):
    primera = crear(entorno, item="GEL")
    segunda = crear(entorno, item="YOG")
    r = get(entorno, "npardo", **RANGO, tamano=1, pagina=2)
    assert ids(r) == [primera["id"]]
    assert (r.json()["total"], r.json()["pagina"], r.json()["tamano"]) == (2, 2, 1)
    assert ids(get(entorno, "npardo", **RANGO, tamano=1)) == [segunda["id"]]


def test_filtro_desconocido_responde_400(entorno):
    r = get(entorno, "npardo", **RANGO, paciente="x")
    assert r.status_code == 400
    assert error(r)["codigo"] == Codigos.FILTRO_NO_PERMITIDO


def test_rango_mayor_al_tope_responde_400(entorno):
    r = get(entorno, "npardo", desde="2026-01-01", hasta="2026-12-31")
    assert r.status_code == 400
    assert error(r)["codigo"] == Codigos.RANGO_INVALIDO


def test_estado_invalido_responde_400(entorno):
    assert get(entorno, "npardo", **RANGO, estado="perdida").status_code == 400


# --- Detalle y seguimiento --------------------------------------------------------------------


def test_detalle_con_seguimiento_completo(entorno):
    p = crear(entorno)
    entorno.reloj.ahora = bog(9, 10)
    assert patch(entorno, "npardo", p["id"], {"version": 1, "cantidad": 2}).status_code == 200
    entorno.reloj.ahora = bog(9, 20)
    assert accion(entorno, "jrios.ext", p["id"], "vista").status_code == 200
    entorno.reloj.ahora = bog(9, 30)
    assert accion(entorno, "dsuarez", p["id"], "cancelar").status_code == 200

    r = get(entorno, "lmartinez", f"/{p['id']}")
    assert r.status_code == 200, r.text
    d = r.json()
    assert (d["estado"], d["motivo_cancelacion"], d["cantidad"]) == ("cancelada", "usuario", 2)
    assert [(h["hito"], h["en"]) for h in d["seguimiento"]] == [
        ("registrada", iso(bog(9))),
        ("modificada", iso(bog(9, 10))),
        ("vista_por_cocina", iso(bog(9, 20))),
        ("cancelada", iso(bog(9, 30))),
    ]
    assert d["seguimiento"][1]["por"]["nombre"] == "Natalia Pardo"
    assert d["seguimiento"][3]["por"]["nombre"] == "Diana Suárez"


def test_m4_detalle_trae_banderas_puede_editar_y_cancelar(entorno):
    # M-4/F-4: el servidor decide editable/cancelable y la UI se guía por esas banderas.
    p = crear(entorno)  # adicional registrada, dentro de la ventana
    d = get(entorno, "npardo", f"/{p['id']}").json()
    assert (d["puede_editar"], d["puede_cancelar"]) == (True, True)
    # M-8: el detalle trae el reloj del servidor (ISO UTC) para que el formulario filtre
    # franjas sin usar el reloj del navegador.
    assert d["ahora_servidor"].endswith("Z")

    forzar(entorno, p["id"], es_dieta=True)  # S-44: una dieta no se cancela, pero sí se edita
    d = get(entorno, "npardo", f"/{p['id']}").json()
    assert (d["puede_editar"], d["puede_cancelar"]) == (True, False)

    forzar(entorno, p["id"], es_dieta=False, estado="enviada")  # enviada: ni editar ni cancelar
    d = get(entorno, "npardo", f"/{p['id']}").json()
    assert (d["puede_editar"], d["puede_cancelar"]) == (False, False)


def test_detalle_de_marcada_no_entregada(entorno):
    p = crear(entorno)
    forzar(
        entorno, p["id"], estado="no_entregada", marcada_por=p["registrada_por"]["id"],
        marcada_en=bog(12, 40).replace(tzinfo=None), justificacion_marca="Paciente en examen",
    )  # fmt: skip
    d = get(entorno, "jrios.ext", f"/{p['id']}").json()
    assert d["seguimiento"][-1]["hito"] == "no_entregada"
    assert d["justificacion_marca"] == "Paciente en examen"


def test_detalle_inexistente_responde_404(entorno):
    assert get(entorno, "npardo", "/999999").status_code == 404


def test_detalle_sin_permiso_responde_403(entorno):
    p = crear(entorno)
    assert get(entorno, "cmendez", f"/{p['id']}").status_code == 403


# --- POST /vista (D3, CL-18) ------------------------------------------------------------------


def test_contratista_marca_vista(entorno):
    p = crear(entorno)
    entorno.reloj.ahora = bog(9, 15)
    r = accion(entorno, "jrios.ext", p["id"], "vista")
    assert r.status_code == 200, r.text
    assert r.json() == {"id": p["id"], "vista_por_cocina_en": iso(bog(9, 15))}
    assert len(bitacora(entorno, p["id"], "marcar_vista")) == 1


@pytest.mark.parametrize("estado", ["en_revision", "aprobado"])
def test_fb_vista_no_exige_periodo_abierto(entorno, estado):
    # F-b/G-b: marcar «vista» es un acuse de cocina, no una edición; funciona aunque el
    # periodo esté en revisión o aprobado (CL-17 solo cubre POST, PATCH y cancelar).
    p = crear(entorno)
    entorno.fijar_estado_periodo(estado)
    entorno.reloj.ahora = bog(9, 15)
    r = accion(entorno, "jrios.ext", p["id"], "vista")
    assert r.status_code == 200, r.text
    assert r.json()["vista_por_cocina_en"] == iso(bog(9, 15))


def test_cl18_vista_dos_veces_con_otra_clave_conserva_el_primer_instante(entorno):
    p = crear(entorno)
    entorno.reloj.ahora = bog(9, 15)
    accion(entorno, "jrios.ext", p["id"], "vista")
    entorno.reloj.ahora = bog(9, 45)
    r = accion(entorno, "pvega.ext", p["id"], "vista")
    assert r.status_code == 200
    assert r.json()["vista_por_cocina_en"] == iso(bog(9, 15))
    assert len(bitacora(entorno, p["id"], "marcar_vista")) == 1


@pytest.mark.parametrize("usuario", ["dsuarez", "npardo", "lmartinez"])
def test_d3_vista_solo_con_envios_confirmar(entorno, usuario):
    p = crear(entorno)
    assert accion(entorno, usuario, p["id"], "vista").status_code == 403


def test_vista_sin_idempotency_key_responde_400(entorno):
    p = crear(entorno)
    assert accion(entorno, "jrios.ext", p["id"], "vista", llave=None).status_code == 400


def test_vista_inexistente_responde_404(entorno):
    assert accion(entorno, "jrios.ext", 999999, "vista").status_code == 404


# --- EXPLAIN de la lista (LT 9.4) -------------------------------------------------------------


@pytest.mark.parametrize(
    ("filtros", "indice"),
    [
        ({"servicio_id": 1}, "servicio_fecha"),
        ({"franja_id": 1, "estado": "registrada"}, "fecha_franja_estado"),
    ],
)
def test_explain_lista_considera_los_indices(entorno, filtros, indice):
    # Con volumen real el optimizador tiene estadísticas; `possible_keys` deja de ser
    # trivial (en una tabla de 2 filas MySQL lista índices que nunca usaría).
    insertar_volumen(entorno)
    f = FiltrosPeticiones(**RANGO, **filtros)
    consulta = repositorio.consulta_lista(f, None)
    with entorno.fabrica() as db:
        sql = consulta.compile(db.get_bind(), compile_kwargs={"literal_binds": True})
        filas = db.execute(text(f"EXPLAIN {sql}")).mappings().all()
    print(f"\nEXPLAIN {filtros}:", [dict(f) for f in filas])
    assert indice in (filas[0]["possible_keys"] or "")


def test_explain_franja_estado_usa_un_indice_con_volumen(entorno):
    # F-c/M-a: `possible_keys` solo dice que el índice es candidato; con volumen real hay
    # que verificar que el plan **usa** un índice (`key` no nulo) y **no** hace table scan
    # (`type != 'ALL'`), que es la exigencia de [LT 9.4]. No se fija un índice concreto: con
    # todo el volumen `cancelada`, MySQL puede preferir el índice FK de `franja_id` al
    # compuesto `fecha_franja_estado` (ambos son uso legítimo de índice); el compuesto se
    # comprueba como candidato en `test_explain_lista_considera_los_indices`.
    insertar_volumen(entorno)
    f = FiltrosPeticiones(**RANGO, franja_id=1, estado="registrada")
    consulta = repositorio.consulta_lista(f, None)
    with entorno.fabrica() as db:
        sql = consulta.compile(db.get_bind(), compile_kwargs={"literal_binds": True})
        fila = db.execute(text(f"EXPLAIN {sql}")).mappings().first()
    print("\nEXPLAIN franja+estado:", dict(fila))
    assert "fecha_franja_estado" in (fila["possible_keys"] or "")
    assert fila["key"] is not None
    assert fila["type"] != "ALL"


def test_explain_busqueda_por_paciente_considera_su_indice(entorno):
    insertar_volumen(entorno)
    f = FiltrosPeticiones(**RANGO)
    consulta = repositorio.consulta_lista(f, [1, 2])
    with entorno.fabrica() as db:
        sql = consulta.compile(db.get_bind(), compile_kwargs={"literal_binds": True})
        filas = db.execute(text(f"EXPLAIN {sql}")).mappings().all()
    print("\nEXPLAIN q→pacientes:", [dict(f) for f in filas])
    assert "paciente_fecha_franja" in (filas[0]["possible_keys"] or "")

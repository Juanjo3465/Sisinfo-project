"""Servicios públicos para P5/P9, Inicio (F1) y concurrencia contra MySQL 8 [guía P4 T5]."""

from __future__ import annotations

from collections import defaultdict

import pytest

from pruebas.concurrencia.ayudas import dos_peticiones_a_la_vez
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado
from sgda.core.seguridad import UsuarioActual
from sgda.modulos.inicio import api as inicio_api
from sgda.modulos.inicio import servicio as inicio
from sgda.modulos.peticiones import resumen
from sgda.modulos.peticiones import servicio as peticiones
from sgda.modulos.peticiones.modelos import PeticionExtra

from .ayudas import accion, bitacora, crear, crear_envio, cuerpo, eventos, forzar, leer, patch
from .conftest import DIA, bog, iso


def _actor(id: int = 1, rol: str = "contratista") -> UsuarioActual:
    """Actor sintético para los servicios de P5/P9 (que reciben `usuario`, no un id)."""
    return UsuarioActual(
        id=id, usuario=rol, nombre=rol.title(), rol=rol, rol_base=rol,
        es_lider=False, permisos=frozenset(), sesion_id=0,
    )  # fmt: skip


def en_tx(entorno, funcion, *args, **kwargs):
    """Corre un servicio público como lo haría P5/P9: dentro de su propia transacción."""
    with entorno.fabrica() as db, db.begin():
        return funcion(db, *args, **kwargs)


# --- marcar_enviadas (P5) ---------------------------------------------------------------------


def test_marcar_enviadas(entorno):
    a, b = crear(entorno, item="GEL"), crear(entorno, item="YOG")
    envio = crear_envio(entorno)
    en_tx(entorno, peticiones.marcar_enviadas, [b["id"], a["id"]], envio)
    for p in (a, b):
        fila = leer(entorno, p["id"])
        assert (fila.estado, fila.envio_id) == ("enviada", envio)


def test_marcar_enviadas_dos_veces_responde_ya_enviado_y_no_cambia_nada(entorno):
    a, b = crear(entorno, item="GEL"), crear(entorno, item="YOG")
    envio = crear_envio(entorno)
    en_tx(entorno, peticiones.marcar_enviadas, [a["id"]], envio)
    with pytest.raises(Conflicto) as e:
        en_tx(entorno, peticiones.marcar_enviadas, [a["id"], b["id"]], envio)
    assert e.value.codigo == Codigos.YA_ENVIADO
    assert leer(entorno, b["id"]).estado == "registrada"  # todo o nada


def test_marcar_enviadas_cancelada_o_inexistente(entorno):
    a = crear(entorno)
    envio = crear_envio(entorno)
    forzar(entorno, a["id"], estado="cancelada")
    with pytest.raises(Conflicto) as e:
        en_tx(entorno, peticiones.marcar_enviadas, [a["id"]], envio)
    assert e.value.codigo == Codigos.OPERACION_NO_PERMITIDA
    with pytest.raises(NoEncontrado):
        en_tx(entorno, peticiones.marcar_enviadas, [999999], envio)


def test_enviada_ya_no_se_edita_ni_cancela(entorno):
    a = crear(entorno)
    en_tx(entorno, peticiones.marcar_enviadas, [a["id"]], crear_envio(entorno))
    assert (
        patch(entorno, "dsuarez", a["id"], {"version": 2, "cantidad": 2}).json()["error"]["codigo"]
        == Codigos.YA_ENVIADO
    )
    assert accion(entorno, "dsuarez", a["id"], "cancelar").json()["error"]["codigo"] == (
        Codigos.YA_ENVIADO
    )


# --- marcar_entrega (P5) ----------------------------------------------------------------------


def test_marcar_no_elaborada_desde_registrada(entorno):
    a = crear(entorno)
    actor = _actor(id=a["registrada_por"]["id"])
    en_tx(
        entorno,
        peticiones.marcar_entrega,
        a["id"],
        "no_elaborada",
        actor,
        " Sin insumos ",
        bog(12),
    )
    fila = leer(entorno, a["id"])
    assert (fila.estado, fila.justificacion_marca, fila.marcada_por) == (
        "no_elaborada",
        "Sin insumos",
        actor.id,
    )
    # H-5: marcar entregas lo audita P5 (dueño del flujo de envío), no P4; aquí NO debe
    # quedar una fila `marcar_entrega` en la bitácora (el quién/cuándo vive en la fila y en
    # el seguimiento). Así no se duplica el rastro al integrar con P5 (igual que marcar_enviadas).
    assert bitacora(entorno, a["id"], "marcar_entrega") == []


def test_marcar_no_entregada_solo_desde_enviada(entorno):
    a = crear(entorno)
    actor = _actor(id=a["registrada_por"]["id"])
    with pytest.raises(Conflicto):
        en_tx(entorno, peticiones.marcar_entrega, a["id"], "no_entregada", actor, "x", bog(12))
    en_tx(entorno, peticiones.marcar_enviadas, [a["id"]], crear_envio(entorno))
    en_tx(entorno, peticiones.marcar_entrega, a["id"], "no_entregada", actor, "Alta", bog(13))
    assert leer(entorno, a["id"]).estado == "no_entregada"


@pytest.mark.parametrize(("estado", "justificacion"), [("perdida", "x"), ("no_elaborada", "  ")])
def test_marcar_entrega_datos_invalidos(entorno, estado, justificacion):
    a = crear(entorno)
    with pytest.raises(DatosInvalidos):
        en_tx(entorno, peticiones.marcar_entrega, a["id"], estado, _actor(), justificacion, bog(12))


# --- cancelar_por_novedad (P9) ----------------------------------------------------------------


def test_cancelar_por_novedad(entorno):
    a = crear(entorno)
    entorno.reloj.ahora = bog(12, 30)  # ya pasó editable_hasta: P9 igual puede cancelar
    en_tx(entorno, peticiones.cancelar_por_novedad, a["id"], _actor(), bog(12, 30))
    fila = leer(entorno, a["id"])
    assert (fila.estado, fila.motivo_cancelacion) == ("cancelada", "novedad")
    assert eventos(entorno, "peticion_cancelada")[0]["peticion_id"] == a["id"]
    # F-2: queda una (y solo una) fila `cancelar` con el actor y el motivo, además
    # del `crear` del registro (que no se duplica aquí).
    filas = bitacora(entorno, a["id"], "cancelar")
    assert len(filas) == 1
    assert filas[0].despues["motivo_cancelacion"] == "novedad"


def test_cancelar_por_novedad_enviada_responde_ya_enviado(entorno):
    a = crear(entorno)
    en_tx(entorno, peticiones.marcar_enviadas, [a["id"]], crear_envio(entorno))
    with pytest.raises(Conflicto) as e:
        en_tx(entorno, peticiones.cancelar_por_novedad, a["id"], _actor(), bog(12))
    assert e.value.codigo == Codigos.YA_ENVIADO


# --- peticiones_pendientes_de_envio (P5) ------------------------------------------------------


def test_pendientes_de_envio_por_prioridad_y_hora(entorno):
    sin_prioridad = entorno.post(
        "dsuarez", {**cuerpo(entorno, item="GEL"), "paciente_id": entorno.paciente_sin_prioridad_id}
    ).json()
    con_prioridad = crear(entorno, item="YOG")
    cancelada = crear(entorno, item="CALDO")
    forzar(entorno, cancelada["id"], estado="cancelada")
    crear(entorno, item="ARO", franja="Comida")  # otra franja
    with entorno.fabrica() as db:
        pendientes = peticiones.peticiones_pendientes_de_envio(db, DIA, entorno.franjas["Almuerzo"])
        por_seccion = peticiones.peticiones_pendientes_de_envio(
            db, DIA, entorno.franjas["Almuerzo"], seccion_id=999
        )
    assert [p["id"] for p in pendientes] == [con_prioridad["id"], sin_prioridad["id"]]
    assert pendientes[0]["hora_entrega"] == iso(bog(12))
    assert por_seccion == []


# --- Inicio: resumen de Enfermería y avisos del contratista -----------------------------------


@pytest.fixture
def con_inicio(entorno, monkeypatch):
    monkeypatch.setattr(inicio, "_proveedores_resumen", defaultdict(list))
    monkeypatch.setattr(inicio, "_proveedores_avisos", defaultdict(list))
    monkeypatch.setattr(resumen, "ahora_utc", entorno.reloj)
    resumen.registrar()
    entorno.app.include_router(inicio_api.router)
    return entorno


def test_panel_de_enfermeria_resume_las_peticiones_de_hoy(con_inicio):
    e = con_inicio
    a = crear(e, item="GEL")
    crear(e, item="YOG")
    c = crear(e, item="CALDO")
    en_tx(e, peticiones.marcar_enviadas, [a["id"]], crear_envio(e))
    forzar(e, c["id"], estado="cancelada")
    cliente, _ = e.cliente("dsuarez")
    r = cliente.get("/panel")
    assert r.status_code == 200, r.text
    bloque = next(b for b in r.json()["bloques"] if b["id"] == "peticiones_hoy")
    assert (bloque["valor"], bloque["detalle"]) == ("2", "1 por enviar · 1 enviadas")


def test_notificaciones_del_contratista_sin_datos_personales(con_inicio):
    e = con_inicio
    nueva = crear(e, item="GEL")
    modificada = crear(e, item="YOG")
    cancelada = crear(e, item="CALDO")
    vista = crear(e, item="ARO")
    e.reloj.ahora = bog(9, 10)
    patch(e, "dsuarez", modificada["id"], {"version": 1, "cantidad": 2})
    accion(e, "dsuarez", cancelada["id"], "cancelar")
    accion(e, "jrios.ext", vista["id"], "vista")

    cliente, _ = e.cliente("jrios.ext")
    r = cliente.get("/notificaciones", params={"desde": iso(bog(8))})
    assert r.status_code == 200, r.text
    avisos = {a["id"]: a for a in r.json()["elementos"]}
    # M-3: `modificada` se registró y luego se modificó → DOS avisos (nueva y modificada),
    # no solo el último. `vista` no aparece (la cocina ya la vio) y `cancelada` solo cancela.
    assert set(avisos) == {
        f"peticion_nueva-{nueva['id']}",
        f"peticion_nueva-{modificada['id']}",
        f"peticion_modificada-{modificada['id']}",
        f"peticion_cancelada-{cancelada['id']}",
    }
    assert avisos[f"peticion_nueva-{nueva['id']}"]["texto"] == (
        "Nueva petición extra: Gelatina sin azúcar ×1 · Almuerzo"
    )
    assert (
        avisos[f"peticion_nueva-{nueva['id']}"]["ruta"] == f"/contratista/peticiones/{nueva['id']}"
    )
    textos = " ".join(a["texto"] for a in avisos.values())
    for dato_personal in ("Paciente Sintético", "9000000001", "122701"):
        assert dato_personal not in textos


def test_notificaciones_respetan_desde(con_inicio):
    e = con_inicio
    crear(e)
    cliente, _ = e.cliente("jrios.ext")
    r = cliente.get("/notificaciones", params={"desde": iso(bog(9, 30))})
    assert r.json()["elementos"] == []


def test_fa_notificaciones_ordenan_por_actividad_no_por_id(con_inicio):
    # F-1: la más reciente por ACTIVIDAD va primero, aunque su id sea menor. `a` se registra
    # antes que `b`, pero al modificar `a` después, su actividad pasa a ser la más reciente.
    e = con_inicio
    e.reloj.ahora = bog(8)
    a = crear(e, item="GEL")
    e.reloj.ahora = bog(8, 30)
    crear(e, item="YOG")
    e.reloj.ahora = bog(9)
    patch(e, "dsuarez", a["id"], {"version": 1, "cantidad": 2})
    cliente, _ = e.cliente("jrios.ext")
    elementos = cliente.get("/notificaciones", params={"desde": iso(bog(7))}).json()["elementos"]
    assert elementos[0]["id"] == f"peticion_modificada-{a['id']}"


def test_fa_notificaciones_paginan_con_cursor_sin_perder_avisos(con_inicio):
    # F-1: con más avisos que `limite`, el feed no los pierde: trae los más recientes y
    # `siguiente` permite pedir la página anterior. (Misma lógica que con >200 avisos.)
    e = con_inicio
    e.reloj.ahora = bog(8)
    a = crear(e, item="GEL")
    e.reloj.ahora = bog(8, 30)
    b = crear(e, item="YOG")
    e.reloj.ahora = bog(9)
    c = crear(e, item="CALDO")
    cliente, _ = e.cliente("jrios.ext")
    p1 = cliente.get("/notificaciones", params={"desde": iso(bog(7)), "limite": 2}).json()
    assert [x["id"] for x in p1["elementos"]] == [
        f"peticion_nueva-{c['id']}",
        f"peticion_nueva-{b['id']}",
    ]
    assert p1["siguiente"] is not None
    p2 = cliente.get(
        "/notificaciones", params={"desde": iso(bog(7)), "antes": p1["siguiente"], "limite": 2}
    ).json()
    assert [x["id"] for x in p2["elementos"]] == [f"peticion_nueva-{a['id']}"]
    assert p2["siguiente"] is None


def test_f3_cursor_corta_entre_dos_hitos_de_una_misma_peticion(con_inicio):
    # F-3: una petición con dos hitos (nueva y modificada) a ambos lados del corte de página
    # NO pierde ninguno. `a` se registra a las 8 y se modifica a las 9 (dos avisos: nueva@8 y
    # modificada@9); `b` se registra a las 8:30. Con limite=2, la 1ª página toma modificada@9
    # y nueva-b@8:30, dejando nueva-a@8 para la 2ª. Con el cursor por actividad máxima (bug
    # anterior) `a` quedaba fuera de la 2ª página (actividad=9 ≥ antes) y su «nueva» se perdía.
    e = con_inicio
    e.reloj.ahora = bog(8)
    a = crear(e, item="GEL")
    e.reloj.ahora = bog(8, 30)
    b = crear(e, item="YOG")
    e.reloj.ahora = bog(9)
    patch(e, "dsuarez", a["id"], {"version": 1, "cantidad": 2})
    cliente, _ = e.cliente("jrios.ext")
    p1 = cliente.get("/notificaciones", params={"desde": iso(bog(7)), "limite": 2}).json()
    assert [x["id"] for x in p1["elementos"]] == [
        f"peticion_modificada-{a['id']}",
        f"peticion_nueva-{b['id']}",
    ]
    assert p1["siguiente"] is not None
    p2 = cliente.get(
        "/notificaciones", params={"desde": iso(bog(7)), "antes": p1["siguiente"], "limite": 2}
    ).json()
    assert [x["id"] for x in p2["elementos"]] == [f"peticion_nueva-{a['id']}"]
    assert p2["siguiente"] is None


def test_f5_paginacion_no_pierde_avisos_con_peticion_de_dos_hitos(con_inicio):
    # F-5: el límite del feed corta por AVISO (hito), no por petición. Con más peticiones que
    # `limite` y una de ellas con dos hitos (nueva + modificada) a lados opuestos del corte,
    # recorrer todas las páginas debe recuperar TODOS los avisos, sin pérdida ni duplicados.
    # `a` se registra primero y se modifica al final (dentro de la ventana de edición) → sus
    # dos avisos quedan en extremos opuestos del orden; b/c/d solo aportan «nueva». Son 4
    # peticiones y 5 avisos.
    e = con_inicio
    e.reloj.ahora = bog(8)
    a = crear(e, item="GEL")
    e.reloj.ahora = bog(8, 10)
    b = crear(e, item="YOG")
    e.reloj.ahora = bog(8, 20)
    c = crear(e, item="CALDO")
    e.reloj.ahora = bog(8, 30)
    d = crear(e, item="ARO")
    e.reloj.ahora = bog(8, 40)
    patch(e, "dsuarez", a["id"], {"version": 1, "cantidad": 2})

    esperados = {
        f"peticion_modificada-{a['id']}",
        f"peticion_nueva-{a['id']}",
        f"peticion_nueva-{b['id']}",
        f"peticion_nueva-{c['id']}",
        f"peticion_nueva-{d['id']}",
    }

    cliente, _ = e.cliente("jrios.ext")
    recogidos: list[str] = []
    antes = None
    for _ in range(10):  # tope de seguridad contra bucles
        params = {"desde": iso(bog(7)), "limite": 2}
        if antes is not None:
            params["antes"] = antes
        pagina = cliente.get("/notificaciones", params=params).json()
        recogidos.extend(x["id"] for x in pagina["elementos"])
        antes = pagina["siguiente"]
        if antes is None:
            break

    assert len(recogidos) == len(esperados)  # sin duplicados
    assert set(recogidos) == esperados  # sin pérdidas (ambos hitos de `a` presentes)


def test_m9_novedades_para_cocina_una_sola_consulta(con_inicio):
    # M-9: `novedades_para_cocina` resuelve el feed en UNA consulta sin importar cuántas
    # peticiones coincidan (nada de N+1 por fila). Contamos el SQL de esa única llamada.
    from sqlalchemy import event

    from sgda.modulos.peticiones import repositorio

    e = con_inicio
    crear(e, item="GEL")
    crear(e, item="YOG")
    crear(e, item="CALDO")
    crear(e, item="ARO")
    crear(e, item="GEL", franja="Comida")  # otra franja: no choca con la primera GEL

    conteo = {"n": 0}

    def _contar(_conn, _cursor, _stmt, _params, _ctx, _executemany):
        conteo["n"] += 1

    with e.fabrica() as db:
        motor = db.get_bind()
        event.listen(motor, "before_cursor_execute", _contar)
        try:
            filas = repositorio.novedades_para_cocina(db, bog(7), DIA, limite=200)
        finally:
            event.remove(motor, "before_cursor_execute", _contar)

    assert len(filas) == 5  # todas coincidieron (si no, el conteo=1 sería trampa)
    assert conteo["n"] == 1  # una sola SELECT, independiente del número de filas


# --- Concurrencia (dos peticiones a la vez) ---------------------------------------------------


@pytest.mark.concurrencia
def test_dos_post_identicos_a_la_vez_uno_201_y_otro_ya_existe(entorno):
    a, b = entorno.cliente("dsuarez"), entorno.cliente("npardo")
    r1, r2 = dos_peticiones_a_la_vez(
        lambda: entorno.post(a, cuerpo(entorno)), lambda: entorno.post(b, cuerpo(entorno))
    )
    assert sorted((r1.status_code, r2.status_code)) == [201, 409]
    perdedor = r1 if r1.status_code == 409 else r2
    assert perdedor.json()["error"]["codigo"] == Codigos.YA_EXISTE
    with entorno.fabrica() as db:
        assert db.query(PeticionExtra).count() == 1


@pytest.mark.concurrencia
def test_patch_y_envio_a_la_vez_nunca_queda_modificada_tras_enviarse(entorno):
    p = crear(entorno)
    envio = crear_envio(entorno)
    cliente, csrf = entorno.cliente("dsuarez")  # login ANTES de la barrera (ayudas B1 T22)

    def editar():
        return cliente.patch(
            f"/peticiones-extra/{p['id']}",
            json={"version": 1, "cantidad": 2},
            headers={"X-CSRF-Token": csrf},
        )

    def enviar():
        try:
            en_tx(entorno, peticiones.marcar_enviadas, [p["id"]], envio)
            return "enviada"
        except Conflicto as error:
            return error.codigo

    r_patch, r_envio = dos_peticiones_a_la_vez(editar, enviar)
    fila = leer(entorno, p["id"])
    assert r_envio == "enviada" and fila.estado == "enviada"
    if r_patch.status_code == 200:  # la edición ganó: se envió ya modificada
        assert fila.cantidad == 2
    else:  # el envío ganó: la edición se rechaza y la cantidad no cambia
        assert r_patch.json()["error"]["codigo"] == Codigos.YA_ENVIADO
        assert fila.cantidad == 1

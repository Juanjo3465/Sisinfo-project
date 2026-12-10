"""Casos de uso de peticiones extra [API 8], [LT 14].

Una transacción por caso de uso (`@caso_de_uso`). Las funciones públicas para P5, P8 y
P9 (sección «Servicios para otros módulos») no la llevan: corren en la transacción del
llamador [LT 7.2].

Patrón de bloqueo de modificar/cancelar/vista sin invertir `ORDEN_BLOQUEO` (periodo →
versión → envío → registros): fecha sin bloqueo → periodo(s) `FOR SHARE` en orden de
fecha → fila `FOR UPDATE` → revalidar la fecha [guía P4 T3].
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, timedelta
from types import SimpleNamespace

from sqlalchemy.orm import Session

from sgda.core import eventos
from sgda.core.configuracion import Parametros, valor
from sgda.core.db import caso_de_uso
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado, RangoInvalido
from sgda.core.paginacion import TOPE_DIAS, TOPE_DIAS_AGRUPADO, paginar
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import a_iso_utc, a_local, ahora_utc, fecha_local
from sgda.modulos.auditoria import servicio as auditoria
from sgda.modulos.parametros import servicio as parametros

from . import dominio, puertos, repositorio
from ._comun import (
    TABLA,
    _bloquear_con_periodo,
    _bloquear_fila,
    _campos_auditables,
    _conflicto_duplicada,
    _datos_evento,
    _estado,
    _franjas_del_dia,
    _producto,
    _producto_para_registrar,
    _sin_zona,
)
from ._respuestas import (
    _campos_salida,
    _catalogo_de_ubicaciones,
    _como_consumo,
    _efectos_de_dieta,
    _Nombres,
    _nombres,
    _nombres_para_consumos,
    _salida,
    _seguimiento,
)
from .esquemas import (
    FiltrosPeticiones,
    PeticionDetalle,
    PeticionEditar,
    PeticionNueva,
)
from .modelos import PeticionExtra

# Gancho de P5 (H-b): dice quién confirmó o marcó una petición, para el 409 `ya_enviado`.
# P4 no importa `envios`; P5 lo registra al arrancar. Sin registro, el texto es el genérico.
_descriptor_envio: Callable[..., str | None] | None = None


def registrar_descriptor_envio(funcion: Callable[..., str | None]) -> None:
    """Registra la función de P5 `describir_envio(db, tipo, id)` (idempotente)."""
    global _descriptor_envio
    _descriptor_envio = funcion


def _estado_con_envio(db, peticion):
    """Estado para validar un cambio, con el texto de quién la envió si ya está enviada."""
    base = _estado(peticion)
    if peticion.estado != dominio.ESTADO_ENVIADA or _descriptor_envio is None:
        return base
    return replace(base, mensaje_envio=_descriptor_envio(db, "peticion", peticion.id))


def _ve_datos_de_salud(usuario: UsuarioActual) -> bool:
    """Quién ve identidad del paciente (nombre, historia, cama) en las respuestas: la regla
    única de P3, reutilizada por su puerto para no duplicar permisos [LT 11.5]."""
    return puertos.programacion().ve_datos_de_salud(usuario)


# --- POST /peticiones-extra (T2) -------------------------------------------------------------


@caso_de_uso
def registrar(
    db: Session, usuario: UsuarioActual, datos: PeticionNueva, ahora: datetime | None = None
) -> dict:
    """`POST /peticiones-extra` [API 8]: adicionales y peticiones de dieta (CL-08 a CL-11).

    Orden de bloqueo: periodo (`FOR SHARE`) → versión y dietas (P3) → peticiones de la
    franja → inserción."""
    exigir_permiso(usuario, "peticiones.registrar")
    ahora = ahora or ahora_utc()
    dominio.validar_datos_de_entrega(datos.entrega_tipo, datos.franja_id, datos.hora_entrega)

    # 1. Área que pide: piso, sección y cama actuales del paciente en el censo (404 si no está).
    #    `ubicacion_actual` es una lectura SIN bloqueo (SELECT del último censo, sin FOR
    #    SHARE/UPDATE), por eso puede ir antes de tomar el periodo sin invertir
    #    ORDEN_BLOQUEO (periodo → versión → envío → registros) ni arriesgar deadlock (F2).
    programacion = puertos.programacion()
    ubicacion = programacion.ubicacion_actual(db, datos.paciente_id)

    # 2. Fecha local (CL-01), franjas del día y periodo abierto (FOR SHARE, primero en el orden).
    fecha = dominio.fecha_de_consulta(datos.entrega_tipo, ahora, datos.hora_entrega)
    franjas = _franjas_del_dia(db, fecha)
    parametros.exigir_periodo_abierto(db, fecha)

    # 3. Producto vigente y reglas.
    producto = _producto_para_registrar(db, datos.menu_dieta_id, fecha)
    entrega = dominio.resolver_entrega_y_franja(
        datos.entrega_tipo,
        ahora,
        franjas,
        datos.franja_id,
        datos.hora_entrega,
        es_dieta=producto.categoria == dominio.CATEGORIA_DIETA,
    )
    es_dieta = dominio.validar_producto_y_cantidad(producto, entrega.franja, datos.cantidad)
    dominio.validar_alcance_rol(usuario.rol_base, a_local(ahora), producto)
    if es_dieta:
        dominio.validar_ventana_dieta(ahora, entrega.franja)  # CL-08
    editable_hasta = dominio.calcular_editable_hasta(
        datos.entrega_tipo,
        entrega.hora_entrega,
        valor(db, Parametros.PETICIONES_ANTELACION_MIN),
        ahora,
        es_dieta=es_dieta,
    )
    prioridad = programacion.prioridad_de(db, datos.paciente_id)

    # 4. Dieta: bloquea versión y dietas (P3) y las peticiones de la franja, y recalcula los
    #    efectos en cada intento: con `confirmar` se re-valida todo bajo bloqueo (CL-10).
    efectos = None
    if es_dieta:
        efectos = _efectos_de_dieta(db, programacion, datos.paciente_id, fecha, entrega.franja.id)
        dominio.exigir_confirmacion_dieta(
            efectos,
            confirmar=datos.confirmar,
            justificacion=datos.justificacion,
            nombre_dieta=producto.nombre,
            nombre_franja=entrega.franja.nombre,
        )

    # 5. Insertar (409 `ya_existe` / `cambio_dieta_repetido` con quién la registró).
    peticion = PeticionExtra(
        paciente_id=datos.paciente_id,
        servicio_id=ubicacion.servicio_id,
        seccion_id=ubicacion.seccion_id,
        cama_id=ubicacion.cama_id,
        menu_dieta_id=producto.id,
        es_dieta=es_dieta,
        cantidad=datos.cantidad,
        fecha=fecha,
        entrega_tipo=datos.entrega_tipo,
        hora_entrega=_sin_zona(entrega.hora_entrega),
        franja_id=entrega.franja.id,
        editable_hasta=_sin_zona(editable_hasta),
        justificacion=(datos.justificacion or "").strip() or None,
        estado=dominio.ESTADO_REGISTRADA,
        prioridad_orden=prioridad[0] if prioridad else None,
        criterio_prioridad_id=prioridad[1] if prioridad else None,
        registrada_por=usuario.id,
        registrada_en=_sin_zona(ahora),
    )
    try:
        repositorio.agregar(db, peticion)
    except repositorio.PeticionDuplicada as error:
        raise _conflicto_duplicada(db, error, peticion) from None

    # 6. Dieta confirmada: reemplaza la lista (P3) y cancela las demás peticiones de la
    #    franja, en la misma transacción.
    enviada = bool(efectos and efectos.dieta_ya_enviada)
    if efectos is not None:
        programacion.reemplazar_dieta_por_peticion(
            db, datos.paciente_id, fecha, entrega.franja.id, peticion.id
        )
        for otra in repositorio.bloquear_varias(db, [p.id for p in efectos.peticiones_canceladas]):
            cambios = _cancelar(db, otra, usuario.id, dominio.MOTIVO_CAMBIO_DE_DIETA, ahora)
            auditoria.registrar(
                db, usuario, "cancelar", tabla=TABLA, registro_id=otra.id, despues=cambios
            )

    # 7. Bitácora y evento en la misma transacción, sin datos personales [LT 11.5].
    despues = _campos_auditables(peticion)
    despues.update({"menu_dieta_id": peticion.menu_dieta_id, "es_dieta": es_dieta})
    auditoria.registrar(db, usuario, "crear", tabla=TABLA, registro_id=peticion.id, despues=despues)
    eventos.publicar(
        db,
        eventos.Evento.PETICION_REGISTRADA,
        _datos_evento(peticion, cambio_dieta_enviada=enviada),
        ahora=ahora,
    )

    # 8. S-14: avisa en la respuesta al llegar al umbral; la novedad la crea `cierre`.
    distintos = repositorio.productos_distintos(db, peticion.paciente_id, fecha, peticion.franja_id)
    novedad = dominio.novedad_muchas_peticiones(
        es_dieta, distintos, valor(db, Parametros.MUCHAS_PETICIONES_UMBRAL)
    )
    nombres = _Nombres(
        productos={producto.id: producto},
        franjas={entrega.franja.id: (entrega.franja.nombre, entrega.franja.tipo)},
        usuarios={usuario.id: usuario.nombre},
        # Quien registra siempre tiene permiso de datos de salud: identidad en la respuesta
        # (M-b), igual que en lista y detalle. La cama sale de `ubicacion` (ya consultada).
        pacientes=programacion.resumen_pacientes(db, {peticion.paciente_id}),
    )
    _catalogo_de_ubicaciones(db, nombres)
    return _salida(peticion, nombres, ubicacion=ubicacion, novedad_creada=novedad)


# --- PATCH /peticiones-extra/{id} y cancelar (T3) --------------------------------------------


@caso_de_uso
def modificar(
    db: Session,
    usuario: UsuarioActual,
    peticion_id: int,
    datos: PeticionEditar,
    ahora: datetime | None = None,
) -> dict:
    """Cambia la cantidad y/o la entrega hasta `editable_hasta` (CL-13 a CL-15) [API 8]."""
    exigir_permiso(usuario, "peticiones.registrar")
    ahora = ahora or ahora_utc()
    cambia_entrega = any(
        v is not None for v in (datos.entrega_tipo, datos.franja_id, datos.hora_entrega)
    )
    if cambia_entrega:
        if datos.entrega_tipo is None:
            raise DatosInvalidos({"entrega_tipo": "Indica el tipo de entrega."})
        dominio.validar_datos_de_entrega(datos.entrega_tipo, datos.franja_id, datos.hora_entrega)
    elif datos.cantidad is None:
        raise DatosInvalidos({"cantidad": "Indica la cantidad o la nueva entrega."})

    fecha_nueva = (
        dominio.fecha_de_consulta(datos.entrega_tipo, ahora, datos.hora_entrega)
        if cambia_entrega
        else None
    )
    peticion = _bloquear_con_periodo(db, peticion_id, [fecha_nueva] if fecha_nueva else [])
    # Primero el estado (enviada/cancelada/vencida dice más que «cambió»), luego la versión.
    dominio.validar_puede_modificar(_estado_con_envio(db, peticion), ahora)
    if datos.version != peticion.version:
        raise Conflicto(
            "La petición cambió mientras la editabas; vuelve a cargarla.",
            codigo=Codigos.CAMBIO_CONCURRENTE,
        )

    antes = _campos_auditables(peticion)
    franja_anterior = peticion.franja_id
    cantidad = datos.cantidad if datos.cantidad is not None else peticion.cantidad

    if cambia_entrega:
        entrega = dominio.resolver_entrega_y_franja(
            datos.entrega_tipo,
            ahora,
            _franjas_del_dia(db, fecha_nueva),
            datos.franja_id,
            datos.hora_entrega,
            es_dieta=peticion.es_dieta,
        )
        if peticion.es_dieta and (
            entrega.franja.id != peticion.franja_id or fecha_nueva != peticion.fecha
        ):
            campo = "franja_id" if datos.entrega_tipo == dominio.ENTREGA_FRANJA else "hora_entrega"
            raise DatosInvalidos(
                {campo: "Una petición de dieta no cambia de franja: cancélala y pide otra."}
            )
        franja, hora, tipo, fecha = (
            entrega.franja,
            entrega.hora_entrega,
            datos.entrega_tipo,
            fecha_nueva,
        )
    else:
        franja = next(
            (f for f in _franjas_del_dia(db, peticion.fecha) if f.id == peticion.franja_id), None
        )
        hora, tipo, fecha = peticion.hora_entrega, peticion.entrega_tipo, peticion.fecha

    producto = _producto(parametros.obtener_item(db, peticion.menu_dieta_id, vigente_en=fecha))
    if peticion.es_dieta:
        if cantidad != 1:
            raise DatosInvalidos({"cantidad": "Una dieta se pide de a una."})
        if cambia_entrega and franja is not None:
            # H-d: al mover la entrega de una dieta hay que revalidar su ventana
            # (corte / fin + ventana_dietas), igual que en el registro (CL-08).
            dominio.validar_ventana_dieta(ahora, franja)
    elif franja is not None:
        dominio.validar_producto_y_cantidad(producto, franja, cantidad)

    nuevos = {
        "cantidad": cantidad,
        "entrega_tipo": tipo,
        "fecha": fecha,
        "franja_id": franja.id if franja is not None else peticion.franja_id,
        "hora_entrega": _sin_zona(hora),
        "editable_hasta": _sin_zona(
            dominio.calcular_editable_hasta(
                tipo,
                hora,
                valor(db, Parametros.PETICIONES_ANTELACION_MIN),
                ahora,
                es_dieta=peticion.es_dieta,
            )
        ),
    }
    antes_cambio, despues_cambio = auditoria.diferencias(antes, {**antes, **nuevos})
    if not despues_cambio:  # nada que cambiar: no se escribe ni se avisa
        return _salida(peticion, _nombres(db, [peticion], _ve_datos_de_salud(usuario)))

    claves = SimpleNamespace(
        id=peticion.id,
        paciente_id=peticion.paciente_id,
        menu_dieta_id=peticion.menu_dieta_id,
        fecha=nuevos["fecha"],
        franja_id=nuevos["franja_id"],
    )
    try:  # cambios dentro del punto de guardado: 409 ya_existe si choca (CL-13)
        repositorio.guardar(
            db,
            peticion,
            {**nuevos, "modificada_en": _sin_zona(ahora), "modificada_por": usuario.id},
        )
    except repositorio.PeticionDuplicada as error:
        raise _conflicto_duplicada(db, error, claves) from None

    auditoria.registrar(
        db,
        usuario,
        "modificar",
        tabla=TABLA,
        registro_id=peticion.id,
        antes=antes_cambio,
        despues=despues_cambio,
    )
    eventos.publicar(
        db,
        eventos.Evento.PETICION_MODIFICADA,
        # Core solo admite *_id, fecha/desde/hasta o banderas: la fecha anterior no viaja.
        _datos_evento(peticion, franja_anterior_id=franja_anterior),
        ahora=ahora,
    )
    return _salida(peticion, _nombres(db, [peticion], _ve_datos_de_salud(usuario)))


def _cancelar(
    db: Session, peticion: PeticionExtra, usuario_id: int, motivo: str, ahora: datetime
) -> dict:
    antes = _campos_auditables(peticion)
    peticion.estado = dominio.ESTADO_CANCELADA
    peticion.motivo_cancelacion = motivo
    peticion.cancelada_por = usuario_id
    peticion.cancelada_en = _sin_zona(ahora)
    db.flush()
    eventos.publicar(db, eventos.Evento.PETICION_CANCELADA, _datos_evento(peticion), ahora=ahora)
    return auditoria.diferencias(antes, _campos_auditables(peticion))[1]


@caso_de_uso
def cancelar(
    db: Session, usuario: UsuarioActual, peticion_id: int, ahora: datetime | None = None
) -> dict:
    """`POST /peticiones-extra/{id}/cancelar`: hasta `editable_hasta`; una «Ahora» mientras
    siga registrada (D1, S-42). No toca la dieta ni las demás peticiones (S-13)."""
    exigir_permiso(usuario, "peticiones.cancelar")
    ahora = ahora or ahora_utc()
    peticion = _bloquear_con_periodo(db, peticion_id)
    dominio.validar_puede_cancelar(_estado_con_envio(db, peticion), ahora)
    despues = _cancelar(db, peticion, usuario.id, dominio.MOTIVO_USUARIO, ahora)
    auditoria.registrar(
        db,
        usuario,
        "cancelar",
        tabla=TABLA,
        registro_id=peticion.id,
        antes={"estado": dominio.ESTADO_REGISTRADA},
        despues={**despues, "motivo_cancelacion": "usuario"},
    )
    return _salida(peticion, _nombres(db, [peticion], _ve_datos_de_salud(usuario)))


# --- Consultas y vista (T4) ------------------------------------------------------------------


@caso_de_uso
def listar(db: Session, usuario: UsuarioActual, filtros: FiltrosPeticiones) -> dict:
    """`GET /peticiones-extra` con lista blanca de filtros [API 8]. `q` busca pacientes
    (cama, nombre o historia) con P3 **y** nombre o código de producto con P2; la petición
    entra si coincide por paciente o por producto."""
    exigir_permiso(usuario, "peticiones.consultar")
    pacientes = menus = None
    if filtros.q:
        pacientes = puertos.programacion().pacientes_que_coinciden(
            db, filtros.q, servicio_id=filtros.servicio_id, seccion_id=filtros.seccion_id
        )
        menus = parametros.buscar_items_por_nombre(db, filtros.q)
    pagina = paginar(db, repositorio.consulta_lista(filtros, pacientes, menus), filtros)
    nombres = _nombres(db, pagina.elementos, _ve_datos_de_salud(usuario))
    return {
        "elementos": [_salida(p, nombres) for p in pagina.elementos],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


@caso_de_uso
def detalle(
    db: Session, usuario: UsuarioActual, peticion_id: int, ahora: datetime | None = None
) -> dict:
    """`GET /peticiones-extra/{id}` con su seguimiento (D7: hito «modificada») y las banderas
    `puede_editar` / `puede_cancelar` que el servidor calcula (M-4/F-4): la UI se guía por
    ellas y no por el reloj del navegador; el `PATCH`/`cancelar` igual revalida."""
    exigir_permiso(usuario, "peticiones.consultar")
    ahora = ahora or ahora_utc()
    peticion = repositorio.obtener(db, peticion_id)
    if peticion is None:
        raise NoEncontrado("La petición no existe.")
    nombres = _nombres(db, [peticion], _ve_datos_de_salud(usuario))
    estado = _estado(peticion)
    datos = {
        **_campos_salida(peticion, nombres),
        "motivo_cancelacion": peticion.motivo_cancelacion,
        "justificacion_marca": peticion.justificacion_marca,
        "seguimiento": _seguimiento(peticion, nombres),
        "puede_editar": dominio.puede_modificar(estado, ahora),
        "puede_cancelar": dominio.puede_cancelar(estado, ahora),
        "ahora_servidor": a_iso_utc(ahora),  # M-8: reloj del servidor para el formulario
    }
    return PeticionDetalle(**datos).model_dump(mode="json")


@caso_de_uso
def marcar_vista(
    db: Session, usuario: UsuarioActual, peticion_id: int, ahora: datetime | None = None
) -> dict:
    """`POST /peticiones-extra/{id}/vista` (D3: `envios.confirmar`). Idempotente aun con
    otra clave: si ya estaba vista, conserva el instante original (CL-18).

    No exige periodo abierto (F-b/G-b): marcar que la cocina vio la petición es un acuse
    operativo que no edita su contenido y debe poder hacerse aunque el periodo esté
    `en_revision` o `aprobado` (CL-17 solo cubre `POST`, `PATCH` y cancelar). Solo bloquea
    la fila (nivel `registros` de ORDEN_BLOQUEO)."""
    exigir_permiso(usuario, "envios.confirmar")
    ahora = ahora or ahora_utc()
    peticion = _bloquear_fila(db, peticion_id)
    if peticion.vista_por_cocina_en is None:
        peticion.vista_por_cocina_en = _sin_zona(ahora)
        db.flush()
        auditoria.registrar(
            db,
            usuario,
            "marcar_vista",
            tabla=TABLA,
            registro_id=peticion.id,
            despues={"vista_por_cocina_en": peticion.vista_por_cocina_en},
        )
    return {"id": peticion.id, "vista_por_cocina_en": a_iso_utc(peticion.vista_por_cocina_en)}


# --- Servicios para otros módulos (T5; sin @caso_de_uso) -------------------------------------


def marcar_enviadas(db: Session, peticion_ids: list[int], envio_id: int) -> None:
    """P5 (`envios`): marca enviadas en su transacción. Todas deben existir y estar
    `registrada`; si no, 404/409 y P5 revierte su envío completo. **No** escribe bitácora
    aquí a propósito (F-2): el envío es un solo evento que P5 ya registra con su actor;
    auditar cada petición duplicaría la bitácora del mismo hecho."""
    peticiones = repositorio.bloquear_varias(db, peticion_ids)
    if len(peticiones) != len(set(peticion_ids)):
        raise NoEncontrado("Alguna petición del envío no existe.")
    for peticion in peticiones:
        dominio.validar_puede_enviarse(_estado(peticion))
        peticion.estado = dominio.ESTADO_ENVIADA
        peticion.envio_id = envio_id
    db.flush()


def marcar_entrega(
    db: Session,
    peticion_id: int,
    estado: str,
    usuario: UsuarioActual,
    justificacion: str,
    ahora: datetime | None = None,
) -> None:
    """P5: `no_elaborada` (desde registrada) o `no_entregada` (desde enviada), con
    justificación [API 9]. El quién/cuándo queda en la fila (`marcada_por`/`marcada_en`) y
    en el `seguimiento` del detalle. **No audita en P4 (H-5):** marcar entregas es parte del
    flujo de envío de P5, que registra la bitácora con su actor; auditar también aquí
    duplicaría el mismo rastro (igual criterio que `marcar_enviadas`)."""
    ahora = ahora or ahora_utc()
    peticion = _bloquear_fila(db, peticion_id)
    dominio.validar_marca_entrega(peticion.estado, estado, justificacion)
    peticion.estado = estado
    peticion.marcada_por = usuario.id
    peticion.marcada_en = _sin_zona(ahora)
    peticion.justificacion_marca = justificacion.strip()
    db.flush()


def cancelar_por_novedad(
    db: Session, peticion_id: int, usuario: UsuarioActual, ahora: datetime | None = None
) -> None:
    """P9 (`cierre`): cancela al resolver una novedad (`motivo_cancelacion = 'novedad'`).
    Deja la fila `cancelar` en la bitácora con quién la resolvió (F-2)."""
    ahora = ahora or ahora_utc()
    peticion = _bloquear_fila(db, peticion_id)
    dominio.validar_cancelacion_por_novedad(_estado_con_envio(db, peticion))
    despues = _cancelar(db, peticion, usuario.id, dominio.MOTIVO_NOVEDAD, ahora)
    auditoria.registrar(
        db,
        usuario,
        "cancelar",
        tabla=TABLA,
        registro_id=peticion.id,
        antes={"estado": dominio.ESTADO_REGISTRADA},
        despues={**despues, "motivo_cancelacion": "novedad"},
    )


def peticiones_pendientes_de_envio(
    db: Session, fecha: date, franja_id: int, seccion_id: int | None = None
) -> list[dict]:
    """P5 «Por despachar»: registradas de la franja (por `franja_id`, D2), en orden de
    prioridad y hora de entrega. Solo identificadores y datos operativos."""
    return [
        {
            "id": p.id,
            "paciente_id": p.paciente_id,
            "servicio_id": p.servicio_id,
            "seccion_id": p.seccion_id,
            "cama_id": p.cama_id,
            "menu_dieta_id": p.menu_dieta_id,
            "es_dieta": p.es_dieta,
            "cantidad": p.cantidad,
            "hora_entrega": a_iso_utc(p.hora_entrega),
            "prioridad_orden": p.prioridad_orden,
            "vista_por_cocina_en": a_iso_utc(p.vista_por_cocina_en),
            "version": p.version,
        }
        for p in repositorio.pendientes_de_envio(db, fecha, franja_id, seccion_id)
    ]


# --- Lectura para P3 (ganchos) y contingencia para P8 ----------------------------------------


def consumos_de_paciente(
    db: Session, paciente_id: int, desde: date | None, hasta: date | None, franja_id: int | None
) -> list[dict]:
    """Proveedor de `GET /pacientes/{id}/consumos` (gancho `proveedor_consumos_peticiones`
    de P3). Sin rango, los últimos `TOPE_DIAS` días."""
    hasta = hasta or fecha_local(ahora_utc())
    desde = desde or hasta - timedelta(days=TOPE_DIAS - 1)
    peticiones = repositorio.del_paciente(db, paciente_id, desde, hasta, franja_id)
    productos, franjas = _nombres_para_consumos(db, peticiones)
    return [_como_consumo(p, productos, franjas) for p in peticiones]


def peticiones_del_periodo(
    db: Session, desde: date, hasta: date, *, estados: set[str] | None = None
) -> list[dict]:
    """Lectura **por periodo** (rango de fechas) de todas las peticiones, sin paciente ni
    usuario de sesión (H-8): P8/P9/P10 leen un periodo completo dentro de su propia
    transacción/caso de uso. `estados` acota (p. ej. `{'enviada'}` para liquidación). Devuelve
    la forma de consumo sin datos personales. El rango va acotado por tope (LT 9.4), como las
    listas: `desde` no puede ser posterior a `hasta` ni el rango superar `TOPE_DIAS_AGRUPADO`
    días (366, el mismo techo que la liquidación por rango de P10). El índice `fecha_franja_estado`
    (líder `fecha`) respalda el filtro por rango de fechas (revisado con EXPLAIN)."""
    if desde > hasta:
        raise RangoInvalido(campos={"rango": "`desde` no puede ser posterior a `hasta`."})
    if (hasta - desde).days + 1 > TOPE_DIAS_AGRUPADO:
        raise RangoInvalido(
            f"El rango no puede superar {TOPE_DIAS_AGRUPADO} días.",
            {"hasta": f"Máximo {TOPE_DIAS_AGRUPADO} días desde 'desde'."},
        )
    peticiones = repositorio.del_rango(db, desde, hasta, estados=estados)
    productos, franjas = _nombres_para_consumos(db, peticiones)
    return [_como_consumo(p, productos, franjas) for p in peticiones]


def peticiones_por_dieta(
    db: Session, claves: dict[int, tuple[int, date, int]]
) -> dict[int, list[dict]]:
    """Enriquecedor de las dietas de P3: `{dieta_id: (paciente_id, fecha, franja_id)}` →
    `{dieta_id: [peticiones de esa franja]}` (por `franja_id`, D2). No se registra aún:
    el gancho de P3 entrega solo `dieta_ids` y P4 no puede leer `dieta_programada`."""
    peticiones = repositorio.de_las_franjas(db, set(claves.values()))
    productos, franjas = _nombres_para_consumos(db, peticiones)
    por_clave: dict[tuple[int, date, int], list[dict]] = {}
    for p in peticiones:
        por_clave.setdefault((p.paciente_id, p.fecha, p.franja_id), []).append(
            _como_consumo(p, productos, franjas)
        )
    return {dieta_id: por_clave.get(clave, []) for dieta_id, clave in claves.items()}


def crear_peticion_contingencia(
    db: Session,
    *,
    fecha: date,
    franja_id: int,
    paciente_id: int,
    menu_dieta_id: int,
    cantidad: int,
    usuario: UsuarioActual,
    fila_carga_id: int | None = None,
    ahora: datetime | None = None,
) -> int:
    """P8 (PC-01, S-17): una petición adicional anotada en papel durante la contingencia,
    en la transacción del llamador. Admite periodo abierto o en revisión (carga tardía);
    no admite periodo aprobado ni que se está cerrando. Sin ventanas de registro ni
    `editable_hasta`: es lo que ya pasó. Las dietas de PC-01 las crea P3
    (`crear_dieta_contingencia`), no aquí. `usuario` (quien sube la carga) es obligatorio:
    siempre deja la fila `crear` en la bitácora (F-2/M-2)."""
    ahora = ahora or ahora_utc()
    parametros.validar_fecha_no_en_periodo_aprobado(db, fecha)
    if parametros.estado_periodo_de_fecha(db, fecha) == dominio.PERIODO_CERRANDO:
        raise Conflicto("El periodo de esa fecha se está cerrando.", codigo=Codigos.TAREA_EN_CURSO)
    franja = next((f for f in _franjas_del_dia(db, fecha) if f.id == franja_id), None)
    if franja is None:
        raise DatosInvalidos({"franja_id": "La franja no existe ese día."})
    producto = _producto(parametros.obtener_item(db, menu_dieta_id, vigente_en=fecha))
    if producto.categoria == dominio.CATEGORIA_DIETA:
        raise DatosInvalidos(
            {"menu_dieta_id": "Las dietas de contingencia se cargan en la programación."}
        )
    dominio.validar_producto_y_cantidad(producto, franja, cantidad)
    programacion = puertos.programacion()
    ubicacion = programacion.ubicacion_actual(db, paciente_id)
    prioridad = programacion.prioridad_de(db, paciente_id)
    peticion = PeticionExtra(
        paciente_id=paciente_id,
        servicio_id=ubicacion.servicio_id,
        seccion_id=ubicacion.seccion_id,
        cama_id=ubicacion.cama_id,
        menu_dieta_id=producto.id,
        es_dieta=False,
        cantidad=cantidad,
        fecha=fecha,
        entrega_tipo=dominio.ENTREGA_FRANJA,
        hora_entrega=_sin_zona(franja.inicio),
        franja_id=franja.id,
        editable_hasta=None,
        estado=dominio.ESTADO_REGISTRADA,
        prioridad_orden=prioridad[0] if prioridad else None,
        criterio_prioridad_id=prioridad[1] if prioridad else None,
        registrada_por=usuario.id,
        registrada_en=_sin_zona(ahora),
        fila_carga_id=fila_carga_id,
    )
    try:
        repositorio.agregar(db, peticion)
    except repositorio.PeticionDuplicada as error:
        raise _conflicto_duplicada(db, error, peticion) from None
    despues = _campos_auditables(peticion)
    despues.update(
        {"menu_dieta_id": peticion.menu_dieta_id, "es_dieta": False, "fila_carga_id": fila_carga_id}
    )
    auditoria.registrar(db, usuario, "crear", tabla=TABLA, registro_id=peticion.id, despues=despues)
    eventos.publicar(db, eventos.Evento.PETICION_REGISTRADA, _datos_evento(peticion), ahora=ahora)
    return peticion.id


def estado_para_envio(db: Session, peticion_ids: list[int]) -> dict[int, dict]:
    """Lectura para P5 (envíos, T2a): estado, envío y marca de cada petición, sin bloquear.

    P5 la usa para decidir qué se puede enviar y para armar el 409 `ya_enviado` con quién
    y cuándo, sin importar el modelo de `peticion_extra`."""
    return {
        p.id: {
            "fecha": p.fecha,
            "franja_id": p.franja_id,
            "servicio_id": p.servicio_id,
            "seccion_id": p.seccion_id,
            "estado": p.estado,
            "envio_id": p.envio_id,
            "marcada_por": p.marcada_por,
            "marcada_en": p.marcada_en,
        }
        for p in repositorio.por_ids_para_envio(db, peticion_ids)
    }


def peticiones_de_envio(db: Session, envio_id: int) -> list[int]:
    """Ids de las peticiones que trae un envío (detalle de P5, T3a)."""
    return [p.id for p in repositorio.de_envio(db, envio_id)]


def hay_peticion_enviada(db: Session, fecha: date, franja_id: int, paciente_id: int) -> bool:
    """Contrato con P5 (contingencia PC-02): ¿hay una petición del paciente ya enviada?"""
    return repositorio.hay_peticion_enviada(db, fecha, franja_id, paciente_id)


def trazabilidad_peticion(db: Session, peticion_id: int) -> dict | None:
    """Contrato con P8 (Trazabilidad del registro, [API 12]): fila de carga y envío de origen.

    Solo lectura y sin datos del paciente; el detalle (`detalle`) no los expone porque no son
    parte del contrato de `GET /peticiones-extra/{id}`."""
    peticion = repositorio.obtener(db, peticion_id)
    if peticion is None:
        return None
    return {"fila_carga_id": peticion.fila_carga_id, "envio_id": peticion.envio_id}


def obtener_peticiones_para_liquidacion(
    db: Session,
    *,
    envio_id: int | None = None,
    ids: list[int] | tuple[int, ...] = (),
) -> list[dict]:
    """Estado actual de peticiones, para P10 (`liquidacion`). Solo lectura y sin datos del
    paciente: solo lo necesario para valorar y ubicar el consumo."""
    return [
        {
            "id": p.id,
            "estado": p.estado,
            "es_dieta": p.es_dieta,
            "cantidad": p.cantidad,
            "fecha": p.fecha.isoformat(),
            "franja_id": p.franja_id,
            "servicio_id": p.servicio_id,
            "seccion_id": p.seccion_id,
            "menu_dieta_id": p.menu_dieta_id,
            "prioridad_orden": p.prioridad_orden,
            "registrada_por": p.registrada_por,
            "envio_id": p.envio_id,
        }
        for p in repositorio.para_liquidacion(db, envio_id, sorted({int(i) for i in ids}))
    ]


def supera_umbral_muchas_peticiones(
    db: Session, paciente_id: int, fecha: date, franja_id: int
) -> bool:
    """Contrato con P9 (S-14): ¿el paciente tiene en esa franja tantos productos distintos
    de adicionales activos como el umbral `MUCHAS_PETICIONES_UMBRAL`? `cierre` crea la
    novedad `muchas_peticiones` cuando se llega al umbral y la cierra sola si baja de él."""
    distintos = repositorio.productos_distintos(db, paciente_id, fecha, franja_id)
    return dominio.novedad_muchas_peticiones(
        False, distintos, valor(db, Parametros.MUCHAS_PETICIONES_UMBRAL)
    )


def datos_para_novedad(db: Session, peticion_ids: list[int]) -> dict[int, dict]:
    """Contrato con P9 (novedades y ajustes): ubicación, producto y cantidad de cada
    petición, sin datos de salud. Solo lectura."""
    return {
        p.id: {
            "paciente_id": p.paciente_id,
            "fecha": p.fecha,
            "franja_id": p.franja_id,
            "servicio_id": p.servicio_id,
            "seccion_id": p.seccion_id,
            "menu_dieta_id": p.menu_dieta_id,
            "cantidad": p.cantidad,
            "es_dieta": p.es_dieta,
            "estado": p.estado,
        }
        for p in repositorio.por_ids_para_envio(db, peticion_ids)
    }


# --- Ajustes de P9 (cierre) sobre peticiones [API 12], [MD 12] ----------------------------


def _cobro_peticion(p: PeticionExtra) -> dict | None:
    if p.estado == dominio.ESTADO_CANCELADA:
        return None
    # Una petición de dieta se cobra como la dieta de su franja; un adicional, sin franja.
    return {
        "menu_dieta_id": p.menu_dieta_id,
        "franja_id": p.franja_id if p.es_dieta else None,
        "fecha": p.fecha,
        "cantidad": p.cantidad,
    }


def aplicar_ajuste_peticion(
    db: Session,
    *,
    accion: str,
    usuario: UsuarioActual,
    peticion_id: int | None = None,
    datos: dict | None = None,
    ahora: datetime | None = None,
) -> dict:
    """Contrato con P9 (`POST /ajustes`): aplica un ajuste del líder de hotelería sobre una
    petición en la transacción del llamador. «Añadir» registra la petición que faltó (las
    de Enfermería que no se digitaron se corrigen así [API 12.1]); «anular» la cancela
    con motivo `novedad` (sale de la liquidación); «modificar» cambia la cantidad."""
    from sgda.core.concurrencia import bloquear

    ahora = ahora or ahora_utc()
    if accion == "anadir":
        d = datos or {}
        faltan = [
            c for c in ("fecha", "franja_id", "paciente_id", "menu_dieta_id") if d.get(c) is None
        ]
        if faltan:
            raise DatosInvalidos(
                {"registros": f"Faltan datos de la petición: {', '.join(faltan)}."}
            )
        nuevo_id = crear_peticion_contingencia(
            db,
            fecha=date.fromisoformat(str(d["fecha"])),
            franja_id=int(d["franja_id"]),
            paciente_id=int(d["paciente_id"]),
            menu_dieta_id=int(d["menu_dieta_id"]),
            cantidad=int(d.get("cantidad") or 1),
            usuario=usuario,
            ahora=ahora,
        )
        peticion = repositorio.obtener(db, nuevo_id)
        return {
            "tabla": TABLA,
            "registro_id": nuevo_id,
            "antes": None,
            "despues": {"cantidad": peticion.cantidad, "estado": peticion.estado},
            "cobro_antes": None,
            "cobro_despues": _cobro_peticion(peticion),
        }
    if peticion_id is None:
        raise DatosInvalidos({"registros": "Indica el id de la petición."})
    if accion not in ("anular", "modificar"):
        raise DatosInvalidos({"accion": "La acción debe ser anadir, anular o modificar."})
    peticion = bloquear(db, PeticionExtra, peticion_id)
    parametros.validar_fecha_no_en_periodo_aprobado(db, peticion.fecha)
    antes = {"cantidad": peticion.cantidad, "estado": peticion.estado}
    cobro_antes = _cobro_peticion(peticion)
    if accion == "anular":
        if peticion.estado == dominio.ESTADO_CANCELADA:
            raise Conflicto("La petición ya está cancelada.", Codigos.YA_EXISTE)
        peticion.estado = dominio.ESTADO_CANCELADA
        peticion.motivo_cancelacion = dominio.MOTIVO_NOVEDAD
        peticion.cancelada_por = usuario.id
        peticion.cancelada_en = ahora.replace(tzinfo=None)
    else:
        cantidad = (datos or {}).get("cantidad")
        if cantidad is None or int(cantidad) < 1:
            raise DatosInvalidos({"registros": "Indica la cantidad nueva (1 o más)."})
        peticion.cantidad = int(cantidad)
    peticion.version += 1
    despues = {"cantidad": peticion.cantidad, "estado": peticion.estado}
    db.flush()
    auditoria.registrar(
        db, usuario, "ajustar", tabla=TABLA, registro_id=peticion.id, antes=antes, despues=despues
    )
    return {
        "tabla": TABLA,
        "registro_id": peticion.id,
        "antes": antes,
        "despues": despues,
        "cobro_antes": cobro_antes,
        "cobro_despues": _cobro_peticion(peticion),
    }


def cobro_de_peticion(db: Session, peticion_id: int) -> dict | None:
    """Lo que se cobra hoy de una petición (previsualizar un ajuste, P9)."""
    peticion = repositorio.obtener(db, peticion_id)
    if peticion is None:
        raise NoEncontrado("La petición no existe.")
    return _cobro_peticion(peticion)


def liberar_envio(db: Session, envio_id: int) -> list[int]:
    """P5 anula un envío por ajuste (P9): sus peticiones enviadas vuelven a `registrada`."""
    liberadas = []
    for peticion in repositorio.de_envio(db, envio_id):
        if peticion.estado == dominio.ESTADO_ENVIADA:
            peticion.estado = dominio.ESTADO_REGISTRADA
        peticion.envio_id = None
        liberadas.append(peticion.id)
    db.flush()
    return liberadas


def peticiones_para_reporte(db: Session, desde: date, hasta: date) -> list[dict]:
    """Todas las peticiones de `[desde, hasta]` (incl. canceladas) sin datos del paciente,
    enriquecidas con nombres de servicio y producto (solo lectura, P11)."""
    from sqlalchemy import select

    from sgda.modulos.peticiones.modelos import PeticionExtra
    from sgda.modulos.programacion import servicio as programacion

    filas = list(
        db.scalars(
            select(PeticionExtra)
            .where(PeticionExtra.fecha.between(desde, hasta))
            .order_by(PeticionExtra.fecha.asc(), PeticionExtra.id.asc())
        )
    )
    if not filas:
        return []
    servicios = {
        s.id: s.nombre for area in programacion.listar_servicios(db).areas for s in area.servicios
    }
    items = parametros.obtener_items_por_ids(db, {p.menu_dieta_id for p in filas})
    return [
        {
            "id": p.id,
            "fecha": p.fecha,
            "franja_id": p.franja_id,
            "servicio_id": p.servicio_id,
            "menu_dieta_id": p.menu_dieta_id,
            "cantidad": int(p.cantidad),
            "entrega_tipo": p.entrega_tipo,
            "registrada_en": p.registrada_en,
            "hora_entrega": p.hora_entrega,
            "estado": p.estado,
            "envio_id": p.envio_id,
            "servicio_nombre": servicios.get(p.servicio_id),
            "producto_nombre": (items.get(p.menu_dieta_id) or {}).get("nombre"),
        }
        for p in filas
    ]

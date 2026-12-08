"""Casos de uso de peticiones extra [API 8], [LT 14].

Una transacción por caso de uso (`@caso_de_uso`). Las funciones públicas para P5, P8 y
P9 (sección «Servicios para otros módulos») no la llevan: corren en la transacción del
llamador [LT 7.2].

Patrón de bloqueo de modificar/cancelar/vista sin invertir `ORDEN_BLOQUEO` (periodo →
versión → envío → registros): fecha sin bloqueo → periodo(s) `FOR SHARE` en orden de
fecha → fila `FOR UPDATE` → revalidar la fecha [guía P4 T3].
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

from sqlalchemy.exc import NoResultFound
from sqlalchemy.orm import Session

from sgda.core import eventos
from sgda.core.concurrencia import bloquear, mensaje_conflicto
from sgda.core.configuracion import Parametros, valor
from sgda.core.db import caso_de_uso
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado
from sgda.core.paginacion import TOPE_DIAS, paginar
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import a_iso_utc, a_local, ahora_utc, fecha_local
from sgda.modulos.acceso import servicio as acceso
from sgda.modulos.auditoria import servicio as auditoria
from sgda.modulos.parametros import servicio as parametros

from . import dominio, puertos, repositorio
from .esquemas import (
    FiltrosPeticiones,
    PeticionDetalle,
    PeticionEditar,
    PeticionNueva,
    PeticionSalida,
)
from .modelos import PeticionExtra

TABLA = "peticion_extra"


def _sin_zona(instante: datetime | None) -> datetime | None:
    """Los instantes se guardan en UTC sin zona [MD 1]."""
    if instante is None:
        return None
    return instante.astimezone(UTC).replace(tzinfo=None) if instante.tzinfo else instante


def _producto(item, franjas_normales: Iterable[int] = ()) -> dominio.ProductoCatalogo:
    return dominio.ProductoCatalogo(
        id=item.id,
        nombre=item.nombre,
        categoria=item.categoria,
        cantidad_maxima=item.cantidad_maxima,
        sin_servicio=bool(item.sin_servicio),
        franjas_normales=frozenset(franjas_normales),
    )


def _producto_para_registrar(
    db: Session, usuario: UsuarioActual, menu_dieta_id: int, fecha: date
) -> dominio.ProductoCatalogo:
    """Ítem vigente con sus franjas si es dieta. Los adicionales no llevan franjas (S-43).
    Las franjas salen del detalle público del catálogo (P2) mientras se fusiona
    `parametros.franjas_de_item` (PR pequeño a P2)."""
    item = parametros.obtener_item(db, menu_dieta_id, vigente_en=fecha)
    if item.categoria != dominio.CATEGORIA_DIETA:
        return _producto(item)
    franjas = parametros.obtener_menu_dieta(db, usuario, item.id)["franjas"]
    return _producto(item, franjas)


def _franjas_del_dia(db: Session, fecha: date) -> list[dominio.FranjaDelDia]:
    return dominio.franjas_desde_parametros(parametros.obtener_franjas_del_dia(db, fecha), fecha)


def _estado(peticion: PeticionExtra) -> dominio.EstadoPeticion:
    # Quién y cuándo se envió vive en `envio` (P5, nivel superior): el 409 `ya_enviado`
    # lleva el texto genérico hasta que P5 lo exponga.
    return dominio.EstadoPeticion(
        estado=peticion.estado,
        entrega_tipo=peticion.entrega_tipo,
        editable_hasta=peticion.editable_hasta,
    )


def _bloquear_fila(db: Session, peticion_id: int) -> PeticionExtra:
    try:
        return bloquear(db, PeticionExtra, peticion_id)
    except NoResultFound:
        raise NoEncontrado("La petición no existe.") from None


def _fecha_o_404(db: Session, peticion_id: int) -> date:
    fecha = repositorio.fecha_de(db, peticion_id)
    if fecha is None:
        raise NoEncontrado("La petición no existe.")
    return fecha


def _bloquear_con_periodo(
    db: Session, peticion_id: int, fechas_extra: Iterable[date] = ()
) -> PeticionExtra:
    """fecha sin lock → periodo(s) en orden de fecha → fila FOR UPDATE → revalidar fecha."""
    fecha_inicial = _fecha_o_404(db, peticion_id)
    for fecha in sorted({fecha_inicial, *fechas_extra}):
        parametros.exigir_periodo_abierto(db, fecha)
    peticion = _bloquear_fila(db, peticion_id)
    if peticion.fecha != fecha_inicial:  # otra transacción la movió antes del bloqueo
        parametros.exigir_periodo_abierto(db, peticion.fecha)
    return peticion


def _conflicto_duplicada(
    db: Session, error: repositorio.PeticionDuplicada, peticion: PeticionExtra
) -> Conflicto:
    # Sin autoflush: en una edición la fila sigue sucia tras deshacer el punto de
    # guardado y volvería a chocar en la transacción externa (que igual se revierte).
    with db.no_autoflush:
        return _armar_conflicto_duplicada(db, error, peticion)


def _armar_conflicto_duplicada(
    db: Session, error: repositorio.PeticionDuplicada, peticion: PeticionExtra
) -> Conflicto:
    if error.clave == repositorio.CLAVE_CAMBIO_DIETA:
        existente = repositorio.activa_de_dieta(
            db, peticion.paciente_id, peticion.fecha, peticion.franja_id
        )
        codigo, base = Codigos.CAMBIO_DIETA_REPETIDO, "El cambio de dieta de esta franja"
    else:
        existente = repositorio.activa_del_mismo_producto(
            db, peticion.paciente_id, peticion.menu_dieta_id, peticion.fecha, peticion.franja_id
        )
        codigo, base = Codigos.YA_EXISTE, "Esta petición"
    if existente is None or existente.id == peticion.id:  # la otra aún no confirma
        return Conflicto(f"{base} ya fue registrada por otra persona.", codigo=codigo)
    resumen = acceso.obtener_usuario_resumen(db, existente.registrada_por) or {}
    quien = resumen.get("nombre_completo") or "otra persona"
    return Conflicto(
        mensaje_conflicto(base, quien, existente.registrada_en, "registrada"), codigo=codigo
    )


def _datos_evento(peticion: PeticionExtra, **extra) -> dict:
    """Solo identificadores: nunca nombres, historia clínica, cama ni justificación."""
    return {
        "peticion_id": peticion.id,
        "paciente_id": peticion.paciente_id,
        "fecha": peticion.fecha.isoformat(),
        "franja_id": peticion.franja_id,
        "es_dieta": peticion.es_dieta,
        "cambio_dieta_enviada": False,
        **extra,
    }


def _campos_auditables(peticion: PeticionExtra) -> dict:
    return {
        "cantidad": peticion.cantidad,
        "fecha": peticion.fecha,
        "franja_id": peticion.franja_id,
        "entrega_tipo": peticion.entrega_tipo,
        "hora_entrega": peticion.hora_entrega,
        "editable_hasta": peticion.editable_hasta,
        "estado": peticion.estado,
    }


# --- Armado de respuestas -------------------------------------------------------------------


@dataclass
class _Nombres:
    """Nombres resueltos en lote para una o varias peticiones (sin N+1 de usuarios)."""

    productos: dict[int, dominio.ProductoCatalogo] = field(default_factory=dict)
    franjas: dict[int, tuple[str, str]] = field(default_factory=dict)
    usuarios: dict[int, str] = field(default_factory=dict)
    servicios: dict[int, str] = field(default_factory=dict)
    secciones: dict[int, tuple[str, str]] = field(default_factory=dict)
    criterios: dict[int, str] = field(default_factory=dict)


def _catalogo_de_ubicaciones(db: Session, nombres: _Nombres) -> None:
    """Nombres de servicio, sección y criterio desde los catálogos públicos de P3 (dos
    consultas por respuesta, sin N+1). Paciente, historia y código de cama no tienen
    lectura en lote en P3: quedan vacíos fuera del registro (pendiente pedido a P3)."""
    programacion = puertos.programacion()
    for area in programacion.listar_servicios(db).areas:
        for servicio_piso in area.servicios:
            nombres.servicios[servicio_piso.id] = servicio_piso.nombre
            for seccion in servicio_piso.secciones:
                nombres.secciones[seccion.id] = (seccion.codigo, seccion.nombre)
    nombres.criterios = {c.id: c.nombre for c in programacion.listar_criterios(db).criterios}


def _nombres(db: Session, peticiones: list[PeticionExtra]) -> _Nombres:
    nombres = _Nombres()
    for menu_id in {p.menu_dieta_id for p in peticiones}:
        nombres.productos[menu_id] = _producto(parametros.obtener_item(db, menu_id))
    # Nombre y tipo de una franja no cambian por día (sí su horario): basta leer las
    # franjas de las fechas necesarias hasta cubrir todos los ids.
    faltan = {p.franja_id for p in peticiones}
    for fecha in sorted({p.fecha for p in peticiones}):
        if not faltan:
            break
        for f in parametros.obtener_franjas_del_dia(db, fecha, incluir_inactivas=True):
            if f["id"] in faltan:
                nombres.franjas[f["id"]] = (f["nombre"], f["tipo"])
                faltan.discard(f["id"])
    ids_usuarios = {
        u
        for p in peticiones
        for u in (p.registrada_por, p.modificada_por, p.cancelada_por, p.marcada_por)
        if u is not None
    }
    nombres.usuarios = {
        uid: r["nombre_completo"]
        for uid, r in acceso.obtener_usuarios_resumen(db, ids_usuarios).items()
    }
    if peticiones:
        _catalogo_de_ubicaciones(db, nombres)
    return nombres


def _referencia_usuario(nombres: _Nombres, usuario_id: int | None) -> dict | None:
    if usuario_id is None:
        return None
    return {"id": usuario_id, "nombre": nombres.usuarios.get(usuario_id)}


def _campos_salida(
    peticion: PeticionExtra,
    nombres: _Nombres,
    ubicacion: puertos.UbicacionPaciente | None = None,
) -> dict:
    """Forma de [API 8]. Servicio, sección y criterio salen de los catálogos de P3; el
    código de cama solo en el registro (`ubicacion`): P3 no expone camas en lote."""
    producto = nombres.productos[peticion.menu_dieta_id]
    nombre_franja, tipo_franja = nombres.franjas.get(peticion.franja_id, (None, None))
    prioridad = None
    if peticion.prioridad_orden is not None and peticion.criterio_prioridad_id is not None:
        prioridad = {
            "orden": peticion.prioridad_orden,
            "criterio_id": peticion.criterio_prioridad_id,
            "criterio": nombres.criterios.get(peticion.criterio_prioridad_id),
        }
    codigo_seccion, nombre_seccion = nombres.secciones.get(peticion.seccion_id, (None, None))
    return {
        "id": peticion.id,
        "estado": peticion.estado,
        "paciente": {"id": peticion.paciente_id},
        "cama": (
            {"id": peticion.cama_id, "codigo": ubicacion.cama_codigo if ubicacion else None}
            if peticion.cama_id is not None
            else None
        ),
        "servicio": {
            "id": peticion.servicio_id,
            "nombre": nombres.servicios.get(peticion.servicio_id),
        },
        "seccion": {"id": peticion.seccion_id, "codigo": codigo_seccion, "nombre": nombre_seccion},
        "producto": {"id": producto.id, "nombre": producto.nombre, "categoria": producto.categoria},
        "es_dieta": peticion.es_dieta,
        "cantidad": peticion.cantidad,
        "fecha": peticion.fecha.isoformat(),
        "entrega_tipo": peticion.entrega_tipo,
        "hora_entrega": a_iso_utc(peticion.hora_entrega),
        "franja": {"id": peticion.franja_id, "nombre": nombre_franja, "tipo": tipo_franja},
        "editable_hasta": a_iso_utc(peticion.editable_hasta),
        "justificacion": peticion.justificacion,
        "prioridad": prioridad,
        "registrada_por": _referencia_usuario(nombres, peticion.registrada_por),
        "registrada_en": a_iso_utc(peticion.registrada_en),
        "vista_por_cocina_en": a_iso_utc(peticion.vista_por_cocina_en),
        "version": peticion.version,
    }


def _salida(peticion: PeticionExtra, nombres: _Nombres, **extra) -> dict:
    ubicacion = extra.pop("ubicacion", None)
    datos = {**_campos_salida(peticion, nombres, ubicacion), **extra}
    return PeticionSalida(**datos).model_dump(mode="json")


def _seguimiento(peticion: PeticionExtra, nombres: _Nombres) -> list[dict]:
    """Hitos en orden cronológico; `enviada` sin instante (lo tiene `envio`, de P5)."""
    con_hora = [
        {
            "hito": "registrada",
            "en": peticion.registrada_en,
            "por": _referencia_usuario(nombres, peticion.registrada_por),
        }
    ]
    if peticion.modificada_en is not None:
        con_hora.append(
            {
                "hito": "modificada",
                "en": peticion.modificada_en,
                "por": _referencia_usuario(nombres, peticion.modificada_por),
            }
        )
    if peticion.vista_por_cocina_en is not None:
        con_hora.append({"hito": "vista_por_cocina", "en": peticion.vista_por_cocina_en})
    con_hora.sort(key=lambda h: h["en"])
    hitos = [{**h, "en": a_iso_utc(h["en"])} for h in con_hora]
    if peticion.envio_id is not None:
        hitos.append({"hito": "enviada", "en": None, "detalle": f"Envío {peticion.envio_id}"})
    if peticion.estado == dominio.ESTADO_CANCELADA:
        hitos.append(
            {
                "hito": "cancelada",
                "en": a_iso_utc(peticion.cancelada_en),
                "por": _referencia_usuario(nombres, peticion.cancelada_por),
                "detalle": peticion.motivo_cancelacion,
            }
        )
    if peticion.estado in dominio.MARCAS_ENTREGA:
        hitos.append(
            {
                "hito": peticion.estado,
                "en": a_iso_utc(peticion.marcada_en),
                "por": _referencia_usuario(nombres, peticion.marcada_por),
            }
        )
    return hitos


def _efectos_de_dieta(
    db: Session,
    programacion: puertos.ServicioProgramacion,
    paciente_id: int,
    fecha: date,
    franja_id: int,
) -> dominio.ResultadoEfectosDieta:
    """Lo que hay en la franja (lista de P3 + peticiones) con bloqueo, y sus efectos.
    `dieta_ya_enviada` lo decide el dominio con los estados de la lista (no cuenta
    `no_elaborada`), no el booleano de P3."""
    lista = programacion.obtener_dieta_para_peticion(db, paciente_id, fecha, franja_id)
    activas = [d for d in lista if d["estado"] not in dominio.ESTADOS_LISTA_INACTIVOS]
    peticiones = repositorio.peticiones_activas_paciente_franja(
        db, paciente_id, fecha, franja_id, bloquear=True
    )
    ids = {d["menu_dieta_id"] for d in lista if d["menu_dieta_id"] is not None}
    ids |= {o["menu_dieta_id"] for d in activas for o in d["observaciones"]}
    ids |= {p.menu_dieta_id for p in peticiones}
    nombres = {i: r["nombre"] for i, r in parametros.obtener_items_por_ids(db, ids).items()}

    def nombre(menu_dieta_id: int | None) -> str:
        return nombres.get(menu_dieta_id) or "Sin dieta"

    resumen = dominio.ResumenDietasFranja(
        dietas=tuple(
            dominio.DietaDeLista(
                id=d["id"], nombre=nombre(d["menu_dieta_id"]), registro=d["registro"],
                estado=d["estado"],
            )
            for d in lista
        ),
        observaciones=tuple(
            dominio.ObservacionDeLista(
                id=o["id"], producto=nombre(o["menu_dieta_id"]), estado=o["estado"]
            )
            for d in activas
            for o in d["observaciones"]
        ),
        peticiones=tuple(
            dominio.PeticionDeFranja(
                id=p.id, producto=nombre(p.menu_dieta_id), es_dieta=p.es_dieta, estado=p.estado
            )
            for p in peticiones
        ),
    )  # fmt: skip
    return dominio.calcular_efectos_dieta(resumen)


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
    programacion = puertos.programacion()
    ubicacion = programacion.ubicacion_actual(db, datos.paciente_id)

    # 2. Fecha local (CL-01), franjas del día y periodo abierto (FOR SHARE, primero en el orden).
    fecha = dominio.fecha_de_consulta(datos.entrega_tipo, ahora, datos.hora_entrega)
    franjas = _franjas_del_dia(db, fecha)
    parametros.exigir_periodo_abierto(db, fecha)

    # 3. Producto vigente y reglas.
    producto = _producto_para_registrar(db, usuario, datos.menu_dieta_id, fecha)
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
    dominio.validar_puede_modificar(_estado(peticion), ahora)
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
        return _salida(peticion, _nombres(db, [peticion]))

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
    return _salida(peticion, _nombres(db, [peticion]))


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
    dominio.validar_puede_cancelar(_estado(peticion), ahora)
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
    return _salida(peticion, _nombres(db, [peticion]))


# --- Consultas y vista (T4) ------------------------------------------------------------------


@caso_de_uso
def listar(db: Session, usuario: UsuarioActual, filtros: FiltrosPeticiones) -> dict:
    """`GET /peticiones-extra` con lista blanca de filtros [API 8]. `q` busca pacientes
    (cama, nombre o historia) con P3; la búsqueda por nombre de producto queda pendiente
    de una lectura pública de P2."""
    exigir_permiso(usuario, "peticiones.consultar")
    pacientes = None
    if filtros.q:
        pacientes = puertos.programacion().pacientes_que_coinciden(
            db, filtros.q, servicio_id=filtros.servicio_id, seccion_id=filtros.seccion_id
        )
    pagina = paginar(db, repositorio.consulta_lista(filtros, pacientes), filtros)
    nombres = _nombres(db, pagina.elementos)
    return {
        "elementos": [_salida(p, nombres) for p in pagina.elementos],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


@caso_de_uso
def detalle(db: Session, usuario: UsuarioActual, peticion_id: int) -> dict:
    """`GET /peticiones-extra/{id}` con su seguimiento (D7: hito «modificada»)."""
    exigir_permiso(usuario, "peticiones.consultar")
    peticion = repositorio.obtener(db, peticion_id)
    if peticion is None:
        raise NoEncontrado("La petición no existe.")
    nombres = _nombres(db, [peticion])
    datos = {
        **_campos_salida(peticion, nombres),
        "motivo_cancelacion": peticion.motivo_cancelacion,
        "justificacion_marca": peticion.justificacion_marca,
        "seguimiento": _seguimiento(peticion, nombres),
    }
    return PeticionDetalle(**datos).model_dump(mode="json")


@caso_de_uso
def marcar_vista(
    db: Session, usuario: UsuarioActual, peticion_id: int, ahora: datetime | None = None
) -> dict:
    """`POST /peticiones-extra/{id}/vista` (D3: `envios.confirmar`). Idempotente aun con
    otra clave: si ya estaba vista, conserva el instante original (CL-18)."""
    exigir_permiso(usuario, "envios.confirmar")
    ahora = ahora or ahora_utc()
    peticion = _bloquear_con_periodo(db, peticion_id)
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
    `registrada`; si no, 404/409 y P5 revierte su envío completo. La bitácora del envío
    la lleva P5."""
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
    usuario_id: int,
    justificacion: str,
    ahora: datetime | None = None,
) -> None:
    """P5: `no_elaborada` (desde registrada) o `no_entregada` (desde enviada), con
    justificación [API 9]."""
    ahora = ahora or ahora_utc()
    peticion = _bloquear_fila(db, peticion_id)
    dominio.validar_marca_entrega(peticion.estado, estado, justificacion)
    peticion.estado = estado
    peticion.marcada_por = usuario_id
    peticion.marcada_en = _sin_zona(ahora)
    peticion.justificacion_marca = justificacion.strip()
    db.flush()


def cancelar_por_novedad(
    db: Session, peticion_id: int, usuario_id: int, ahora: datetime | None = None
) -> None:
    """P9 (`cierre`): cancela al resolver una novedad (`motivo_cancelacion = 'novedad'`)."""
    ahora = ahora or ahora_utc()
    peticion = _bloquear_fila(db, peticion_id)
    dominio.validar_cancelacion_por_novedad(_estado(peticion))
    _cancelar(db, peticion, usuario_id, dominio.MOTIVO_NOVEDAD, ahora)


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


def _como_consumo(peticion: PeticionExtra, productos: dict[int, str], franjas: dict) -> dict:
    """Forma de `peticiones` en las dietas y el historial de [API 7]: sin datos personales."""
    return {
        "id": peticion.id,
        "producto": productos.get(peticion.menu_dieta_id),
        "cantidad": peticion.cantidad,
        "franja": franjas.get(peticion.franja_id),
        "hora_entrega": a_iso_utc(peticion.hora_entrega),
        "estado": peticion.estado,
    }


def _nombres_para_consumos(db: Session, peticiones: list[PeticionExtra]) -> tuple[dict, dict]:
    ids = {p.menu_dieta_id for p in peticiones}
    productos = {i: r["nombre"] for i, r in parametros.obtener_items_por_ids(db, ids).items()}
    franjas: dict[int, str] = {}
    for fecha in sorted({p.fecha for p in peticiones}):
        for f in parametros.obtener_franjas_del_dia(db, fecha, incluir_inactivas=True):
            franjas.setdefault(f["id"], f["nombre"])
    return productos, franjas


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
    usuario_id: int,
    fila_carga_id: int | None = None,
    ahora: datetime | None = None,
    usuario: UsuarioActual | None = None,
) -> int:
    """P8 (PC-01, S-17): una petición adicional anotada en papel durante la contingencia,
    en la transacción del llamador. Admite periodo abierto o en revisión (carga tardía);
    no admite periodo aprobado ni que se está cerrando. Sin ventanas de registro ni
    `editable_hasta`: es lo que ya pasó. Las dietas de PC-01 las crea P3
    (`crear_dieta_contingencia`), no aquí. Con `usuario` (quien sube la carga) deja la
    fila `crear` en la bitácora; sin él, la trazabilidad queda en la carga de P8."""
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
        registrada_por=usuario_id,
        registrada_en=_sin_zona(ahora),
        fila_carga_id=fila_carga_id,
    )
    try:
        repositorio.agregar(db, peticion)
    except repositorio.PeticionDuplicada as error:
        raise _conflicto_duplicada(db, error, peticion) from None
    if usuario is not None:
        despues = _campos_auditables(peticion)
        despues.update(
            {
                "menu_dieta_id": peticion.menu_dieta_id,
                "es_dieta": False,
                "fila_carga_id": fila_carga_id,
            }
        )
        auditoria.registrar(
            db, usuario, "crear", tabla=TABLA, registro_id=peticion.id, despues=despues
        )
    eventos.publicar(db, eventos.Evento.PETICION_REGISTRADA, _datos_evento(peticion), ahora=ahora)
    return peticion.id

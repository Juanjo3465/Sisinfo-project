"""Armado de las respuestas de [API 8] (salida, seguimiento, consumos) y el cálculo de
efectos de una petición de dieta. Nombres resueltos en lote (sin N+1).

Sin reloj propio (ver `_comun`): los instantes llegan ya resueltos."""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from sgda.core.tiempo import a_iso_utc
from sgda.modulos.acceso import servicio as acceso
from sgda.modulos.parametros import servicio as parametros

from . import dominio, puertos, repositorio
from ._comun import _producto
from .esquemas import PeticionSalida
from .modelos import PeticionExtra


@dataclass
class _Nombres:
    """Nombres resueltos en lote para una o varias peticiones (sin N+1 de usuarios)."""

    productos: dict[int, dominio.ProductoCatalogo] = field(default_factory=dict)
    franjas: dict[int, tuple[str, str]] = field(default_factory=dict)
    usuarios: dict[int, str] = field(default_factory=dict)
    servicios: dict[int, str] = field(default_factory=dict)
    secciones: dict[int, tuple[str, str]] = field(default_factory=dict)
    criterios: dict[int, str] = field(default_factory=dict)
    pacientes: dict[int, dict] = field(default_factory=dict)
    camas_codigo: dict[int, str] = field(default_factory=dict)


def _catalogo_de_ubicaciones(db: Session, nombres: _Nombres) -> None:
    """Nombres de servicio, sección y criterio desde los catálogos públicos de P3 (dos
    consultas por respuesta, sin N+1)."""
    programacion = puertos.programacion()
    for area in programacion.listar_servicios(db).areas:
        for servicio_piso in area.servicios:
            nombres.servicios[servicio_piso.id] = servicio_piso.nombre
            for seccion in servicio_piso.secciones:
                nombres.secciones[seccion.id] = (seccion.codigo, seccion.nombre)
    nombres.criterios = {c.id: c.nombre for c in programacion.listar_criterios(db).criterios}


def _nombres(
    db: Session, peticiones: list[PeticionExtra], ve_datos_de_salud: bool = False
) -> _Nombres:
    """`ve_datos_de_salud` decide si se resuelve la identidad del paciente (nombre, historia
    y código de cama). Por defecto no, para que roles sin ese permiso reciban `null` [LT 11.5]."""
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
        programacion = puertos.programacion()
        _catalogo_de_ubicaciones(db, nombres)
        if ve_datos_de_salud:
            nombres.pacientes = programacion.resumen_pacientes(
                db, {p.paciente_id for p in peticiones}
            )
            nombres.camas_codigo = programacion.codigos_de_camas(
                db, {p.cama_id for p in peticiones if p.cama_id is not None}
            )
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
    """Forma de [API 8]. Servicio, sección, criterio, paciente y cama salen de los catálogos
    y lecturas en lote de P3; en el registro el código de cama viene de `ubicacion`."""
    producto = nombres.productos[peticion.menu_dieta_id]
    paciente = nombres.pacientes.get(peticion.paciente_id, {})
    cama_codigo = ubicacion.cama_codigo if ubicacion else nombres.camas_codigo.get(peticion.cama_id)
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
        "paciente": {
            "id": peticion.paciente_id,
            "nombre": paciente.get("nombre"),
            "historia_clinica": paciente.get("historia_clinica"),
        },
        "cama": (
            {"id": peticion.cama_id, "codigo": cama_codigo}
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
    fecha,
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


def _como_consumo(peticion: PeticionExtra, productos: dict[int, str], franjas: dict) -> dict:
    """Forma de `peticiones` en las dietas y el historial de [API 7]: sin datos personales.
    Lleva `fecha` para el historial por rango (en el detalle de dieta es la de su franja)."""
    return {
        "id": peticion.id,
        "fecha": peticion.fecha.isoformat(),
        "producto": productos.get(peticion.menu_dieta_id),
        "cantidad": peticion.cantidad,
        "franja": franjas.get(peticion.franja_id),
        "hora_entrega": a_iso_utc(peticion.hora_entrega),
        "estado": peticion.estado,
    }


def _nombres_para_consumos(db: Session, peticiones: list[PeticionExtra]) -> tuple[dict, dict]:
    """Nombres de producto y franja en **dos consultas** (una cada uno), sin importar el
    rango: el historial puede ser de hasta 31 días y una consulta por fecha sería N+1 (M-1).
    La franja se resuelve por id (nombre y tipo no cambian por día)."""
    items = parametros.obtener_items_por_ids(db, {p.menu_dieta_id for p in peticiones})
    franjas_por_id = parametros.obtener_franjas_por_ids(db, {p.franja_id for p in peticiones})
    productos = {i: r["nombre"] for i, r in items.items()}
    franjas = {i: r["nombre"] for i, r in franjas_por_id.items()}
    return productos, franjas

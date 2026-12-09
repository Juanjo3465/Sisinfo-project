"""Ayudas internas de bajo nivel compartidas por los casos de uso de `servicio`.

Sin reloj propio: ninguna función de aquí llama `ahora_utc()`; los instantes llegan
siempre como argumento. Así el reloj de pruebas se sigue inyectando en un único lugar
(`monkeypatch` sobre `peticiones.servicio.ahora_utc`) [backend/README.md §5]."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, date, datetime

from sqlalchemy.exc import NoResultFound
from sqlalchemy.orm import Session

from sgda.core.concurrencia import bloquear, mensaje_conflicto
from sgda.core.errores import Codigos, Conflicto, NoEncontrado
from sgda.modulos.acceso import servicio as acceso
from sgda.modulos.parametros import servicio as parametros

from . import dominio, repositorio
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
    db: Session, menu_dieta_id: int, fecha: date
) -> dominio.ProductoCatalogo:
    """Ítem vigente con sus franjas si es dieta. Los adicionales no llevan franjas (S-43).
    Las franjas salen del contrato público `parametros.franjas_de_item` (MD 6)."""
    item = parametros.obtener_item(db, menu_dieta_id, vigente_en=fecha)
    if item.categoria != dominio.CATEGORIA_DIETA:
        return _producto(item)
    return _producto(item, parametros.franjas_de_item(db, item.id))


def _franjas_del_dia(db: Session, fecha: date) -> list[dominio.FranjaDelDia]:
    return dominio.franjas_desde_parametros(parametros.obtener_franjas_del_dia(db, fecha), fecha)


def _estado(peticion: PeticionExtra) -> dominio.EstadoPeticion:
    # Quién y cuándo se envió vive en `envio` (P5, nivel superior): el 409 `ya_enviado`
    # lleva el texto genérico hasta que P5 lo exponga.
    return dominio.EstadoPeticion(
        estado=peticion.estado,
        entrega_tipo=peticion.entrega_tipo,
        editable_hasta=peticion.editable_hasta,
        es_dieta=peticion.es_dieta,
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

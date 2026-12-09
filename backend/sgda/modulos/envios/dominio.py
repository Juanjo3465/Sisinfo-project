"""Reglas puras de despacho (P5), sin base de datos ni FastAPI [LT 5.1].

Todos los instantes llegan en UTC (con o sin zona, como en `tiempo.a_local`); los
mensajes se redactan en hora local de Bogotá. Supuesto S-15: un envío tardío se
acepta hasta el inicio de la siguiente franja normal.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sgda.core import tiempo
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos

FRANJA_NORMAL = "normal"
FRANJA_INTERMEDIA = "intermedia"

MARCA_NO_ELABORADA = "no_elaborada"
MARCA_NO_ENTREGADA = "no_entregada"
MARCAS = (MARCA_NO_ELABORADA, MARCA_NO_ENTREGADA)

# Estados de un elemento (dieta, observación o petición) antes y después del envío.
ESTADOS_PENDIENTES = ("programada", "registrada")
ESTADO_ENVIADO = "enviada"


@dataclass(frozen=True)
class FranjaEnvio:
    """Franja con sus instantes en UTC. `siguiente_id` solo importa en intermedias."""

    id: int
    nombre: str
    tipo: str
    inicio: datetime
    fin: datetime
    siguiente_id: int | None = None


def _hora_local(instante: datetime) -> str:
    return tiempo.a_local(instante).strftime("%H:%M")


def limite_envio(
    franja: FranjaEnvio,
    normales_del_dia: Sequence[FranjaEnvio],
    primera_normal_del_dia_siguiente: FranjaEnvio | None,
) -> FranjaEnvio:
    """Franja cuyo inicio es el límite de envío tardío de `franja` (S-15, CL-03).

    - Normal intermedia del día: la normal activa que le sigue en el mismo día.
    - Última normal del día: la primera normal del día siguiente (desayuno).
    - Intermedia: la normal indicada en `siguiente_id`; si no tiene, la primera normal
      del día siguiente (la intermedia cierra el día).

    Lanza `ValueError` si la configuración de P2 no tiene la franja que hace falta.
    """
    if franja.tipo == FRANJA_INTERMEDIA:
        if franja.siguiente_id is None:
            if primera_normal_del_dia_siguiente is None:
                raise ValueError("Falta la primera franja normal del día siguiente.")
            return primera_normal_del_dia_siguiente
        for normal in normales_del_dia:
            if normal.id == franja.siguiente_id:
                return normal
        raise ValueError(f"La franja siguiente {franja.siguiente_id} no es una normal del día.")

    ordenadas = sorted(normales_del_dia, key=lambda f: f.inicio)
    for posicion, normal in enumerate(ordenadas):
        if normal.id == franja.id:
            if posicion + 1 < len(ordenadas):
                return ordenadas[posicion + 1]
            if primera_normal_del_dia_siguiente is None:
                raise ValueError("Falta la primera franja normal del día siguiente.")
            return primera_normal_del_dia_siguiente
    raise ValueError(f"La franja {franja.id} no está entre las normales del día.")


def evaluar_oportunidad_envio(
    ahora: datetime,
    franja: FranjaEnvio,
    limite: FranjaEnvio,
) -> bool:
    """Devuelve `tardio` si el envío llega después del fin de la franja (S-15).

    - `ahora <= fin`: a tiempo (`False`).
    - `fin < ahora <= inicio del límite`: tardío (`True`).
    - `ahora > inicio del límite`: `409 envio_vencido` con la hora límite en Bogotá.
    """
    if ahora <= franja.fin:
        return False
    if ahora <= limite.inicio:
        return True
    raise Conflicto(
        f"Los envíos de «{franja.nombre}» se recibían hasta el inicio de «{limite.nombre}», "
        f"a las {_hora_local(limite.inicio)}; la novedad ya quedó para hotelería.",
        Codigos.ENVIO_VENCIDO,
    )


def exigir_version_definitiva(
    version: dict | None,
    nombre_franja: str,
    corte: datetime | None,
) -> None:
    """Solo se envían dietas u observaciones con una versión `definitiva` (CL-02).

    Se llama únicamente cuando el envío trae dietas u observaciones; un envío de solo
    peticiones no pasa por aquí.
    """
    if version is not None and version.get("definitiva") is True:
        return
    if corte is None:
        raise Conflicto(
            f"Las dietas de «{nombre_franja}» aún no son definitivas.",
            Codigos.ANTES_DEL_CORTE,
        )
    raise Conflicto(
        f"Las dietas de «{nombre_franja}» se pueden enviar desde el corte, "
        f"a las {_hora_local(corte)}.",
        Codigos.ANTES_DEL_CORTE,
    )


def validar_marca_entrega(marca: str, estado_actual: str, justificacion: str | None) -> None:
    """Valida una marca de entrega (CL-05) antes de tocar el elemento.

    Orden: tipo de marca y justificación (400), luego el estado (409
    `operacion_no_permitida`). `no_elaborada` solo si el elemento está pendiente;
    `no_entregada` solo si ya se envió.
    """
    if marca not in MARCAS:
        raise DatosInvalidos({"estado": "Debe ser no_elaborada o no_entregada."})
    if justificacion is None or not justificacion.strip():
        raise DatosInvalidos({"justificacion": "Escribe la justificación de la marca."})
    if marca == MARCA_NO_ELABORADA and estado_actual not in ESTADOS_PENDIENTES:
        raise Conflicto(
            "Solo se marca no elaborada lo que todavía no se ha enviado.",
            Codigos.OPERACION_NO_PERMITIDA,
        )
    if marca == MARCA_NO_ENTREGADA and estado_actual != ESTADO_ENVIADO:
        raise Conflicto(
            "Solo se marca no entregada lo que ya se envió.",
            Codigos.OPERACION_NO_PERMITIDA,
        )

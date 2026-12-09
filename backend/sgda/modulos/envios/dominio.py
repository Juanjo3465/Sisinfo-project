"""Reglas puras de despacho (P5), sin base de datos ni FastAPI [LT 5.1].

Todos los instantes llegan en UTC (con o sin zona, como en `tiempo.a_local`); los
mensajes se redactan en hora local de Bogotá. Supuesto S-15: un envío tardío se
acepta hasta el inicio de la siguiente franja normal.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sgda.core import tiempo
from sgda.core.errores import Codigos, ConfiguracionIncompleta, Conflicto, DatosInvalidos
from sgda.core.tiempo import ZONA_LOCAL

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
    corte: datetime | None = None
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

    Lanza `ConfiguracionIncompleta` (500) si la configuración de P2 no tiene la franja
    que hace falta.
    """
    if franja.tipo == FRANJA_INTERMEDIA:
        if franja.siguiente_id is None:
            if primera_normal_del_dia_siguiente is None:
                raise ConfiguracionIncompleta("Falta la primera franja normal del día siguiente.")
            return primera_normal_del_dia_siguiente
        for normal in normales_del_dia:
            if normal.id == franja.siguiente_id:
                return normal
        raise ConfiguracionIncompleta(
            f"La franja siguiente {franja.siguiente_id} no es una normal del día."
        )

    ordenadas = sorted(normales_del_dia, key=lambda f: f.inicio)
    for posicion, normal in enumerate(ordenadas):
        if normal.id == franja.id:
            if posicion + 1 < len(ordenadas):
                return ordenadas[posicion + 1]
            if primera_normal_del_dia_siguiente is None:
                raise ConfiguracionIncompleta("Falta la primera franja normal del día siguiente.")
            return primera_normal_del_dia_siguiente
    raise ConfiguracionIncompleta(f"La franja {franja.id} no está entre las normales del día.")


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
        f"a las {_hora_local(limite.inicio)}.",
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


def _instante(fecha: date, hora: str) -> datetime:
    h, m = (int(x) for x in hora.split(":"))
    return datetime.combine(fecha, time(h, m), tzinfo=ZONA_LOCAL).astimezone(UTC)


def franjas_desde_parametros(datos: Iterable[dict], fecha: date) -> list[FranjaEnvio]:
    """Convierte `parametros.obtener_franjas_del_dia` (horas locales) en franjas UTC.

    Descarta las franjas de médicos y las inactivas. Una franja que termina antes de
    empezar cierra al día siguiente; una intermedia sin `siguiente` cierra el día a
    las 24:00 (P2 la deja en 23:59)."""
    franjas: list[FranjaEnvio] = []
    for d in datos:
        if d.get("aplica_a") == "medicos" or d.get("activa") is False:
            continue
        inicio = _instante(fecha, d["desde"])
        siguiente = d.get("siguiente")
        if d["tipo"] == FRANJA_INTERMEDIA and siguiente is None:
            fin = _instante(fecha + timedelta(days=1), "00:00")
        else:
            fin = _instante(fecha, d["hasta"])
            if fin <= inicio:
                fin += timedelta(days=1)
        franjas.append(
            FranjaEnvio(
                id=d["id"],
                nombre=d["nombre"],
                tipo=d["tipo"],
                inicio=inicio,
                fin=fin,
                corte=_instante(fecha, d["corte"]) if d.get("corte") else None,
                siguiente_id=siguiente["id"] if isinstance(siguiente, dict) else None,
            )
        )
    return franjas

"""Reglas puras de `parametros` [guía P2 T1], [MD 6], [API 6].

Sin SQLAlchemy ni FastAPI: reciben datos ya leídos y devuelven un resultado o
lanzan un error de dominio. Lo que toca la base vive en `repositorio`/`servicio`.

Cubre tres reglas transversales del paquete:
- no traslape de rangos de fechas (contratos, periodos, vigencias de costo/impuesto);
- no traslape de horarios de franjas del mismo grupo en un día;
- cálculo de las franjas intermedias a partir de las franjas normales de pacientes.

El dinero siempre es `Decimal` (nunca `float`): aquí solo se aplica un incremento y
se redondea a 5 decimales (`costo.valor DECIMAL(14,5)`) [guía P2 D2], [MD 1].
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time
from decimal import ROUND_HALF_UP, Decimal

from sgda.core.errores import Codigos, Conflicto, DatosInvalidos

# Nombres de las franjas intermedias que el sistema genera (nunca se crean por API).
NOMBRE_MADRUGADA = "Madrugada"
NOMBRE_NOCHE = "Noche"
# Medianoche: inicio del día de la primera intermedia y fin de la última.
MEDIANOCHE_INICIO = time(0, 0)
MEDIANOCHE_FIN = time(23, 59)

# Hasta 5 decimales en los costos [MD 6 `costo.valor`].
_CUANTO_COSTO = Decimal("0.00001")


# --- No traslape de rangos de fechas [guía P2 §2.6] -----------------------------


def rangos_se_traslapan(
    desde_a: date,
    hasta_a: date | None,
    desde_b: date,
    hasta_b: date | None,
) -> bool:
    """¿Dos rangos `[desde, hasta]` se traslapan? `hasta = None` significa abierto
    (vigente indefinidamente). Los extremos son inclusivos: dos rangos que comparten
    un día se consideran traslapados."""
    fin_a = hasta_a if hasta_a is not None else date.max
    fin_b = hasta_b if hasta_b is not None else date.max
    return desde_a <= fin_b and desde_b <= fin_a


def exigir_sin_traslape(
    desde_a: date,
    hasta_a: date | None,
    desde_b: date,
    hasta_b: date | None,
    *,
    mensaje: str,
    codigo: str = Codigos.YA_EXISTE,
) -> None:
    """Lanza `Conflicto` si los dos rangos se traslapan."""
    if rangos_se_traslapan(desde_a, hasta_a, desde_b, hasta_b):
        raise Conflicto(mensaje, codigo)


def rango_valido(desde: date, hasta: date | None, campo: str = "vigente_hasta") -> None:
    """`hasta` (si viene) no puede ser anterior a `desde`."""
    if hasta is not None and hasta < desde:
        raise DatosInvalidos({campo: "La fecha de fin no puede ser anterior a la de inicio."})


# --- No traslape de horarios de franjas [guía P2 §2.6], [API 6] -----------------


def horarios_se_traslapan(desde_a: time, hasta_a: time, desde_b: time, hasta_b: time) -> bool:
    """¿Dos horarios del día se traslapan? Extremos tratados como medio abiertos
    `[desde, hasta)`: dos franjas contiguas (una termina justo cuando empieza la
    otra) NO se traslapan."""
    return desde_a < hasta_b and desde_b < hasta_a


def exigir_horario_valido(desde: time, hasta: time) -> None:
    """El inicio de una franja debe ser anterior a su fin."""
    if desde >= hasta:
        raise DatosInvalidos({"hasta": "La hora de fin debe ser posterior a la de inicio."})


# --- Estado del periodo de una escritura [API 1.10], [guía P2 §2.5] -------------

# Transiciones de estado de un periodo [API 6, MD 6 `periodo`].
ESTADO_ABIERTO = "abierto"
ESTADO_CERRANDO = "cerrando"
ESTADO_EN_REVISION = "en_revision"
ESTADO_APROBADO = "aprobado"
ESTADOS_PERIODO = (ESTADO_ABIERTO, ESTADO_CERRANDO, ESTADO_EN_REVISION, ESTADO_APROBADO)

TRANSICIONES_PERIODO: dict[str, frozenset[str]] = {
    ESTADO_ABIERTO: frozenset({ESTADO_CERRANDO}),
    ESTADO_CERRANDO: frozenset({ESTADO_EN_REVISION, ESTADO_ABIERTO}),
    ESTADO_EN_REVISION: frozenset({ESTADO_APROBADO}),
    ESTADO_APROBADO: frozenset(),
}


def exigir_transicion_periodo_valida(de_estado: str, a_estado: str) -> None:
    """Valida que `a_estado` sea un estado válido y alcanzable desde `de_estado`.
    Nunca se puede salir de `aprobado`."""
    if a_estado not in ESTADOS_PERIODO:
        raise DatosInvalidos({"estado": f"Estado no válido: {a_estado}."})
    permitidos = TRANSICIONES_PERIODO.get(de_estado, frozenset())
    if a_estado not in permitidos:
        raise DatosInvalidos(
            {"estado": f"Transición de estado no válida: {de_estado} → {a_estado}."}
        )


def exigir_fecha_no_en_periodo_aprobado(
    estado: str | None,
    descripcion_periodo: str,
    aprobado_detalle: str | None = None,
) -> None:
    """Ningún parámetro con `vigente_desde`/`desde` en un periodo aprobado se puede
    cambiar (inmutabilidad) → 409 `periodo_aprobado` [guía P2 §2.5], [API 1.10].

    `estado = None` (la fecha no cae en ningún periodo) se permite: las semillas y la
    apertura inicial ocurren antes de que exista un periodo. Solo `aprobado` bloquea
    a `parametros`: un periodo `en_revision` admite cargas y ajustes, no cambios de
    parámetros, pero esa distinción no la decide P2 (lo hace cada escritura que use
    `exigir_periodo_abierto`); las escrituras de catálogo, costos, impuestos, franjas
    y reglas solo se bloquean con `aprobado`, que es inmutable para siempre."""
    if estado == ESTADO_APROBADO:
        sufijo = f" {aprobado_detalle}" if aprobado_detalle else ""
        raise Conflicto(
            f"El periodo {descripcion_periodo} ya fue aprobado{sufijo}. Ya no se puede modificar.",
            Codigos.PERIODO_APROBADO,
        )


def exigir_estado_periodo_abierto(
    estado: str | None,
    descripcion_periodo: str,
    aprobado_detalle: str | None = None,
) -> None:
    """Exige que el periodo esté `abierto` (o que no exista periodo aún para la fecha)
    [API 1.10], [guía P2 §6]."""
    if estado is None or estado == ESTADO_ABIERTO:
        return
    if estado == ESTADO_CERRANDO:
        raise Conflicto(
            f"El periodo {descripcion_periodo} se está cerrando en este momento. "
            "Intenta de nuevo cuando termine.",
            Codigos.TAREA_EN_CURSO,
        )
    if estado == ESTADO_EN_REVISION:
        raise Conflicto(
            f"El periodo {descripcion_periodo} está en revisión y no admite esta operación.",
            Codigos.PERIODO_EN_REVISION,
        )
    if estado == ESTADO_APROBADO:
        exigir_fecha_no_en_periodo_aprobado(estado, descripcion_periodo, aprobado_detalle)


# --- Incremento de precios [guía P2 D2], [API 6] --------------------------------


def aplicar_incremento(valor: Decimal, porcentaje: Decimal) -> Decimal:
    """Costo nuevo = valor * (1 + porcentaje/100), redondeado a 5 decimales
    (`ROUND_HALF_UP`). Opera solo con `Decimal` [MD 1]."""
    nuevo = valor * (Decimal(1) + porcentaje / Decimal(100))
    return nuevo.quantize(_CUANTO_COSTO, rounding=ROUND_HALF_UP)


# --- Franjas intermedias [guía P2 §2.7], [API 6] --------------------------------


@dataclass(frozen=True)
class FranjaNormal:
    """Una franja normal de pacientes con su horario vigente, para calcular las
    intermedias que la rodean. `orden` fija la secuencia del día."""

    id: int
    nombre: str
    orden: int
    desde: time
    hasta: time


@dataclass(frozen=True)
class Intermedia:
    """Franja intermedia calculada (no persistida como horario). `anterior_id` y
    `siguiente_id` apuntan a las franjas normales vecinas (o `None` en los bordes
    del día)."""

    nombre: str
    desde: time
    hasta: time
    anterior_id: int | None
    siguiente_id: int | None


def calcular_intermedias(normales_pacientes: list[FranjaNormal]) -> list[Intermedia]:
    """Genera las franjas intermedias que cubren los huecos del día entre las
    franjas normales de pacientes activas, ordenadas por `orden` [API 6 ejemplo]:

    - `Madrugada`: desde las 00:00 hasta el inicio de la primera franja.
    - `Entre X y Y`: entre el fin de una franja y el inicio de la siguiente.
    - `Noche`: desde el fin de la última franja hasta medianoche.

    Un hueco de duración cero (dos franjas contiguas) no genera intermedia. Si no
    hay franjas normales, se devuelve una única intermedia que cubre todo el día.
    """
    ordenadas = sorted(normales_pacientes, key=lambda f: f.orden)
    if not ordenadas:
        return [
            Intermedia(
                nombre=NOMBRE_MADRUGADA,
                desde=MEDIANOCHE_INICIO,
                hasta=MEDIANOCHE_FIN,
                anterior_id=None,
                siguiente_id=None,
            )
        ]

    intermedias: list[Intermedia] = []
    primera = ordenadas[0]
    if primera.desde > MEDIANOCHE_INICIO:
        intermedias.append(
            Intermedia(
                nombre=NOMBRE_MADRUGADA,
                desde=MEDIANOCHE_INICIO,
                hasta=primera.desde,
                anterior_id=None,
                siguiente_id=primera.id,
            )
        )
    for anterior, siguiente in zip(ordenadas, ordenadas[1:], strict=False):
        if anterior.hasta < siguiente.desde:
            intermedias.append(
                Intermedia(
                    nombre=f"Entre {anterior.nombre.lower()} y {siguiente.nombre.lower()}",
                    desde=anterior.hasta,
                    hasta=siguiente.desde,
                    anterior_id=anterior.id,
                    siguiente_id=siguiente.id,
                )
            )
    ultima = ordenadas[-1]
    if ultima.hasta < MEDIANOCHE_FIN:
        intermedias.append(
            Intermedia(
                nombre=NOMBRE_NOCHE,
                desde=ultima.hasta,
                hasta=MEDIANOCHE_FIN,
                anterior_id=ultima.id,
                siguiente_id=None,
            )
        )
    return intermedias

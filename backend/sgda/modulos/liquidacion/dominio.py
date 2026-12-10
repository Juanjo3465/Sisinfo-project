"""Reglas puras de `liquidacion` (sin BD ni HTTP) [MD 2.10], [MD 13], [API 13].

Aquí viven el cálculo financiero y las validaciones de las consultas, para probarlos sin
base de datos. Los supuestos por confirmar (S-19, S-23, S-26, S-30, S-31, S-33) están como
constantes y funciones con nombre explícito [LT 13.7].

Precisión (RNF-08):

- Todo es `Decimal`; un `float` se rechaza (`TypeError`) para que un error de coma flotante
  no llegue nunca a una factura.
- Cada línea conserva 5 decimales, que es la precisión de las columnas `DECIMAL(14,5)` y
  `DECIMAL(16,5)`. No se redondea a pesos por línea ni por grupo.
- Solo el `total` final se redondea a pesos (`ROUND_HALF_UP`), una sola vez.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final

from sgda.core.errores import Codigos, ErrorDominio, RangoInvalido

# --- Valores permitidos [MD 13] -------------------------------------------------

CONCEPTOS: Final = ("dieta", "adicional", "menu_medico")
ESTADOS_SERVICIO: Final = ("vigente", "anulado")

# Dimensiones de `agrupar_por` en `GET /liquidacion` [API 13]: 10, con `fecha`.
DIMENSIONES_CONSULTA: Final = (
    "concepto",
    "subcategoria",
    "area",
    "servicio",
    "seccion",
    "especialidad",
    "franja",
    "producto",
    "solicitante",
    "fecha",
)
# `LiquidacionResumen.dimension` guarda solo 9: `fecha` se agrupa en vivo [guía P10 7.2].
DIMENSIONES_RESUMEN: Final = tuple(d for d in DIMENSIONES_CONSULTA if d != "fecha")

MAX_DIAS_RANGO: Final = 366
MAX_DIMENSIONES: Final = 2

# --- Precisión ------------------------------------------------------------------

_CINCO_DECIMALES: Final = Decimal("0.00001")
_PESO: Final = Decimal("1")
_CIEN: Final = Decimal(100)
CERO: Final = Decimal(0)

# --- Motivos de lo no liquidable [MD 13] ----------------------------------------

MOTIVO_NO_ELABORADA: Final = "no_elaborada"
MOTIVO_NO_ENTREGADA_PENDIENTE: Final = "no_entregada_pendiente"
MOTIVO_NO_ENTREGADA: Final = "no_entregada"
MOTIVO_NO_ENVIADA: Final = "no_enviada"
MOTIVO_SIN_MARCACION: Final = "sin_marcacion"

# Estados de una dieta, observación o petición [MD 8]; resoluciones de novedad [MD 12].
ESTADO_ENVIADA: Final = "enviada"
ESTADO_NO_ELABORADA: Final = "no_elaborada"
ESTADO_NO_ENTREGADA: Final = "no_entregada"
RESOLUCION_SE_PAGA: Final = "resuelta_se_paga"
RESOLUCION_NO_SE_PAGA: Final = "resuelta_no_se_paga"

# Estados de la comida frente al convenio [MD 11]; solo `dentro` se liquida.
ESTADO_CONVENIO_DENTRO: Final = "dentro"
ESTADOS_CONVENIO_NO_LIQUIDABLES: Final = frozenset(
    {"sin_convenio", "sobre_limite", "fuera_de_fecha"}
)

# --- Claves de origen [guía P10 sección 2, punto 5] ------------------------------

_PREFIJOS_ORIGEN: Final = {
    "dieta": "dieta",
    "observacion": "obs",
    "peticion": "pet",
    "comida": "comida",
    "ajuste": "ajuste",
}


class FiltroNoPermitido(ErrorDominio):
    """400 `filtro_no_permitido`: dimensión o filtro fuera de la lista blanca."""

    http = 400
    codigo = Codigos.FILTRO_NO_PERMITIDO

    def __init__(self, campo: str, mensaje: str | None = None) -> None:
        super().__init__(
            mensaje or "Ese filtro no está permitido en esta lista.",
            {campo: "Filtro no permitido"},
        )


@dataclass(frozen=True)
class Totales:
    """Resultado de sumar las líneas liquidables de una consulta o de un periodo."""

    subtotal: Decimal
    impuestos: Decimal
    valor_ajustes: Decimal
    total: Decimal  # redondeado a pesos
    registros: int


# --- Cálculo financiero [RNF-08] -------------------------------------------------


def a_decimal(valor: Any, campo: str = "valor") -> Decimal:
    """Convierte a `Decimal` desde `Decimal`, `int` o texto. Un `float` es un error de
    programación: se rechaza antes de que contamine un cálculo financiero."""
    if isinstance(valor, bool) or isinstance(valor, float):
        raise TypeError(f"{campo}: usa Decimal, int o texto, nunca float ni bool.")
    if isinstance(valor, Decimal):
        return valor
    if isinstance(valor, int | str):
        return Decimal(valor)
    raise TypeError(f"{campo}: tipo no admitido ({type(valor).__name__}).")


def calcular_linea(
    cantidad: int, valor_unitario: Any, impuesto_porcentaje: Any = CERO
) -> tuple[Decimal, Decimal]:
    """`(valor, valor_impuesto)` de una línea, con 5 decimales y sin redondear a pesos.

    `valor = cantidad × valor_unitario` y `valor_impuesto = valor × porcentaje / 100`; los
    dos se ajustan a 5 decimales (la precisión de la columna) con `ROUND_HALF_UP`.
    """
    if isinstance(cantidad, bool) or not isinstance(cantidad, int):
        raise TypeError("cantidad: debe ser un entero.")
    if cantidad < 0:
        raise ValueError("cantidad: no puede ser negativa.")
    unitario = a_decimal(valor_unitario, "valor_unitario")
    porcentaje = a_decimal(impuesto_porcentaje, "impuesto_porcentaje")
    if unitario < 0 or porcentaje < 0:
        raise ValueError("valor_unitario e impuesto_porcentaje no pueden ser negativos.")
    valor = (cantidad * unitario).quantize(_CINCO_DECIMALES, rounding=ROUND_HALF_UP)
    impuesto = (valor * porcentaje / _CIEN).quantize(_CINCO_DECIMALES, rounding=ROUND_HALF_UP)
    return valor, impuesto


def redondear_a_pesos(valor: Any) -> Decimal:
    """Redondea a pesos enteros (`ROUND_HALF_UP`). Solo se usa para el `total` final."""
    return a_decimal(valor).quantize(_PESO, rounding=ROUND_HALF_UP)


def calcular_totales(
    lineas: Iterable[tuple[Decimal, Decimal]], valor_ajustes: Any = CERO
) -> Totales:
    """Suma las líneas liquidables `(valor, valor_impuesto)` y los ajustes de solo valor.

    Se suma todo con 5 decimales y el redondeo a pesos ocurre **una sola vez**, sobre
    `subtotal + impuestos + ajustes` (CL-01). Los ajustes pueden ser negativos (S-26).
    """
    subtotal = CERO
    impuestos = CERO
    registros = 0
    for valor, valor_impuesto in lineas:
        subtotal += a_decimal(valor, "valor")
        impuestos += a_decimal(valor_impuesto, "valor_impuesto")
        registros += 1
    ajustes = a_decimal(valor_ajustes, "valor_ajustes")
    return Totales(
        subtotal=subtotal,
        impuestos=impuestos,
        valor_ajustes=ajustes,
        total=redondear_a_pesos(subtotal + impuestos + ajustes),
        registros=registros,
    )


def totales_desde_sumas(
    subtotal: Any, impuestos: Any, valor_ajustes: Any, registros: int
) -> Totales:
    """Igual que `calcular_totales`, pero a partir de sumas que ya hizo la base de datos
    (`SUM` sobre `DECIMAL(16,5)` es exacto). El redondeo a pesos sigue siendo uno solo."""
    subtotal_d = a_decimal(subtotal, "subtotal")
    impuestos_d = a_decimal(impuestos, "impuestos")
    ajustes = a_decimal(valor_ajustes, "valor_ajustes")
    return Totales(
        subtotal=subtotal_d,
        impuestos=impuestos_d,
        valor_ajustes=ajustes,
        total=redondear_a_pesos(subtotal_d + impuestos_d + ajustes),
        registros=registros,
    )


# --- Qué se liquida [guía P10 sección 2], [SUP S-30, S-33] ------------------------


def decidir_liquidable_dieta(
    estado: str, resolucion_novedad: str | None = None
) -> tuple[bool, str | None]:
    """`(liquidable, motivo_no_liquidable)` de una dieta, observación o petición.

    Solo se liquida lo enviado (CL-04): una `no_elaborada` nunca; una `no_entregada` solo si
    su novedad se resolvió `resuelta_se_paga`, y mientras esté sin resolver no cuenta.
    """
    if estado == ESTADO_ENVIADA:
        return True, None
    if estado == ESTADO_NO_ELABORADA:
        return False, MOTIVO_NO_ELABORADA
    if estado == ESTADO_NO_ENTREGADA:
        if resolucion_novedad == RESOLUCION_SE_PAGA:
            return True, None
        if resolucion_novedad == RESOLUCION_NO_SE_PAGA:
            return False, MOTIVO_NO_ENTREGADA
        return False, MOTIVO_NO_ENTREGADA_PENDIENTE
    return False, MOTIVO_NO_ENVIADA


def decidir_liquidable_comida(
    estado_convenio: str, marcacion_id: int | None
) -> tuple[bool, str | None]:
    """`(liquidable, motivo_no_liquidable)` de una comida de médico (CL-06).

    Se liquida solo si está `dentro` del convenio y tiene marcación. Lo que no se paga se
    guarda igual, con su motivo, para el análisis con `incluir_no_liquidable`.
    """
    if estado_convenio in ESTADOS_CONVENIO_NO_LIQUIDABLES:
        return False, estado_convenio
    if estado_convenio != ESTADO_CONVENIO_DENTRO:
        raise ValueError(f"estado_convenio desconocido: {estado_convenio!r}")
    if marcacion_id is None:
        return False, MOTIVO_SIN_MARCACION
    return True, None


def genera_servicio_de_dieta(sin_servicio: bool) -> bool:
    """«Nada vía oral» (S-33) no se prepara ni se cobra: no crea `servicio_prestado` de dieta
    (sus adicionales sí, porque son otra fila de origen) (CL-07)."""
    return not sin_servicio


# --- Claves de origen -------------------------------------------------------------


def clave_origen(tipo: str, id_origen: int) -> str:
    """`dieta:<id>`, `obs:<id>`, `pet:<id>`, `comida:<id>` o `ajuste:<id>`.

    Es la clave única que hace idempotente cualquier reintento de evento (CL-02). Dos
    registros del mismo paciente son dos `dieta_programada` distintos y se cobran ambos (S-30).
    """
    try:
        prefijo = _PREFIJOS_ORIGEN[tipo]
    except KeyError:
        raise ValueError(f"tipo de origen desconocido: {tipo!r}") from None
    return f"{prefijo}:{id_origen}"


def clave_dieta(dieta_programada_id: int) -> str:
    return clave_origen("dieta", dieta_programada_id)


def clave_observacion(observacion_dieta_id: int) -> str:
    return clave_origen("observacion", observacion_dieta_id)


def clave_peticion(peticion_extra_id: int) -> str:
    return clave_origen("peticion", peticion_extra_id)


def clave_comida(comida_medico_id: int) -> str:
    return clave_origen("comida", comida_medico_id)


def clave_ajuste(ajuste_id: int) -> str:
    return clave_origen("ajuste", ajuste_id)


# --- Validación de consultas [API 13], CL-09 --------------------------------------


def parsear_agrupacion(agrupar_por: str | Sequence[str] | None) -> tuple[str, ...]:
    """`"concepto,franja"` o una lista -> tupla de dimensiones, sin vacíos ni espacios."""
    if agrupar_por is None:
        return ()
    partes = agrupar_por.split(",") if isinstance(agrupar_por, str) else list(agrupar_por)
    return tuple(p.strip() for p in partes if p and p.strip())


def validar_agrupacion(agrupar_por: str | Sequence[str] | None) -> tuple[str, ...]:
    """Hasta 2 dimensiones, sin repetir y dentro de la lista blanca; si no,
    `FiltroNoPermitido` (400 `filtro_no_permitido`)."""
    dimensiones = parsear_agrupacion(agrupar_por)
    if len(dimensiones) > MAX_DIMENSIONES:
        raise FiltroNoPermitido(
            "agrupar_por", f"Se puede agrupar por hasta {MAX_DIMENSIONES} dimensiones."
        )
    if len(set(dimensiones)) != len(dimensiones):
        raise FiltroNoPermitido("agrupar_por", "No se puede repetir una dimensión.")
    for dimension in dimensiones:
        if dimension not in DIMENSIONES_CONSULTA:
            raise FiltroNoPermitido("agrupar_por")
    return dimensiones


def validar_rango(desde: date, hasta: date) -> int:
    """Días del rango, contando `desde` y `hasta` (igual que `core.paginacion.RangoFechas`).
    `desde > hasta` o más de 366 días -> 400 `rango_invalido`."""
    if hasta < desde:
        raise RangoInvalido(
            "«Desde» no puede ser posterior a «Hasta».", {"desde": "Rango inválido"}
        )
    dias = (hasta - desde).days + 1
    if dias > MAX_DIAS_RANGO:
        raise RangoInvalido(
            f"El rango no puede superar {MAX_DIAS_RANGO} días.", {"hasta": "Rango demasiado largo"}
        )
    return dias


def validar_rango_y_agrupacion(
    desde: date, hasta: date, agrupar_por: str | Sequence[str] | None = None
) -> tuple[str, ...]:
    """Valida el rango (máx. 366 días) y la agrupación (máx. 2 dimensiones de la lista blanca)
    y devuelve las dimensiones ya limpias."""
    validar_rango(desde, hasta)
    return validar_agrupacion(agrupar_por)

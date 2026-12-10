"""Reglas puras de los reportes de P11 [API 14], [MD 2.10], [guía P11 §2 y §2B].

Sin base de datos ni HTTP: reciben filas de los puertos (`puertos.py`) y devuelven
cifras. Todo monto va en `Decimal` (nunca `float`) y toda división está protegida
(CL-01): un denominador cero da `None` (o `0` en la proyección), nunca una excepción.

Redondeo: se suma exacto y se redondea **solo al presentar**, mitad hacia arriba
(`ROUND_HALF_UP`), montos y porcentajes a 2 decimales. Así un total nunca acumula
errores de redondeo de sus partes.

Cada regla que puede cambiar con el cliente está en una función o constante con
nombre (D3, denominadores, conceptos de paciente) para ajustarla en un solo sitio.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sgda.modulos.reportes.puertos import (
    ConteoEntrega,
    EnvioReporte,
    LiquidacionPeriodo,
    PeticionReporte,
    ValorServido,
    VigenciaPresupuestal,
)

CERO = Decimal("0")
CIEN = Decimal("100")
CUANTO_MONTO = Decimal("0.01")
CUANTO_PORCENTAJE = Decimal("0.01")

# Peticiones que no entran al indicador de oportunidad (se anularon antes de servir).
ESTADOS_PETICION_EXCLUIDOS = frozenset({"cancelada"})
# Conceptos que cuentan como «valor del día» del paciente para la ración (MD 2.10
# reporte 5). Residentes, internos y médicos quedan fuera. Pendiente de confirmar.
CONCEPTOS_PACIENTE = frozenset({"dieta", "adicional"})
# Conceptos del reporte «Residentes e internos por día y comida» (MD 2.10 reporte 4).
CONCEPTOS_RESIDENTES = frozenset({"residente", "interno"})


# --- Aritmética segura -------------------------------------------------------------


def redondear_monto(valor: Decimal) -> Decimal:
    return valor.quantize(CUANTO_MONTO, rounding=ROUND_HALF_UP)


def dividir(numerador: Decimal | int, denominador: Decimal | int) -> Decimal | None:
    """Cociente exacto en `Decimal`; `None` si el denominador es cero (CL-01)."""
    denominador = Decimal(denominador)
    if denominador == 0:
        return None
    return Decimal(numerador) / denominador


def porcentaje(parte: int | Decimal, total: int | Decimal) -> Decimal | None:
    """`parte / total × 100` redondeado a 2 decimales; `None` si `total` es cero."""
    cociente = dividir(parte, total)
    if cociente is None:
        return None
    return (cociente * CIEN).quantize(CUANTO_PORCENTAJE, rounding=ROUND_HALF_UP)


def dias_del_rango(desde: date, hasta: date) -> int:
    """Días de `desde` a `hasta`, ambos incluidos (una sola fecha = 1)."""
    return max((hasta - desde).days + 1, 0)


def dias_transcurridos(desde: date, hasta: date, hoy: date) -> int:
    """Días del rango ya vividos hasta `hoy` incluido. 0 si el rango empieza después
    de hoy; el total del rango si ya terminó."""
    if hoy < desde:
        return 0
    return dias_del_rango(desde, min(hasta, hoy))


# --- Oportunidad de peticiones extra (D3, CL-04, S-16) ----------------------------


def referencia_oportunidad(peticion: PeticionReporte) -> datetime:
    """Desde cuándo corre el plazo (D3): `ahora` → `registrada_en`; `franja`/`hora`
    → `hora_entrega` (el inicio de la franja o la hora pedida). Si una programada no
    trae `hora_entrega`, se usa `registrada_en` (no debería pasar: es NOT NULL)."""
    if peticion.entrega_tipo == "ahora" or peticion.hora_entrega is None:
        return peticion.registrada_en
    return peticion.hora_entrega


def enviada_a_tiempo(
    peticion: PeticionReporte, confirmado_en: datetime | None, plazo_min: int
) -> bool:
    """D3: a tiempo si `confirmado_en <= referencia + plazo`. Sin confirmación no está
    a tiempo. Confirmar antes de la hora pedida también cuenta como a tiempo."""
    if confirmado_en is None:
        return False
    return confirmado_en <= referencia_oportunidad(peticion) + timedelta(minutes=plazo_min)


@dataclass(frozen=True)
class Oportunidad:
    plazo_min: int
    registradas: int  # sin las canceladas: denominador del indicador
    enviadas: int
    a_tiempo: int
    fuera_de_plazo: int
    sin_enviar: int
    porcentaje: Decimal | None  # a_tiempo / registradas; None si no hay ninguna


def oportunidad_peticiones(
    peticiones: Iterable[PeticionReporte],
    confirmaciones: dict[int, datetime | None],
    plazo_min: int,
) -> Oportunidad:
    """Indicador de oportunidad (MD 2.10 reporte 9). `confirmaciones` va de `envio_id`
    a `confirmado_en`. Denominador: peticiones no canceladas (una no enviada, no
    elaborada o no entregada cuenta en contra)."""
    registradas = enviadas = a_tiempo = 0
    for peticion in peticiones:
        if peticion.estado in ESTADOS_PETICION_EXCLUIDOS:
            continue
        registradas += 1
        confirmado = (
            confirmaciones.get(peticion.envio_id) if peticion.envio_id is not None else None
        )
        if confirmado is None:
            continue
        enviadas += 1
        if enviada_a_tiempo(peticion, confirmado, plazo_min):
            a_tiempo += 1
    return Oportunidad(
        plazo_min=plazo_min,
        registradas=registradas,
        enviadas=enviadas,
        a_tiempo=a_tiempo,
        fuera_de_plazo=enviadas - a_tiempo,
        sin_enviar=registradas - enviadas,
        porcentaje=porcentaje(a_tiempo, registradas),
    )


def peticiones_por_servicio_y_producto(
    peticiones: Iterable[PeticionReporte],
) -> list[dict]:
    """Cantidad pedida por servicio y producto, sin las canceladas. Orden estable."""
    cuenta: dict[tuple[int, int], int] = defaultdict(int)
    nombres: dict[tuple[int, int], tuple[str | None, str | None]] = {}
    for p in peticiones:
        if p.estado in ESTADOS_PETICION_EXCLUIDOS:
            continue
        cuenta[(p.servicio_id, p.menu_dieta_id)] += p.cantidad
        nombres.setdefault((p.servicio_id, p.menu_dieta_id), (p.servicio_nombre, p.producto_nombre))
    return [
        {
            "servicio_id": s,
            "servicio": nombres[(s, m)][0],
            "menu_dieta_id": m,
            "producto": nombres[(s, m)][1],
            "cantidad": c,
        }
        for (s, m), c in sorted(cuenta.items())
    ]


# --- Cumplimiento y tardanza de envíos (P5) ---------------------------------------


def minutos_tarde(envio: EnvioReporte) -> Decimal | None:
    """Minutos después del límite (0 si llegó a tiempo); `None` sin confirmar o sin
    límite."""
    if envio.confirmado_en is None or envio.limite_en is None:
        return None
    segundos = Decimal((envio.confirmado_en - envio.limite_en).total_seconds())
    return max(segundos / Decimal(60), CERO)


def cumplimiento_envios(envios: Iterable[EnvioReporte]) -> list[dict]:
    """Por servicio y franja: total, a tiempo, tarde, sin confirmar, % de cumplimiento
    (a tiempo / total) y tardanza promedio de los que llegaron tarde (minutos)."""
    grupos: dict[tuple[int, int], list[EnvioReporte]] = defaultdict(list)
    for envio in envios:
        grupos[(envio.servicio_id, envio.franja_id)].append(envio)

    filas = []
    for (servicio_id, franja_id), del_grupo in sorted(grupos.items()):
        tardanzas = [minutos_tarde(e) for e in del_grupo]
        confirmados = [t for t in tardanzas if t is not None]
        tarde = [t for t in confirmados if t > 0]
        a_tiempo = len(confirmados) - len(tarde)
        sin_confirmar = sum(1 for e in del_grupo if e.confirmado_en is None)
        promedio = dividir(sum(tarde, CERO), len(tarde))
        filas.append(
            {
                "servicio_id": servicio_id,
                "servicio": del_grupo[0].servicio_nombre,
                "franja_id": franja_id,
                "franja": del_grupo[0].franja_nombre,
                "total": len(del_grupo),
                "a_tiempo": a_tiempo,
                "tarde": len(tarde),
                "sin_confirmar": sin_confirmar,
                "porcentaje_cumplimiento": porcentaje(a_tiempo, len(del_grupo)),
                "tardanza_promedio_min": None if promedio is None else redondear_monto(promedio),
            }
        )
    return filas


def entregas_fallidas_por_tipo(conteos: Iterable[ConteoEntrega]) -> dict[str, int]:
    """No elaboradas y no entregadas del rango (siempre con las dos claves)."""
    total = {"no_elaborada": 0, "no_entregada": 0}
    for conteo in conteos:
        total[conteo.estado] = total.get(conteo.estado, 0) + conteo.cantidad
    return total


# --- Consumo (MD 2.10 reportes 2 a 6) ---------------------------------------------


def _sumar(filas: Iterable[ValorServido], clave) -> dict:
    acumulado: dict = defaultdict(lambda: [0, CERO])
    for fila in filas:
        celda = acumulado[clave(fila)]
        celda[0] += fila.cantidad
        celda[1] += fila.total
    return acumulado


def _ordenable(valor):
    """Ordena con `None` al final (adicionales sin franja, filas sin servicio)."""
    return (valor is None, valor if valor is not None else 0)


def totales_diarios(valores: Iterable[ValorServido]) -> list[dict]:
    """Por día y tiempo de comida: cantidad y valor, más el total del día."""
    por_dia: dict[date, dict] = defaultdict(lambda: defaultdict(lambda: [0, CERO]))
    for v in valores:
        celda = por_dia[v.fecha][v.franja_id]
        celda[0] += v.cantidad
        celda[1] += v.total
    filas = []
    for fecha in sorted(por_dia):
        franjas = por_dia[fecha]
        filas.append(
            {
                "fecha": fecha,
                "por_franja": [
                    {"franja_id": f, "cantidad": c, "valor": redondear_monto(t)}
                    for f, (c, t) in sorted(franjas.items(), key=lambda kv: _ordenable(kv[0]))
                ],
                "valor": redondear_monto(sum((t for _, t in franjas.values()), CERO)),
            }
        )
    return filas


def promedio_diario_por_franja(valores: list[ValorServido], dias: int) -> list[dict]:
    """Promedio diario de cada tiempo de comida: total del rango ÷ `dias`. Con
    `dias == 0` el promedio es `None` (CL-01)."""
    sumas = _sumar(valores, lambda v: v.franja_id)
    filas = []
    for franja_id, (cantidad, total) in sorted(sumas.items(), key=lambda kv: _ordenable(kv[0])):
        prom_valor = dividir(total, dias)
        prom_cantidad = dividir(cantidad, dias)
        filas.append(
            {
                "franja_id": franja_id,
                "cantidad_promedio": None
                if prom_cantidad is None
                else redondear_monto(prom_cantidad),
                "valor_promedio": None if prom_valor is None else redondear_monto(prom_valor),
            }
        )
    return filas


def agrupar_consumo(valores: Iterable[ValorServido], dimension: str) -> list[dict]:
    """Cantidad y valor por `servicio_id` (piso, con su nombre en `servicio`) o `area`."""
    valores = list(valores)
    sumas = _sumar(valores, lambda v: getattr(v, dimension))
    nombres = {v.servicio_id: v.servicio_nombre for v in valores}
    filas = []
    for clave, (c, t) in sorted(sumas.items(), key=lambda kv: _ordenable(kv[0])):
        fila = {dimension: clave, "cantidad": c, "valor": redondear_monto(t)}
        if dimension == "servicio_id":
            fila["servicio"] = nombres.get(clave)
        filas.append(fila)
    return filas


def residentes_por_dia_y_comida(valores: Iterable[ValorServido]) -> list[dict]:
    """Residentes e internos por día, comida y concepto, con su impuesto."""
    acumulado: dict = defaultdict(lambda: [0, CERO, CERO, CERO])
    for v in valores:
        if v.concepto not in CONCEPTOS_RESIDENTES:
            continue
        celda = acumulado[(v.fecha, v.franja_id, v.concepto)]
        celda[0] += v.cantidad
        celda[1] += v.subtotal
        celda[2] += v.impuesto
        celda[3] += v.total
    return [
        {
            "fecha": fecha,
            "franja_id": franja_id,
            "concepto": concepto,
            "cantidad": c,
            "subtotal": redondear_monto(s),
            "impuesto": redondear_monto(i),
            "valor": redondear_monto(t),
        }
        for (fecha, franja_id, concepto), (c, s, i, t) in sorted(
            acumulado.items(), key=lambda kv: (kv[0][0], _ordenable(kv[0][1]), kv[0][2])
        )
    ]


def costo_racion_paciente_dia(
    valores: Iterable[ValorServido], camas_por_dia: dict[date, int], desde: date, hasta: date
) -> list[dict]:
    """Por cada día del rango: valor de lo servido a pacientes ÷ camas ocupadas del
    censo. Día sin censo o con 0 camas → `costo = None` y `camas_ocupadas = 0`
    (CL-01). Los días se listan todos, haya o no consumo."""
    valor_dia: dict[date, Decimal] = defaultdict(lambda: CERO)
    for v in valores:
        if v.concepto in CONCEPTOS_PACIENTE:
            valor_dia[v.fecha] += v.total
    filas = []
    for i in range(dias_del_rango(desde, hasta)):
        fecha = desde + timedelta(days=i)
        camas = camas_por_dia.get(fecha, 0)
        costo = dividir(valor_dia[fecha], camas)
        filas.append(
            {
                "fecha": fecha,
                "valor": redondear_monto(valor_dia[fecha]),
                "camas_ocupadas": camas,
                "costo": None if costo is None else redondear_monto(costo),
            }
        )
    return filas


@dataclass(frozen=True)
class Proyeccion:
    total_a_la_fecha: Decimal
    dias_transcurridos: int
    dias_del_mes: int
    promedio_por_dia: Decimal
    proyeccion_mes: Decimal


def proyeccion_mes(
    valores: Iterable[ValorServido], desde: date, hasta: date, hoy: date
) -> Proyeccion:
    """MD 2.10 reporte 6: total a la fecha, promedio por día y total si se mantiene el
    ritmo. El «mes» es el rango pedido (el periodo o `desde`..`hasta`). Sin días
    transcurridos → promedio y proyección `0` (CL-01)."""
    transcurridos = dias_transcurridos(desde, hasta, hoy)
    total = sum((v.total for v in valores if v.fecha <= hoy), CERO)
    promedio = dividir(total, transcurridos)
    if promedio is None:
        promedio = CERO
    dias = dias_del_rango(desde, hasta)
    return Proyeccion(
        total_a_la_fecha=redondear_monto(total),
        dias_transcurridos=transcurridos,
        dias_del_mes=dias,
        promedio_por_dia=redondear_monto(promedio),
        proyeccion_mes=redondear_monto(promedio * dias),
    )


# --- Presupuesto (MD 2.10 reporte 7, CL-05) ---------------------------------------


def ejecutado_por_anio(liquidaciones: Iterable[LiquidacionPeriodo]) -> dict[int, Decimal]:
    """Suma por año de la liquidación de cada periodo: la `final` si existe, si no la
    `provisional`. Un periodo con las dos se cuenta una sola vez (CL-05)."""
    por_periodo: dict[int, LiquidacionPeriodo] = {}
    for liq in liquidaciones:
        previa = por_periodo.get(liq.periodo_id)
        if previa is None or (previa.tipo != "final" and liq.tipo == "final"):
            por_periodo[liq.periodo_id] = liq
    anios: dict[int, Decimal] = defaultdict(lambda: CERO)
    for liq in por_periodo.values():
        anios[liq.anio] += liq.total
    return dict(anios)


def ejecucion_presupuesto(
    vigencias: Iterable[VigenciaPresupuestal], liquidaciones: Iterable[LiquidacionPeriodo]
) -> list[dict]:
    """Por vigencia anual: valor, ejecutado, saldo (`valor - ejecutado`, puede ser
    negativo si se pasó) y % ejecutado (`None` si la vigencia vale 0)."""
    ejecutado = ejecutado_por_anio(liquidaciones)
    filas = []
    for vigencia in sorted(vigencias, key=lambda v: v.anio):
        usado = ejecutado.get(vigencia.anio, CERO)
        filas.append(
            {
                "anio": vigencia.anio,
                "valor": redondear_monto(vigencia.valor),
                "ejecutado": redondear_monto(usado),
                "saldo": redondear_monto(vigencia.valor - usado),
                "porcentaje_ejecutado": porcentaje(usado, vigencia.valor),
            }
        )
    return filas


# --- Fotos guardadas en `reporte` (CL-06, D6, D8) ---------------------------------

# Momento de una foto, guardado en `reporte.datos["momento"]`.
MOMENTO_ACTUAL = "actual"  # periodo abierto: se recalcula al consultarlo (D6)
MOMENTO_CIERRE = "cierre"  # evento `periodo_cerrado`
MOMENTO_APROBACION = "aprobacion"  # evento `periodo_aprobado`: final e inmutable

# Estado del periodo en el que consultar el desempeño refresca la foto vigente (D6).
ESTADOS_FOTO_ACTUAL = frozenset({"abierto"})

OMITIR = "omitir"
INSERTAR = "insertar"
ACTUALIZAR = "actualizar"


def accion_foto(momentos_existentes: Iterable[str], momento: str) -> str:
    """Qué hacer al pedir una foto de `momento`, dadas las fotos ya guardadas del
    mismo `(periodo_id, tipo)`:

    - Con foto de aprobación, nada cambia: el periodo aprobado es inmutable.
    - Aprobación: se inserta (y las demás dejan de ser vigentes).
    - Cierre: se inserta si no hay otra de cierre; si ya la hay, es una re-entrega
      del evento y no se duplica.
    - Actual: solo antes del cierre; se actualiza la que haya (una por periodo, no
      crece con cada consulta) o se inserta la primera.
    """
    existentes = set(momentos_existentes)
    if MOMENTO_APROBACION in existentes:
        return OMITIR
    if momento == MOMENTO_APROBACION:
        return INSERTAR
    if momento == MOMENTO_CIERRE:
        return OMITIR if MOMENTO_CIERRE in existentes else INSERTAR
    if momento == MOMENTO_ACTUAL:
        if MOMENTO_CIERRE in existentes:
            return OMITIR
        return ACTUALIZAR if MOMENTO_ACTUAL in existentes else INSERTAR
    raise ValueError(f"momento de foto desconocido: {momento!r}")

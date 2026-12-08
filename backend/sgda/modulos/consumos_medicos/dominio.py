"""Reglas de negocio puras de `consumos_medicos` (sin BD ni HTTP) [MD 10], [MD 11], [API 11].

Los supuestos por confirmar (S-01, S-02, S-06, S-07, S-08, S-40, S-41) viven aquí como
constantes y funciones con nombre explícito para facilitar cambios cuando el cliente
responda [LT 13.7].
"""

from __future__ import annotations

import unicodedata
from collections.abc import Collection, Mapping, Sequence
from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from sgda.core.errores import DatosInvalidos

_ZONA_BOGOTA = ZoneInfo("America/Bogota")

# --- Supuestos configurables [SUP S-01, S-06, S-40, S-41] -----------------------

# S-01: el cupo de días hábiles y las fechas especiales de fin de semana/festivo se suman.
FECHAS_ESPECIALES_SE_SUMAN_AL_CUPO: bool = True

# S-40 (D1): sin convenio vigente, hotelería debe indicar explícitamente `menu_dieta_id`.
EXIGIR_MENU_SIN_CONVENIO: bool = True

# S-41 (D3): tolerancia en minutos fuera de `[desde, hasta]` al asignar franja de
# marcación biométrica. En 0, toda marcación fuera de horario queda con `franja_id = NULL`
# para revisión/novedad `diferencia_biometrico` en cierre (P9).
TOLERANCIA_MARCACION_MIN: int = 0

# S-06: raíz textual para identificar variantes vegetarianas en el catálogo `menu_medico`.
RAIZ_MENU_VEGETARIANO: str = "vegetarian"

# --- Valores permitidos [MD 11] -------------------------------------------------

ESTADOS_CONVENIO = frozenset({"dentro", "sin_convenio", "sobre_limite", "fuera_de_fecha"})
ORIGENES_COMIDA = frozenset({"sistema", "contingencia"})
APLICA_A_MEDICOS = frozenset({"medicos", "ambos"})
CATEGORIA_MENU_MEDICO = "menu_medico"


# --- Helpers puros --------------------------------------------------------------


def _normalizar_texto(valor: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", valor.strip())
    sin_marcas = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return sin_marcas.lower()


def _es_menu_vegetariano(item: Mapping[str, Any]) -> bool:
    nombre = str(item.get("nombre") or "")
    return RAIZ_MENU_VEGETARIANO in _normalizar_texto(nombre)


def _a_hora(valor: time | str) -> time:
    if isinstance(valor, time):
        return valor
    texto = valor.strip()
    partes = texto.split(":")
    if len(partes) == 2:
        return time(int(partes[0]), int(partes[1]))
    if len(partes) == 3:
        return time(int(partes[0]), int(partes[1]), int(partes[2]))
    raise ValueError(f"Hora no válida: {valor!r}")


def _a_segundos(hora: time) -> float:
    return hora.hour * 3600 + hora.minute * 60 + hora.second + hora.microsecond / 1_000_000


def _validar_mes_convenio(fecha: date, convenio: Mapping[str, Any]) -> None:
    mes_conv = convenio.get("mes")
    if mes_conv is None:
        return
    if isinstance(mes_conv, datetime):
        mes_date = mes_conv.date()
    elif isinstance(mes_conv, date):
        mes_date = mes_conv
    elif isinstance(mes_conv, str):
        partes = mes_conv.strip().split("-")
        if len(partes) >= 2:
            mes_date = date(int(partes[0]), int(partes[1]), 1)
        else:
            raise ValueError(f"Mes de convenio no válido: {mes_conv!r}")
    else:
        raise ValueError(f"Mes de convenio no válido: {mes_conv!r}")

    if (mes_date.year, mes_date.month) != (fecha.year, fecha.month):
        raise ValueError(
            f"El convenio del mes {mes_date.year:04d}-{mes_date.month:02d} "
            f"no corresponde a la fecha {fecha.isoformat()}."
        )


# --- Reglas de franja y calendario [MD 6], [MD 10], [SUP S-07, S-08] ------------


def es_franja_de_medicos(franja: Mapping[str, Any] | None) -> bool:
    """Verdadero si la franja es normal, está activa y aplica a médicos (`medicos` o `ambos`)
    [CL-07, S-08]."""
    if franja is None:
        return False
    if franja.get("tipo", "normal") != "normal":
        return False
    if not franja.get("activa", True):
        return False
    return franja.get("aplica_a") in APLICA_A_MEDICOS


def exigir_franja_de_medicos(franja: Mapping[str, Any] | None, *, campo: str = "franja_id") -> None:
    """Exige que la franja sea normal, activa y aplicable a médicos [CL-07, S-08]."""
    if not es_franja_de_medicos(franja):
        raise DatosInvalidos({campo: "La franja seleccionada no aplica a comidas de médicos."})


def es_dia_habil(fecha: date, festivos: Collection[date]) -> bool:
    """Verdadero si `fecha` es lunes a viernes y no está en `festivos` activos [MD 10, S-07]."""
    return fecha.weekday() < 5 and fecha not in festivos


# --- Evaluación frente al convenio [API 11], [MD 10], [CL-01, S-01..S-03] --------


def evaluar_estado_convenio(
    fecha: date,
    franja_id: int,
    convenio: Mapping[str, Any] | None,
    es_habil: bool,
    usadas_habiles_mes: int,
) -> tuple[str, int | None]:
    """Evalúa `(estado_convenio, convenio_id)` para una comida de médico [CL-01].

    - Sin convenio del mes o convenio `terminado` → `("sin_convenio", None)`.
    - Si `convenio["mes"]` viene informado y no coincide con `(fecha.year, fecha.month)`,
      lanza `ValueError`.
    - Día hábil: `usadas_habiles_mes < cupo` → `"dentro"`; si no → `"sobre_limite"`.
    - Sábado, domingo o festivo: si `(fecha, franja_id)` no está en `fechas_especiales`
      → `"fuera_de_fecha"`; si sí está: `"dentro"` cuando `FECHAS_ESPECIALES_SE_SUMAN_AL_CUPO`
      es `True` (S-01), o verifica `usadas_habiles_mes < cupo` cuando es `False`.
    """
    if convenio is None:
        return ("sin_convenio", None)

    _validar_mes_convenio(fecha, convenio)

    if convenio.get("estado") != "vigente":
        return ("sin_convenio", None)

    convenio_id = int(convenio["id"])
    cupos: Mapping[int, int] = convenio.get("cupos") or {}
    cupo = int(cupos.get(franja_id, 0))

    if es_habil:
        if usadas_habiles_mes < cupo:
            return ("dentro", convenio_id)
        return ("sobre_limite", convenio_id)

    fechas_especiales = {(f, int(fid)) for f, fid in (convenio.get("fechas_especiales") or ())}
    if (fecha, franja_id) not in fechas_especiales:
        return ("fuera_de_fecha", convenio_id)

    if FECHAS_ESPECIALES_SE_SUMAN_AL_CUPO:
        return ("dentro", convenio_id)
    if usadas_habiles_mes < cupo:
        return ("dentro", convenio_id)
    return ("sobre_limite", convenio_id)


# --- Resolución del menú [API 11], [CL-06, S-06, S-40] --------------------------


def _menu_es_valido(item: Mapping[str, Any]) -> bool:
    return (
        item.get("categoria") == CATEGORIA_MENU_MEDICO
        and not item.get("sin_servicio", False)
        and bool(item.get("activo", True))
    )


def resolver_menu_comida(
    menu_enviado: Mapping[str, Any] | None,
    franja: Mapping[str, Any],
    convenio: Mapping[str, Any] | None,
    catalogo_medicos_franja: Sequence[Mapping[str, Any]],
    *,
    campo: str = "menu_dieta_id",
) -> tuple[int, bool]:
    """Resuelve `(menu_dieta_id, menu_de_convenio)` para una comida de médico [CL-06].

    - Valida que `franja` sea normal, activa y aplique a médicos (CL-07).
    - Si `menu_enviado` viene informado: exige `categoria == 'menu_medico'`, `activo=True`,
      `sin_servicio=False` y pertenencia a `catalogo_medicos_franja`; devuelve
      `(menu_enviado["id"], False)`.
    - Si `menu_enviado` es `None`:
      - Sin convenio vigente y `EXIGIR_MENU_SIN_CONVENIO` (S-40): lanza `DatosInvalidos`.
      - Con convenio vigente: elige el ítem `menu_medico` activo de la franja acorde a
        `convenio["tipo_menu"]` (`vegetariano` si existe variante vegetariana en la franja,
        si no cae al menú normal de esa franja; S-06) y devuelve `(id, True)`.
    """
    exigir_franja_de_medicos(franja)

    disponibles = [item for item in catalogo_medicos_franja if _menu_es_valido(item)]

    if menu_enviado is not None:
        if not _menu_es_valido(menu_enviado):
            raise DatosInvalidos(
                {campo: "El ítem seleccionado no corresponde a un menú de médicos activo."}
            )
        menu_id = int(menu_enviado["id"])
        ids_disponibles = {int(item["id"]) for item in disponibles}
        if menu_id not in ids_disponibles:
            raise DatosInvalidos(
                {campo: "El menú seleccionado no está disponible en la franja indicada."}
            )
        return (menu_id, False)

    convenio_vigente = convenio is not None and convenio.get("estado") == "vigente"
    if not convenio_vigente:
        if EXIGIR_MENU_SIN_CONVENIO:
            raise DatosInvalidos(
                {
                    campo: (
                        "El médico no tiene convenio vigente en este mes; indique el menú servido."
                    )
                }
            )
        normales = [item for item in disponibles if not _es_menu_vegetariano(item)]
        if len(normales) != 1:
            raise DatosInvalidos(
                {campo: "No se pudo determinar un menú por defecto para esta franja; indíquelo."}
            )
        return (int(normales[0]["id"]), False)

    tipo_menu = convenio.get("tipo_menu") or "normal"
    vegetarianos = [item for item in disponibles if _es_menu_vegetariano(item)]
    normales = [item for item in disponibles if not _es_menu_vegetariano(item)]

    if tipo_menu == "vegetariano":
        candidatos = vegetarianos if vegetarianos else normales
    else:
        candidatos = normales

    if not candidatos:
        raise DatosInvalidos(
            {campo: "No hay un menú de médicos configurado para la franja indicada."}
        )
    if len(candidatos) > 1:
        raise DatosInvalidos(
            {
                campo: (
                    "Hay más de un menú de médicos posible para esta franja; "
                    "seleccione el menú explícitamente."
                )
            }
        )
    return (int(candidatos[0]["id"]), True)


# --- Asignación de franja a marcación biométrica [CL-04, CL-07, S-08, S-41] -----


def franja_de_marcacion(
    instante_local: datetime | time,
    franjas_medicos: Sequence[Mapping[str, Any]],
    *,
    tolerancia_min: int = TOLERANCIA_MARCACION_MIN,
) -> int | None:
    """Determina la `franja_id` de médicos correspondiente a la hora local de marcación.

    - Si `instante_local` es un `datetime` con zona horaria (`tzinfo is not None`), lo
      convierte primero a hora local de Colombia (`America/Bogota`).
    - Ignora franjas que no aplican a médicos, intermedias o inactivas (CL-07, S-08).
    - Coincidencia exacta dentro de `[desde, hasta]`; si no coincide y `tolerancia_min > 0`,
      evalúa `[desde - tolerancia, hasta + tolerancia]` eligiendo el borde más cercano.
    - Si queda fuera de todas las franjas, devuelve `None` (CL-04, S-41).
    """
    if isinstance(instante_local, datetime):
        if instante_local.tzinfo is not None:
            hora = instante_local.astimezone(_ZONA_BOGOTA).time()
        else:
            hora = instante_local.time()
    else:
        hora = instante_local
    seg_hora = _a_segundos(hora)

    candidatas: list[tuple[float, float, int, int]] = []
    for franja in franjas_medicos:
        if not es_franja_de_medicos(franja):
            continue
        desde_raw = franja.get("desde")
        hasta_raw = franja.get("hasta")
        if desde_raw is None or hasta_raw is None:
            continue
        seg_desde = _a_segundos(_a_hora(desde_raw))
        seg_hasta = _a_segundos(_a_hora(hasta_raw))
        orden = int(franja.get("orden", 0))
        fid = int(franja["id"])
        candidatas.append((seg_desde, seg_hasta, orden, fid))

    # Orden determinista por hora de inicio, orden y id.
    candidatas.sort(key=lambda item: (item[0], item[2], item[3]))

    for seg_desde, seg_hasta, _orden, fid in candidatas:
        if seg_desde <= seg_hora <= seg_hasta:
            return fid

    if tolerancia_min <= 0:
        return None

    tol_seg = tolerancia_min * 60.0
    mejor: tuple[float, int, int] | None = None
    for seg_desde, seg_hasta, orden, fid in candidatas:
        if seg_desde - tol_seg <= seg_hora <= seg_hasta + tol_seg:
            distancia = seg_desde - seg_hora if seg_hora < seg_desde else seg_hora - seg_hasta
            clave = (distancia, orden, fid)
            if mejor is None or clave < mejor:
                mejor = clave
    return mejor[2] if mejor is not None else None


# --- Recálculo determinista de un mes [CL-05] -----------------------------------


def recalcular_estados_mes(
    comidas_ordenadas: Sequence[Mapping[str, Any]],
    convenio: Mapping[str, Any] | None,
    festivos: Collection[date],
    *,
    usadas_iniciales: Mapping[int, int] | None = None,
) -> list[tuple[int, str, int | None]]:
    """Recalcula `(comida_id, estado_convenio, convenio_id)` para todas las comidas de un
    médico en un mes en orden determinista `(fecha ASC, id ASC)` [CL-05].

    `usadas_iniciales` permite inyectar cupos ya consumidos en subperiodos `aprobado` del
    mismo mes (p. ej. quincenas aprobadas) para no perder ese consumo al recalcular solo
    las comidas en periodos abiertos o en revisión.
    """
    ordenadas = sorted(comidas_ordenadas, key=lambda c: (c["fecha"], int(c["id"])))
    usadas_por_franja: dict[int, int] = {
        int(fid): int(cant) for fid, cant in (usadas_iniciales or {}).items()
    }
    resultado: list[tuple[int, str, int | None]] = []

    for comida in ordenadas:
        comida_id = int(comida["id"])
        fecha: date = comida["fecha"]
        franja_id = int(comida["franja_id"])
        habil = es_dia_habil(fecha, festivos)
        usadas = usadas_por_franja.get(franja_id, 0)

        estado, convenio_id = evaluar_estado_convenio(
            fecha=fecha,
            franja_id=franja_id,
            convenio=convenio,
            es_habil=habil,
            usadas_habiles_mes=usadas,
        )
        if habil or (not FECHAS_ESPECIALES_SE_SUMAN_AL_CUPO and estado == "dentro"):
            usadas_por_franja[franja_id] = usadas + 1

        resultado.append((comida_id, estado, convenio_id))

    return resultado

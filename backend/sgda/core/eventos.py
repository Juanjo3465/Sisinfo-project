"""Eventos asíncronos [LT 6], [LT 8.2], [API 17], [guía B1 T11].

Un caso de uso **publica** un evento en la misma transacción que lo causó
(`publicar`); si la transacción se revierte, el evento tampoco queda. El trabajador
(T13) lo entrega después del commit a los manejadores registrados con `@al(...)`.

Mecanismo (igual que los trabajos, [LT 8.2]):

- `reclamar` toma UN evento con `SELECT ... FOR UPDATE SKIP LOCKED` y lo marca
  `en_proceso` en una transacción **corta** que confirma antes de ejecutar nada (no
  se retiene el bloqueo durante los manejadores). También retoma `en_proceso` con
  préstamo vencido (el trabajador murió).
- Cada manejador corre en **su propia transacción** y, en esa misma transacción, se
  anota como hecho en `manejadores_hechos`: si falla, su efecto y la marca se
  revierten juntos, y el reintento corre **solo** los manejadores que faltan.
- Un evento sin manejadores se marca `terminado` (con aviso), no queda pendiente
  para siempre.
- Fallos: espera creciente con tope; al llegar a `MAX_INTENTOS` queda `fallido`.

Reglas para los manejadores:

- **Idempotentes**: con préstamo vencido o reintentos, un manejador puede correr dos
  veces; recibir el mismo evento dos veces no puede producir efecto doble [LT 6 r4].
- **Sin orden garantizado**: con SKIP LOCKED y varios trabajadores no hay orden entre
  eventos; un manejador no debe depender de que `x_creado` llegue antes que
  `x_modificado`.

Retención: los `terminado` los depura `depurar_tecnicas` (T14); los `fallido` se
conservan para revisión [guía B1 T14].
"""

from __future__ import annotations

import logging
import random
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from sgda.core.db import FabricaSesion
from sgda.core.modelos import EventoPendiente
from sgda.core.tiempo import ahora_utc

_log = logging.getLogger("sgda.eventos")

PRESTAMO = timedelta(minutes=2)
MAX_INTENTOS = 5
ESPERA_MAX = timedelta(minutes=5)


class Evento:
    """Catálogo de eventos [API 17]. Nadie escribe el nombre a mano; `publicar`
    rechaza cualquier nombre que no esté aquí (no solo los mal escritos)."""

    VERSION_PUBLICADA = "version_publicada"
    VERSION_RETIRADA = "version_retirada"
    VERSION_DEFINITIVA = "version_definitiva"
    PETICION_REGISTRADA = "peticion_registrada"
    PETICION_MODIFICADA = "peticion_modificada"
    PETICION_CANCELADA = "peticion_cancelada"
    ENVIO_CONFIRMADO = "envio_confirmado"
    DIETA_CANCELADA = "dieta_cancelada"
    ENTREGA_MARCADA = "entrega_marcada"
    LIMITE_ENVIO_PASADO = "limite_envio_pasado"
    DATOS_TARDIOS_INCLUIDOS = "datos_tardios_incluidos"
    COMIDA_REGISTRADA = "comida_registrada"
    COMIDA_MODIFICADA = "comida_modificada"
    CARGA_APLICADA = "carga_aplicada"
    CONVENIO_ACTUALIZADO = "convenio_actualizado"
    NOVEDAD_RESUELTA = "novedad_resuelta"
    AJUSTE_REGISTRADO = "ajuste_registrado"
    PERIODO_CERRADO = "periodo_cerrado"
    PERIODO_APROBADO = "periodo_aprobado"
    CONTRASENA_SOLICITADA = "contrasena_solicitada"
    USUARIO_CREADO = "usuario_creado"


CATALOGO: frozenset[str] = frozenset(
    v for k, v in vars(Evento).items() if not k.startswith("_") and isinstance(v, str)
)

# Claves de `datos` que esperan un instante/fecha o mes en texto ISO.
_CLAVES_FECHA = frozenset({"fecha", "desde", "hasta", "mes"})
_MAX_TEXTO = 100


class EventoInvalido(ValueError):
    """Un `publicar` mal formado: es un error de programación, no de dominio."""


# --- Registro de manejadores ----------------------------------------------------

_Manejador = Callable[[Any, dict], None]
_manejadores: dict[str, list[tuple[str, _Manejador]]] = {}


def al(nombre: str) -> Callable[[_Manejador], _Manejador]:
    """Registra un manejador para un evento [LT 6]. El nombre del manejador
    (módulo + función) sirve para no repetirlo si otro del mismo evento falla."""
    if nombre not in CATALOGO:
        raise EventoInvalido(f"evento fuera del catálogo: {nombre!r}")

    def decorador(funcion: _Manejador) -> _Manejador:
        clave = f"{funcion.__module__}.{funcion.__qualname__}"
        _manejadores.setdefault(nombre, []).append((clave, funcion))
        return funcion

    return decorador


def manejadores_de(nombre: str) -> list[tuple[str, _Manejador]]:
    return list(_manejadores.get(nombre, []))


# --- Publicar [LT 6 regla 3] ----------------------------------------------------


def _valida_valor(clave: str, valor: Any) -> bool:
    if isinstance(valor, bool):  # una bandera, con cualquier nombre
        return True
    if clave.endswith("_id"):
        return isinstance(valor, int)
    if clave.endswith("_ids"):
        return isinstance(valor, list) and all(isinstance(x, int) for x in valor)
    if clave in _CLAVES_FECHA:
        return isinstance(valor, str) and 0 < len(valor) <= _MAX_TEXTO
    return False


def _validar_datos(datos: dict) -> None:
    """Solo identificadores y valores simples [LT 6 regla 2]. Se rechazan textos
    largos, diccionarios anidados, float y Decimal: por la **forma**, no solo por el
    nombre. Claves permitidas: `*_id` (int), `*_ids` (lista de int), `fecha/desde/
    hasta` (texto ISO) y banderas (bool)."""
    if not isinstance(datos, dict):
        raise EventoInvalido("los datos del evento deben ser un diccionario plano")
    for clave, valor in datos.items():
        if not _valida_valor(clave, valor):
            raise EventoInvalido(
                f"dato de evento no permitido: {clave!r}={type(valor).__name__} "
                "(solo *_id, *_ids, fecha/desde/hasta o banderas)"
            )


def publicar(
    db: Any, nombre: str, datos: dict | None = None, ahora: datetime | None = None
) -> None:
    """Inserta el evento en la **misma transacción** del caso de uso [LT 6 r3].
    No abre transacción propia: usa el `db` que recibe."""
    if nombre not in CATALOGO:
        raise EventoInvalido(f"evento fuera del catálogo: {nombre!r}")
    datos = datos or {}
    _validar_datos(datos)
    momento = (ahora or ahora_utc()).replace(tzinfo=None)
    db.add(
        EventoPendiente(
            nombre=nombre,
            datos=datos,
            estado="pendiente",
            disponible_desde=momento,
            creado_en=momento,
        )
    )


def hay_pendientes(db: Session, nombres: Iterable[str]) -> bool:
    """¿Hay eventos de esos nombres por procesar (`pendiente` o `en_proceso`)?

    Lo usan las consultas que se alimentan de eventos (liquidación) para avisar
    «actualizando cálculos» en lugar de mostrar totales que parecen definitivos [API 13].
    Así quien consulta no importa el modelo interno `EventoPendiente`.
    """
    lista = list(nombres)
    if not lista:
        return False
    existe = db.scalar(
        select(EventoPendiente.id)
        .where(
            EventoPendiente.estado.in_(("pendiente", "en_proceso")),
            EventoPendiente.nombre.in_(lista),
        )
        .limit(1)
    )
    return existe is not None


# --- Despacho (lo usa el trabajador T13) ----------------------------------------


@dataclass
class _Tomado:
    id: int
    nombre: str
    datos: dict
    intentos: int
    hechos: list[str] = field(default_factory=list)


def _naive(dt: datetime) -> datetime:
    return dt.replace(tzinfo=None)


def _espera(intentos: int) -> timedelta:
    """Espera creciente con tope y algo de aleatoriedad, para que un fallo masivo no
    reintente todo a la vez."""
    base = min(ESPERA_MAX.total_seconds(), 2 ** min(intentos, 10))
    return timedelta(seconds=base + random.uniform(0, base * 0.2))


def reclamar(yo: str, ahora: datetime | None = None) -> _Tomado | None:
    """Toma un evento con SKIP LOCKED y lo marca `en_proceso` en una transacción
    corta (incluye los `en_proceso` con préstamo vencido). Devuelve una instantánea
    para no usar un objeto ORM fuera de su sesión."""
    momento = _naive(ahora or ahora_utc())
    with FabricaSesion() as db, db.begin():
        evento = db.execute(
            select(EventoPendiente)
            .where(EventoPendiente.disponible_desde <= momento)
            .where(
                or_(
                    EventoPendiente.estado == "pendiente",
                    and_(
                        EventoPendiente.estado == "en_proceso",
                        EventoPendiente.vence_en < momento,
                    ),
                )
            )
            .order_by(EventoPendiente.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).scalar_one_or_none()
        if evento is None:
            return None
        evento.estado = "en_proceso"
        evento.tomado_por = yo
        evento.vence_en = momento + PRESTAMO
        evento.intentos += 1
        return _Tomado(
            id=evento.id,
            nombre=evento.nombre,
            datos=dict(evento.datos or {}),
            intentos=evento.intentos,
            hechos=list(evento.manejadores_hechos or []),
        )


def _correr_manejador(evento_id: int, nombre_fn: str, manejador: _Manejador, datos: dict) -> None:
    """Corre un manejador y lo anota como hecho en la MISMA transacción: su efecto y
    la marca se confirman o se revierten juntos."""
    with FabricaSesion() as db, db.begin():
        manejador(db, datos)
        evento = db.get(EventoPendiente, evento_id)
        hechos = list(evento.manejadores_hechos or [])
        if nombre_fn not in hechos:
            hechos.append(nombre_fn)
            evento.manejadores_hechos = hechos


def _finalizar(
    evento_id: int, estado: str, ahora: datetime, disponible_desde: datetime | None = None
) -> None:
    valores: dict[str, Any] = {"estado": estado, "tomado_por": None, "vence_en": None}
    if estado == "terminado":
        valores["procesado_en"] = _naive(ahora)
    if disponible_desde is not None:
        valores["disponible_desde"] = _naive(disponible_desde)
    with FabricaSesion() as db, db.begin():
        db.execute(update(EventoPendiente).where(EventoPendiente.id == evento_id).values(**valores))


def despachar(tomado: _Tomado, ahora: datetime | None = None) -> None:
    """Entrega un evento ya reclamado a sus manejadores. Solo corre los que faltan;
    si alguno falla, reprograma el evento (los hechos no se repiten)."""
    ahora = ahora or ahora_utc()
    manejadores = manejadores_de(tomado.nombre)
    if not manejadores:
        _log.warning("evento sin manejadores; se marca terminado", extra={"evento": tomado.nombre})
        _finalizar(tomado.id, "terminado", ahora)
        return

    hubo_fallo = False
    for nombre_fn, funcion in manejadores:
        if nombre_fn in tomado.hechos:
            continue
        try:
            _correr_manejador(tomado.id, nombre_fn, funcion, tomado.datos)
        except Exception:  # noqa: BLE001 - un manejador no tumba a los demás; se reintenta
            hubo_fallo = True
            _log.exception(
                "manejador de evento falló; se reintentará",
                extra={"evento": tomado.nombre, "manejador": nombre_fn},
            )

    if not hubo_fallo:
        _finalizar(tomado.id, "terminado", ahora)
    elif tomado.intentos >= MAX_INTENTOS:
        _finalizar(tomado.id, "fallido", ahora)
    else:
        _finalizar(tomado.id, "pendiente", ahora, disponible_desde=ahora + _espera(tomado.intentos))


def procesar_pendientes(yo: str, ahora: datetime | None = None, limite: int = 100) -> int:
    """Reclama y despacha eventos listos, hasta `limite`. Lo llama el ciclo del
    trabajador (T13). Devuelve cuántos procesó."""
    procesados = 0
    while procesados < limite:
        tomado = reclamar(yo, ahora)
        if tomado is None:
            break
        despachar(tomado, ahora)
        procesados += 1
    return procesados


__all__ = [
    "CATALOGO",
    "Evento",
    "EventoInvalido",
    "al",
    "despachar",
    "manejadores_de",
    "procesar_pendientes",
    "publicar",
    "reclamar",
]

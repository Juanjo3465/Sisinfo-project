"""Trabajos en segundo plano y `GET /trabajos/{id}` [LT 8.2], [LT 8.3], [API 1.7],
[API 2], [guía B1 T12].

Los trabajadores Uvicorn **solo encolan** (`encolar` inserta en la transacción del
caso de uso); **solo el proceso trabajador ejecuta** (T13). Préstamo con
`SELECT ... FOR UPDATE SKIP LOCKED`, renovación condicionada al dueño, reintentos
con espera creciente y punto de control para los reanudables.

Reglas:

- El punto de control se guarda **en la misma transacción que el lote**
  (`guardar_punto_control`): al retomar, los lotes guardados no se repiten [LT 8.3].
- La renovación (`renovar`) está condicionada a seguir siendo el dueño; si no
  actualiza nada, el trabajador perdió el préstamo (`PrestamoPerdido`) y debe abortar
  sin escribir nada más, ni el resultado final.
- Un tipo sin manejador registrado queda `fallido` (no rota para siempre).
- `ultimo_error` y el `mensaje` que ve el usuario salen de `errores.mensaje_seguro`:
  sin datos personales ni rutas internas.
"""

from __future__ import annotations

import logging
import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from sgda.core.db import FabricaSesion, sesion_bd
from sgda.core.errores import NoEncontrado, mensaje_seguro
from sgda.core.modelos import Trabajo
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.core.tiempo import ahora_utc

_log = logging.getLogger("sgda.trabajos")

PRESTAMO = timedelta(minutes=2)
ESPERA_MAX = timedelta(minutes=5)


class PrestamoPerdido(Exception):
    """El trabajador dejó de ser dueño del trabajo (otro lo retomó). Debe abortar
    sin escribir nada más."""

    def __init__(self, trabajo_id: int) -> None:
        self.trabajo_id = trabajo_id
        super().__init__(f"préstamo perdido del trabajo {trabajo_id}")


# --- Registro de manejadores ----------------------------------------------------

_Manejador = Callable[["Session", "TrabajoTomado", str], "dict | None"]
_AlFallar = Callable[["Session", "TrabajoTomado", str], None]


@dataclass(frozen=True)
class _ManejadorInfo:
    funcion: _Manejador
    reanudable: bool
    al_fallar: _AlFallar | None = None


_manejadores: dict[str, _ManejadorInfo] = {}


def manejador(
    tipo: str, reanudable: bool = False, *, al_fallar: _AlFallar | None = None
) -> Callable[[_Manejador], _Manejador]:
    """Registra el manejador de un tipo de trabajo [LT 8.3].

    `reanudable=True`: el manejador sigue desde `trabajo.punto_control` y no repite
    lotes ya guardados. `reanudable=False`: se reinicia desde cero sin efecto doble.
    `al_fallar`: callback opcional `(db, trabajo, error)` ejecutado en transacción
    cuando el trabajo agota reintentos y pasa a `fallido`.
    El manejador recibe `(db, trabajo, yo)` y maneja sus propias transacciones de
    lote; debe ser idempotente (puede correr dos veces si el préstamo venció)."""

    def decorador(funcion: _Manejador) -> _Manejador:
        _manejadores[tipo] = _ManejadorInfo(funcion, reanudable, al_fallar)
        return funcion

    return decorador


# --- Encolar [LT 8.1] -----------------------------------------------------------


def encolar(
    db: Any,
    tipo: str,
    datos: dict | None = None,
    creado_por: int | None = None,
    ahora: datetime | None = None,
) -> Trabajo:
    """Inserta un trabajo en la **misma transacción** del caso de uso (si se
    revierte, el trabajo no existe). No lo ejecuta: eso es del trabajador."""
    momento = (ahora or ahora_utc()).replace(tzinfo=None)
    trabajo = Trabajo(
        tipo=tipo,
        datos=datos or {},
        estado="pendiente",
        disponible_desde=momento,
        creado_por=creado_por,
        creado_en=momento,
    )
    db.add(trabajo)
    db.flush()  # asigna el id para la respuesta 202, dentro de la misma transacción
    return trabajo


# --- Préstamo [LT 8.2] ----------------------------------------------------------


@dataclass
class TrabajoTomado:
    id: int
    tipo: str
    datos: dict
    punto_control: Any
    intentos: int
    max_intentos: int


def _naive(dt: datetime) -> datetime:
    return dt.replace(tzinfo=None)


def tomar(yo: str, ahora: datetime | None = None) -> TrabajoTomado | None:
    """Toma un trabajo con SKIP LOCKED (incluye `en_proceso` con préstamo vencido) y
    lo marca `en_proceso` en una transacción corta, antes de ejecutar."""
    momento = _naive(ahora or ahora_utc())
    with FabricaSesion() as db, db.begin():
        trabajo = db.execute(
            select(Trabajo)
            .where(Trabajo.disponible_desde <= momento)
            .where(
                or_(
                    Trabajo.estado == "pendiente",
                    and_(Trabajo.estado == "en_proceso", Trabajo.vence_en < momento),
                )
            )
            .order_by(Trabajo.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).scalar_one_or_none()
        if trabajo is None:
            return None
        trabajo.estado = "en_proceso"
        trabajo.tomado_por = yo
        trabajo.vence_en = momento + PRESTAMO
        trabajo.intentos += 1
        return TrabajoTomado(
            id=trabajo.id,
            tipo=trabajo.tipo,
            datos=dict(trabajo.datos or {}),
            punto_control=trabajo.punto_control,
            intentos=trabajo.intentos,
            max_intentos=trabajo.max_intentos,
        )


def renovar(trabajo_id: int, yo: str, ahora: datetime | None = None) -> None:
    """Renueva el préstamo, condicionado a seguir siendo el dueño. Si no actualizó
    ninguna fila, perdió el trabajo: lanza `PrestamoPerdido`."""
    momento = _naive(ahora or ahora_utc())
    with FabricaSesion() as db, db.begin():
        filas = db.execute(
            update(Trabajo)
            .where(
                Trabajo.id == trabajo_id,
                Trabajo.tomado_por == yo,
                Trabajo.estado == "en_proceso",
            )
            .values(vence_en=momento + PRESTAMO)
        ).rowcount
    if filas == 0:
        raise PrestamoPerdido(trabajo_id)


def avanzar(db: Any, trabajo_id: int, hechas: int, total: int) -> None:
    """Actualiza el avance (lo muestra `GET /trabajos/{id}`). Va en la transacción
    del lote que le pasa el manejador."""
    db.execute(
        update(Trabajo)
        .where(Trabajo.id == trabajo_id)
        .values(avance_hechas=hechas, avance_total=total)
    )


def guardar_punto_control(db: Any, trabajo_id: int, valor: Any) -> None:
    """Guarda el punto de control en la **misma transacción** del lote [LT 8.3]."""
    db.execute(update(Trabajo).where(Trabajo.id == trabajo_id).values(punto_control=valor))


def _espera(intentos: int) -> timedelta:
    base = min(ESPERA_MAX.total_seconds(), 2 ** min(intentos, 10))
    return timedelta(seconds=base + random.uniform(0, base * 0.2))


def _terminar(trabajo_id: int, yo: str, resultado: dict | None, ahora: datetime) -> bool:
    """Marca `terminado`, condicionado a seguir siendo el dueño. Devuelve False si
    ya no lo es (perdió el préstamo): entonces no escribe el resultado."""
    with FabricaSesion() as db, db.begin():
        filas = db.execute(
            update(Trabajo)
            .where(
                Trabajo.id == trabajo_id, Trabajo.tomado_por == yo, Trabajo.estado == "en_proceso"
            )
            .values(
                estado="terminado",
                resultado=resultado,
                terminado_en=_naive(ahora),
                tomado_por=None,
                vence_en=None,
            )
        ).rowcount
    return filas == 1


def _reprogramar_o_fallar(
    tomado: TrabajoTomado,
    yo: str,
    error: str,
    ahora: datetime,
    al_fallar: _AlFallar | None = None,
) -> None:
    agotado = tomado.intentos >= tomado.max_intentos
    valores: dict[str, Any] = {"ultimo_error": error, "tomado_por": None, "vence_en": None}
    if agotado:
        valores["estado"] = "fallido"
        valores["terminado_en"] = _naive(ahora)
    else:
        valores["estado"] = "pendiente"
        valores["disponible_desde"] = _naive(ahora) + _espera(tomado.intentos)
    with FabricaSesion() as db, db.begin():
        resultado = db.execute(
            update(Trabajo)
            .where(Trabajo.id == tomado.id, Trabajo.tomado_por == yo)
            .values(**valores)
        )
    if agotado and resultado.rowcount == 1 and al_fallar is not None:
        try:
            with FabricaSesion() as db, db.begin():
                al_fallar(db, tomado, error)
        except Exception:  # noqa: BLE001 - el callback no debe romper al trabajador
            _log.exception(
                "falló el callback al_fallar", extra={"trabajo": tomado.id, "tipo": tomado.tipo}
            )


def _fallar_sin_manejador(trabajo_id: int, yo: str, ahora: datetime) -> None:
    with FabricaSesion() as db, db.begin():
        db.execute(
            update(Trabajo)
            .where(Trabajo.id == trabajo_id, Trabajo.tomado_por == yo)
            .values(
                estado="fallido",
                ultimo_error="No hay manejador registrado para este tipo de trabajo.",
                terminado_en=_naive(ahora),
                tomado_por=None,
                vence_en=None,
            )
        )


def procesar_uno(yo: str, ahora: datetime | None = None) -> bool:
    """Toma y ejecuta un trabajo. Devuelve True si había alguno. Lo llama el ciclo
    del trabajador (T13)."""
    ahora = ahora or ahora_utc()
    tomado = tomar(yo, ahora)
    if tomado is None:
        return False
    info = _manejadores.get(tomado.tipo)
    if info is None:
        _log.error("trabajo sin manejador; queda fallido", extra={"tipo": tomado.tipo})
        _fallar_sin_manejador(tomado.id, yo, ahora)
        return True
    try:
        with FabricaSesion() as db:
            resultado = info.funcion(db, tomado, yo)
    except PrestamoPerdido:
        # Otro trabajador lo retomó: abortar sin escribir nada.
        _log.warning("préstamo perdido; se abandona el trabajo", extra={"trabajo": tomado.id})
        return True
    except Exception as error:  # noqa: BLE001 - el trabajo falla; se reintenta o queda fallido
        _log.exception("el trabajo falló", extra={"trabajo": tomado.id, "tipo": tomado.tipo})
        _reprogramar_o_fallar(tomado, yo, mensaje_seguro(error), ahora, info.al_fallar)
        return True
    _terminar(tomado.id, yo, resultado, ahora)
    return True


def procesar_pendientes(yo: str, ahora: datetime | None = None, limite: int = 100) -> int:
    procesados = 0
    while procesados < limite and procesar_uno(yo, ahora):
        procesados += 1
    return procesados


# --- 202 y GET /trabajos/{id} [API 1.7], [API 2] --------------------------------


def respuesta_aceptada(trabajo: Trabajo, recurso: str | None = None) -> dict:
    """Cuerpo del 202 Accepted [API 1.7]: el trabajo para consultarlo y, si lo hay,
    el enlace al recurso asociado."""
    cuerpo: dict[str, Any] = {
        "trabajo": {"id": trabajo.id, "tipo": trabajo.tipo, "estado": trabajo.estado},
    }
    if recurso is not None:
        cuerpo["recurso"] = recurso
    return cuerpo


router = APIRouter(prefix="/trabajos", tags=["trabajos"])


@router.get("/{trabajo_id}")
def obtener(
    trabajo_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    """Estado de un trabajo, solo para quien lo lanzó. A otro usuario, 404 idéntico
    al de un id inexistente (no revela que existe) [API 1.4 «alcance»]."""
    trabajo = db.get(Trabajo, trabajo_id)
    if trabajo is None or trabajo.creado_por != usuario.id:
        raise NoEncontrado()
    return {
        "id": trabajo.id,
        "tipo": trabajo.tipo,
        "estado": trabajo.estado,
        "avance": {"hechas": trabajo.avance_hechas, "total": trabajo.avance_total},
        "resultado": trabajo.resultado,
        "mensaje": trabajo.ultimo_error,  # ya saneado al guardarse
    }


# --- Trabajo de muestra (solo en pruebas) ---------------------------------------


def muestra_contar(db: Session, trabajo: TrabajoTomado, yo: str) -> dict:
    """Trabajo reanudable de prueba: cuenta hasta `datos['hasta']`, guardando el
    punto de control en cada paso. Al retomarse sigue desde ahí."""
    hasta = int(trabajo.datos["hasta"])
    inicio = int(trabajo.punto_control or 0) + 1
    for i in range(inicio, hasta + 1):
        with db.begin():
            guardar_punto_control(db, trabajo.id, i)
            avanzar(db, trabajo.id, i, hasta)
        renovar(trabajo.id, yo)
    return {"contado": hasta}


def registrar_muestra() -> None:
    """Registra `muestra_contar` SOLO en entorno de pruebas, para no dejarlo en
    producción. Lo llama `registrar_manejadores()` del trabajador (T13)."""
    from sgda.core.config import ajustes

    if ajustes.entorno == "pruebas":
        manejador("muestra_contar", reanudable=True)(muestra_contar)


__all__ = [
    "PrestamoPerdido",
    "TrabajoTomado",
    "avanzar",
    "encolar",
    "guardar_punto_control",
    "manejador",
    "procesar_pendientes",
    "procesar_uno",
    "registrar_muestra",
    "renovar",
    "respuesta_aceptada",
    "router",
    "tomar",
]

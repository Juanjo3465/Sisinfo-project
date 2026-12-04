"""Tareas programadas del trabajador [LT 7.5], [LT 8], [MD 14], [guía B1 T14].

El trabajador (T13) llama `procesar_tareas` cada vuelta. El despachador toma UNA
tarea vencida con `FOR UPDATE SKIP LOCKED`, **calcula y guarda `proxima_en` antes de
ejecutar** (en la misma transacción corta): así dos trabajadores no la corren a la
vez y una tarea lenta no se solapa consigo misma.

Recuperación tras caída: `proxima_en` se recalcula **desde ahora**, no se ejecutan en
ráfaga las corridas perdidas. Una tarea sin función registrada se salta con aviso.
Si la función falla, se registra y no se repite hasta el próximo ciclo (su
`proxima_en` ya avanzó): aceptable para las de cada minuto; para las diarias deja
alerta en el log.

B1 trae dos funciones (las demás las escriben otros paquetes):
- `depurar_tecnicas`: borra por lotes solo tablas **técnicas** (nunca la bitácora ni
  datos del negocio) [LT 9.1].
- `vigilar_transacciones`: avisa/mata transacciones demasiado largas [LT 7.5], [D3].
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from typing import Any

from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Engine

from sgda.core.config import ajustes
from sgda.core.db import FabricaSesion, motor
from sgda.core.modelos import TareaProgramada
from sgda.core.tiempo import ZONA_LOCAL, a_local, ahora_utc

_log = logging.getLogger("sgda.tareas")

LOTE_DEPURACION = 1000
VIGILANCIA_AVISO_S = 10
VIGILANCIA_CORTE_S = 60

# Tablas técnicas que `depurar_tecnicas` puede borrar (NUNCA la bitácora ni tablas
# del negocio) [LT 9.1]. Se nombran como literales: no vienen de una entrada.
_TECNICAS = ("sesion", "clave_idempotencia", "trabajo", "evento_pendiente")


# --- Registro de tareas ---------------------------------------------------------

_Tarea = Callable[[datetime], None]
_tareas: dict[str, _Tarea] = {}


def programada(nombre: str) -> Callable[[_Tarea], _Tarea]:
    def decorador(funcion: _Tarea) -> _Tarea:
        _tareas[nombre] = funcion
        return funcion

    return decorador


def registrada(nombre: str) -> _Tarea | None:
    return _tareas.get(nombre)


# --- Próxima ejecución ----------------------------------------------------------


def _proxima(cada: str, hora: time | None, ahora: datetime) -> datetime:
    """Siguiente ejecución en UTC (naíf), calculada **desde ahora**.

    `cada == "minuto"`: el próximo minuto. `cada == "diario"`: la próxima vez que den
    las `hora` en Bogotá (zoneinfo; Bogotá no tiene horario de verano, pero el cálculo
    no lo asume: usa la conversión de zona)."""
    if cada == "diario" and hora is not None:
        local = a_local(ahora)
        objetivo = datetime.combine(local.date(), hora, tzinfo=ZONA_LOCAL)
        if objetivo <= local:
            objetivo = datetime.combine(local.date() + timedelta(days=1), hora, tzinfo=ZONA_LOCAL)
        return objetivo.astimezone(UTC).replace(tzinfo=None)
    # Por minuto (predeterminado): el próximo minuto en punto.
    base = ahora.astimezone(UTC).replace(tzinfo=None, second=0, microsecond=0)
    return base + timedelta(minutes=1)


# --- Despachador ----------------------------------------------------------------


def procesar_tareas(yo: str, ahora: datetime | None = None, limite: int = 50) -> int:
    """Corre las tareas vencidas (hasta `limite`). Devuelve cuántas corrió. Lo llama
    el ciclo del trabajador (T13)."""
    ahora = ahora or ahora_utc()
    momento = ahora.astimezone(UTC).replace(tzinfo=None)
    corridas = 0
    while corridas < limite:
        # Reclamar + avanzar proxima_en en una tx corta, ANTES de ejecutar.
        with FabricaSesion() as db, db.begin():
            tarea = db.execute(
                select(TareaProgramada)
                .where(TareaProgramada.proxima_en <= momento)
                .order_by(TareaProgramada.proxima_en)
                .limit(1)
                .with_for_update(skip_locked=True)
            ).scalar_one_or_none()
            if tarea is None:
                break
            nombre = tarea.nombre
            tarea.ultima_en = momento
            tarea.proxima_en = _proxima(tarea.cada, tarea.hora, ahora)
        corridas += 1
        funcion = _tareas.get(nombre)
        if funcion is None:
            _log.warning("tarea sin función registrada; se salta", extra={"tarea": nombre})
            continue
        try:
            funcion(ahora)
        except Exception:  # noqa: BLE001 - una tarea no detiene a las demás ni al ciclo
            _log.exception("la tarea programada falló", extra={"tarea": nombre})
    return corridas


# --- depurar_tecnicas -----------------------------------------------------------

_gancho_exportaciones: Callable[[datetime], None] | None = None


def registrar_gancho_exportaciones(funcion: Callable[[datetime], None]) -> None:
    """Gancho opcional para borrar exportaciones viejas (lo pone B2/P11). Si no se
    registra, `depurar_tecnicas` no hace nada con exportaciones ni falla."""
    global _gancho_exportaciones
    _gancho_exportaciones = funcion


def _borrar_por_lotes(tabla: str, condicion: str, params: dict[str, Any]) -> int:
    """Borra en lotes (nunca un DELETE gigante). `tabla` es un literal de `_TECNICAS`."""
    assert tabla in _TECNICAS  # red de seguridad: solo tablas técnicas
    borradas = 0
    while True:
        with FabricaSesion() as db, db.begin():
            n = db.execute(
                text(f"DELETE FROM {tabla} WHERE {condicion} LIMIT {LOTE_DEPURACION}"), params
            ).rowcount
        borradas += n
        if n < LOTE_DEPURACION:
            return borradas


@programada("depurar_tecnicas")
def depurar_tecnicas(ahora: datetime) -> None:
    """Borra, por lotes, solo tablas técnicas vencidas [MD 14], [API 1.8]. Nunca
    toca la bitácora ni datos del negocio [LT 9.1]. Idempotente. No borra trabajos ni
    eventos `fallido`/`pendiente`: solo `terminado` de más de 30 días."""
    momento = ahora.astimezone(UTC).replace(tzinfo=None)
    hace_24h = momento - timedelta(hours=24)
    hace_30d = momento - timedelta(days=30)
    _borrar_por_lotes("sesion", "vence_en < :lim", {"lim": momento})
    _borrar_por_lotes("clave_idempotencia", "creada_en < :lim", {"lim": hace_24h})
    _borrar_por_lotes("trabajo", "estado = 'terminado' AND terminado_en < :lim", {"lim": hace_30d})
    _borrar_por_lotes(
        "evento_pendiente", "estado = 'terminado' AND procesado_en < :lim", {"lim": hace_30d}
    )
    if _gancho_exportaciones is not None:
        _gancho_exportaciones(ahora)


# --- vigilar_transacciones [LT 7.5], [D3] ---------------------------------------


_motor_vig_cache: Engine | None = None


def _motor_vigilancia() -> Engine:
    """Motor para `vigilar_transacciones` usando `sgda_vigilancia` (D3, ADR-008)
    si está cableado; en pruebas/dev sin ese secreto usa el motor de la app."""
    global _motor_vig_cache
    if _motor_vig_cache is not None:
        return _motor_vig_cache
    url = ajustes.url_bd_vigilancia
    if url:
        _motor_vig_cache = create_engine(url, pool_pre_ping=True, pool_recycle=280, future=True)
        return _motor_vig_cache
    return motor


def _decidir(
    filas: list[dict], propia: int, excluidos: frozenset[int]
) -> tuple[list[tuple[int, int, str]], list[int]]:
    """Decide a cuáles avisar y a cuáles matar. Puro (sin BD), para poder probarlo.

    Mata si lleva más de 60 s y está **inactiva** (sin consulta en curso) o
    **bloqueando** (tiene filas bloqueadas). Nunca mata su propia conexión ni las
    autorizadas de largo aliento. Registra el hilo y un hash de la consulta, nunca el
    texto SQL (puede traer datos personales)."""
    avisos: list[tuple[int, int, str]] = []
    matar: list[int] = []
    for fila in filas:
        hilo = fila["hilo"]
        if hilo == propia or hilo in excluidos:
            continue
        segundos = fila["segundos"] or 0
        digest = hashlib.sha256((fila.get("consulta") or "").encode("utf-8")).hexdigest()[:16]
        if segundos > VIGILANCIA_AVISO_S:
            avisos.append((hilo, segundos, digest))
        inactiva = not fila.get("consulta")
        bloqueando = (fila.get("bloqueos") or 0) > 0
        if segundos > VIGILANCIA_CORTE_S and (inactiva or bloqueando):
            matar.append(hilo)
    return avisos, matar


@programada("vigilar_transacciones")
def vigilar_transacciones(ahora: datetime, motor_vig: Engine | None = None) -> None:
    """Avisa (>10 s) y corta (`KILL`, >60 s inactiva o bloqueando) transacciones
    largas [LT 7.5]. `motor_vig` se inyecta en las pruebas."""
    maquina = motor_vig or _motor_vigilancia()
    with maquina.connect() as con:
        propia = int(con.execute(text("SELECT CONNECTION_ID()")).scalar_one())
        filas = [
            dict(f)
            for f in con.execute(
                text(
                    "SELECT t.trx_mysql_thread_id AS hilo, "
                    "TIMESTAMPDIFF(SECOND, t.trx_started, UTC_TIMESTAMP()) AS segundos, "
                    "t.trx_rows_locked AS bloqueos, t.trx_query AS consulta "
                    "FROM information_schema.innodb_trx t "
                    "JOIN information_schema.processlist p ON p.ID = t.trx_mysql_thread_id "
                    "WHERE p.USER = 'sgda_app'"
                )
            ).mappings()
        ]
        avisos, matar = _decidir(filas, propia, _EXCLUIDOS)
        for hilo, segundos, digest in avisos:
            _log.warning(
                "transacción larga",
                extra={"hilo": hilo, "segundos": segundos, "consulta_hash": digest},
            )
        for hilo in matar:
            try:
                con.execute(text(f"KILL {int(hilo)}"))
                _log.warning("transacción cortada por exceder el máximo", extra={"hilo": hilo})
            except Exception:  # noqa: BLE001 - sin privilegio de KILL (falta D3): se registra
                _log.exception("no se pudo cortar la transacción", extra={"hilo": hilo})


# Conexiones autorizadas de largo aliento a excluir (se cablea con D3 si hace falta).
_EXCLUIDOS: frozenset[int] = frozenset()


__all__ = [
    "depurar_tecnicas",
    "procesar_tareas",
    "programada",
    "registrada",
    "registrar_gancho_exportaciones",
    "vigilar_transacciones",
]

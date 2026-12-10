"""Ayudantes reutilizables para pruebas de concurrencia [guía B1 T22].

Uso pensado para B1 y los paquetes P1–P11:

- Cada hilo/proceso debe abrir **su propia sesión de BD o su propio TestClient**;
  compartir una sesión entre hilos invalida la prueba.
- La sincronización con ``threading.Barrier`` ocurre **justo antes** de la operación
  crítica (después de crear la sesión o preparar los datos del hilo), nunca antes.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor

TIMEOUT_CONCURRENCIA_S = 15.0


def ejecutar_en_paralelo[T](
    tareas: Sequence[Callable[[threading.Barrier], T]],
    *,
    timeout_s: float = TIMEOUT_CONCURRENCIA_S,
) -> list[T]:
    """Ejecuta ``tareas`` en paralelo sincronizándolas con una ``Barrier``.

    Cada elemento de ``tareas`` recibe la barrera para hacer su preparación propia
    (p. ej. abrir su ``Session`` o su ``TestClient``) y llamar ``barrera.wait()``
    justo antes de la operación crítica.
    """
    barrera = threading.Barrier(len(tareas), timeout=timeout_s)

    def _correr(tarea: Callable[[threading.Barrier], T]) -> T:
        return tarea(barrera)

    # Sin `with`: al salir, el gestor de contexto llama `shutdown(wait=True)` y, si un
    # hilo quedó colgado (p. ej. en un bloqueo real), esperaría sin límite —anulando el
    # `timeout_s`— hasta `innodb_lock_wait_timeout` o para siempre (M-c). Cerramos a mano
    # con `wait=False, cancel_futures=True` para que un timeout falle a los `timeout_s`.
    pool = ThreadPoolExecutor(max_workers=len(tareas))
    try:
        futuros = [pool.submit(_correr, tarea) for tarea in tareas]
        return [futuro.result(timeout=timeout_s) for futuro in futuros]
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def dos_peticiones_a_la_vez[T](
    peticion_a: Callable[[], T],
    peticion_b: Callable[[], T],
    *,
    timeout_s: float = TIMEOUT_CONCURRENCIA_S,
) -> tuple[T, T]:
    """Dispara ``peticion_a`` y ``peticion_b`` sincronizadas justo antes de ejecutar.

    Ideal para los paquetes P1–P11 cuando prueban dos llamadas HTTP o dos casos de uso
    concurrentes; cada callable debe crear su propia sesión/cliente dentro o antes
    del llamado según necesite.
    """

    def _envolver(fn: Callable[[], T]) -> Callable[[threading.Barrier], T]:
        def _paso(barrera: threading.Barrier) -> T:
            barrera.wait()
            return fn()

        return _paso

    resultados = ejecutar_en_paralelo(
        [_envolver(peticion_a), _envolver(peticion_b)],
        timeout_s=timeout_s,
    )
    return resultados[0], resultados[1]

"""Proceso trabajador [LT 8.1], [LT 8.4], [guía B1 T13].

Mismo código que la API, otro punto de entrada. **Solo este proceso ejecuta** tareas
programadas, eventos y trabajos; la API solo encola. Importar este módulo NO arranca
nada: el ciclo solo corre desde `main()` bajo `__main__`.

Robustez:
- Un fallo en un paso (tareas, eventos, trabajos) se registra y el ciclo sigue; solo
  SIGTERM o un error de arranque terminan el proceso.
- El **latido** va en un hilo aparte: aunque un lote dure minutos, `/salud` no alerta
  en falso.
- Equidad: un límite de elementos por vuelta evita que los trabajos dejen sin atender
  a tareas y eventos. Si no hubo nada, duerme un segundo (sin quemar CPU).
- Pérdida de MySQL: cada paso reintenta en la vuelta siguiente, no se sale.
- Todo instante con `core.tiempo.ahora_utc()`.
"""

from __future__ import annotations

import importlib
import importlib.util
import logging
import os
import signal
import socket
import threading
import time
from collections.abc import Callable

from sqlalchemy import text

from sgda.core import eventos, tareas, trabajos
from sgda.core.db import FabricaSesion
from sgda.core.registro import configurar_registro
from sgda.core.tiempo import ahora_utc

_log = logging.getLogger("sgda.trabajador")

# Cada paso corre acotado por vuelta (equidad): un trabajo largo no deja sin atender
# a tareas ni eventos.
LIMITE_TAREAS = 50
LIMITE_EVENTOS = 20
ESPERA_SIN_TRABAJO_S = 1.0
LATIDO_CADA_S = 5.0

# Módulos cuyos `manejadores.py` / `lector.py` / `resumen.py` / `tareas.py` registran
# manejadores de eventos, tipos de trabajo y tareas. Los que aún no existen se saltan.
_MODULOS = (
    "auditoria",
    "acceso",
    "archivos",
    "inicio",
    "cargas",
    "parametros",
    "programacion",
    "convenios",
    "peticiones",
    "consumos_medicos",
    "envios",
    "cierre",
    "liquidacion",
    "reportes",
)
_SUBMODULOS = ("manejadores", "lector", "resumen", "tareas")


def version_codigo() -> str:
    return os.environ.get("SGDA_VERSION_CODIGO", "dev")


def yo() -> str:
    """Identidad del trabajador: contenedor + PID. Cambia en cada reinicio, así el
    préstamo vencido de la vida anterior lo puede retomar cualquiera."""
    return f"{socket.gethostname()}:{os.getpid()}"


def registrar_manejadores() -> None:
    """Importa los `manejadores/lector/resumen/tareas` de cada módulo que existan.
    Un submódulo ausente se salta; si existe pero su import falla, el error se propaga
    (fallar fuerte). Registra además las tareas de `core` y el trabajo de muestra."""
    from sgda.core import tareas as _core_tareas  # noqa: F401 - registra depurar/vigilar

    for modulo in _MODULOS:
        paquete = f"sgda.modulos.{modulo}"
        if importlib.util.find_spec(paquete) is None:
            continue  # el módulo aún no existe (p. ej. `inicio`): se salta
        for submodulo in _SUBMODULOS:
            nombre = f"{paquete}.{submodulo}"
            if importlib.util.find_spec(nombre) is None:
                continue  # el submódulo no existe aún: se salta
            importlib.import_module(nombre)  # existe: si falla el import, que reviente
    trabajos.registrar_muestra()
    _conectar_verificador_periodo()


def _conectar_verificador_periodo() -> None:
    if (
        importlib.util.find_spec("sgda.modulos.cargas.servicio") is None
        or importlib.util.find_spec("sgda.modulos.parametros.servicio") is None
    ):
        return
    from sgda.modulos.cargas import servicio as cargas_servicio
    from sgda.modulos.parametros import servicio as parametros_servicio

    def _verificador(db, fecha):
        p = parametros_servicio.periodo_de_fecha(db, fecha)
        return None if p is None else cargas_servicio.PeriodoInfo(id=p.id, estado=p.estado)

    try:
        cargas_servicio.registrar_verificador_periodo(_verificador)
    except ValueError:
        pass

    def _resolver_periodos(db, ids):
        resultado = {}
        for pid in ids:
            p = parametros_servicio.obtener_periodo(db, pid)
            if p is not None:
                resultado[pid] = {"nombre": f"{p.desde} — {p.hasta}", "estado": p.estado}
        return resultado

    def _resolver_franjas(db, ids):
        franjas = parametros_servicio.obtener_franjas_por_ids(db, ids)
        return {fid: {"nombre": info["nombre"]} for fid, info in franjas.items()}

    for clase, fn in (("periodo", _resolver_periodos), ("franja", _resolver_franjas)):
        try:
            cargas_servicio.registrar_resolutor(clase, fn)
        except ValueError:
            pass

    if importlib.util.find_spec("sgda.modulos.programacion.servicio") is not None:
        from sgda.modulos.programacion import servicio as programacion_servicio

        def _resolver_secciones(db, ids):
            buscados = set(ids)
            resultado = {}
            for area in programacion_servicio.listar_servicios(db).areas:
                for srv in area.servicios:
                    for sec in srv.secciones:
                        if sec.id in buscados:
                            resultado[sec.id] = {"nombre": sec.nombre, "codigo": sec.codigo}
            return resultado

        try:
            cargas_servicio.registrar_resolutor("seccion", _resolver_secciones)
        except ValueError:
            pass


# --- Latido en hilo aparte [LT 8.4] ---------------------------------------------


def escribir_latido(identidad: str) -> None:
    momento = ahora_utc().replace(tzinfo=None)
    with FabricaSesion() as db, db.begin():
        db.execute(
            text(
                "INSERT INTO latido_trabajador (trabajador, ultimo_latido_en, version_codigo) "
                "VALUES (:t, :e, :v) "
                "ON DUPLICATE KEY UPDATE ultimo_latido_en = :e, version_codigo = :v"
            ),
            {"t": identidad, "e": momento, "v": version_codigo()},
        )


def _bucle_latido(identidad: str, parar: threading.Event) -> None:
    while not parar.is_set():
        try:
            escribir_latido(identidad)
        except Exception:  # noqa: BLE001 - si MySQL no responde, el latido se atrasa, no muere
            _log.exception("no se pudo escribir el latido")
        parar.wait(LATIDO_CADA_S)


# --- Ciclo ----------------------------------------------------------------------


def _un_paso(nombre: str, accion: Callable[[], int]) -> int:
    """Corre un paso del ciclo; un fallo se registra y NO detiene el ciclo."""
    try:
        return accion()
    except Exception:  # noqa: BLE001 - un paso no tumba el proceso (incluye MySQL caído)
        _log.exception("fallo en el paso del ciclo; se continúa", extra={"paso": nombre})
        return 0


def ciclo(identidad: str, debe_parar: Callable[[], bool], max_vueltas: int | None = None) -> None:
    """Repite: tareas vencidas → eventos → trabajos; duerme un segundo si no hubo
    nada. Revisa `debe_parar()` entre pasos (SIGTERM). `max_vueltas` es para las
    pruebas; en producción es `None` (indefinido)."""
    vueltas = 0
    while not debe_parar():
        hecho = 0
        hecho += _un_paso("tareas", lambda: tareas.procesar_tareas(identidad, limite=LIMITE_TAREAS))
        if debe_parar():
            break
        hecho += _un_paso(
            "eventos", lambda: eventos.procesar_pendientes(identidad, limite=LIMITE_EVENTOS)
        )
        if debe_parar():
            break
        hecho += _un_paso("trabajos", lambda: 1 if trabajos.procesar_uno(identidad) else 0)
        vueltas += 1
        if max_vueltas is not None and vueltas >= max_vueltas:
            break
        if hecho == 0 and not debe_parar():
            time.sleep(ESPERA_SIN_TRABAJO_S)


def main() -> None:  # pragma: no cover - punto de entrada del proceso
    configurar_registro()
    registrar_manejadores()
    identidad = yo()
    parar = threading.Event()

    def _apagar(*_: object) -> None:
        # El manejador solo levanta la bandera; el ciclo la revisa entre pasos.
        _log.info("SIGTERM recibido; se apaga tras el paso en curso")
        parar.set()

    signal.signal(signal.SIGTERM, _apagar)
    signal.signal(signal.SIGINT, _apagar)

    latido = threading.Thread(target=_bucle_latido, args=(identidad, parar), daemon=True)
    latido.start()
    _log.info("trabajador en marcha", extra={"yo": identidad})
    try:
        ciclo(identidad, parar.is_set)
    finally:
        parar.set()
        latido.join(timeout=LATIDO_CADA_S + 1)
        _log.info("trabajador detenido", extra={"yo": identidad})


if __name__ == "__main__":  # pragma: no cover
    main()

"""Servicio público de `cargas` (nivel 2) [LT 5.4], [guía B2 T3].

Es lo único de este módulo que otros módulos pueden importar (`import-linter`), por eso
**reexporta** los tipos del contrato del lector (`Lector`, `FilaLeida`, ...). Los dueños de
las fuentes escriben, en su `lector.py`:

    from sgda.modulos.cargas import servicio as cargas

    class LectorBiometrico: ...
    cargas.registrar_lector(LectorBiometrico())

`main.py` y `trabajador.py` importan los `lector.py` de cada módulo al arrancar, así que
los lectores quedan registrados en la web y en el trabajador.

Ganchos entre niveles [decisión D1]
-----------------------------------
`cargas` necesita saber en qué estado está un periodo y si el corte de una franja ya pasó,
pero eso vive en `parametros` y `programacion`, que `cargas` no puede importar. Cada dueño
registra su verificador:

- `registrar_verificador_periodo(fn)`: `fn(db, fecha) -> estado del periodo` o `None`.
- `registrar_verificador_corte(fn)`: `fn(db, fecha_servicio, franja_id, ahora) -> bool`.

Si se pregunta antes de que el dueño registre su verificador es un error de arranque
(`RuntimeError`), no un permiso silencioso: lo que no se puede verificar no se permite.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime

from sqlalchemy.orm import Session

from sgda.core.errores import ErrorDominio
from sgda.modulos.cargas import dominio
from sgda.modulos.cargas.dominio import (
    ESTADOS,
    TIPOS,
    TIPOS_CON_APLICAR,
    TIPOS_SIN_APLICAR,
    ArchivoIlegible,
    ContextoCarga,
    FilaLeida,
    FilaParaAplicar,
    Lector,
    LectorConCorreccion,
    Lectura,
    ObservacionCorregida,
    ObservacionDetectada,
    ResultadoAplicacion,
    ResultadoFila,
    TransicionInvalida,
)


class LectorNoRegistrado(ErrorDominio):
    """No hay lector para ese tipo de carga. Llega al usuario solo si un módulo olvidó
    registrar el suyo, por eso es 400 con mensaje genérico (sin nombres internos)."""

    http = 400

    def __init__(self, tipo: str) -> None:
        self.tipo = tipo
        super().__init__("Ese tipo de carga no está disponible.", {"tipo": "Tipo no disponible."})


# --- Registro de lectores [LT 5.4] ----------------------------------------------

_lectores: dict[str, Lector] = {}


def registrar_lector(lector: Lector) -> None:
    """Registra el lector de un tipo de carga. Lanza `ValueError` si no cumple el
    contrato o si ya hay otro lector para ese tipo (dos módulos peleando por el mismo
    tipo es un error de programación y debe verse al arrancar)."""
    dominio.validar_declaracion(lector)
    if lector.tipo in _lectores:
        raise ValueError(f"Ya hay un lector registrado para el tipo {lector.tipo!r}")
    _lectores[lector.tipo] = lector


def obtener_lector(tipo: str) -> Lector:
    """Lector del tipo, o `LectorNoRegistrado` (400)."""
    lector = _lectores.get(tipo)
    if lector is None:
        raise LectorNoRegistrado(tipo)
    return lector


def tipos_registrados() -> tuple[str, ...]:
    """Tipos con lector registrado, en el orden de `TIPOS`."""
    return tuple(tipo for tipo in TIPOS if tipo in _lectores)


# --- Ganchos de periodo y corte [D1] --------------------------------------------

VerificadorPeriodo = Callable[[Session, date], str | None]
VerificadorCorte = Callable[[Session, date, int, datetime], bool]

_verificador_periodo: VerificadorPeriodo | None = None
_verificador_corte: VerificadorCorte | None = None


def registrar_verificador_periodo(funcion: VerificadorPeriodo) -> None:
    """`parametros` registra cómo saber el estado (`abierto`, `cerrando`, `en_revision`,
    `aprobado`) del periodo que contiene una fecha; `None` si ninguno la contiene."""
    global _verificador_periodo
    if _verificador_periodo is not None:
        raise ValueError("Ya hay un verificador de periodo registrado")
    _verificador_periodo = funcion


def registrar_verificador_corte(funcion: VerificadorCorte) -> None:
    """`programacion` registra cómo saber si el corte de una franja, para una fecha de
    servicio, ya pasó en el instante dado."""
    global _verificador_corte
    if _verificador_corte is not None:
        raise ValueError("Ya hay un verificador de corte registrado")
    _verificador_corte = funcion


def estado_del_periodo(db: Session, fecha: date) -> str | None:
    if _verificador_periodo is None:
        raise RuntimeError("Falta registrar el verificador de periodo (lo pone `parametros`).")
    return _verificador_periodo(db, fecha)


def corte_pasado(db: Session, fecha_servicio: date, franja_id: int, ahora: datetime) -> bool:
    if _verificador_corte is None:
        raise RuntimeError("Falta registrar el verificador de corte (lo pone `programacion`).")
    return _verificador_corte(db, fecha_servicio, franja_id, ahora)


__all__ = [
    "ESTADOS",
    "TIPOS",
    "TIPOS_CON_APLICAR",
    "TIPOS_SIN_APLICAR",
    "ArchivoIlegible",
    "ContextoCarga",
    "FilaLeida",
    "FilaParaAplicar",
    "Lectura",
    "Lector",
    "LectorConCorreccion",
    "LectorNoRegistrado",
    "ObservacionCorregida",
    "ObservacionDetectada",
    "ResultadoAplicacion",
    "ResultadoFila",
    "TransicionInvalida",
    "corte_pasado",
    "estado_del_periodo",
    "obtener_lector",
    "registrar_lector",
    "registrar_verificador_corte",
    "registrar_verificador_periodo",
    "tipos_registrados",
]

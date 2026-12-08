"""Puertos de `cierre` hacia P3/P4/P5/P7 (D1) [LT 5.3].

`cierre` (nivel 6) necesita datos de programación (P3), peticiones (P4), envíos (P5)
y consumos médicos (P7) para cruzar el periodo y aplicar ajustes. Mientras esos
módulos no estén todos en `main`, P9 habla con ellos a través de protocolos pequeños
registrables: en producción se conecta el servicio real (importación perezosa) y en
pruebas se inyecta un doble. Así P9 pasa `lint-imports` y toda su suite sin depender
de que esos paquetes existan todavía.
"""

from __future__ import annotations

from datetime import date
from typing import Protocol, runtime_checkable

from sqlalchemy.orm import Session


@runtime_checkable
class PuertoMedicos(Protocol):
    """Datos de comidas de médicos (P7) para el cruce de cierre."""

    def comidas_sin_marcacion(self, db: Session, periodo_id: int) -> list[dict]:
        """Comidas registradas sin marcación biométrica enlazada (diferencia_biometrico)."""
        ...

    def comidas_fuera_de_convenio(self, db: Session, periodo_id: int) -> list[dict]:
        """Comidas sin convenio vigente (comida_sin_convenio)."""
        ...

    def comidas_sobre_limite(self, db: Session, periodo_id: int) -> list[dict]:
        """Comidas que superan el cupo del convenio (comida_sobre_limite)."""
        ...


@runtime_checkable
class PuertoPacientes(Protocol):
    """Datos de dietas/peticiones/envíos (P3/P4/P5) para el cruce y la revisión."""

    def peticiones_activas(self, db: Session, paciente_id: int, fecha: date, franja_id: int) -> int:
        """Cuántas peticiones extra activas tiene un paciente en (fecha, franja)."""
        ...


# --- Registro (perezoso en producción, inyectado en pruebas) --------------------

_puerto_medicos: PuertoMedicos | None = None
_puerto_pacientes: PuertoPacientes | None = None


def registrar_puerto_medicos(puerto: PuertoMedicos) -> None:
    global _puerto_medicos
    _puerto_medicos = puerto


def registrar_puerto_pacientes(puerto: PuertoPacientes) -> None:
    global _puerto_pacientes
    _puerto_pacientes = puerto


def puerto_medicos() -> PuertoMedicos | None:
    """Devuelve el puerto de médicos registrado, o `None` si P7 no está conectado."""
    return _puerto_medicos


def puerto_pacientes() -> PuertoPacientes | None:
    """Devuelve el puerto de pacientes registrado, o `None` si P3/P4/P5 no están."""
    return _puerto_pacientes


__all__ = [
    "PuertoMedicos",
    "PuertoPacientes",
    "puerto_medicos",
    "puerto_pacientes",
    "registrar_puerto_medicos",
    "registrar_puerto_pacientes",
]

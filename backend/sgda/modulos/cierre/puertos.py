"""Puertos de `cierre` hacia P4 y P7 (D1) [LT 5.3].

`cierre` (nivel 6) necesita datos de peticiones (P4) y de comidas de médicos (P7) para
cruzar el periodo y revisar los datos tardíos. Cada puerto tiene un **adaptador real**
por defecto, que llama al servicio público del módulo dueño; las pruebas pueden inyectar
un doble con `registrar_puerto_*` y volver al real registrando `None`.

Al integrar P3, P4, P5 y P7 en `main` (dic 2026) los puertos dejaron de ser provisionales:
el resto de `cierre` usa directamente los servicios de esos módulos.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Protocol, runtime_checkable

from sqlalchemy.orm import Session

from sgda.modulos.consumos_medicos import servicio as consumos
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.peticiones import servicio as peticiones

# Estados de convenio de P7 que generan cada novedad de cierre [API 12].
_SIN_CONVENIO = frozenset({"sin_convenio"})
_SOBRE_LIMITE = frozenset({"sobre_limite", "fuera_de_fecha"})
_DENTRO = "dentro"


@runtime_checkable
class PuertoMedicos(Protocol):
    """Datos de comidas de médicos (P7) para el cruce de cierre."""

    def comidas_sin_marcacion(self, db: Session, periodo_id: int) -> list[dict]:
        """Comidas dentro del convenio sin marcación enlazada (`diferencia_biometrico`)."""
        ...

    def comidas_fuera_de_convenio(self, db: Session, periodo_id: int) -> list[dict]:
        """Comidas sin convenio vigente (`comida_sin_convenio`)."""
        ...

    def comidas_sobre_limite(self, db: Session, periodo_id: int) -> list[dict]:
        """Comidas sobre el cupo o fuera de fecha (`comida_sobre_limite`)."""
        ...


@runtime_checkable
class PuertoPacientes(Protocol):
    """Datos de peticiones (P4) para las novedades operativas."""

    def supera_umbral_muchas_peticiones(
        self, db: Session, paciente_id: int, fecha: date, franja_id: int
    ) -> bool:
        """¿El paciente llega al umbral S-14 de productos distintos en esa franja?"""
        ...


# --- Adaptadores reales -------------------------------------------------------------


def costo_vigente(
    db: Session, menu_dieta_id: int | None, franja_id: int | None, fecha: date
) -> Decimal:
    """Valor en juego de una comida: el costo vigente de su menú en esa fecha (Decimal)."""
    if menu_dieta_id is None:
        return Decimal("0")
    # El costo puede estar por franja (precio por tiempo de comida) o sin franja.
    costo = parametros.obtener_costo_vigente(db, menu_dieta_id, franja_id, fecha)
    if costo is None and franja_id is not None:
        costo = parametros.obtener_costo_vigente(db, menu_dieta_id, None, fecha)
    return Decimal(str(costo.valor)) if costo is not None else Decimal("0")


_QUE_PASO = {
    "sin_convenio": "Comida registrada sin convenio vigente ese mes.",
    "sobre_limite": "Comida por encima del cupo del convenio.",
    "fuera_de_fecha": "Comida en una fecha que el convenio no cubre.",
    "sin_marcacion": "Comida sin marcación del biométrico.",
}


class AdaptadorMedicos:
    """Lee las comidas del periodo de P7 (`comidas_del_periodo_para_cruce`)."""

    def _comidas(self, db: Session, periodo_id: int) -> list[dict]:
        periodo = parametros.obtener_periodo(db, periodo_id)
        if periodo is None:
            return []
        cruce = consumos.comidas_del_periodo_para_cruce(db, periodo.desde, periodo.hasta)
        return [c for c in cruce["comidas"] if not c["anulada"]]

    def _salida(self, db: Session, comida: dict, motivo: str) -> dict:
        fecha = date.fromisoformat(comida["fecha"])
        return {
            "fecha_servicio": fecha,
            "medico_id": comida["medico_id"],
            "comida_medico_id": comida["id"],
            "franja_id": comida["franja_id"],
            "que_paso": _QUE_PASO[motivo],
            "valor_en_juego": costo_vigente(
                db, comida["menu_dieta_id"], comida["franja_id"], fecha
            ),
        }

    def comidas_fuera_de_convenio(self, db: Session, periodo_id: int) -> list[dict]:
        return [
            self._salida(db, c, c["estado_convenio"])
            for c in self._comidas(db, periodo_id)
            if c["estado_convenio"] in _SIN_CONVENIO
        ]

    def comidas_sobre_limite(self, db: Session, periodo_id: int) -> list[dict]:
        return [
            self._salida(db, c, c["estado_convenio"])
            for c in self._comidas(db, periodo_id)
            if c["estado_convenio"] in _SOBRE_LIMITE
        ]

    def comidas_sin_marcacion(self, db: Session, periodo_id: int) -> list[dict]:
        # Solo las que se pagarían (dentro del convenio): las demás ya tienen su novedad.
        return [
            self._salida(db, c, "sin_marcacion")
            for c in self._comidas(db, periodo_id)
            if c["estado_convenio"] == _DENTRO and c["marcacion_id"] is None
        ]


class AdaptadorPacientes:
    """Regla S-14 de P4 (`supera_umbral_muchas_peticiones`)."""

    def supera_umbral_muchas_peticiones(
        self, db: Session, paciente_id: int, fecha: date, franja_id: int
    ) -> bool:
        return peticiones.supera_umbral_muchas_peticiones(db, paciente_id, fecha, franja_id)


_MEDICOS_REAL = AdaptadorMedicos()
_PACIENTES_REAL = AdaptadorPacientes()

# --- Registro (real por defecto, inyectable en pruebas) -----------------------------

_puerto_medicos: PuertoMedicos | None = None
_puerto_pacientes: PuertoPacientes | None = None


def registrar_puerto_medicos(puerto: PuertoMedicos | None) -> None:
    """Inyecta un doble (pruebas); `None` vuelve al adaptador real."""
    global _puerto_medicos
    _puerto_medicos = puerto


def registrar_puerto_pacientes(puerto: PuertoPacientes | None) -> None:
    """Inyecta un doble (pruebas); `None` vuelve al adaptador real."""
    global _puerto_pacientes
    _puerto_pacientes = puerto


def puerto_medicos() -> PuertoMedicos:
    return _puerto_medicos or _MEDICOS_REAL


def puerto_pacientes() -> PuertoPacientes:
    return _puerto_pacientes or _PACIENTES_REAL


__all__ = [
    "AdaptadorMedicos",
    "AdaptadorPacientes",
    "costo_vigente",
    "PuertoMedicos",
    "PuertoPacientes",
    "puerto_medicos",
    "puerto_pacientes",
    "registrar_puerto_medicos",
    "registrar_puerto_pacientes",
]

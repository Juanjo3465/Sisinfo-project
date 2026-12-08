"""Contrato de P4 con `programacion` (P3): lo único que P4 usa de su servicio público.

El `Protocol` documenta y tipa esa dependencia; `programacion()` es la única puerta y
devuelve el servicio real de P3. Las pruebas de API corren contra P3 real en MySQL.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Protocol

from sqlalchemy.orm import Session

from sgda.modulos.programacion import servicio as _servicio_p3


class UbicacionPaciente(Protocol):
    """Lo que P4 usa de `programacion.dominio.Ubicacion`."""

    paciente_id: int
    servicio_id: int
    piso: int
    seccion_id: int
    seccion_codigo: str
    seccion_nombre: str
    cama_id: int | None
    cama_codigo: str | None
    edad: int | None
    generado_en: datetime


class ServicioProgramacion(Protocol):
    def ubicacion_actual(self, db: Session, paciente_id: int) -> UbicacionPaciente:
        """404 si el paciente no está en el último censo."""
        ...

    def prioridad_de(self, db: Session, paciente_id: int) -> tuple[int, int] | None:
        """`(orden, criterio_prioridad_id)` o `None`."""
        ...

    def pacientes_que_coinciden(
        self,
        db: Session,
        q: str,
        *,
        servicio_id: int | None = None,
        seccion_id: int | None = None,
        limite: int = ...,
    ) -> list[int]: ...

    def obtener_version_definitiva(self, db: Session, fecha: date, franja_id: int) -> dict | None:
        """`{id, numero, estado, definitiva, tardia}` de la versión activa o `None`."""
        ...

    def obtener_dieta_para_peticion(
        self, db: Session, paciente_id: int, fecha: date, franja_id: int
    ) -> list[dict]:
        """Bloquea versión y dietas del paciente. Cada dieta: `{id, registro,
        menu_dieta_id, estado, envio_id, observaciones: [{id, menu_dieta_id, cantidad,
        estado}]}`."""
        ...

    def reemplazar_dieta_por_peticion(
        self, db: Session, paciente_id: int, fecha: date, franja_id: int, peticion_id: int
    ) -> dict:
        """`{dietas_reemplazadas: [{id, menu_dieta_id, registro}],
        observaciones_canceladas: [id], dieta_ya_enviada}`. P4 no usa
        `dieta_ya_enviada` (lo calcula su dominio)."""
        ...

    def listar_servicios(self, db: Session) -> Any:
        """`RespuestaServicios`: áreas → servicios (piso, nombre) → secciones (código,
        nombre). P4 lo usa para los nombres de servicio y sección de las respuestas."""
        ...

    def registrar_proveedor_consumos_peticiones(self, funcion: Any) -> None:
        """P3 llama `funcion(db, paciente_id, desde, hasta, franja_id)` en el historial."""
        ...

    def listar_criterios(self, db: Session) -> Any:
        """`RespuestaCriterios`: criterios de prioridad con su nombre."""
        ...


def programacion() -> ServicioProgramacion:
    """Servicio público de P3 (única puerta hacia `programacion`)."""
    return _servicio_p3  # type: ignore[return-value]

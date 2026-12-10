"""Rutas HTTP de `reportes` [API 14]. Solo traduce HTTP ↔ servicio [LT 5.2].

Orden (D7): las rutas fijas (`/reportes/desempeno`, `/desempeno/exportar`,
`/consumo`, `/presupuesto`, `/exportar`) van **antes** de
`/reportes/{reporte_id:int}`. Starlette prueba las rutas en orden y una ruta con
parámetro declarada antes sombrearía a las fijas; `:int` además la limita a números.

También monta aquí los `…/exportar` de las listas de [API 16] y la guía de Por
despachar [API 7] (ver `listas.py`). `reportes` se registra al final: las que un
router ajeno sombrea con su `/{id}` están en `test_rutas_exportar.py` (D7).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from sgda.core.db import caso_de_uso, sesion_bd
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.reportes import esquemas, exportacion, listas, servicio
from sgda.modulos.reportes.esquemas import (
    FiltrosExportarDesempeno,
    FiltrosHistorial,
    FiltrosReportes,
)

Usuario = Annotated[UsuarioActual, Depends(usuario_actual)]
Db = Annotated[Session, Depends(sesion_bd)]

router = APIRouter(tags=["reportes"])


@router.get("/reportes/desempeno")
def reporte_desempeno(
    filtros: Annotated[FiltrosReportes, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    # Transacción: con un periodo abierto también refresca su foto «actual» (D6).
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return servicio.desempeno(db, usuario, filtros)

    return _hacer(db)


@router.get("/reportes/desempeno/exportar")
def exportar_desempeno(
    filtros: Annotated[FiltrosExportarDesempeno, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> Response:
    resultado = servicio.exportar_desempeno(db, usuario, filtros, filtros.formato)
    return exportacion.respuesta_http(resultado)


@router.get("/reportes/consumo")
def reporte_consumo(
    filtros: Annotated[FiltrosReportes, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.consumo(db, usuario, filtros)


@router.get("/reportes/presupuesto")
def reporte_presupuesto(
    filtros: Annotated[FiltrosReportes, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.presupuesto(db, usuario, filtros)


@router.get("/reportes")
def historial_reportes(
    filtros: Annotated[FiltrosHistorial, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.historial(db, usuario, filtros)


@router.get("/reportes/exportar")
def exportar_historial_reportes(
    filtros: Annotated[esquemas.ExportarHistorial, Query()], usuario: Usuario, db: Db
) -> Response:
    return _exportar(db, usuario, "historial_reportes", filtros)


# Siempre la última de `/reportes`: con parámetro.
@router.get("/reportes/{reporte_id:int}")
def obtener_reporte(
    reporte_id: Annotated[int, Path(ge=1)],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.obtener_reporte(db, usuario, reporte_id)


# --- `…/exportar` de las listas de [API 16] y Por despachar [API 7] -----------------


def _exportar(db: Session, usuario: UsuarioActual, fuente: str, filtros, **ids: int) -> Response:
    resultado = listas.exportar_lista(db, usuario, listas.LISTAS[fuente], filtros, **ids)
    return exportacion.respuesta_http(resultado)


@router.get("/programacion/exportar")
def exportar_por_despachar(
    filtros: Annotated[esquemas.ExportarPorDespachar, Query()], usuario: Usuario, db: Db
) -> Response:
    return exportacion.respuesta_http(listas.exportar_por_despachar(db, usuario, filtros))


@router.get("/dietas-programadas/exportar")
def exportar_dietas(
    filtros: Annotated[esquemas.ExportarDietas, Query()], usuario: Usuario, db: Db
) -> Response:
    return _exportar(db, usuario, "dietas_programadas", filtros)


@router.get("/versiones-programacion/exportar")
def exportar_versiones(
    filtros: Annotated[esquemas.ExportarVersiones, Query()], usuario: Usuario, db: Db
) -> Response:
    return _exportar(db, usuario, "versiones_programacion", filtros)


@router.get("/pacientes/{paciente_id:int}/consumos/exportar")
def exportar_consumos_paciente(
    paciente_id: Annotated[int, Path(ge=1)],
    filtros: Annotated[esquemas.ExportarConsumos, Query()],
    usuario: Usuario,
    db: Db,
) -> Response:
    return _exportar(db, usuario, "consumos_paciente", filtros, paciente_id=paciente_id)


@router.get("/cargas/exportar")
def exportar_cargas(
    filtros: Annotated[esquemas.ExportarCargas, Query()], usuario: Usuario, db: Db
) -> Response:
    return _exportar(db, usuario, "cargas", filtros)


@router.get("/convenios/cambios/exportar")
def exportar_cambios_convenio(
    filtros: Annotated[esquemas.ExportarCambiosConvenio, Query()], usuario: Usuario, db: Db
) -> Response:
    return _exportar(db, usuario, "cambios_convenio", filtros)


@router.get("/medicos/{medico_id:int}/comidas/exportar")
def exportar_comidas_medico(
    medico_id: Annotated[int, Path(ge=1)],
    filtros: Annotated[esquemas.ExportarComidasMedico, Query()],
    usuario: Usuario,
    db: Db,
) -> Response:
    return _exportar(db, usuario, "comidas_medico", filtros, medico_id=medico_id)


@router.get("/usuarios/cambios/exportar")
def exportar_cambios_usuarios(
    filtros: Annotated[esquemas.ExportarCambiosUsuarios, Query()], usuario: Usuario, db: Db
) -> Response:
    return _exportar(db, usuario, "cambios_usuarios", filtros)


@router.get("/peticiones-extra/exportar")
def exportar_peticiones(
    filtros: Annotated[esquemas.ExportarPeticiones, Query()], usuario: Usuario, db: Db
) -> Response:
    return _exportar(db, usuario, "peticiones_extra", filtros)


@router.get("/envios/exportar")
def exportar_envios(
    filtros: Annotated[esquemas.ExportarEnvios, Query()], usuario: Usuario, db: Db
) -> Response:
    return _exportar(db, usuario, "envios", filtros)


@router.get("/novedades/exportar")
def exportar_novedades(
    filtros: Annotated[esquemas.ExportarNovedades, Query()], usuario: Usuario, db: Db
) -> Response:
    return _exportar(db, usuario, "novedades", filtros)


@router.get("/periodos/{periodo_id:int}/ajustes/exportar")
def exportar_ajustes(
    periodo_id: Annotated[int, Path(ge=1)],
    filtros: Annotated[esquemas.ExportarAjustes, Query()],
    usuario: Usuario,
    db: Db,
) -> Response:
    return _exportar(db, usuario, "ajustes_periodo", filtros, periodo_id=periodo_id)

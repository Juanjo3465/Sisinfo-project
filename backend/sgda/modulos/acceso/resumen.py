"""Proveedor de resumen de Inicio para `admin_ti` [API 4], [LT 5.4], [D3], [guía P1 T7].

Se registra en `inicio.servicio.registrar_resumen` al importarse el submódulo
(lo hace `sgda.main` al arrancar).
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso.modelos import CambioUsuario, Usuario
from sgda.modulos.inicio import servicio as inicio


def resumen_admin_ti(db: Session, _usuario) -> list[dict]:
    """Bloques de resumen para el panel de Administración TI [D3]."""
    activos = int(db.scalar(select(func.count(Usuario.id)).where(Usuario.estado == "activo")) or 0)
    desactivados = int(
        db.scalar(
            select(func.count(Usuario.id)).where(
                Usuario.estado == "desactivado", Usuario.usuario != "sistema"
            )
        )
        or 0
    )
    corte_30d = ahora_utc().replace(tzinfo=None) - timedelta(days=30)
    sin_actividad = int(
        db.scalar(
            select(func.count(Usuario.id)).where(
                Usuario.estado == "activo",
                or_(Usuario.ultimo_ingreso.is_(None), Usuario.ultimo_ingreso < corte_30d),
            )
        )
        or 0
    )
    ultimos_5 = (
        db.execute(
            select(CambioUsuario)
            .order_by(CambioUsuario.en.desc(), CambioUsuario.id.desc())
            .limit(5)
        )
        .scalars()
        .all()
    )
    ultimo_detalle = (
        f"Último: {ultimos_5[0].accion} ({ultimos_5[0].motivo[:40]})"
        if ultimos_5
        else "Sin cambios recientes"
    )
    return [
        {
            "id": "usuarios_activos",
            "titulo": "Usuarios activos",
            "valor": str(activos),
            "detalle": f"{desactivados} desactivados",
            "tono": "neutro",
            "accion": {"texto": "Ver usuarios", "ruta": "/admin/usuarios"},
        },
        {
            "id": "sin_actividad_30d",
            "titulo": "Sin actividad > 30 días",
            "valor": str(sin_actividad),
            "detalle": "Cuentas activas sin ingreso reciente",
            "tono": "atencion" if sin_actividad > 0 else "neutro",
            "accion": {
                "texto": "Revisar cuentas",
                "ruta": "/admin/usuarios?sin_actividad=30",
            },
        },
        {
            "id": "ultimos_cambios",
            "titulo": "Últimos cambios",
            "valor": str(len(ultimos_5)),
            "detalle": ultimo_detalle,
            "tono": "neutro",
            "accion": {"texto": "Ver historial", "ruta": "/admin/historiales/usuarios"},
        },
    ]


inicio.registrar_resumen("admin_ti", resumen_admin_ti)

"""Proveedor de resumen de Inicio para `admin_ti` [API 4], [LT 5.4], [D3], [guía P1 T7].

Se registra en `inicio.servicio.registrar_resumen` al importarse el submódulo
(lo hace `sgda.main` al arrancar).
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso import repositorio
from sgda.modulos.inicio import servicio as inicio

_ETIQUETAS_ACCION = {
    "creacion": "Creación de usuario",
    "edicion": "Edición",
    "cambio_de_rol": "Cambio de rol",
    "cambio_de_permisos": "Cambio de permisos",
    "desactivacion": "Desactivación",
    "reactivacion": "Reactivación",
    "restablecimiento": "Restablecimiento de contraseña",
}


def resumen_admin_ti(db: Session, _usuario) -> list[dict]:
    """Bloques de resumen para el panel de Administración TI [D3]."""
    activos = repositorio.contar_usuarios_por_estado(db, "activo")
    desactivados = repositorio.contar_usuarios_por_estado(db, "desactivado")
    corte_30d = ahora_utc().replace(tzinfo=None) - timedelta(days=30)
    sin_actividad = repositorio.contar_usuarios_sin_actividad(db, corte_30d)
    ultimos_5 = repositorio.ultimos_cambios_globales(db, 5)
    if ultimos_5:
        ultimo = ultimos_5[0]
        etiqueta = _ETIQUETAS_ACCION.get(ultimo.accion, ultimo.accion)
        motivo = ultimo.motivo.strip()
        motivo_corto = f"{motivo[:40]}…" if len(motivo) > 40 else motivo
        ultimo_detalle = f"Último: {etiqueta} ({motivo_corto})"
    else:
        ultimo_detalle = "Sin cambios recientes"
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

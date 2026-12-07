"""Proveedor de resumen de Inicio para `docencia` [API 4], [LT 5.4], [guía P6 T4].

Se registra en `inicio.servicio.registrar_resumen` al importarse el submódulo
(lo hace `sgda.main` al arrancar). Sin datos personales [LT 11.5].
"""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from sgda.core.tiempo import ahora_utc, fecha_local
from sgda.modulos.convenios import dominio, repositorio
from sgda.modulos.inicio import servicio as inicio

_ETIQUETAS_CAMBIO = {
    "creado": "Convenio creado",
    "cupos": "Cupos actualizados",
    "fechas_especiales": "Fechas especiales",
    "tipo_menu": "Tipo de menú",
    "servicio": "Especialidad",
    "observaciones": "Observaciones",
    "terminado": "Convenio terminado",
}


def resumen_docencia(db: Session, _usuario) -> list[dict]:
    """Bloques de resumen para el panel de Inicio de Docencia [guía P6 T4]."""
    hoy = fecha_local(ahora_utc())
    mes_actual = date(hoy.year, hoy.month, 1)
    mes_texto = dominio.formatear_mes(mes_actual)

    conteos = repositorio.contar_convenios_mes_por_estado(db, mes_actual)
    vigentes = conteos.get("vigente", 0)
    terminados = conteos.get("terminado", 0)

    festivos_anio = repositorio.contar_festivos_activos_anio(db, hoy.year)
    total_cambios_mes = repositorio.contar_cambios_convenio_mes(db, mes_actual)
    ultimos = repositorio.ultimos_cambios_convenio(db, 1)
    if ultimos:
        ultimo = ultimos[0]
        etiqueta = _ETIQUETAS_CAMBIO.get(ultimo.cambio, ultimo.cambio)
        ultimo_detalle = f"Último: {etiqueta} ({ultimo.origen})"
    else:
        ultimo_detalle = "Sin cambios recientes"

    return [
        {
            "id": "convenios_vigentes",
            "titulo": f"Convenios vigentes ({mes_texto})",
            "valor": str(vigentes),
            "detalle": f"{terminados} terminados en el mes",
            "tono": "neutro",
            "accion": {"texto": "Ver convenios", "ruta": "/docencia/convenios"},
        },
        {
            "id": "festivos_anio",
            "titulo": f"Festivos {hoy.year}",
            "valor": str(festivos_anio),
            "detalle": "Calendario oficial activo",
            "tono": "neutro",
            "accion": {"texto": "Ver festivos", "ruta": "/docencia/festivos"},
        },
        {
            "id": "ultimos_cambios_convenios",
            "titulo": f"Cambios del mes ({mes_texto})",
            "valor": str(total_cambios_mes),
            "detalle": ultimo_detalle,
            "tono": "neutro",
            "accion": {"texto": "Ver historial", "ruta": "/docencia/historiales/convenios"},
        },
    ]


inicio.registrar_resumen("docencia", resumen_docencia)

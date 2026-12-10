"""Proveedor de resumen de Inicio para `hoteleria` [API 4], [LT 5.4], [guía P10 T4].

Se registra en `inicio.servicio.registrar_resumen` al importarse el submódulo (lo hace
`sgda.main` al arrancar). Solo lee: nunca guarda la foto provisional. Sin datos personales
[LT 11.5]."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from sgda.modulos.inicio import servicio as inicio
from sgda.modulos.liquidacion import servicio
from sgda.modulos.parametros import servicio as parametros_servicio


def _pesos(valor: Decimal) -> str:
    """`112661633` -> `$ 112.661.633` (separador de miles de Colombia)."""
    return "$ " + f"{int(valor):,}".replace(",", ".")


def resumen_hoteleria(db: Session, _usuario) -> list[dict]:
    periodo = parametros_servicio.periodo_de_fecha(db, parametros_servicio.fecha_hoy())
    if periodo is None:
        return [
            {
                "id": "liquidacion_periodo",
                "titulo": "Liquidación del periodo",
                "valor": "—",
                "detalle": "Hoy no hay un periodo definido",
                "tono": "atencion",
                "accion": {"texto": "Ver periodos", "ruta": "/hoteleria/periodos"},
            }
        ]
    totales, estado, pendientes = servicio.total_actual_de_periodo(db, periodo)
    etiqueta = "Final" if estado == "final" else "Provisional"
    detalle = f"{etiqueta} · {totales.registros} servicios"
    if pendientes:
        detalle += " · actualizando cálculos"
    return [
        {
            "id": "liquidacion_periodo",
            "titulo": f"Liquidación de {periodo.nombre}",
            "valor": _pesos(totales.total),
            "detalle": detalle,
            "tono": "atencion" if pendientes else "neutro",
            "accion": {
                "texto": "Ver liquidación",
                "ruta": f"/hoteleria/periodos/{periodo.id}/liquidacion",
            },
        }
    ]


inicio.registrar_resumen("hoteleria", resumen_hoteleria)

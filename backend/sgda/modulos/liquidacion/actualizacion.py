"""Mantiene `servicio_prestado` al día a partir de los eventos [guía P10 T3], [LT 6].

Cada función lee el **estado actual** del registro de origen (no confía en el payload) y hace
`upsert` por `clave_origen`: correr dos veces el mismo evento, o recibirlo fuera de orden,
deja el mismo resultado (CL-02). Nunca toca un periodo `aprobado` (CL-04, CL-06).

Hoy cubre las comidas de médicos (P7). Las dietas, observaciones y peticiones (P4/P5) y los
ajustes (P9) se agregan aquí cuando esos paquetes estén en `main`.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from sgda.modulos.consumos_medicos import servicio as consumos_servicio
from sgda.modulos.liquidacion import dominio, repositorio
from sgda.modulos.parametros import servicio as parametros_servicio

CONCEPTO_COMIDA = "menu_medico"
SUBCATEGORIA_COMIDA = "comida_medico"
SOLICITANTE_COMIDA = "hoteleria"


class SinPrecio(ValueError):
    """No hay costo vigente para armar la línea. El evento queda `fallido` y se reintenta:
    perder la fila en silencio dejaría la liquidación incompleta."""


def _periodo_editable(db, periodo) -> bool:
    return periodo is not None and periodo.estado != "aprobado"


def aplicar_comida(db, comida_medico_id: int) -> str:
    """Refleja una `comida_medico` en `servicio_prestado`. Devuelve qué pasó:
    `creada`, `actualizada`, `anulada` o `ignorada`."""
    comida = consumos_servicio.obtener_comida_para_liquidacion(db, comida_medico_id)
    clave = dominio.clave_comida(comida_medico_id)
    if comida is None:
        return "ignorada"

    existente = repositorio.obtener_por_clave(db, clave, bloquear=True)
    if existente is not None:
        previo = parametros_servicio.obtener_periodo(db, existente.periodo_id)
        if not _periodo_editable(db, previo):
            return "ignorada"

    if comida["anulada"]:
        if existente is None:
            return "ignorada"
        existente.estado = "anulado"
        existente.liquidable = False
        db.flush()
        return "anulada"

    fecha = date.fromisoformat(comida["fecha"])
    periodo = parametros_servicio.periodo_de_fecha(db, fecha)
    if not _periodo_editable(db, periodo):
        return "ignorada"

    liquidable, motivo = dominio.decidir_liquidable_comida(
        comida["estado_convenio"], comida["marcacion_id"]
    )
    valores = _valores_comida(db, comida, fecha, periodo.id, liquidable, motivo)
    _, creada = repositorio.upsert_servicio_prestado(db, clave, valores)
    return "creada" if creada else "actualizada"


def _valores_comida(
    db, comida: dict[str, Any], fecha: date, periodo_id: int, liquidable: bool, motivo: str | None
) -> dict[str, Any]:
    costo = parametros_servicio.obtener_costo_vigente(
        db, comida["menu_dieta_id"], comida["franja_id"], fecha
    )
    if costo is None:
        raise SinPrecio(
            f"Sin costo vigente para el ítem {comida['menu_dieta_id']} "
            f"(franja {comida['franja_id']}) el {fecha.isoformat()}."
        )
    impuesto = parametros_servicio.obtener_impuesto_vigente(db, CONCEPTO_COMIDA, fecha)
    porcentaje = Decimal(impuesto.porcentaje) if impuesto is not None else dominio.CERO
    valor, valor_impuesto = dominio.calcular_linea(1, Decimal(costo.valor), porcentaje)
    return {
        "periodo_id": periodo_id,
        "fecha": fecha,
        "franja_id": comida["franja_id"],
        "area_id": None,
        "servicio_id": None,
        "seccion_id": None,
        "especialidad_id": None,
        "concepto": CONCEPTO_COMIDA,
        "subcategoria": SUBCATEGORIA_COMIDA,
        "menu_dieta_id": comida["menu_dieta_id"],
        "solicitante": SOLICITANTE_COMIDA,
        "solicitado_por": None,
        "origen": comida["origen"],
        "cantidad": 1,
        "costo_id": costo.id,
        "valor_unitario": Decimal(costo.valor),
        "valor": valor,
        "impuesto_porcentaje": porcentaje,
        "valor_impuesto": valor_impuesto,
        "liquidable": liquidable,
        "motivo_no_liquidable": motivo,
        "tardio": False,
        "prioridad_orden": None,
        "estado": "vigente",
        "dieta_programada_id": None,
        "observacion_dieta_id": None,
        "peticion_extra_id": None,
        "comida_medico_id": comida["id"],
        "ajuste_id": None,
    }

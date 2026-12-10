"""Mantiene `servicio_prestado` al día a partir de los eventos [guía P10 T3], [LT 6].

Cada función lee el **estado actual** del registro de origen (no confía en el payload) y hace
`upsert` por `clave_origen`: correr dos veces el mismo evento, o recibirlo fuera de orden,
deja el mismo resultado (CL-02). Nunca toca un periodo `aprobado` (CL-04, CL-06).

Cubre las comidas de médicos (P7) y las dietas, observaciones y peticiones que salen en un
envío (P3/P4/P5). Los ajustes y novedades (P9) se agregan aquí cuando P9 esté en `main`.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from sgda.core.errores import NoEncontrado
from sgda.modulos.acceso import servicio as acceso_servicio
from sgda.modulos.consumos_medicos import servicio as consumos_servicio
from sgda.modulos.envios import servicio as envios_servicio
from sgda.modulos.liquidacion import dominio, puertos, repositorio
from sgda.modulos.parametros import servicio as parametros_servicio
from sgda.modulos.peticiones import servicio as peticiones_servicio
from sgda.modulos.programacion import servicio as programacion_servicio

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


# --- Dietas, observaciones y peticiones de un envío (P3, P4, P5) -------------------------

CONCEPTO_DIETA = "dieta"
CONCEPTO_ADICIONAL = "adicional"
SUBCATEGORIA_OBSERVACION = "observacion"
SUBCATEGORIA_DIETA_ADICIONAL = "dieta_adicional"
SUBCATEGORIA_PRODUCTO = "producto"
SUBCATEGORIAS_DE_AREA = ("hospitalizacion", "urgencias")
# Solo estos estados llegan a facturación; el resto (programada, reemplazada, cancelada y
# no_elaborada) nunca fue servido y no crea fila [guía P10 §2].
ESTADOS_QUE_SE_LIQUIDAN = (dominio.ESTADO_ENVIADA, dominio.ESTADO_NO_ENTREGADA)


def _solicitante_de_peticion(roles: dict[int, dict], usuario_id: int) -> str:
    rol = (roles.get(usuario_id) or {}).get("rol") or {}
    codigo = str(rol.get("codigo") or "")
    if codigo.startswith("nutri"):
        return "nutricion"
    if codigo.startswith("enfer"):
        return "enfermeria"
    return "hoteleria"


def _linea_de_costo(
    db, menu_dieta_id: int, franja_id: int, fecha: date, concepto: str, cantidad: int
) -> dict[str, Any]:
    costo = parametros_servicio.obtener_costo_vigente(db, menu_dieta_id, franja_id, fecha)
    if costo is None:
        raise SinPrecio(
            f"Sin costo vigente para el ítem {menu_dieta_id} (franja {franja_id}) "
            f"el {fecha.isoformat()}."
        )
    impuesto = parametros_servicio.obtener_impuesto_vigente(db, concepto, fecha)
    porcentaje = Decimal(impuesto.porcentaje) if impuesto is not None else dominio.CERO
    valor, valor_impuesto = dominio.calcular_linea(cantidad, Decimal(costo.valor), porcentaje)
    return {
        "costo_id": costo.id,
        "valor_unitario": Decimal(costo.valor),
        "valor": valor,
        "impuesto_porcentaje": porcentaje,
        "valor_impuesto": valor_impuesto,
    }


def _base_envio(
    db,
    clave: str,
    estado: str,
    clase: str,
    registro_id: int,
    fecha: date,
):
    """Decide si hay que escribir la fila. Devuelve `(periodo, liquidable, motivo)` o `None`."""
    existente = repositorio.obtener_por_clave(db, clave, bloquear=True)
    if existente is not None:
        previo = parametros_servicio.obtener_periodo(db, existente.periodo_id)
        if not _periodo_editable(db, previo):
            return None
    if estado not in ESTADOS_QUE_SE_LIQUIDAN:
        return None
    periodo = parametros_servicio.periodo_de_fecha(db, fecha)
    if not _periodo_editable(db, periodo):
        return None
    resolucion = None
    if estado == dominio.ESTADO_NO_ENTREGADA:
        resolucion = puertos.resolucion_de_registro(db, clase, registro_id)
    liquidable, motivo = dominio.decidir_liquidable_dieta(estado, resolucion)
    return periodo, liquidable, motivo


def _fila_envio(
    *,
    periodo_id: int,
    fecha: date,
    franja_id: int,
    area: dict | None,
    servicio_id: int,
    seccion_id: int,
    especialidad_id: int | None,
    concepto: str,
    subcategoria: str,
    menu_dieta_id: int,
    solicitante: str,
    solicitado_por: int | None,
    origen: str,
    cantidad: int,
    linea: dict[str, Any],
    liquidable: bool,
    motivo: str | None,
    tardio: bool,
    prioridad_orden: int | None,
    **origen_fk: int,
) -> dict[str, Any]:
    fila: dict[str, Any] = {
        "periodo_id": periodo_id,
        "fecha": fecha,
        "franja_id": franja_id,
        "area_id": area["area_id"] if area else None,
        "servicio_id": servicio_id,
        "seccion_id": seccion_id,
        "especialidad_id": especialidad_id,
        "concepto": concepto,
        "subcategoria": subcategoria,
        "menu_dieta_id": menu_dieta_id,
        "solicitante": solicitante,
        "solicitado_por": solicitado_por,
        "origen": origen,
        "cantidad": cantidad,
        **linea,
        "liquidable": liquidable,
        "motivo_no_liquidable": motivo,
        "tardio": tardio,
        "prioridad_orden": prioridad_orden,
        "estado": "vigente",
        "dieta_programada_id": None,
        "observacion_dieta_id": None,
        "peticion_extra_id": None,
        "comida_medico_id": None,
        "ajuste_id": None,
    }
    fila.update(origen_fk)
    return fila


def aplicar_elementos(
    db,
    *,
    envio_id: int | None = None,
    dieta_ids=(),
    observacion_ids=(),
    peticion_ids=(),
) -> dict[str, int]:
    """Refleja en `servicio_prestado` las dietas, observaciones y peticiones de un envío y/o de
    los ids dados (`ENVIO_CONFIRMADO`, `ENTREGA_MARCADA`). Lee el **estado actual** y hace
    `upsert` por `clave_origen`: repetir o desordenar eventos deja el mismo resultado (CL-02).

    Devuelve cuántas filas `creadas`, `actualizadas` e `ignoradas`."""
    cuenta = {"creadas": 0, "actualizadas": 0, "ignoradas": 0}
    elementos = programacion_servicio.obtener_elementos_para_liquidacion(
        db, envio_id=envio_id, dieta_ids=dieta_ids, observacion_ids=observacion_ids
    )
    peticiones = peticiones_servicio.obtener_peticiones_para_liquidacion(
        db, envio_id=envio_id, ids=peticion_ids
    )
    if not (elementos["dietas"] or elementos["observaciones"] or peticiones):
        return cuenta
    areas = programacion_servicio.obtener_areas_de_servicios(db)
    envios: dict[int, dict | None] = {}

    def encabezado(eid: int | None) -> dict:
        if eid is None:
            return {"origen": "sistema", "tardio": False}
        if eid not in envios:
            try:
                envios[eid] = envios_servicio.obtener_envio_para_liquidacion(db, eid)
            except NoEncontrado:
                envios[eid] = None
        return envios[eid] or {"origen": "sistema", "tardio": False}

    def anotar(resultado: str) -> None:
        cuenta[resultado] += 1

    def escribir(clave: str, base, construir) -> None:
        if base is None:
            anotar("ignoradas")
            return
        periodo, liquidable, motivo = base
        _, creada = repositorio.upsert_servicio_prestado(
            db, clave, construir(periodo.id, liquidable, motivo)
        )
        anotar("creadas" if creada else "actualizadas")

    def area_de(servicio_id: int) -> dict:
        area = areas.get(servicio_id)
        if area is None or area["area_codigo"] not in SUBCATEGORIAS_DE_AREA:
            raise ValueError(f"El servicio {servicio_id} no tiene un área facturable.")
        return area

    for dieta in elementos["dietas"]:
        # «Nada vía oral» (S-33) o sin ítem: no se prepara ni se cobra.
        if (
            not dominio.genera_servicio_de_dieta(dieta["sin_dieta"])
            or dieta["menu_dieta_id"] is None
        ):
            anotar("ignoradas")
            continue
        fecha = date.fromisoformat(dieta["fecha"])
        clave = dominio.clave_dieta(dieta["id"])
        envio = encabezado(dieta["envio_id"])
        base = _base_envio(db, clave, dieta["estado"], "dieta", dieta["id"], fecha)
        area = area_de(dieta["servicio_id"]) if base else None

        def construir(periodo_id, liquidable, motivo, d=dieta, f=fecha, e=envio, a=area):
            return _fila_envio(
                periodo_id=periodo_id,
                fecha=f,
                franja_id=d["franja_id"],
                area=a,
                servicio_id=d["servicio_id"],
                seccion_id=d["seccion_id"],
                especialidad_id=d["especialidad_id"],
                concepto=CONCEPTO_DIETA,
                subcategoria=a["area_codigo"],
                menu_dieta_id=d["menu_dieta_id"],
                solicitante="contingencia" if e["origen"] == "contingencia" else "dinamica",
                solicitado_por=None,
                origen=e["origen"],
                cantidad=1,
                linea=_linea_de_costo(db, d["menu_dieta_id"], d["franja_id"], f, CONCEPTO_DIETA, 1),
                liquidable=liquidable,
                motivo=motivo,
                tardio=e["tardio"],
                prioridad_orden=d["prioridad_orden"],
                dieta_programada_id=d["id"],
            )

        escribir(clave, base, construir)

    for obs in elementos["observaciones"]:
        fecha = date.fromisoformat(obs["fecha"])
        clave = dominio.clave_observacion(obs["id"])
        envio = encabezado(obs["envio_id"])
        base = _base_envio(db, clave, obs["estado"], "observacion", obs["id"], fecha)
        area = area_de(obs["servicio_id"]) if base else None

        def construir_obs(periodo_id, liquidable, motivo, o=obs, f=fecha, e=envio, a=area):
            return _fila_envio(
                periodo_id=periodo_id,
                fecha=f,
                franja_id=o["franja_id"],
                area=a,
                servicio_id=o["servicio_id"],
                seccion_id=o["seccion_id"],
                especialidad_id=o["especialidad_id"],
                concepto=CONCEPTO_ADICIONAL,
                subcategoria=SUBCATEGORIA_OBSERVACION,
                menu_dieta_id=o["menu_dieta_id"],
                solicitante="contingencia" if e["origen"] == "contingencia" else "dinamica",
                solicitado_por=None,
                origen=e["origen"],
                cantidad=o["cantidad"],
                linea=_linea_de_costo(
                    db, o["menu_dieta_id"], o["franja_id"], f, CONCEPTO_ADICIONAL, o["cantidad"]
                ),
                liquidable=liquidable,
                motivo=motivo,
                tardio=e["tardio"],
                prioridad_orden=o["prioridad_orden"],
                observacion_dieta_id=o["id"],
            )

        escribir(clave, base, construir_obs)

    roles = (
        acceso_servicio.obtener_usuarios_resumen(db, {p["registrada_por"] for p in peticiones})
        if peticiones
        else {}
    )
    for pet in peticiones:
        fecha = date.fromisoformat(pet["fecha"])
        clave = dominio.clave_peticion(pet["id"])
        envio = encabezado(pet["envio_id"])
        base = _base_envio(db, clave, pet["estado"], "peticion", pet["id"], fecha)
        area = area_de(pet["servicio_id"]) if base else None

        def construir_pet(periodo_id, liquidable, motivo, p=pet, f=fecha, e=envio, a=area):
            return _fila_envio(
                periodo_id=periodo_id,
                fecha=f,
                franja_id=p["franja_id"],
                area=a,
                servicio_id=p["servicio_id"],
                seccion_id=p["seccion_id"],
                especialidad_id=None,
                concepto=CONCEPTO_ADICIONAL,
                subcategoria=(
                    SUBCATEGORIA_DIETA_ADICIONAL if p["es_dieta"] else SUBCATEGORIA_PRODUCTO
                ),
                menu_dieta_id=p["menu_dieta_id"],
                solicitante=(
                    "contingencia"
                    if e["origen"] == "contingencia"
                    else _solicitante_de_peticion(roles, p["registrada_por"])
                ),
                solicitado_por=p["registrada_por"],
                origen=e["origen"],
                cantidad=p["cantidad"],
                linea=_linea_de_costo(
                    db, p["menu_dieta_id"], p["franja_id"], f, CONCEPTO_ADICIONAL, p["cantidad"]
                ),
                liquidable=liquidable,
                motivo=motivo,
                tardio=e["tardio"],
                prioridad_orden=p["prioridad_orden"],
                peticion_extra_id=p["id"],
            )

        escribir(clave, base, construir_pet)
    return cuenta

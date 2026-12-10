"""Novedades operativas de `cierre` (P9) desde los eventos de P4 y P5 [API 12], [API 17].

- `PETICION_REGISTRADA` (P4): `cambio_dieta_enviada` si la petición cambia una dieta ya
  enviada; `muchas_peticiones` si el paciente llega al umbral S-14.
- `PETICION_MODIFICADA` (P4): reevalúa `muchas_peticiones` en la franja nueva y la anterior.
- `PETICION_CANCELADA` (P4): cierra sola `muchas_peticiones` si baja del umbral (P9-D5).
- `ENTREGA_MARCADA` (P5, contrato §1.4 aprobado sin cambios): `no_elaborada` o `no_entregada`.
- `LIMITE_ENVIO_PASADO` (P5): `envio_sin_confirmar` de la sección.

Todas son idempotentes por `(periodo_id, clave)`: un evento repetido no duplica nada. Los
eventos solo traen identificadores [LT 11.5]; ubicación, menú y cantidad se leen de los
servicios públicos de P3 y P4. Una fecha sin periodo, o de un periodo aprobado, no crea
novedad.
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from sgda.core.tiempo import ahora_utc
from sgda.modulos.auditoria import servicio as auditoria
from sgda.modulos.cierre import dominio, puertos, repositorio
from sgda.modulos.cierre.modelos import Novedad, NovedadDestino, SeguimientoNovedad
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.peticiones import servicio as peticiones
from sgda.modulos.programacion import servicio as programacion

_log = logging.getLogger("sgda.cierre")

ESTADO_PERIODO_APROBADO = "aprobado"
ESTADOS_ELEMENTO_PENDIENTE = frozenset({"programada", "registrada"})

QUE_PASO = {
    dominio.TIPO_CAMBIO_DIETA_ENVIADA: "Se pidió un cambio de dieta después de enviar la dieta.",
    dominio.TIPO_MUCHAS_PETICIONES: (
        "El paciente llegó al número de peticiones extra de la franja (S-14)."
    ),
    dominio.TIPO_NO_ELABORADA: "El contratista marcó el elemento como no elaborado.",
    dominio.TIPO_NO_ENTREGADA: "El contratista marcó el elemento como no entregado.",
    dominio.TIPO_ENVIO_SIN_CONFIRMAR: "La sección no confirmó el envío antes del límite.",
}
CERRADA_BAJO_UMBRAL = "Cerrada sola: las peticiones de la franja bajaron del límite."

# Clase del elemento marcado (clave del evento) → columna de la novedad.
COLUMNA_POR_CLASE = {
    "dieta": "dieta_programada_id",
    "observacion": "observacion_dieta_id",
    "peticion": "peticion_extra_id",
}


def _ahora():
    return ahora_utc().replace(tzinfo=None)


def crear_novedad(db: Session, tipo: str, clave: str, fecha: date, **campos) -> Novedad | None:
    """Crea la novedad operativa si su periodo la admite y no existe ya (idempotente)."""
    periodo = parametros.periodo_de_fecha(db, fecha)
    if periodo is None or periodo.estado == ESTADO_PERIODO_APROBADO:
        return None
    if repositorio.novedad_por_clave(db, periodo.id, clave) is not None:
        return None
    novedad = Novedad(
        periodo_id=periodo.id,
        tipo=tipo,
        momento=dominio.MOMENTO_POR_TIPO[tipo],
        origen=dominio.ORIGEN_POR_TIPO[tipo],
        clave=clave,
        fecha_servicio=fecha,
        que_paso=campos.pop("que_paso", None) or QUE_PASO[tipo],
        estado=dominio.ESTADO_ABIERTA,
        detectada_en=_ahora(),
        registros_afectados=campos.pop("registros_afectados", 1),
        valor_en_juego=campos.pop("valor_en_juego", Decimal("0")),
        **campos,
    )
    db.add(novedad)
    db.flush()
    for rol in dominio.destinos_de(tipo):
        db.add(NovedadDestino(novedad_id=novedad.id, rol_codigo=rol))
    return novedad


def cerrar_sola(db: Session, novedad: Novedad, texto: str, *, carga_id: int | None = None) -> bool:
    """Cierra una novedad **abierta** sin intervención del líder, con seguimiento y bitácora.
    Nunca toca una ya resuelta o cerrada (inmutabilidad de resoluciones humanas)."""
    if novedad.estado != dominio.ESTADO_ABIERTA:
        return False
    novedad.estado = dominio.ESTADO_CERRADA
    novedad.resolucion_observacion = texto
    novedad.resuelta_en = _ahora()
    if carga_id is not None:
        novedad.cerrada_por_carga_id = carga_id
    db.add(SeguimientoNovedad(novedad_id=novedad.id, en=_ahora(), descripcion=texto))
    despues: dict = {"estado": dominio.ESTADO_CERRADA}
    if carga_id is not None:
        despues["cerrada_por_carga_id"] = carga_id
    auditoria.registrar(
        db,
        None,
        "cerrar",
        tabla="novedad",
        registro_id=novedad.id,
        antes={"estado": dominio.ESTADO_ABIERTA},
        despues=despues,
    )
    return True


def _valor(db: Session, info: dict) -> Decimal:
    franja = None if info.get("es_dieta") is False else info["franja_id"]
    costo = puertos.costo_vigente(db, info["menu_dieta_id"], franja, info["fecha"])
    if costo == 0 and franja is None:
        costo = puertos.costo_vigente(db, info["menu_dieta_id"], info["franja_id"], info["fecha"])
    return costo * info.get("cantidad", 1)


# --- muchas_peticiones (S-14, P9-D5) --------------------------------------------------


def clave_muchas_peticiones(fecha: date, franja_id: int, paciente_id: int) -> str:
    return dominio.clave_novedad(dominio.TIPO_MUCHAS_PETICIONES, fecha, franja_id, paciente_id)


def evaluar_muchas_peticiones(
    db: Session,
    paciente_id: int,
    fecha: date,
    franja_id: int,
    *,
    servicio_id: int | None = None,
    seccion_id: int | None = None,
) -> None:
    """Crea `muchas_peticiones` si el paciente llega al umbral; si bajó, la cierra sola."""
    clave = clave_muchas_peticiones(fecha, franja_id, paciente_id)
    if puertos.puerto_pacientes().supera_umbral_muchas_peticiones(
        db, paciente_id, fecha, franja_id
    ):
        crear_novedad(
            db,
            dominio.TIPO_MUCHAS_PETICIONES,
            clave,
            fecha,
            paciente_id=paciente_id,
            franja_id=franja_id,
            servicio_id=servicio_id,
            seccion_id=seccion_id,
        )
        return
    periodo = parametros.periodo_de_fecha(db, fecha)
    if periodo is None:
        return
    novedad = repositorio.novedad_por_clave(db, periodo.id, clave)
    if novedad is not None:
        cerrar_sola(db, novedad, CERRADA_BAJO_UMBRAL)


# --- Manejadores de eventos -----------------------------------------------------------


def al_peticion_registrada(db: Session, datos: dict) -> None:
    peticion_id = int(datos["peticion_id"])
    info = peticiones.datos_para_novedad(db, [peticion_id]).get(peticion_id)
    if info is None:
        return
    if datos.get("cambio_dieta_enviada"):
        crear_novedad(
            db,
            dominio.TIPO_CAMBIO_DIETA_ENVIADA,
            dominio.clave_novedad(dominio.TIPO_CAMBIO_DIETA_ENVIADA, peticion_id),
            info["fecha"],
            paciente_id=info["paciente_id"],
            franja_id=info["franja_id"],
            servicio_id=info["servicio_id"],
            seccion_id=info["seccion_id"],
            peticion_extra_id=peticion_id,
            valor_en_juego=_valor(db, info),
        )
    if not info["es_dieta"]:
        evaluar_muchas_peticiones(
            db,
            info["paciente_id"],
            info["fecha"],
            info["franja_id"],
            servicio_id=info["servicio_id"],
            seccion_id=info["seccion_id"],
        )


def al_peticion_modificada(db: Session, datos: dict) -> None:
    """Si la petición cambió de franja, el conteo cambia en las dos franjas."""
    peticion_id = int(datos["peticion_id"])
    info = peticiones.datos_para_novedad(db, [peticion_id]).get(peticion_id)
    if info is None or info["es_dieta"]:
        return
    franjas = {info["franja_id"], datos.get("franja_anterior_id")} - {None}
    for franja_id in franjas:
        evaluar_muchas_peticiones(
            db,
            info["paciente_id"],
            info["fecha"],
            int(franja_id),
            servicio_id=info["servicio_id"],
            seccion_id=info["seccion_id"],
        )


def al_peticion_cancelada(db: Session, datos: dict) -> None:
    if datos.get("es_dieta"):
        return
    evaluar_muchas_peticiones(
        db, int(datos["paciente_id"]), date.fromisoformat(datos["fecha"]), int(datos["franja_id"])
    )


def _info_elemento(db: Session, clase: str, elemento_id: int) -> dict | None:
    if clase == "peticion":
        return peticiones.datos_para_novedad(db, [elemento_id]).get(elemento_id)
    if clase == "dieta":
        return programacion.datos_para_novedad(db, dieta_ids=[elemento_id])["dietas"].get(
            elemento_id
        )
    return programacion.datos_para_novedad(db, observacion_ids=[elemento_id])["observaciones"].get(
        elemento_id
    )


def al_entrega_marcada(db: Session, datos: dict) -> None:
    """Contrato de P5 (§1.4, aprobado sin cambios): exactamente uno de `dieta_id`,
    `observacion_id` o `peticion_id`, y `no_elaborada` (`true`) o no entregada."""
    clase = next((c for c in COLUMNA_POR_CLASE if datos.get(f"{c}_id") is not None), None)
    if clase is None:
        _log.warning("entrega_marcada sin elemento")
        return
    elemento_id = int(datos[f"{clase}_id"])
    info = _info_elemento(db, clase, elemento_id)
    if info is None:
        return
    tipo = dominio.TIPO_NO_ELABORADA if datos.get("no_elaborada") else dominio.TIPO_NO_ENTREGADA
    crear_novedad(
        db,
        tipo,
        dominio.clave_novedad(tipo, clase, elemento_id),
        info["fecha"],
        paciente_id=info["paciente_id"],
        franja_id=info["franja_id"],
        servicio_id=info["servicio_id"],
        seccion_id=info["seccion_id"],
        valor_en_juego=_valor(db, info),
        **{COLUMNA_POR_CLASE[clase]: elemento_id},
    )


def pendientes_de_seccion(db: Session, fecha: date, franja_id: int, seccion_id: int) -> dict:
    """Dietas (programadas, con servicio) y peticiones sin enviar de la sección."""
    base = programacion.elementos_de_seccion_para_envio(db, fecha, franja_id, seccion_id)
    dietas = [
        d["id"] for d in base["dietas"] if d["estado"] == "programada" and not d.get("sin_servicio")
    ]
    peticiones_ids = [
        p["id"] for p in peticiones.peticiones_pendientes_de_envio(db, fecha, franja_id, seccion_id)
    ]
    return {"dietas": dietas, "peticiones": peticiones_ids}


def al_limite_envio_pasado(db: Session, datos: dict) -> None:
    fecha = date.fromisoformat(datos["fecha"])
    franja_id = int(datos["franja_id"])
    seccion_id = int(datos["seccion_id"])
    pendientes = pendientes_de_seccion(db, fecha, franja_id, seccion_id)
    total = len(pendientes["dietas"]) + len(pendientes["peticiones"])
    if total == 0:
        return
    infos = [
        *programacion.datos_para_novedad(db, dieta_ids=pendientes["dietas"])["dietas"].values(),
        *peticiones.datos_para_novedad(db, pendientes["peticiones"]).values(),
    ]
    crear_novedad(
        db,
        dominio.TIPO_ENVIO_SIN_CONFIRMAR,
        dominio.clave_novedad(dominio.TIPO_ENVIO_SIN_CONFIRMAR, fecha, franja_id, seccion_id),
        fecha,
        franja_id=franja_id,
        servicio_id=programacion.servicio_de_seccion(db, seccion_id),
        seccion_id=seccion_id,
        registros_afectados=total,
        valor_en_juego=sum((_valor(db, i) for i in infos), Decimal("0")),
    )


__all__ = [
    "al_entrega_marcada",
    "al_limite_envio_pasado",
    "al_peticion_cancelada",
    "al_peticion_modificada",
    "al_peticion_registrada",
    "cerrar_sola",
    "crear_novedad",
    "evaluar_muchas_peticiones",
    "pendientes_de_seccion",
]

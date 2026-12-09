"""Semillas de envíos (P5): un envío a tiempo de la sección con dietas de hoy en almuerzo.

Sintético y de ejemplo. No siembra envíos tardíos ni marcas (quedan para pruebas).
Idempotente: si ya hay un envío del sistema, no hace nada. En producción no siembra."""

from __future__ import annotations

from sqlalchemy import select

from sgda.core.tiempo import ahora_utc
from sgda.modulos.envios import repositorio
from sgda.modulos.envios.modelos import Envio
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.programacion import servicio as programacion
from sgda.semillas import ID_SISTEMA, Contexto, registrar_grupo


def sembrar(ctx: Contexto) -> None:
    if ctx.entorno == "produccion":
        return
    db = ctx.db
    hoy = parametros.fecha_hoy()
    franja_id = next(
        (f["id"] for f in parametros.obtener_franjas_del_dia(db, hoy) if f["nombre"] == "Almuerzo"),
        None,
    )
    if franja_id is None:
        return
    secciones = programacion.secciones_con_dietas_de_franja(db, hoy, franja_id)
    if not secciones:
        return
    seccion_id = min(secciones)
    base = programacion.elementos_de_seccion_para_envio(db, hoy, franja_id, seccion_id)
    dietas = [d for d in base["dietas"] if d["estado"] == "programada" and not d["sin_servicio"]]
    if not dietas:
        return
    envio = repositorio.crear_envio(
        db,
        fecha=hoy,
        franja_id=franja_id,
        servicio_id=programacion.servicio_de_seccion(db, seccion_id),
        seccion_id=seccion_id,
        modo="seccion",
        version_id=dietas[0]["version_id"],
        origen="sistema",
        fila_carga_id=None,
        elementos=len(dietas),
        tardio=False,
        confirmado_por=ID_SISTEMA,
        confirmado_en=ahora_utc().replace(tzinfo=None),
    )
    programacion.marcar_enviadas(db, envio.id, [d["id"] for d in dietas], [])


def _ya_aplicado(db) -> bool:
    return (
        db.scalar(select(Envio.id).where(Envio.confirmado_por == ID_SISTEMA).limit(1)) is not None
    )


registrar_grupo(
    "envios", sembrar, depende_de=("parametros", "programacion"), ya_aplicado=_ya_aplicado
)

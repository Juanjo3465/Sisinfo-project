"""Semillas de envíos (P5), sintéticas y de ejemplo, del almuerzo de hoy.

- Primera sección con dietas pendientes: un envío a tiempo con todo lo pendiente.
- Segunda sección: una dieta marcada «no elaborada» (CL-05) y el resto en un envío
  tardío (`tardio = True`).

Idempotente: si ya hay un envío del sistema, no hace nada. En producción no siembra."""

from __future__ import annotations

from sqlalchemy import select

from sgda.core.tiempo import ahora_utc
from sgda.modulos.envios import repositorio
from sgda.modulos.envios.modelos import Envio
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.programacion import servicio as programacion
from sgda.semillas import ID_SISTEMA, Contexto, registrar_grupo

JUSTIFICACION_EJEMPLO = "Dato de ejemplo: no elaborada en la semilla."


def _pendientes(base: dict) -> list[int]:
    return [
        d["id"] for d in base["dietas"] if d["estado"] == "programada" and not d["sin_servicio"]
    ]


def _enviar(db, hoy, franja_id, seccion_id, dietas, tardio: bool, ahora) -> None:
    base = programacion.elementos_de_seccion_para_envio(db, hoy, franja_id, seccion_id)
    version_id = next(d["version_id"] for d in base["dietas"] if d["id"] in dietas)
    envio = repositorio.crear_envio(
        db,
        fecha=hoy,
        franja_id=franja_id,
        servicio_id=programacion.servicio_de_seccion(db, seccion_id),
        seccion_id=seccion_id,
        modo="seccion",
        version_id=version_id,
        origen="sistema",
        fila_carga_id=None,
        elementos=len(dietas),
        tardio=tardio,
        confirmado_por=ID_SISTEMA,
        confirmado_en=ahora.replace(tzinfo=None),
    )
    programacion.marcar_enviadas(db, envio.id, dietas, [])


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
    secciones = sorted(programacion.secciones_con_dietas_de_franja(db, hoy, franja_id))
    if not secciones:
        return
    ahora = ahora_utc()
    primera = secciones[0]
    dietas_primera = _pendientes(
        programacion.elementos_de_seccion_para_envio(db, hoy, franja_id, primera)
    )
    if not dietas_primera:
        return
    _enviar(db, hoy, franja_id, primera, dietas_primera, tardio=False, ahora=ahora)

    if len(secciones) < 2:
        return
    segunda = secciones[1]
    dietas_segunda = _pendientes(
        programacion.elementos_de_seccion_para_envio(db, hoy, franja_id, segunda)
    )
    if not dietas_segunda:
        return
    no_elaborada, *resto = dietas_segunda
    programacion.marcar_entrega(
        db, "no_elaborada", [no_elaborada], [], ID_SISTEMA, JUSTIFICACION_EJEMPLO, ahora
    )
    if resto:
        _enviar(db, hoy, franja_id, segunda, resto, tardio=True, ahora=ahora)


def _ya_aplicado(db) -> bool:
    return (
        db.scalar(select(Envio.id).where(Envio.confirmado_por == ID_SISTEMA).limit(1)) is not None
    )


registrar_grupo(
    "envios", sembrar, depende_de=("parametros", "programacion"), ya_aplicado=_ya_aplicado
)

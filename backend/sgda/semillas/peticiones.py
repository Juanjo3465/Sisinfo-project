"""Semillas de `peticiones` (P4): solo ejemplos para desarrollo y pruebas.

Idempotente: cada petición se busca por su clave natural (paciente, producto, fecha y
franja) antes de crearla. En producción no siembra nada. Datos sintéticos: los
pacientes de ejemplo los siembra el grupo `programacion` (S-17, Ley 1581).
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select

from sgda.core.tiempo import ahora_utc
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.parametros.modelos import MenuDieta
from sgda.modulos.peticiones import dominio
from sgda.modulos.peticiones.modelos import PeticionExtra
from sgda.modulos.programacion import servicio as programacion
from sgda.modulos.programacion.modelos import Paciente
from sgda.semillas import ID_SISTEMA, Contexto, crear_si_falta, registrar_grupo

# (historia clínica del paciente de ejemplo de P3, código del adicional, franja, cantidad).
_EJEMPLOS = (
    ("9000000001", "GEL", "Almuerzo", 1),
    ("9000000002", "YOG", "Comida", 2),
    ("9000000003", "GEL", "Onces", 1),
)


def _sin_zona(instante):
    return instante.replace(tzinfo=None)


def _ejemplos(ctx: Contexto, hoy: date) -> None:
    franjas = {
        f.nombre: f
        for f in dominio.franjas_desde_parametros(
            parametros.obtener_franjas_del_dia(ctx.db, hoy), hoy
        )
    }
    ahora = _sin_zona(ahora_utc())
    for historia, codigo, nombre_franja, cantidad in _EJEMPLOS:
        paciente_id = ctx.db.scalar(
            select(Paciente.id).where(Paciente.historia_clinica == historia)
        )
        menu_id = ctx.db.scalar(
            select(MenuDieta.id).where(
                MenuDieta.codigo == codigo, MenuDieta.categoria == dominio.CATEGORIA_ADICIONAL
            )
        )
        franja = franjas.get(nombre_franja)
        if paciente_id is None or menu_id is None or franja is None:
            continue
        ubicacion = programacion.ubicacion_actual(ctx.db, paciente_id)
        prioridad = programacion.prioridad_de(ctx.db, paciente_id)
        crear_si_falta(
            ctx,
            PeticionExtra,
            {"paciente_id": paciente_id, "menu_dieta_id": menu_id, "fecha": hoy,
             "franja_id": franja.id},
            {
                "servicio_id": ubicacion.servicio_id, "seccion_id": ubicacion.seccion_id,
                "cama_id": ubicacion.cama_id, "es_dieta": False, "cantidad": cantidad,
                "entrega_tipo": dominio.ENTREGA_FRANJA, "hora_entrega": _sin_zona(franja.inicio),
                "editable_hasta": None, "estado": dominio.ESTADO_REGISTRADA,
                "prioridad_orden": prioridad[0] if prioridad else None,
                "criterio_prioridad_id": prioridad[1] if prioridad else None,
                "registrada_por": ID_SISTEMA, "registrada_en": ahora,
            },
        )  # fmt: skip


def sembrar(ctx: Contexto) -> None:
    if ctx.entorno != "produccion":
        _ejemplos(ctx, parametros.fecha_hoy())


def _ya_aplicado(db) -> bool:
    return (
        db.scalar(select(PeticionExtra.id).where(PeticionExtra.registrada_por == ID_SISTEMA))
        is not None
    )


registrar_grupo(
    "peticiones", sembrar, depende_de=("parametros", "programacion"), ya_aplicado=_ya_aplicado
)

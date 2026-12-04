from __future__ import annotations

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from sgda.core.errores import Codigos, Conflicto, DatosInvalidos
from sgda.modulos.programacion.modelos import (
    Area,
    CriterioPrioridad,
    EquivalenciaTexto,
    Seccion,
    Servicio,
)

_LLAVE_DUPLICADA = 1062
_REFERENCIA_INEXISTENTE = 1452


def listar_areas(db: Session) -> list[Area]:
    return list(db.scalars(select(Area).order_by(Area.id)))


def listar_servicios(db: Session) -> list[Servicio]:
    return list(db.scalars(select(Servicio).order_by(Servicio.piso, Servicio.id)))


def listar_secciones(db: Session) -> list[Seccion]:
    return list(db.scalars(select(Seccion).order_by(Seccion.codigo, Seccion.id)))


def criterios_por_id(db: Session) -> dict[int, CriterioPrioridad]:
    return {c.id: c for c in db.scalars(select(CriterioPrioridad))}


def consulta_equivalencias(
    tipo: str | None, activa: bool | None, prefijo: str | None
) -> Select[tuple[EquivalenciaTexto]]:
    consulta = select(EquivalenciaTexto)
    if tipo is not None:
        consulta = consulta.where(EquivalenciaTexto.tipo == tipo)
    if activa is not None:
        consulta = consulta.where(EquivalenciaTexto.activa == activa)
    if prefijo:
        consulta = consulta.where(
            EquivalenciaTexto.texto_normalizado.startswith(prefijo, autoescape=True)
        )
    return consulta.order_by(EquivalenciaTexto.creada_en.desc(), EquivalenciaTexto.id.desc())


def buscar_equivalencia(db: Session, tipo: str, texto_normalizado: str) -> EquivalenciaTexto | None:
    return db.scalar(
        select(EquivalenciaTexto).where(
            EquivalenciaTexto.tipo == tipo,
            EquivalenciaTexto.texto_normalizado == texto_normalizado,
        )
    )


def bloquear_equivalencia(db: Session, equivalencia_id: int) -> EquivalenciaTexto | None:
    return db.scalar(
        select(EquivalenciaTexto).where(EquivalenciaTexto.id == equivalencia_id).with_for_update()
    )


def guardar_equivalencia(db: Session, equivalencia: EquivalenciaTexto) -> EquivalenciaTexto:
    try:
        with db.begin_nested():
            db.add(equivalencia)
            db.flush()
    except IntegrityError as error:
        numero = getattr(error.orig, "args", [None])[0]
        if numero == _LLAVE_DUPLICADA:
            raise Conflicto(
                "Ya existe una equivalencia de ese tipo con ese texto.", Codigos.YA_EXISTE
            ) from error
        if numero == _REFERENCIA_INEXISTENTE:
            campo = "franja_id" if "franja" in str(error.orig) else "menu_dieta_id"
            raise DatosInvalidos(
                {campo: "No existe en el catálogo del contrato."},
                mensaje="El ítem o la franja elegidos no existen.",
            ) from error
        raise
    return equivalencia

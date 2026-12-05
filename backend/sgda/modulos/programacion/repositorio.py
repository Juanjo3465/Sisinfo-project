from __future__ import annotations

from sqlalchemy import Select, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from sgda.core.errores import Codigos, Conflicto, DatosInvalidos
from sgda.modulos.programacion.modelos import (
    Area,
    CambioPrioridad,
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


def listar_criterios(db: Session) -> list[CriterioPrioridad]:
    return list(db.scalars(select(CriterioPrioridad).order_by(CriterioPrioridad.orden)))


def secciones_con_criterio(db: Session) -> list[Seccion]:
    return list(
        db.scalars(
            select(Seccion)
            .where(Seccion.criterio_prioridad_id.is_not(None))
            .order_by(Seccion.codigo, Seccion.id)
        )
    )


def codigos_de_criterios(db: Session) -> set[str]:
    return set(db.scalars(select(CriterioPrioridad.codigo)))


def mayor_orden(db: Session) -> int:
    return db.scalar(select(func.max(CriterioPrioridad.orden))) or 0


def obtener_criterio(db: Session, criterio_id: int) -> CriterioPrioridad | None:
    return db.get(CriterioPrioridad, criterio_id)


def bloquear_criterio(db: Session, criterio_id: int) -> CriterioPrioridad | None:
    return db.scalar(
        select(CriterioPrioridad).where(CriterioPrioridad.id == criterio_id).with_for_update()
    )


def bloquear_criterios(db: Session) -> list[CriterioPrioridad]:
    return list(
        db.scalars(select(CriterioPrioridad).order_by(CriterioPrioridad.id).with_for_update())
    )


def bloquear_seccion(db: Session, seccion_id: int) -> Seccion | None:
    return db.scalar(select(Seccion).where(Seccion.id == seccion_id).with_for_update())


def obtener_seccion(db: Session, seccion_id: int) -> Seccion | None:
    return db.get(Seccion, seccion_id)


def guardar(db: Session, fila: object) -> None:
    try:
        with db.begin_nested():
            db.add(fila)
            db.flush()
    except IntegrityError as error:
        if getattr(error.orig, "args", [None])[0] == _LLAVE_DUPLICADA:
            raise Conflicto(
                "Ya existe un registro con esos datos; recarga e inténtalo de nuevo.",
                Codigos.YA_EXISTE,
            ) from error
        raise


def reordenar_criterios(db: Session, ids_en_orden: list[int], mayor: int) -> None:
    db.flush()
    db.execute(
        update(CriterioPrioridad)
        .where(CriterioPrioridad.id.in_(ids_en_orden))
        .values(orden=CriterioPrioridad.orden + mayor)
        .execution_options(synchronize_session=False)
    )
    for posicion, criterio_id in enumerate(ids_en_orden, start=1):
        db.execute(
            update(CriterioPrioridad)
            .where(CriterioPrioridad.id == criterio_id)
            .values(orden=posicion, version=CriterioPrioridad.version + 1)
            .execution_options(synchronize_session=False)
        )
    db.expire_all()


def agregar_cambio(db: Session, cambio: CambioPrioridad) -> None:
    db.add(cambio)
    db.flush()

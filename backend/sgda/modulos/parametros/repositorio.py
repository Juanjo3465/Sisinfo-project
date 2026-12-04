"""Consultas y escrituras de `parametros` con SQLAlchemy [LT 5.2].

El repositorio no revisa permisos ni abre transacciones: solo arma consultas y
escrituras. Las reglas y la transacción las pone `servicio`.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from sgda.modulos.parametros.modelos import (
    Contrato,
    Costo,
    Franja,
    HorarioFranja,
    Impuesto,
    MenuDieta,
    MenuFranja,
    Periodo,
    ReglaFranja,
    VigenciaPresupuestal,
)

# --- Contrato -------------------------------------------------------------------


def contrato_vigente_en(db: Session, fecha: date) -> Contrato | None:
    """Contrato cuya vigencia cubre `fecha` (un solo contrato vigente por fecha)."""
    return db.execute(
        select(Contrato).where(
            Contrato.vigente_desde <= fecha,
            Contrato.vigente_hasta >= fecha,
        )
    ).scalar_one_or_none()


def contrato_mas_reciente(db: Session) -> Contrato | None:
    """El contrato de vigencia más reciente (para cuando no hay uno vigente a hoy)."""
    return db.execute(
        select(Contrato).order_by(Contrato.vigente_desde.desc(), Contrato.id.desc()).limit(1)
    ).scalar_one_or_none()


def contratos_que_traslapan(
    db: Session, desde: date, hasta: date, excluir_id: int | None = None
) -> Contrato | None:
    """Primer contrato cuya vigencia se traslapa con `[desde, hasta]` (si existe)."""
    consulta = select(Contrato).where(
        Contrato.vigente_desde <= hasta,
        Contrato.vigente_hasta >= desde,
    )
    if excluir_id is not None:
        consulta = consulta.where(Contrato.id != excluir_id)
    return db.execute(consulta.limit(1)).scalar_one_or_none()


def obtener_contrato_por_id(db: Session, contrato_id: int) -> Contrato | None:
    return db.get(Contrato, contrato_id)


def listar_contratos(db: Session) -> list[Contrato]:
    """Todos los contratos ordenados por vigencia (anteriores, vigente, siguiente)."""
    return list(db.execute(select(Contrato).order_by(Contrato.vigente_desde)).scalars().all())


def reemplazar_vigencias(db: Session, contrato_id: int, vigencias) -> None:
    """Deja las vigencias del contrato exactamente como la lista dada: actualiza las
    existentes por año, crea las nuevas y borra las que ya no están. `vigencia_
    presupuestal` es una tabla de configuración del contrato (no un registro de
    negocio con historial), así que aquí sí se pueden quitar filas que el usuario
    eliminó del formulario."""
    actuales = {v.anio: v for v in vigencias_de(db, contrato_id)}
    deseados = {v.anio: v for v in vigencias}
    for anio, entrada in deseados.items():
        existente = actuales.get(anio)
        if existente is None:
            db.add(
                VigenciaPresupuestal(
                    contrato_id=contrato_id,
                    anio=anio,
                    valor=entrada.valor,
                    motivo=entrada.motivo,
                )
            )
        else:
            existente.valor = entrada.valor
            existente.motivo = entrada.motivo
    for anio, existente in actuales.items():
        if anio not in deseados:
            db.delete(existente)
    db.flush()


def vigencias_de(db: Session, contrato_id: int) -> list[VigenciaPresupuestal]:
    return list(
        db.execute(
            select(VigenciaPresupuestal)
            .where(VigenciaPresupuestal.contrato_id == contrato_id)
            .order_by(VigenciaPresupuestal.anio)
        )
        .scalars()
        .all()
    )


# --- Lecturas para copiar un contrato (D1) --------------------------------------


def items_vigentes_en(db: Session, contrato_id: int, fecha: date) -> list[MenuDieta]:
    """Ítems del catálogo del contrato vigentes a `fecha` (sin fin, o que terminan
    en/después de `fecha`)."""
    return list(
        db.execute(
            select(MenuDieta).where(
                MenuDieta.contrato_id == contrato_id,
                MenuDieta.disponible_desde <= fecha,
                (MenuDieta.disponible_hasta.is_(None)) | (MenuDieta.disponible_hasta >= fecha),
            )
        )
        .scalars()
        .all()
    )


def costo_vigente(
    db: Session, menu_dieta_id: int, franja_id: int | None, fecha: date
) -> Costo | None:
    """Costo vigente de un ítem (y franja) a `fecha`."""
    consulta = select(Costo).where(
        Costo.menu_dieta_id == menu_dieta_id,
        Costo.vigente_desde <= fecha,
        (Costo.vigente_hasta.is_(None)) | (Costo.vigente_hasta >= fecha),
    )
    consulta = (
        consulta.where(Costo.franja_id == franja_id)
        if franja_id is not None
        else consulta.where(Costo.franja_id.is_(None))
    )
    return db.execute(consulta.order_by(Costo.vigente_desde.desc())).scalars().first()


def franjas_de_menu(db: Session, menu_dieta_id: int) -> list[int]:
    """IDs de las franjas asociadas a un ítem (tabla `menu_franja`)."""
    return list(
        db.execute(select(MenuFranja.franja_id).where(MenuFranja.menu_dieta_id == menu_dieta_id))
        .scalars()
        .all()
    )


def franjas_de_contrato(db: Session, contrato_id: int) -> list[Franja]:
    return list(
        db.execute(
            select(Franja)
            .where(Franja.contrato_id == contrato_id)
            .order_by(Franja.aplica_a, Franja.orden)
        )
        .scalars()
        .all()
    )


def horario_vigente(db: Session, franja_id: int, fecha: date) -> HorarioFranja | None:
    return (
        db.execute(
            select(HorarioFranja)
            .where(HorarioFranja.franja_id == franja_id, HorarioFranja.vigente_desde <= fecha)
            .order_by(HorarioFranja.vigente_desde.desc())
        )
        .scalars()
        .first()
    )


def regla_vigente(db: Session, franja_id: int, fecha: date) -> ReglaFranja | None:
    return (
        db.execute(
            select(ReglaFranja)
            .where(ReglaFranja.franja_id == franja_id, ReglaFranja.vigente_desde <= fecha)
            .order_by(ReglaFranja.vigente_desde.desc())
        )
        .scalars()
        .first()
    )


def impuestos_vigentes(db: Session, fecha: date) -> list[Impuesto]:
    """Un impuesto vigente por concepto a `fecha`."""
    filas = (
        db.execute(
            select(Impuesto)
            .where(
                Impuesto.vigente_desde <= fecha,
                (Impuesto.vigente_hasta.is_(None)) | (Impuesto.vigente_hasta >= fecha),
            )
            .order_by(Impuesto.concepto, Impuesto.vigente_desde.desc())
        )
        .scalars()
        .all()
    )
    vistos: dict[str, Impuesto] = {}
    for imp in filas:
        vistos.setdefault(imp.concepto, imp)
    return list(vistos.values())


# --- Periodos -------------------------------------------------------------------


def obtener_periodo(db: Session, periodo_id: int) -> Periodo | None:
    return db.get(Periodo, periodo_id)


def periodo_de_fecha(db: Session, fecha: date) -> Periodo | None:
    """Periodo cuyo rango `[desde, hasta]` contiene `fecha` (no se traslapan, así
    que hay a lo sumo uno)."""
    return db.execute(
        select(Periodo).where(Periodo.desde <= fecha, Periodo.hasta >= fecha)
    ).scalar_one_or_none()


def periodos_que_traslapan(
    db: Session, desde: date, hasta: date, excluir_id: int | None = None
) -> Periodo | None:
    """Primer periodo cuyo rango se traslapa con `[desde, hasta]` (si existe)."""
    consulta = select(Periodo).where(Periodo.desde <= hasta, Periodo.hasta >= desde)
    if excluir_id is not None:
        consulta = consulta.where(Periodo.id != excluir_id)
    return db.execute(consulta.limit(1)).scalar_one_or_none()


def consulta_periodos(
    db: Session,
    estado: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
) -> Select:
    """Consulta de periodos con filtros opcionales, ordenada por fecha e id
    (lo más reciente primero). La ejecuta `paginar`."""
    consulta = select(Periodo)
    if estado is not None:
        consulta = consulta.where(Periodo.estado == estado)
    if desde is not None:
        consulta = consulta.where(Periodo.hasta >= desde)
    if hasta is not None:
        consulta = consulta.where(Periodo.desde <= hasta)
    return consulta.order_by(Periodo.desde.desc(), Periodo.id.desc())


def bloquear_periodo(db: Session, periodo_id: int) -> Periodo | None:
    """Toma el periodo con `FOR UPDATE` para cambiar su estado [LT 7.4]."""
    return db.execute(
        select(Periodo).where(Periodo.id == periodo_id).with_for_update()
    ).scalar_one_or_none()

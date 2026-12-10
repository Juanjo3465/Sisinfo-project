"""Acceso a datos de `liquidacion` [MD 13]. Solo SQL; las reglas viven en `dominio` y la
orquestación en `servicio`.

Toda consulta es una suma sobre `servicio_prestado`. Las columnas por las que se agrupa salen
de un diccionario fijo (`COLUMNAS_DIMENSION`): nunca se interpola texto del usuario en el SQL.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import ColumnElement, Select, case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from sgda.modulos.liquidacion.dominio import CERO
from sgda.modulos.liquidacion.modelos import Liquidacion, LiquidacionResumen, ServicioPrestado

SP = ServicioPrestado

COLUMNAS_DIMENSION: dict[str, ColumnElement] = {
    "concepto": SP.concepto,
    "subcategoria": SP.subcategoria,
    "area": SP.area_id,
    "servicio": SP.servicio_id,
    "seccion": SP.seccion_id,
    "especialidad": SP.especialidad_id,
    "franja": SP.franja_id,
    "producto": SP.menu_dieta_id,
    "solicitante": SP.solicitante,
    "fecha": SP.fecha,
}

# Dimensiones cuyo valor es un id que `servicio` convierte en nombre.
DIMENSIONES_CON_ID = frozenset(
    {"area", "servicio", "seccion", "especialidad", "franja", "producto"}
)

# Valor de `liquidacion_resumen.valor_dimension` cuando la dimensión no aplica a la fila.
SIN_DATO = "sin_dato"


def condiciones(
    *,
    desde: date | None = None,
    hasta: date | None = None,
    periodo_id: int | None = None,
    concepto: str | None = None,
    subcategoria: str | None = None,
    area_id: int | None = None,
    servicio_id: int | None = None,
    seccion_id: int | None = None,
    especialidad_id: int | None = None,
    franja_id: int | None = None,
    solicitante: str | None = None,
    origen: str | None = None,
    liquidable: bool | None = True,
) -> list[ColumnElement[bool]]:
    """Condiciones de una consulta. Siempre solo lo `vigente` (lo anulado no cuenta).
    `liquidable=True` (por defecto) solo lo que se paga; `None`, todo; `False`, lo que no."""
    cond: list[ColumnElement[bool]] = [SP.estado == "vigente"]
    if desde is not None:
        cond.append(SP.fecha >= desde)
    if hasta is not None:
        cond.append(SP.fecha <= hasta)
    if liquidable is not None:
        cond.append(SP.liquidable.is_(liquidable))
    filtros = {
        SP.periodo_id: periodo_id,
        SP.concepto: concepto,
        SP.subcategoria: subcategoria,
        SP.area_id: area_id,
        SP.servicio_id: servicio_id,
        SP.seccion_id: seccion_id,
        SP.especialidad_id: especialidad_id,
        SP.franja_id: franja_id,
        SP.solicitante: solicitante,
        SP.origen: origen,
    }
    cond.extend(columna == valor for columna, valor in filtros.items() if valor is not None)
    return cond


def sumar(db: Session, cond: list[ColumnElement[bool]]) -> tuple[Decimal, Decimal, int]:
    """`(subtotal, impuestos, registros)` de las filas que cumplen `cond`."""
    fila = db.execute(
        select(
            func.coalesce(func.sum(SP.valor), 0),
            func.coalesce(func.sum(SP.valor_impuesto), 0),
            func.count(),
        ).where(*cond)
    ).one()
    return Decimal(fila[0]), Decimal(fila[1]), int(fila[2])


def agrupar(db: Session, cond: list[ColumnElement[bool]], dimensiones: tuple[str, ...]) -> list:
    """Una fila por grupo: las columnas de las dimensiones (en orden) y luego `registros`,
    `valor` e `impuestos` (solo lo liquidable), `filas` (todo lo que entró) y
    `valor_no_liquidable`. Con `cond` solo liquidable, `filas == registros`."""
    columnas = [COLUMNAS_DIMENSION[d] for d in dimensiones]
    liquidable = SP.liquidable.is_(True)
    consulta = (
        select(
            *columnas,
            func.coalesce(func.sum(case((liquidable, 1), else_=0)), 0).label("registros"),
            func.coalesce(func.sum(case((liquidable, SP.valor), else_=0)), 0).label("valor"),
            func.coalesce(func.sum(case((liquidable, SP.valor_impuesto), else_=0)), 0).label(
                "impuestos"
            ),
            func.count().label("filas"),
            func.coalesce(func.sum(case((~liquidable, SP.valor), else_=0)), 0).label(
                "valor_no_liquidable"
            ),
        )
        .where(*cond)
        .group_by(*columnas)
        .order_by(*columnas)
    )
    return list(db.execute(consulta).all())


def lineas_agrupadas(db: Session, cond: list[ColumnElement[bool]]) -> list:
    """Una fila por `(concepto, producto, franja, valor unitario, % impuesto)` con las sumas de
    `cantidad`, `valor` e impuesto: las líneas de la factura. Agrupar por precio unitario hace
    que `valor == valor_unitario × cantidad` exacto en cada línea."""
    claves = (
        SP.concepto,
        SP.menu_dieta_id,
        SP.franja_id,
        SP.valor_unitario,
        SP.impuesto_porcentaje,
    )
    consulta = (
        select(
            *claves,
            func.sum(SP.cantidad),
            func.sum(SP.valor),
            func.sum(SP.valor_impuesto),
        )
        .where(*cond)
        .group_by(*claves)
        .order_by(*claves)
    )
    return list(db.execute(consulta).all())


def cantidades_por_dia(db: Session, cond: list[ColumnElement[bool]]) -> list:
    """`(concepto, producto, franja, fecha, cantidad)`: la base de la matriz días × comida."""
    claves = (SP.concepto, SP.menu_dieta_id, SP.franja_id, SP.fecha)
    consulta = (
        select(*claves, func.sum(SP.cantidad)).where(*cond).group_by(*claves).order_by(*claves)
    )
    return list(db.execute(consulta).all())


def consulta_detalle(cond: list[ColumnElement[bool]]) -> Select[tuple[ServicioPrestado]]:
    """Detalle de lo servido, del más reciente al más antiguo (orden estable por `id`)."""
    return select(SP).where(*cond).order_by(SP.fecha.desc(), SP.id.desc())


def resumen_por_dimension(db: Session, periodo_id: int, dimension: str) -> list:
    """`(valor_de_la_dimension, registros, valor)` de lo liquidable de un periodo."""
    columna = COLUMNAS_DIMENSION[dimension]
    consulta = (
        select(
            columna,
            func.count(),
            func.coalesce(func.sum(SP.valor), 0),
        )
        .where(*condiciones(periodo_id=periodo_id))
        .group_by(columna)
        .order_by(columna)
    )
    return list(db.execute(consulta).all())


# --- Escritura de servicios prestados ---------------------------------------------


def obtener_por_clave(
    db: Session, clave_origen: str, *, bloquear: bool = False
) -> ServicioPrestado | None:
    consulta = select(SP).where(SP.clave_origen == clave_origen)
    if bloquear:
        consulta = consulta.with_for_update()
    return db.scalar(consulta)


def upsert_servicio_prestado(
    db: Session, clave_origen: str, valores: dict
) -> tuple[ServicioPrestado, bool]:
    """Crea o actualiza la fila de `clave_origen` y devuelve `(fila, creada)`.

    Idempotente y segura ante dos manejadores a la vez (CL-02): la restricción única de
    `clave_origen` decide quién crea; el otro vuelve a leer la fila y la actualiza."""
    fila = obtener_por_clave(db, clave_origen, bloquear=True)
    creada = False
    if fila is None:
        try:
            with db.begin_nested():
                fila = SP(clave_origen=clave_origen, **valores)
                db.add(fila)
                db.flush()
            return fila, True
        except IntegrityError:
            fila = obtener_por_clave(db, clave_origen, bloquear=True)
            if fila is None:
                raise
    for campo, valor in valores.items():
        setattr(fila, campo, valor)
    db.flush()
    return fila, creada


# --- Fotos de liquidación ---------------------------------------------------------


def obtener_foto(
    db: Session, periodo_id: int, estado: str, *, bloquear: bool = False
) -> Liquidacion | None:
    consulta = select(Liquidacion).where(
        Liquidacion.periodo_id == periodo_id, Liquidacion.estado == estado
    )
    if bloquear:
        consulta = consulta.with_for_update()
    return db.scalar(consulta)


def resumen_de_foto(db: Session, liquidacion_id: int) -> list[LiquidacionResumen]:
    return list(
        db.scalars(
            select(LiquidacionResumen)
            .where(LiquidacionResumen.liquidacion_id == liquidacion_id)
            .order_by(LiquidacionResumen.dimension, LiquidacionResumen.id)
        )
    )


def guardar_foto(
    db: Session,
    *,
    periodo_id: int,
    estado: str,
    calculada_en: datetime,
    subtotal: Decimal,
    impuestos: Decimal,
    valor_ajustes: Decimal,
    total: Decimal,
    registros: int,
    ajustes_incluidos: int,
    resumen: list[tuple[str, str, int, Decimal]],
    sobrescribir: bool = True,
) -> Liquidacion:
    """Crea o actualiza la foto `(periodo, estado)` y reemplaza su resumen.

    Con `sobrescribir=False` una foto que ya existe no se toca (la `final` es inmutable,
    CL-02). Es segura ante dos llamadas a la vez: la restricción única `(periodo, estado)`
    decide quién crea, y el otro vuelve a leer la fila ya creada."""
    foto = obtener_foto(db, periodo_id, estado, bloquear=True)
    if foto is None:
        try:
            with db.begin_nested():
                foto = Liquidacion(
                    periodo_id=periodo_id,
                    estado=estado,
                    calculada_en=calculada_en,
                    subtotal=subtotal,
                    impuestos=impuestos,
                    valor_ajustes=valor_ajustes,
                    total=total,
                    registros=registros,
                    ajustes_incluidos=ajustes_incluidos,
                )
                db.add(foto)
                db.flush()
        except IntegrityError:
            foto = obtener_foto(db, periodo_id, estado, bloquear=True)
            if foto is None:
                raise
            if not sobrescribir:
                return foto
        else:
            _reemplazar_resumen(db, foto, resumen)
            return foto
    elif not sobrescribir:
        return foto
    foto.calculada_en = calculada_en
    foto.subtotal = subtotal
    foto.impuestos = impuestos
    foto.valor_ajustes = valor_ajustes
    foto.total = total
    foto.registros = registros
    foto.ajustes_incluidos = ajustes_incluidos
    _reemplazar_resumen(db, foto, resumen)
    return foto


def _reemplazar_resumen(
    db: Session, foto: Liquidacion, resumen: list[tuple[str, str, int, Decimal]]
) -> None:
    for fila in resumen_de_foto(db, foto.id):
        db.delete(fila)
    db.flush()
    db.add_all(
        LiquidacionResumen(
            liquidacion_id=foto.id,
            dimension=dimension,
            valor_dimension=valor_dimension,
            registros=registros,
            valor=valor,
        )
        for dimension, valor_dimension, registros, valor in resumen
    )
    db.flush()


__all__ = [
    "CERO",
    "COLUMNAS_DIMENSION",
    "DIMENSIONES_CON_ID",
    "SIN_DATO",
    "agrupar",
    "cantidades_por_dia",
    "condiciones",
    "consulta_detalle",
    "guardar_foto",
    "lineas_agrupadas",
    "obtener_foto",
    "obtener_por_clave",
    "resumen_de_foto",
    "resumen_por_dimension",
    "sumar",
    "upsert_servicio_prestado",
]

"""Acceso a `peticion_extra` (única tabla de P4) [MD 8].

Toda consulta «por franja» filtra por `franja_id` (y `fecha`), nunca por rango de
`hora_entrega`: una dieta pedida en la ventana después de la franja queda con entrega
posterior a su fin pero sigue siendo de esa franja (D2).
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Select, case, func, literal, or_, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .dominio import ESTADO_CANCELADA, ESTADO_REGISTRADA
from .esquemas import FiltrosPeticiones
from .modelos import PeticionExtra

CLAVE_UNICA = "clave_unica"
CLAVE_CAMBIO_DIETA = "clave_cambio_dieta"


class PeticionDuplicada(Exception):
    """Choque con un único condicional; `clave` dice cuál (`CLAVE_UNICA` o
    `CLAVE_CAMBIO_DIETA`). El servicio lo traduce a 409 con quién la registró."""

    def __init__(self, clave: str) -> None:
        self.clave = clave
        super().__init__(clave)


def agregar(db: Session, peticion: PeticionExtra) -> PeticionExtra:
    """Inserta con un punto de guardado: el choque con el UNIQUE no tumba la transacción."""
    try:
        with db.begin_nested():
            db.add(peticion)
            db.flush()
    except IntegrityError as error:
        texto = str(error.orig)
        for clave in (CLAVE_CAMBIO_DIETA, CLAVE_UNICA):
            if clave in texto:
                raise PeticionDuplicada(clave) from error
        raise
    return peticion


def obtener(db: Session, peticion_id: int) -> PeticionExtra | None:
    return db.get(PeticionExtra, peticion_id)


def fecha_de(db: Session, peticion_id: int) -> date | None:
    """Solo la fecha, sin bloqueo: primer paso del patrón fecha → periodo → fila."""
    return db.scalar(select(PeticionExtra.fecha).where(PeticionExtra.id == peticion_id))


def guardar(db: Session, peticion: PeticionExtra, cambios: dict) -> PeticionExtra:
    """Aplica `cambios` DENTRO de un punto de guardado (`begin_nested` hace flush de lo
    pendiente antes del SAVEPOINT: un cambio previo chocaría en la transacción externa).
    Único condicional → `PeticionDuplicada`, con la fila de vuelta a su estado anterior.
    Una `version` vieja la detecta el ORM (`StaleDataError` → 409 `cambio_concurrente`)."""
    try:
        with db.begin_nested():
            for campo, valor in cambios.items():
                setattr(peticion, campo, valor)
            db.flush()
    except IntegrityError as error:
        texto = str(error.orig)
        for clave in (CLAVE_CAMBIO_DIETA, CLAVE_UNICA):
            if clave in texto:
                raise PeticionDuplicada(clave) from error
        raise
    return peticion


def bloquear_varias(db: Session, peticion_ids: list[int]) -> list[PeticionExtra]:
    """`FOR UPDATE` por clave primaria en orden de id (orden fijo, sin deadlocks cruzados)."""
    return list(
        db.scalars(
            select(PeticionExtra)
            .where(PeticionExtra.id.in_(sorted(set(peticion_ids))))
            .order_by(PeticionExtra.id)
            .with_for_update()
        )
    )


def consulta_lista(
    filtros: FiltrosPeticiones,
    pacientes: list[int] | None,
    menus: list[int] | None = None,
) -> Select:
    """Lista con lista blanca de filtros, orden estable `fecha DESC, id DESC` [LT 9.4].
    Índices: `servicio_fecha` (piso), `fecha_franja_estado` (franja/estado) y
    `paciente_fecha_franja` (búsqueda por paciente).

    Cuando hay búsqueda `q`, `pacientes` y `menus` traen los paciente_id y menu_dieta_id
    que coinciden (en P3 y P2); la petición entra si coincide por paciente **o** por
    producto. `None` en ambos = sin búsqueda `q`."""
    consulta = select(PeticionExtra).where(
        PeticionExtra.fecha.between(filtros.desde, filtros.hasta)
    )
    for columna, valor in (
        (PeticionExtra.servicio_id, filtros.servicio_id),
        (PeticionExtra.seccion_id, filtros.seccion_id),
        (PeticionExtra.franja_id, filtros.franja_id),
        (PeticionExtra.estado, filtros.estado),
        (PeticionExtra.es_dieta, filtros.es_dieta),
        (PeticionExtra.entrega_tipo, filtros.entrega_tipo),
    ):
        if valor is not None:
            consulta = consulta.where(columna == valor)
    if pacientes is not None or menus is not None:
        consulta = consulta.where(
            or_(
                PeticionExtra.paciente_id.in_(pacientes or []),
                PeticionExtra.menu_dieta_id.in_(menus or []),
            )
        )
    return consulta.order_by(PeticionExtra.fecha.desc(), PeticionExtra.id.desc())


def pendientes_de_envio(
    db: Session, fecha: date, franja_id: int, seccion_id: int | None = None
) -> list[PeticionExtra]:
    """Registradas de la franja (por `franja_id`, D2), por prioridad y hora de entrega
    (índice `fecha_franja_estado`)."""
    consulta = select(PeticionExtra).where(
        PeticionExtra.fecha == fecha,
        PeticionExtra.franja_id == franja_id,
        PeticionExtra.estado == ESTADO_REGISTRADA,
    )
    if seccion_id is not None:
        consulta = consulta.where(PeticionExtra.seccion_id == seccion_id)
    return list(
        db.scalars(
            consulta.order_by(
                PeticionExtra.prioridad_orden.is_(None),
                PeticionExtra.prioridad_orden,
                PeticionExtra.hora_entrega,
                PeticionExtra.id,
            )
        )
    )


def contar_por_estado(db: Session, fecha: date) -> dict[str, int]:
    """Peticiones de una fecha por estado (resumen de Inicio; índice `fecha_franja_estado`)."""
    filas = db.execute(
        select(PeticionExtra.estado, func.count())
        .where(PeticionExtra.fecha == fecha)
        .group_by(PeticionExtra.estado)
    )
    return {estado: int(total) for estado, total in filas.all()}


def _condiciones_hitos(desde: datetime, antes: datetime | None):
    """Las tres condiciones de hito-aviso (nueva, modificada, cancelada) acotadas a la
    ventana `[desde, antes)`. Cada aviso lleva su propio instante (M-3): una petición puede
    tener un hito dentro de la ventana y otro fuera, por eso la ventana se aplica por hito,
    no por la actividad máxima de la fila (F-3)."""
    nueva = (
        (PeticionExtra.estado == ESTADO_REGISTRADA)
        & PeticionExtra.vista_por_cocina_en.is_(None)
        & (PeticionExtra.registrada_en >= desde)
    )
    modificada = (PeticionExtra.estado == ESTADO_REGISTRADA) & (
        PeticionExtra.modificada_en >= desde
    )
    cancelada = PeticionExtra.cancelada_en >= desde
    if antes is not None:
        nueva = nueva & (PeticionExtra.registrada_en < antes)
        modificada = modificada & (PeticionExtra.modificada_en < antes)
        cancelada = cancelada & (PeticionExtra.cancelada_en < antes)
    return nueva, modificada, cancelada


def _actividad_en_ventana(desde: datetime, nueva, modificada, cancelada):
    """Mayor instante de hito **dentro de la ventana** de la petición, para ordenar el feed
    por hito y no por su actividad máxima (que podría ser un hito fuera de la ventana y
    arrastrar a la fila a una posición que no le toca, perdiendo avisos al cortar por
    `limite`, F-3). `desde` es el piso (todo hito elegible es `>= desde`), así GREATEST no
    devuelve NULL aunque un hito no aplique."""
    piso = literal(desde)
    return func.greatest(
        case((nueva, PeticionExtra.registrada_en), else_=piso),
        case((modificada, PeticionExtra.modificada_en), else_=piso),
        case((cancelada, PeticionExtra.cancelada_en), else_=piso),
    )


def novedades_para_cocina(
    db: Session,
    desde: datetime,
    fecha_minima: date,
    *,
    antes: datetime | None = None,
    limite: int = 200,
) -> list[PeticionExtra]:
    """Peticiones de `fecha_minima` en adelante con algún hito-aviso en `(antes, desde]`
    (registrada sin ver, modificada o cancelada), **ordenadas por el hito más reciente de
    la ventana** (no por id ni por la actividad máxima de la fila) para no perder los avisos
    recientes al topar con `limite` [F-1, F-3]. `antes` es el cursor temporal: cada hito
    cuenta solo si es **anterior** a ese instante, así una petición con dos hitos (p. ej.
    nueva y modificada) a ambos lados del corte aparece en la página que le toca, sin
    perderse. El cursor es por instante (microsegundos): dos avisos con el mismo instante
    exacto en el borde de página podrían repetirse o saltarse; en la práctica difieren.

    Devuelve filas; `inicio` las expande a un aviso por hito y vuelve a filtrar cada hito
    por `< antes` y ordenarlos, que es la paginación autoritativa a nivel de aviso."""
    nueva, modificada, cancelada = _condiciones_hitos(desde, antes)
    actividad = _actividad_en_ventana(desde, nueva, modificada, cancelada)
    consulta = select(PeticionExtra).where(
        PeticionExtra.fecha >= fecha_minima,
        or_(nueva, modificada, cancelada),
    )
    return list(
        db.scalars(consulta.order_by(actividad.desc(), PeticionExtra.id.desc()).limit(limite))
    )


def _de_la_franja(paciente_id: int, fecha: date, franja_id: int):
    return (
        PeticionExtra.paciente_id == paciente_id,
        PeticionExtra.fecha == fecha,
        PeticionExtra.franja_id == franja_id,
    )


def activa_del_mismo_producto(
    db: Session, paciente_id: int, menu_dieta_id: int, fecha: date, franja_id: int
) -> PeticionExtra | None:
    """La petición no cancelada que ocupa `clave_unica` (para el mensaje del 409)."""
    return db.scalars(
        select(PeticionExtra).where(
            *_de_la_franja(paciente_id, fecha, franja_id),
            PeticionExtra.menu_dieta_id == menu_dieta_id,
            PeticionExtra.estado != ESTADO_CANCELADA,
        )
    ).first()


def activa_de_dieta(
    db: Session, paciente_id: int, fecha: date, franja_id: int
) -> PeticionExtra | None:
    """La petición de dieta no cancelada que ocupa `clave_cambio_dieta`."""
    return db.scalars(
        select(PeticionExtra).where(
            *_de_la_franja(paciente_id, fecha, franja_id),
            PeticionExtra.es_dieta.is_(True),
            PeticionExtra.estado != ESTADO_CANCELADA,
        )
    ).first()


def peticiones_activas_paciente_franja(
    db: Session, paciente_id: int, fecha: date, franja_id: int, *, bloquear: bool = False
) -> list[PeticionExtra]:
    """Peticiones no canceladas del paciente en la franja (índice `paciente_fecha_franja`).
    Con `bloquear`, `FOR UPDATE` (cambio de dieta)."""
    consulta = (
        select(PeticionExtra)
        .where(
            *_de_la_franja(paciente_id, fecha, franja_id),
            PeticionExtra.estado != ESTADO_CANCELADA,
        )
        .order_by(PeticionExtra.id)
    )
    if bloquear:
        consulta = consulta.with_for_update()
    return list(db.scalars(consulta))


def productos_distintos(db: Session, paciente_id: int, fecha: date, franja_id: int) -> int:
    """S-14 / CL-16: productos distintos de adicionales no cancelados del paciente en la
    franja. Las peticiones de dieta no cuentan."""
    return db.scalar(
        select(func.count(func.distinct(PeticionExtra.menu_dieta_id))).where(
            *_de_la_franja(paciente_id, fecha, franja_id),
            PeticionExtra.es_dieta.is_(False),
            PeticionExtra.estado != ESTADO_CANCELADA,
        )
    )


def del_paciente(
    db: Session, paciente_id: int, desde: date, hasta: date, franja_id: int | None
) -> list[PeticionExtra]:
    """Historial de consumos (P3): índice `paciente_fecha_franja`, rango con tope."""
    consulta = select(PeticionExtra).where(
        PeticionExtra.paciente_id == paciente_id,
        PeticionExtra.fecha.between(desde, hasta),
    )
    if franja_id is not None:
        consulta = consulta.where(PeticionExtra.franja_id == franja_id)
    return list(
        db.scalars(consulta.order_by(PeticionExtra.fecha.desc(), PeticionExtra.hora_entrega.desc()))
    )


def del_rango(
    db: Session, desde: date, hasta: date, *, estados: set[str] | None = None
) -> list[PeticionExtra]:
    """Todas las peticiones con `fecha` en `[desde, hasta]`, de cualquier paciente, en una
    consulta (H-8: lectura por periodo para P8/P9/P10, sin usuario de sesión). Filtra por
    `estados` si se dan (p. ej. solo `enviada` para liquidación). Orden estable."""
    consulta = select(PeticionExtra).where(PeticionExtra.fecha.between(desde, hasta))
    if estados:
        consulta = consulta.where(PeticionExtra.estado.in_(sorted(estados)))
    return list(
        db.scalars(
            consulta.order_by(
                PeticionExtra.fecha, PeticionExtra.franja_id, PeticionExtra.hora_entrega,
                PeticionExtra.id,
            )
        )
    )  # fmt: skip


def de_las_franjas(db: Session, claves: set[tuple[int, date, int]]) -> list[PeticionExtra]:
    """Peticiones de varios `(paciente_id, fecha, franja_id)` en una consulta (D2)."""
    if not claves:
        return []
    columnas = tuple_(PeticionExtra.paciente_id, PeticionExtra.fecha, PeticionExtra.franja_id)
    return list(
        db.scalars(
            select(PeticionExtra)
            .where(columnas.in_(sorted(claves)))
            .order_by(PeticionExtra.hora_entrega, PeticionExtra.id)
        )
    )


def por_ids_para_envio(db: Session, peticion_ids: list[int]) -> list[PeticionExtra]:
    """Lectura sin bloquear para P5 (envíos, T2a)."""
    if not peticion_ids:
        return []
    return list(
        db.scalars(
            select(PeticionExtra)
            .where(PeticionExtra.id.in_(sorted(set(peticion_ids))))
            .order_by(PeticionExtra.id)
        )
    )


def de_envio(db: Session, envio_id: int) -> list[PeticionExtra]:
    """Lectura para el detalle de un envío (P5, T3a)."""
    return list(
        db.scalars(
            select(PeticionExtra)
            .where(PeticionExtra.envio_id == envio_id)
            .order_by(PeticionExtra.id)
        )
    )


def hay_peticion_enviada(db: Session, fecha: date, franja_id: int, paciente_id: int) -> bool:
    """¿Ya se envió una petición de ese paciente en la franja? (P5, contingencia PC-02)."""
    return (
        db.scalar(
            select(PeticionExtra.id)
            .where(
                PeticionExtra.fecha == fecha,
                PeticionExtra.franja_id == franja_id,
                PeticionExtra.paciente_id == paciente_id,
                PeticionExtra.envio_id.is_not(None),
            )
            .limit(1)
        )
        is not None
    )


def para_liquidacion(db: Session, envio_id: int | None, ids: list[int]) -> list[PeticionExtra]:
    """Peticiones de un envío y/o por id, sin bloquear (lectura para P10)."""
    condiciones = []
    if envio_id is not None:
        condiciones.append(PeticionExtra.envio_id == envio_id)
    if ids:
        condiciones.append(PeticionExtra.id.in_(ids))
    if not condiciones:
        return []
    return list(
        db.scalars(select(PeticionExtra).where(or_(*condiciones)).order_by(PeticionExtra.id))
    )

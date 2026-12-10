"""Acceso a datos de `carga`, `carga_archivo`, `carga_alcance`, `fila_carga` y
`observacion_carga` [MD 5]. Único lugar que lee y escribe esas tablas.

Nada aquí confirma ni revierte: la transacción es del caso de uso o del lote del trabajo
que llama [LT 7.2]. Nunca se borra (RNF-07)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from typing import Any

from sqlalchemy import Select, and_, false, func, or_, select, update
from sqlalchemy.orm import Session

from sgda.modulos.cargas.dominio import (
    ESTADOS_FILA_APLICABLE,
    TIPOS_QUE_NO_BLOQUEAN,
    TIPOS_SOLO_ACEPTAR,
    Alcance,
)
from sgda.modulos.cargas.modelos import (
    Carga,
    CargaAlcance,
    CargaArchivo,
    FilaCarga,
    ObservacionCarga,
)


def crear_carga(
    db: Session,
    *,
    tipo: str,
    subtipo: str | None,
    cargada_por: int,
    cargada_en: datetime,
    periodo_id: int | None,
    fecha_servicio: date | None,
    franja_id: int | None,
    tardia: bool,
    motivo: str | None,
    campos: dict[str, Any] | None = None,
) -> Carga:
    """Inserta la carga en `validando` con los contadores en cero y hace `flush`."""
    carga = Carga(
        tipo=tipo,
        subtipo=subtipo,
        cargada_por=cargada_por,
        cargada_en=cargada_en,
        periodo_id=periodo_id,
        fecha_servicio=fecha_servicio,
        franja_id=franja_id,
        tardia=tardia,
        motivo=motivo,
        campos=campos,
        filas_leidas=0,
        filas_validas=0,
        filas_con_error=0,
        filas_novedad=0,
        estado="validando",
    )
    db.add(carga)
    db.flush()
    return carga


def obtener_bloqueadas(db: Session, carga_ids: Iterable[int]) -> list[Carga]:
    """Varias cargas con `FOR UPDATE`, siempre en orden de `id`: dos procesos que
    bloquean los mismos conjuntos no se esperan en círculo."""
    ids = sorted(set(carga_ids))
    if not ids:
        return []
    return list(
        db.scalars(select(Carga).where(Carga.id.in_(ids)).order_by(Carga.id).with_for_update())
    )


def hay_cargas_en_estado(db: Session, estado: str, periodo_id: int | None) -> bool:
    consulta = select(Carga.id).where(Carga.estado == estado)
    if periodo_id is not None:
        consulta = consulta.where(Carga.periodo_id == periodo_id)
    return db.execute(consulta.limit(1)).first() is not None


def filas_aplicables(
    db: Session,
    carga_id: int,
    *,
    despues_de_id: int,
    limite: int,
    incluir_incluidas: bool = False,
) -> list[FilaCarga]:
    """Filas por aplicar (válidas, corregidas o de novedad) con `id` mayor al dado, en
    orden de `id` (índice `carga_estado_id`). Con `incluir_incluidas=True` incluye
    también las ya aplicadas en lotes anteriores (útil para cierre reanudable)."""
    estados = (*ESTADOS_FILA_APLICABLE, "incluida") if incluir_incluidas else ESTADOS_FILA_APLICABLE
    return list(
        db.scalars(
            select(FilaCarga)
            .where(
                FilaCarga.carga_id == carga_id,
                FilaCarga.estado.in_(estados),
                FilaCarga.id > despues_de_id,
            )
            .order_by(FilaCarga.id)
            .limit(limite)
        )
    )


def rango_fechas_validas_carga(
    db: Session,
    carga_id: int,
    *,
    excluir_numero_fila: int | None = None,
) -> tuple[date | None, date | None]:
    """Devuelve `(min_fecha, max_fecha)` de las filas aplicables/incluidas de la carga en una
    sola consulta agregada (O(1) para detectar mezcla de periodos sin cargar filas)."""
    estados = (*ESTADOS_FILA_APLICABLE, "incluida")
    consulta = select(func.min(FilaCarga.fecha), func.max(FilaCarga.fecha)).where(
        FilaCarga.carga_id == carga_id,
        FilaCarga.estado.in_(estados),
        FilaCarga.fecha.is_not(None),
    )
    if excluir_numero_fila is not None:
        consulta = consulta.where(FilaCarga.numero_fila != excluir_numero_fila)
    fila = db.execute(consulta).one()
    return fila[0], fila[1]


def filas_de_carga_por_medico_fecha(
    db: Session,
    carga_id: int,
    medico_id: int,
    fecha: date,
    *,
    excluir_numero_fila: int | None = None,
) -> list[FilaCarga]:
    """Consulta puntual de filas aplicables/incluidas de la carga para un `(medico_id, fecha)`
    específico (evita barridos O(N^2) al detectar duplicados intra-archivo)."""
    estados = (*ESTADOS_FILA_APLICABLE, "incluida")
    consulta = select(FilaCarga).where(
        FilaCarga.carga_id == carga_id,
        FilaCarga.estado.in_(estados),
        FilaCarga.medico_id == medico_id,
        FilaCarga.fecha == fecha,
    )
    if excluir_numero_fila is not None:
        consulta = consulta.where(FilaCarga.numero_fila != excluir_numero_fila)
    return list(db.scalars(consulta.order_by(FilaCarga.id)))


def correcciones_por_fila(db: Session, fila_ids: Iterable[int]) -> dict[int, dict[str, str]]:
    """`{fila_id: {campo: valor corregido}}` con lo corregido o aceptado con sugerencia."""
    ids = list(fila_ids)
    if not ids:
        return {}
    filas = db.execute(
        select(ObservacionCarga.fila_carga_id, ObservacionCarga.campo, ObservacionCarga.correccion)
        .where(
            ObservacionCarga.fila_carga_id.in_(ids),
            ObservacionCarga.estado.in_(("corregida", "aceptada")),
            ObservacionCarga.correccion.is_not(None),
        )
        .order_by(ObservacionCarga.id)
    ).all()
    resultado: dict[int, dict[str, str]] = {}
    for fila_id, campo, correccion in filas:
        resultado.setdefault(fila_id, {})[campo] = correccion
    return resultado


def marcar_filas_incluidas(db: Session, fila_ids: Iterable[int]) -> None:
    ids = list(fila_ids)
    if not ids:
        return
    db.execute(
        update(FilaCarga)
        .where(FilaCarga.id.in_(ids))
        .values(estado="incluida")
        .execution_options(synchronize_session=False)
    )
    db.flush()


def vincular_archivo(db: Session, carga_id: int, archivo_id: int) -> None:
    db.add(CargaArchivo(carga_id=carga_id, archivo_id=archivo_id))
    db.flush()


def fila_por_id(db: Session, fila_id: int) -> FilaCarga | None:
    return db.get(FilaCarga, fila_id)


def obtener(db: Session, carga_id: int) -> Carga | None:
    return db.get(Carga, carga_id)


def obtener_bloqueada(db: Session, carga_id: int) -> Carga | None:
    """La carga con `FOR UPDATE`: para cambiar su estado dentro del bloqueo [LT 7.4]."""
    return db.execute(
        select(Carga).where(Carga.id == carga_id).with_for_update()
    ).scalar_one_or_none()


def archivo_id_de(db: Session, carga_id: int) -> int | None:
    return db.scalar(select(CargaArchivo.archivo_id).where(CargaArchivo.carga_id == carga_id))


def carga_de_archivo(db: Session, archivo_id: int) -> Carga | None:
    return db.scalar(
        select(Carga)
        .join(CargaArchivo, CargaArchivo.carga_id == Carga.id)
        .where(CargaArchivo.archivo_id == archivo_id)
    )


def guardar_fila(
    db: Session,
    *,
    carga_id: int,
    numero_fila: int,
    datos_originales: dict[str, Any],
    seccion_id: int | None,
    paciente_id: int | None,
    cama_id: int | None,
    medico_id: int | None,
    fecha: date | None,
    franja_id: int | None,
    menu_dieta_id: int | None,
    cantidad: int | None,
    resultado: str | None,
    estado: str,
) -> FilaCarga:
    fila = FilaCarga(
        carga_id=carga_id,
        numero_fila=numero_fila,
        datos_originales=datos_originales,
        seccion_id=seccion_id,
        paciente_id=paciente_id,
        cama_id=cama_id,
        medico_id=medico_id,
        fecha=fecha,
        franja_id=franja_id,
        menu_dieta_id=menu_dieta_id,
        cantidad=cantidad,
        resultado=resultado,
        estado=estado,
    )
    db.add(fila)
    return fila


def guardar_observacion(
    db: Session,
    *,
    fila_carga_id: int,
    tipo: str,
    campo: str,
    valor_archivo: str | None,
    que_corregir: str,
    sugerencia: str | None,
    guardar_equivalencia: bool,
) -> ObservacionCarga:
    observacion = ObservacionCarga(
        fila_carga_id=fila_carga_id,
        tipo=tipo,
        campo=campo,
        valor_archivo=valor_archivo,
        que_corregir=que_corregir,
        sugerencia=sugerencia,
        guardar_equivalencia=guardar_equivalencia,
        estado="por_corregir",
    )
    db.add(observacion)
    return observacion


def filas_por_estado(db: Session, carga_id: int) -> dict[str, int]:
    """Conteo de filas de la carga por su estado (`valida`, `con_error`, `novedad`...)."""
    filas = db.execute(
        select(FilaCarga.estado, func.count())
        .where(FilaCarga.carga_id == carga_id)
        .group_by(FilaCarga.estado)
    ).all()
    return dict(filas)


def contar_observaciones_abiertas(db: Session, carga_id: int) -> int:
    """Observaciones sin resolver que **bloquean** (un aviso informativo no cuenta)."""
    return (
        db.scalar(
            select(func.count())
            .select_from(ObservacionCarga)
            .join(FilaCarga, FilaCarga.id == ObservacionCarga.fila_carga_id)
            .where(
                FilaCarga.carga_id == carga_id,
                ObservacionCarga.estado == "por_corregir",
                ObservacionCarga.tipo.not_in(TIPOS_QUE_NO_BLOQUEAN),
            )
        )
        or 0
    )


def secciones_de_las_filas(db: Session, carga_id: int) -> list[int]:
    return list(
        db.scalars(
            select(FilaCarga.seccion_id)
            .where(FilaCarga.carga_id == carga_id, FilaCarga.seccion_id.is_not(None))
            .distinct()
        )
    )


def agregar_alcance(db: Session, carga_id: int, secciones: Iterable[int]) -> None:
    """Registra las secciones que trae la carga (sin repetir las ya guardadas)."""
    existentes = set(
        db.scalars(select(CargaAlcance.seccion_id).where(CargaAlcance.carga_id == carga_id))
    )
    for seccion_id in secciones:
        if seccion_id not in existentes:
            db.add(CargaAlcance(carga_id=carga_id, seccion_id=seccion_id))
    db.flush()


def consulta_cargas(
    *,
    alcance: Alcance | None,
    tipo: str | None,
    tipos: tuple[str, ...] | None = None,
    estado: str | None,
    periodo_id: int | None,
    fecha_servicio: date | None,
    franja_id: int | None,
    tardia: bool | None,
    desde_utc: datetime | None,
    hasta_utc: datetime | None,
    carga_ids_por_q: set[int] | None,
    cargada_por_ids: set[int] | None,
) -> Select:
    """Consulta del historial, ordenada: lo más reciente primero y `id` para desempatar
    [API 1.5]. `alcance=None` ve todo; un `alcance` vacío no ve nada. `desde_utc` incluye
    y `hasta_utc` excluye (rango semiabierto: usa el índice `(tipo, cargada_en)`).
    `carga_ids_por_q` y `cargada_por_ids` se combinan con O (texto libre `q`)."""
    consulta = select(Carga)
    if alcance is not None:
        if not alcance:
            consulta = consulta.where(false())
        else:
            pares = [
                and_(Carga.tipo == t, Carga.subtipo == s) if s is not None else Carga.tipo == t
                for t, s in sorted(alcance, key=lambda par: (par[0], par[1] or ""))
            ]
            consulta = consulta.where(or_(*pares))
    if tipos:
        consulta = consulta.where(Carga.tipo.in_(tipos))
    for columna, valor in (
        (Carga.tipo, tipo),
        (Carga.estado, estado),
        (Carga.periodo_id, periodo_id),
        (Carga.fecha_servicio, fecha_servicio),
        (Carga.franja_id, franja_id),
        (Carga.tardia, tardia),
    ):
        if valor is not None:
            consulta = consulta.where(columna == valor)
    if desde_utc is not None:
        consulta = consulta.where(Carga.cargada_en >= desde_utc)
    if hasta_utc is not None:
        consulta = consulta.where(Carga.cargada_en < hasta_utc)
    if carga_ids_por_q is not None or cargada_por_ids is not None:
        opciones = []
        if carga_ids_por_q:
            opciones.append(Carga.id.in_(carga_ids_por_q))
        if cargada_por_ids:
            opciones.append(Carga.cargada_por.in_(cargada_por_ids))
        consulta = consulta.where(or_(*opciones) if opciones else false())
    return consulta.order_by(Carga.cargada_en.desc(), Carga.id.desc())


def cargas_de_archivos(db: Session, archivo_ids: Iterable[int]) -> set[int]:
    ids = set(archivo_ids)
    if not ids:
        return set()
    return set(db.scalars(select(CargaArchivo.carga_id).where(CargaArchivo.archivo_id.in_(ids))))


def archivo_ids_de_consulta(db: Session, consulta: Select) -> list[int]:
    """Ids de archivos vinculados a las cargas seleccionadas por `consulta`."""
    sub = consulta.with_only_columns(Carga.id).order_by(None).subquery()
    return list(
        db.scalars(
            select(CargaArchivo.archivo_id).where(CargaArchivo.carga_id.in_(select(sub.c.id)))
        )
    )


def archivo_por_carga(db: Session, carga_ids: Iterable[int]) -> dict[int, int]:
    ids = set(carga_ids)
    if not ids:
        return {}
    filas = db.execute(
        select(CargaArchivo.carga_id, CargaArchivo.archivo_id).where(CargaArchivo.carga_id.in_(ids))
    ).all()
    return dict(filas)


def secciones_del_alcance(db: Session, carga_id: int) -> list[int]:
    return sorted(
        db.scalars(select(CargaAlcance.seccion_id).where(CargaAlcance.carga_id == carga_id))
    )


def consulta_observaciones(carga_id: int, tipo: str | None, estado: str | None) -> Select:
    """Observaciones de una carga por fila y campo. Entra por `fila_carga`
    `(carga_id, estado, id)` y ordena por `numero_fila` (índice único `carga_numero`)."""
    consulta = (
        select(ObservacionCarga)
        .join(FilaCarga, FilaCarga.id == ObservacionCarga.fila_carga_id)
        .where(FilaCarga.carga_id == carga_id)
    )
    if tipo is not None:
        consulta = consulta.where(ObservacionCarga.tipo == tipo)
    if estado is not None:
        consulta = consulta.where(ObservacionCarga.estado == estado)
    return consulta.order_by(FilaCarga.numero_fila, ObservacionCarga.id)


def numeros_de_fila(db: Session, fila_ids: Iterable[int]) -> dict[int, int]:
    ids = set(fila_ids)
    if not ids:
        return {}
    filas = db.execute(
        select(FilaCarga.id, FilaCarga.numero_fila).where(FilaCarga.id.in_(ids))
    ).all()
    return dict(filas)


def poner_contadores(db: Session, carga: Carga) -> None:
    """Recalcula los contadores de la carga desde sus filas: una fila corregida cuenta
    como válida. Idempotente; se llama con la carga bloqueada."""
    por_estado = filas_por_estado(db, carga.id)
    carga.filas_validas = por_estado.get("valida", 0) + por_estado.get("corregida", 0)
    carga.filas_con_error = por_estado.get("con_error", 0)
    carga.filas_novedad = por_estado.get("novedad", 0)
    carga.filas_leidas = sum(por_estado.values())


def obtener_observacion(db: Session, carga_id: int, observacion_id: int) -> ObservacionCarga | None:
    """La observación solo si pertenece a esa carga."""
    return db.execute(
        select(ObservacionCarga)
        .join(FilaCarga, FilaCarga.id == ObservacionCarga.fila_carga_id)
        .where(ObservacionCarga.id == observacion_id, FilaCarga.carga_id == carga_id)
    ).scalar_one_or_none()


def observaciones_con_sugerencia(db: Session, carga_id: int) -> list[ObservacionCarga]:
    """Observaciones pendientes que traen una sugerencia no vacía (excluye las de solo aceptar)."""
    return list(
        db.scalars(
            select(ObservacionCarga)
            .join(FilaCarga, FilaCarga.id == ObservacionCarga.fila_carga_id)
            .where(
                FilaCarga.carga_id == carga_id,
                ObservacionCarga.estado == "por_corregir",
                ObservacionCarga.tipo.not_in(TIPOS_SOLO_ACEPTAR),
                ObservacionCarga.sugerencia.is_not(None),
                ObservacionCarga.sugerencia != "",
            )
            .order_by(FilaCarga.numero_fila, ObservacionCarga.id)
        )
    )


def reclasificar_filas_corregidas(db: Session, carga_id: int) -> None:
    """Las filas `con_error` que ya no tienen observaciones bloqueantes abiertas pasan a
    `descartada` si tienen alguna observación aceptada sin corrección (o de solo aceptar),
    y el resto pasa a `corregida`."""
    abierta = (
        select(ObservacionCarga.id)
        .where(
            ObservacionCarga.fila_carga_id == FilaCarga.id,
            ObservacionCarga.estado == "por_corregir",
            ObservacionCarga.tipo.not_in(TIPOS_QUE_NO_BLOQUEAN),
        )
        .exists()
    )
    aceptada_sin_correccion = (
        select(ObservacionCarga.id)
        .where(
            ObservacionCarga.fila_carga_id == FilaCarga.id,
            ObservacionCarga.estado == "aceptada",
            or_(
                ObservacionCarga.correccion.is_(None),
                ObservacionCarga.tipo.in_(TIPOS_SOLO_ACEPTAR),
            ),
        )
        .exists()
    )
    db.execute(
        update(FilaCarga)
        .where(
            FilaCarga.carga_id == carga_id,
            FilaCarga.estado == "con_error",
            ~abierta,
            aceptada_sin_correccion,
        )
        .values(estado="descartada")
        .execution_options(synchronize_session=False)
    )
    db.execute(
        update(FilaCarga)
        .where(FilaCarga.carga_id == carga_id, FilaCarga.estado == "con_error", ~abierta)
        .values(estado="corregida")
        .execution_options(synchronize_session=False)
    )
    db.flush()


def descartar_filas(db: Session, carga_id: int) -> None:
    """Marca todas las filas de la carga como `descartada` (no se borra nada, RNF-07)."""
    db.execute(
        update(FilaCarga)
        .where(FilaCarga.carga_id == carga_id)
        .values(estado="descartada")
        .execution_options(synchronize_session=False)
    )
    db.flush()


__all__ = [
    "correcciones_por_fila",
    "filas_aplicables",
    "filas_de_carga_por_medico_fecha",
    "hay_cargas_en_estado",
    "rango_fechas_validas_carga",
    "marcar_filas_incluidas",
    "obtener_bloqueadas",
    "descartar_filas",
    "obtener_observacion",
    "observaciones_con_sugerencia",
    "poner_contadores",
    "reclasificar_filas_corregidas",
    "archivo_ids_de_consulta",
    "archivo_por_carga",
    "carga_de_archivo",
    "cargas_de_archivos",
    "consulta_cargas",
    "consulta_observaciones",
    "numeros_de_fila",
    "secciones_del_alcance",
    "agregar_alcance",
    "archivo_id_de",
    "contar_observaciones_abiertas",
    "crear_carga",
    "filas_por_estado",
    "guardar_fila",
    "guardar_observacion",
    "obtener",
    "obtener_bloqueada",
    "secciones_de_las_filas",
    "vincular_archivo",
]

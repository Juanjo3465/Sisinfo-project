from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import Select, and_, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from sgda.core.errores import Codigos, Conflicto, DatosInvalidos
from sgda.modulos.programacion.modelos import (
    Area,
    AreaServicio,
    Cama,
    CambioPrioridad,
    CriterioPrioridad,
    DietaProgramada,
    EquivalenciaTexto,
    Especialidad,
    ObservacionDieta,
    Paciente,
    RegistroCenso,
    Seccion,
    Servicio,
    VersionCarga,
    VersionProgramacion,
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
    tipo: str | None, activa: bool | None, texto: str | None
) -> Select[tuple[EquivalenciaTexto]]:
    consulta = select(EquivalenciaTexto)
    if tipo is not None:
        consulta = consulta.where(EquivalenciaTexto.tipo == tipo)
    if activa is not None:
        consulta = consulta.where(EquivalenciaTexto.activa == activa)
    if texto:
        consulta = consulta.where(
            EquivalenciaTexto.texto_normalizado.contains(texto, autoescape=True)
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


def obtener_o_crear[M](db: Session, consulta: Select[tuple[M]], nueva: M) -> M:
    existente = db.scalar(consulta)
    if existente is not None:
        return existente
    try:
        with db.begin_nested():
            db.add(nueva)
            db.flush()
    except IntegrityError:
        existente = db.scalar(consulta)
        if existente is None:
            raise
        return existente
    return nueva


def consulta_area(codigo: str) -> Select[tuple[Area]]:
    return select(Area).where(Area.codigo == codigo)


def consulta_servicio(area_id: int, piso: int) -> Select[tuple[Servicio]]:
    return select(Servicio).where(Servicio.area_id == area_id, Servicio.piso == piso)


def consulta_seccion(codigo: str) -> Select[tuple[Seccion]]:
    return select(Seccion).where(Seccion.codigo == codigo)


def consulta_cama(seccion_id: int, codigo: str) -> Select[tuple[Cama]]:
    return select(Cama).where(Cama.seccion_id == seccion_id, Cama.codigo == codigo)


def especialidades_por_ids(db: Session, ids: list[int]) -> list[Especialidad]:
    if not ids:
        return []
    return list(db.scalars(select(Especialidad).where(Especialidad.id.in_(ids))))


def consulta_especialidad(nombre_normalizado: str) -> Select[tuple[Especialidad]]:
    return select(Especialidad).where(Especialidad.nombre_normalizado == nombre_normalizado)


def consulta_paciente(historia_clinica: str) -> Select[tuple[Paciente]]:
    return select(Paciente).where(Paciente.historia_clinica == historia_clinica)


def _registros_del_area(area_id: int) -> Select:
    return (
        select(RegistroCenso)
        .join(Seccion, Seccion.id == RegistroCenso.seccion_id)
        .join(Servicio, Servicio.id == Seccion.servicio_id)
        .where(Servicio.area_id == area_id)
    )


def censo_anterior(db: Session, area_id: int, generado_en: datetime) -> datetime | None:
    return db.scalar(
        select(func.max(RegistroCenso.generado_en))
        .join(Seccion, Seccion.id == RegistroCenso.seccion_id)
        .join(Servicio, Servicio.id == Seccion.servicio_id)
        .where(Servicio.area_id == area_id, RegistroCenso.generado_en < generado_en)
    )


def registro_de_paciente(
    db: Session, area_id: int, generado_en: datetime, paciente_id: int
) -> RegistroCenso | None:
    return db.scalar(
        _registros_del_area(area_id)
        .where(
            RegistroCenso.generado_en == generado_en,
            RegistroCenso.paciente_id == paciente_id,
        )
        .order_by(RegistroCenso.id)
        .limit(1)
    )


def registros_del_censo(db: Session, area_id: int, generado_en: datetime) -> list[RegistroCenso]:
    return list(
        db.scalars(
            _registros_del_area(area_id)
            .where(RegistroCenso.generado_en == generado_en)
            .order_by(RegistroCenso.id)
        )
    )


def agregar(db: Session, fila: object) -> None:
    db.add(fila)
    db.flush()


def filas_con_registro_censo(db: Session, fila_carga_ids: list[int]) -> set[int]:
    if not fila_carga_ids:
        return set()
    return set(
        db.scalars(
            select(RegistroCenso.fila_carga_id).where(
                RegistroCenso.fila_carga_id.in_(fila_carga_ids)
            )
        )
    )


def ultimos_censos(db: Session) -> dict[int, datetime]:
    consulta = (
        select(Servicio.area_id, func.max(RegistroCenso.generado_en))
        .join(Seccion, Seccion.servicio_id == Servicio.id)
        .join(RegistroCenso, RegistroCenso.seccion_id == Seccion.id)
        .group_by(Servicio.area_id)
    )
    return dict(db.execute(consulta).all())


def ultimo_registro_de_paciente(
    db: Session, paciente_id: int
) -> tuple[RegistroCenso, Seccion, Servicio, Area, Cama | None] | None:
    fila = db.execute(
        select(RegistroCenso, Seccion, Servicio, Area, Cama)
        .join(Seccion, Seccion.id == RegistroCenso.seccion_id)
        .join(Servicio, Servicio.id == Seccion.servicio_id)
        .join(Area, Area.id == Servicio.area_id)
        .outerjoin(Cama, Cama.id == RegistroCenso.cama_id)
        .where(RegistroCenso.paciente_id == paciente_id)
        .order_by(RegistroCenso.generado_en.desc(), RegistroCenso.id.desc())
        .limit(1)
    ).first()
    return tuple(fila) if fila else None


def ultimos_registros_de_pacientes(
    db: Session, paciente_ids: list[int], ultimos: dict[int, datetime]
) -> dict[int, tuple[RegistroCenso, Seccion, Servicio, Area, Cama | None]]:
    if not paciente_ids or not ultimos:
        return {}
    filas = db.execute(
        select(RegistroCenso, Seccion, Servicio, Area, Cama)
        .join(Seccion, Seccion.id == RegistroCenso.seccion_id)
        .join(Servicio, Servicio.id == Seccion.servicio_id)
        .join(Area, Area.id == Servicio.area_id)
        .outerjoin(Cama, Cama.id == RegistroCenso.cama_id)
        .where(
            RegistroCenso.paciente_id.in_(paciente_ids),
            or_(
                *(
                    and_(Servicio.area_id == area_id, RegistroCenso.generado_en == generado_en)
                    for area_id, generado_en in ultimos.items()
                )
            ),
        )
        .order_by(RegistroCenso.generado_en.desc(), RegistroCenso.id.desc())
    ).all()
    resultado: dict[int, tuple[RegistroCenso, Seccion, Servicio, Area, Cama | None]] = {}
    for fila in filas:
        registro = fila[0]
        if registro.paciente_id not in resultado:
            resultado[registro.paciente_id] = tuple(fila)
    return resultado


def pacientes_en_ultimo_censo(
    db: Session,
    ultimos: dict[int, datetime],
    q: str,
    servicio_id: int | None,
    seccion_id: int | None,
    limite: int,
) -> list[int]:
    if not ultimos:
        return []
    consulta = (
        select(RegistroCenso.paciente_id)
        .join(Paciente, Paciente.id == RegistroCenso.paciente_id)
        .join(Seccion, Seccion.id == RegistroCenso.seccion_id)
        .join(Servicio, Servicio.id == Seccion.servicio_id)
        .outerjoin(Cama, Cama.id == RegistroCenso.cama_id)
        .where(
            or_(
                *(
                    and_(Servicio.area_id == area_id, RegistroCenso.generado_en == generado_en)
                    for area_id, generado_en in ultimos.items()
                )
            ),
            or_(
                Paciente.nombre.contains(q, autoescape=True),
                Paciente.historia_clinica.startswith(q, autoescape=True),
                Cama.codigo.startswith(q, autoescape=True),
            ),
        )
    )
    if servicio_id is not None:
        consulta = consulta.where(Servicio.id == servicio_id)
    if seccion_id is not None:
        consulta = consulta.where(Seccion.id == seccion_id)
    consulta = consulta.group_by(RegistroCenso.paciente_id, Paciente.nombre).order_by(
        Paciente.nombre, RegistroCenso.paciente_id
    )
    return list(db.scalars(consulta.limit(limite)))


def equivalencias_activas(db: Session) -> list[EquivalenciaTexto]:
    return list(
        db.scalars(
            select(EquivalenciaTexto)
            .where(EquivalenciaTexto.activa.is_(True))
            .order_by(EquivalenciaTexto.id)
        )
    )


def censo_hasta(db: Session, area_id: int, hasta: datetime | None) -> datetime | None:
    consulta = (
        select(func.max(RegistroCenso.generado_en))
        .join(Seccion, Seccion.id == RegistroCenso.seccion_id)
        .join(Servicio, Servicio.id == Seccion.servicio_id)
        .where(Servicio.area_id == area_id)
    )
    if hasta is not None:
        consulta = consulta.where(RegistroCenso.generado_en <= hasta)
    return db.scalar(consulta)


def camas_del_censo(
    db: Session, area_id: int, generado_en: datetime
) -> list[tuple[str | None, str, int, int | None, int, str]]:
    filas = db.execute(
        select(
            Cama.codigo,
            Seccion.codigo,
            Seccion.id,
            Cama.id,
            Paciente.id,
            Paciente.nombre,
        )
        .select_from(RegistroCenso)
        .join(Seccion, Seccion.id == RegistroCenso.seccion_id)
        .join(Servicio, Servicio.id == Seccion.servicio_id)
        .join(Paciente, Paciente.id == RegistroCenso.paciente_id)
        .outerjoin(Cama, Cama.id == RegistroCenso.cama_id)
        .where(Servicio.area_id == area_id, RegistroCenso.generado_en == generado_en)
        .order_by(RegistroCenso.id)
    )
    return [tuple(f) for f in filas]


def version_activa(db: Session, fecha: date, franja_id: int) -> VersionProgramacion | None:
    return db.scalar(
        select(VersionProgramacion)
        .where(
            VersionProgramacion.fecha == fecha,
            VersionProgramacion.franja_id == franja_id,
            VersionProgramacion.estado.in_(("vigente", "definitiva")),
        )
        .order_by(VersionProgramacion.numero.desc())
        .limit(1)
    )


def borrador(db: Session, fecha: date, franja_id: int) -> VersionProgramacion | None:
    return db.scalar(
        select(VersionProgramacion).where(
            VersionProgramacion.fecha == fecha,
            VersionProgramacion.franja_id == franja_id,
            VersionProgramacion.estado == "borrador",
        )
    )


def siguiente_numero(db: Session, fecha: date, franja_id: int) -> int:
    actual = db.scalar(
        select(func.max(VersionProgramacion.numero)).where(
            VersionProgramacion.fecha == fecha, VersionProgramacion.franja_id == franja_id
        )
    )
    return (actual or 0) + 1


def bloquear_version(db: Session, version_id: int) -> VersionProgramacion | None:
    return db.scalar(
        select(VersionProgramacion)
        .where(VersionProgramacion.id == version_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def cargas_de_version(db: Session, version_id: int) -> list[int]:
    return list(
        db.scalars(
            select(VersionCarga.carga_id)
            .where(VersionCarga.version_id == version_id)
            .order_by(VersionCarga.carga_id)
        )
    )


def reemplazar_cargas_de_version(db: Session, version_id: int, carga_ids: list[int]) -> None:
    db.execute(delete(VersionCarga).where(VersionCarga.version_id == version_id))
    db.add_all(VersionCarga(version_id=version_id, carga_id=c) for c in carga_ids)
    db.flush()


def dietas_de_version(db: Session, version_id: int) -> list[DietaProgramada]:
    return list(
        db.scalars(
            select(DietaProgramada)
            .where(DietaProgramada.version_id == version_id)
            .order_by(DietaProgramada.id)
        )
    )


def observaciones_de_dietas(db: Session, dieta_ids: list[int]) -> list[ObservacionDieta]:
    if not dieta_ids:
        return []
    return list(
        db.scalars(
            select(ObservacionDieta)
            .where(ObservacionDieta.dieta_programada_id.in_(dieta_ids))
            .order_by(ObservacionDieta.id)
        )
    )


def area_servicio(db: Session, nombre: str) -> AreaServicio:
    return obtener_o_crear(
        db,
        select(AreaServicio).where(AreaServicio.nombre_normalizado == nombre.lower()),
        AreaServicio(nombre=nombre),
    )


def consulta_versiones(
    desde: date | None,
    hasta: date | None,
    franja_id: int | None,
    estado: str | None,
    tardia: bool | None,
) -> Select[tuple[VersionProgramacion]]:
    consulta = select(VersionProgramacion).where(VersionProgramacion.estado != "borrador")
    if desde is not None:
        consulta = consulta.where(VersionProgramacion.fecha >= desde)
    if hasta is not None:
        consulta = consulta.where(VersionProgramacion.fecha <= hasta)
    if franja_id is not None:
        consulta = consulta.where(VersionProgramacion.franja_id == franja_id)
    if estado is not None:
        consulta = consulta.where(VersionProgramacion.estado == estado)
    if tardia is not None:
        consulta = consulta.where(VersionProgramacion.tardia == tardia)
    return consulta.order_by(
        VersionProgramacion.fecha.desc(),
        VersionProgramacion.franja_id,
        VersionProgramacion.numero.desc(),
        VersionProgramacion.id.desc(),
    )


def vigentes_hasta(db: Session, hasta: date) -> list[VersionProgramacion]:
    return list(
        db.scalars(
            select(VersionProgramacion)
            .where(VersionProgramacion.estado == "vigente", VersionProgramacion.fecha <= hasta)
            .order_by(VersionProgramacion.id)
            .with_for_update(skip_locked=True)
        )
    )


def secciones_por_id(db: Session, ids: set[int]) -> dict[int, Seccion]:
    if not ids:
        return {}
    return {s.id: s for s in db.scalars(select(Seccion).where(Seccion.id.in_(ids)))}


_PUBLICADAS = ("vigente", "definitiva")


def consulta_dietas(
    desde: date | None,
    hasta: date | None,
    franja_id: int | None,
    servicio_id: int | None,
    seccion_id: int | None,
    estado: str | None,
    prioritaria: bool | None,
    criterio_prioridad_id: int | None,
    q: str | None,
    paciente_id: int | None = None,
) -> Select[tuple[DietaProgramada]]:
    consulta = (
        select(DietaProgramada)
        .join(VersionProgramacion, VersionProgramacion.id == DietaProgramada.version_id)
        .where(VersionProgramacion.estado.in_(_PUBLICADAS))
    )
    if desde is not None:
        consulta = consulta.where(DietaProgramada.fecha >= desde)
    if hasta is not None:
        consulta = consulta.where(DietaProgramada.fecha <= hasta)
    iguales = (
        (DietaProgramada.franja_id, franja_id),
        (DietaProgramada.servicio_id, servicio_id),
        (DietaProgramada.seccion_id, seccion_id),
        (DietaProgramada.estado, estado),
        (DietaProgramada.criterio_prioridad_id, criterio_prioridad_id),
        (DietaProgramada.paciente_id, paciente_id),
    )
    for columna, valor in iguales:
        if valor is not None:
            consulta = consulta.where(columna == valor)
    if prioritaria is not None:
        consulta = consulta.where(
            DietaProgramada.prioridad_orden.is_not(None)
            if prioritaria
            else DietaProgramada.prioridad_orden.is_(None)
        )
    if q:
        consulta = (
            consulta.join(Paciente, Paciente.id == DietaProgramada.paciente_id)
            .outerjoin(Cama, Cama.id == DietaProgramada.cama_id)
            .where(
                or_(
                    Paciente.nombre.contains(q, autoescape=True),
                    Paciente.historia_clinica.startswith(q, autoescape=True),
                    Cama.codigo.startswith(q, autoescape=True),
                    DietaProgramada.dieta_texto.contains(q, autoescape=True),
                )
            )
        )
    return consulta.order_by(
        DietaProgramada.fecha.desc(), DietaProgramada.franja_id, DietaProgramada.id.desc()
    )


def dietas_para_lista(
    db: Session, version_id: int, servicio_id: int | None, seccion_id: int | None
) -> list[DietaProgramada]:
    consulta = select(DietaProgramada).where(DietaProgramada.version_id == version_id)
    if servicio_id is not None:
        consulta = consulta.where(DietaProgramada.servicio_id == servicio_id)
    if seccion_id is not None:
        consulta = consulta.where(DietaProgramada.seccion_id == seccion_id)
    return list(db.scalars(consulta.order_by(DietaProgramada.id)))


def bloquear_dieta(db: Session, dieta_id: int) -> DietaProgramada | None:
    return db.scalar(
        select(DietaProgramada)
        .where(DietaProgramada.id == dieta_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def por_ids(db: Session, modelo: type, ids: set[int]) -> dict[int, Any]:
    if not ids:
        return {}
    return {fila.id: fila for fila in db.scalars(select(modelo).where(modelo.id.in_(ids)))}


def dietas_de_paciente_en_version(
    db: Session, version_id: int, paciente_id: int, bloquear: bool = False
) -> list[DietaProgramada]:
    consulta = (
        select(DietaProgramada)
        .where(
            DietaProgramada.version_id == version_id,
            DietaProgramada.paciente_id == paciente_id,
        )
        .order_by(DietaProgramada.registro, DietaProgramada.id)
    )
    if bloquear:
        consulta = consulta.with_for_update()
    return list(db.scalars(consulta))


def bloquear_dietas(db: Session, ids: list[int]) -> list[DietaProgramada]:
    if not ids:
        return []
    return list(
        db.scalars(
            select(DietaProgramada)
            .where(DietaProgramada.id.in_(ids))
            .order_by(DietaProgramada.id)
            .with_for_update()
        )
    )


def bloquear_observaciones(db: Session, ids: list[int]) -> list[ObservacionDieta]:
    if not ids:
        return []
    return list(
        db.scalars(
            select(ObservacionDieta)
            .where(ObservacionDieta.id.in_(ids))
            .order_by(ObservacionDieta.id)
            .with_for_update()
        )
    )


def contar_pacientes_en_censo(db: Session, ultimos: dict[int, datetime]) -> int:
    if not ultimos:
        return 0
    return (
        db.scalar(
            select(func.count(func.distinct(RegistroCenso.paciente_id)))
            .join(Seccion, Seccion.id == RegistroCenso.seccion_id)
            .join(Servicio, Servicio.id == Seccion.servicio_id)
            .where(
                or_(
                    *(
                        and_(Servicio.area_id == area_id, RegistroCenso.generado_en == generado)
                        for area_id, generado in ultimos.items()
                    )
                )
            )
        )
        or 0
    )


# --- Lectura para envíos (P5, T2a): sin bloquear -----------------------------------------


def dietas_de_seccion(
    db: Session, fecha: date, franja_id: int, seccion_id: int
) -> list[DietaProgramada]:
    return list(
        db.scalars(
            select(DietaProgramada)
            .where(
                DietaProgramada.fecha == fecha,
                DietaProgramada.franja_id == franja_id,
                DietaProgramada.seccion_id == seccion_id,
            )
            .order_by(DietaProgramada.id)
        )
    )


def dietas_por_ids(db: Session, ids: list[int]) -> list[DietaProgramada]:
    if not ids:
        return []
    return list(
        db.scalars(
            select(DietaProgramada)
            .where(DietaProgramada.id.in_(sorted(set(ids))))
            .order_by(DietaProgramada.id)
        )
    )


def observaciones_por_ids(db: Session, ids: list[int]) -> list[ObservacionDieta]:
    if not ids:
        return []
    return list(
        db.scalars(
            select(ObservacionDieta)
            .where(ObservacionDieta.id.in_(sorted(set(ids))))
            .order_by(ObservacionDieta.id)
        )
    )


# --- Lectura para consultas de envíos (P5, T3a) -----------------------------------------


def dietas_de_envio(db: Session, envio_id: int) -> list[DietaProgramada]:
    return list(
        db.scalars(
            select(DietaProgramada)
            .where(DietaProgramada.envio_id == envio_id)
            .order_by(DietaProgramada.id)
        )
    )


def observaciones_de_envio(db: Session, envio_id: int) -> list[ObservacionDieta]:
    return list(
        db.scalars(
            select(ObservacionDieta)
            .where(ObservacionDieta.envio_id == envio_id)
            .order_by(ObservacionDieta.id)
        )
    )


def secciones_que_coinciden(db: Session, texto: str) -> list[int]:
    patron = f"%{texto}%"
    return list(
        db.scalars(
            select(Seccion.id).where(or_(Seccion.codigo.like(patron), Seccion.nombre.like(patron)))
        )
    )


def hay_dieta_enviada(db: Session, fecha: date, franja_id: int, paciente_id: int) -> bool:
    return (
        db.scalar(
            select(DietaProgramada.id)
            .where(
                DietaProgramada.fecha == fecha,
                DietaProgramada.franja_id == franja_id,
                DietaProgramada.paciente_id == paciente_id,
                DietaProgramada.envio_id.is_not(None),
            )
            .limit(1)
        )
        is not None
    )


def secciones_con_dietas_de_franja(db: Session, fecha: date, franja_id: int) -> list[int]:
    return list(
        db.scalars(
            select(DietaProgramada.seccion_id)
            .where(
                DietaProgramada.fecha == fecha,
                DietaProgramada.franja_id == franja_id,
                DietaProgramada.estado == "programada",
            )
            .distinct()
        )
    )


def paciente_por_historia(db: Session, historia: str) -> int | None:
    return db.scalar(select(Paciente.id).where(Paciente.historia_clinica == historia))


def seccion_por_codigo(db: Session, codigo: str) -> int | None:
    return db.scalar(select(Seccion.id).where(Seccion.codigo == codigo))


def cama_de_seccion(db: Session, seccion_id: int, codigo: str) -> int | None:
    return db.scalar(select(Cama.id).where(Cama.seccion_id == seccion_id, Cama.codigo == codigo))


def dietas_para_liquidacion(
    db: Session, envio_id: int | None, dieta_ids: list[int]
) -> list[DietaProgramada]:
    """Dietas de un envío y/o por id, sin bloquear (lectura para P10)."""
    condiciones = []
    if envio_id is not None:
        condiciones.append(DietaProgramada.envio_id == envio_id)
    if dieta_ids:
        condiciones.append(DietaProgramada.id.in_(dieta_ids))
    if not condiciones:
        return []
    return list(
        db.scalars(select(DietaProgramada).where(or_(*condiciones)).order_by(DietaProgramada.id))
    )


def observaciones_para_liquidacion(
    db: Session, envio_id: int | None, observacion_ids: list[int]
) -> list[ObservacionDieta]:
    condiciones = []
    if envio_id is not None:
        condiciones.append(ObservacionDieta.envio_id == envio_id)
    if observacion_ids:
        condiciones.append(ObservacionDieta.id.in_(observacion_ids))
    if not condiciones:
        return []
    return list(
        db.scalars(select(ObservacionDieta).where(or_(*condiciones)).order_by(ObservacionDieta.id))
    )

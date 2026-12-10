"""Consultas y escrituras de `parametros` con SQLAlchemy [LT 5.2].

El repositorio no revisa permisos ni abre transacciones: solo arma consultas y
escrituras. Las reglas y la transacción las pone `servicio`.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import Select, select, text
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


def contrato_que_cubre_rango(db: Session, desde: date, hasta: date) -> Contrato | None:
    """Contrato cuya vigencia cubre el rango completo `[desde, hasta]`."""
    return db.execute(
        select(Contrato).where(
            Contrato.vigente_desde <= desde,
            Contrato.vigente_hasta >= hasta,
        )
    ).scalar_one_or_none()


def adquirir_lock_contrato(db: Session, timeout_seg: int = 5):
    """Serializa la creación de contratos contra traslapes concurrentes mediante un
    lock nombrado de MySQL en una conexión dedicada (fuera de la transacción de `db`)."""
    enlace = db.get_bind()
    conn = enlace.connect() if hasattr(enlace, "connect") else enlace
    res = conn.execute(
        text("SELECT GET_LOCK('sgda_crear_contrato', :t)"), {"t": timeout_seg}
    ).scalar()
    if res != 1:
        if conn is not enlace:
            conn.close()
        return None
    return conn


def liberar_lock_contrato(db: Session, conn) -> None:
    if conn is None:
        return
    try:
        conn.execute(text("SELECT RELEASE_LOCK('sgda_crear_contrato')"))
    finally:
        if conn is not db.get_bind():
            conn.close()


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


def bloquear_contrato(db: Session, contrato_id: int) -> Contrato | None:
    """Toma el contrato con `FOR UPDATE`: serializa la apertura de periodos del
    contrato para que el chequeo de traslape no tenga condición de carrera [LT 7.4]."""
    return db.execute(
        select(Contrato).where(Contrato.id == contrato_id).with_for_update()
    ).scalar_one_or_none()


def listar_contratos(db: Session) -> list[Contrato]:
    """Todos los contratos ordenados por vigencia (anteriores, vigente, siguiente)."""
    return list(db.execute(select(Contrato).order_by(Contrato.vigente_desde)).scalars().all())


def listar_contratos_que_traslapan(db: Session, desde: date, hasta: date) -> list[Contrato]:
    """Todos los contratos cuya vigencia traslapa el rango `[desde, hasta]`."""
    return list(
        db.execute(
            select(Contrato)
            .where(Contrato.vigente_desde <= hasta, Contrato.vigente_hasta >= desde)
            .order_by(Contrato.vigente_desde.asc(), Contrato.id.asc())
        )
        .scalars()
        .all()
    )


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


def franjas_de_menus(db: Session, menu_dieta_ids: list[int]) -> dict[int, list[int]]:
    """Mapa `menu_dieta_id -> [franja_id, ...]` en una sola consulta."""
    resultado: dict[int, list[int]] = {mid: [] for mid in menu_dieta_ids}
    if not menu_dieta_ids:
        return resultado
    filas = db.execute(
        select(MenuFranja.menu_dieta_id, MenuFranja.franja_id).where(
            MenuFranja.menu_dieta_id.in_(menu_dieta_ids)
        )
    ).all()
    for mid, fid in filas:
        resultado[mid].append(fid)
    return resultado


def costos_vigentes_de_menus(
    db: Session, menu_dieta_ids: list[int], fecha: date
) -> dict[tuple[int, int | None], Costo]:
    """Mapa `(menu_dieta_id, franja_id) -> Costo vigente a fecha` en una sola consulta."""
    if not menu_dieta_ids:
        return {}
    filas = (
        db.execute(
            select(Costo)
            .where(
                Costo.menu_dieta_id.in_(menu_dieta_ids),
                Costo.vigente_desde <= fecha,
                (Costo.vigente_hasta.is_(None)) | (Costo.vigente_hasta >= fecha),
            )
            .order_by(Costo.vigente_desde.desc(), Costo.id.desc())
        )
        .scalars()
        .all()
    )
    vistos: dict[tuple[int, int | None], Costo] = {}
    for c in filas:
        vistos.setdefault((c.menu_dieta_id, c.franja_id), c)
    return vistos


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
            .order_by(HorarioFranja.vigente_desde.desc(), HorarioFranja.id.desc())
        )
        .scalars()
        .first()
    )


def existe_horario_en(db: Session, franja_id: int, vigente_desde: date) -> bool:
    return (
        db.execute(
            select(HorarioFranja.id).where(
                HorarioFranja.franja_id == franja_id,
                HorarioFranja.vigente_desde == vigente_desde,
            )
        ).first()
        is not None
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


# --- Catálogo de dietas/menús y costos ------------------------------------------


def obtener_item(db: Session, menu_dieta_id: int) -> MenuDieta | None:
    return db.get(MenuDieta, menu_dieta_id)


def items_por_ids(db: Session, item_ids: list[int]) -> list[MenuDieta]:
    if not item_ids:
        return []
    return list(db.execute(select(MenuDieta).where(MenuDieta.id.in_(item_ids))).scalars().all())


def menus_medicos_en_franja(db: Session, franja_id: int, fecha: date) -> list[MenuDieta]:
    """Ítems `menu_medico` (con servicio) vigentes en `fecha` y asociados a `franja_id`."""
    return list(
        db.execute(
            select(MenuDieta)
            .join(MenuFranja, MenuFranja.menu_dieta_id == MenuDieta.id)
            .where(
                MenuFranja.franja_id == franja_id,
                MenuDieta.categoria == "menu_medico",
                MenuDieta.sin_servicio.is_(False),
                MenuDieta.disponible_desde <= fecha,
                (MenuDieta.disponible_hasta.is_(None)) | (MenuDieta.disponible_hasta >= fecha),
            )
            .order_by(MenuDieta.id.asc())
        )
        .scalars()
        .all()
    )


def bloquear_item(db: Session, menu_dieta_id: int) -> MenuDieta | None:
    """Toma el ítem con `FOR UPDATE` para editarlo [LT 7.4]."""
    return db.execute(
        select(MenuDieta).where(MenuDieta.id == menu_dieta_id).with_for_update()
    ).scalar_one_or_none()


def existe_item_con_nombre(
    db: Session, contrato_id: int, categoria: str, nombre: str, excluir_id: int | None = None
) -> bool:
    consulta = select(MenuDieta.id).where(
        MenuDieta.contrato_id == contrato_id,
        MenuDieta.categoria == categoria,
        MenuDieta.nombre == nombre,
    )
    if excluir_id is not None:
        consulta = consulta.where(MenuDieta.id != excluir_id)
    return db.execute(consulta.limit(1)).first() is not None


def existe_item_con_codigo(
    db: Session, contrato_id: int, codigo: str, excluir_id: int | None = None
) -> bool:
    consulta = select(MenuDieta.id).where(
        MenuDieta.contrato_id == contrato_id,
        MenuDieta.codigo == codigo,
    )
    if excluir_id is not None:
        consulta = consulta.where(MenuDieta.id != excluir_id)
    return db.execute(consulta.limit(1)).first() is not None


def consulta_items(
    db: Session,
    contrato_id: int,
    categoria: str | None = None,
    franja_id: int | None = None,
    vigente: bool | None = None,
    q: str | None = None,
    hoy: date | None = None,
) -> Select:
    """Catálogo del contrato con filtros, ordenado por categoría y nombre. El costo
    vigente por franja lo resuelve el servicio por ítem."""
    consulta = select(MenuDieta).where(MenuDieta.contrato_id == contrato_id)
    if categoria is not None:
        consulta = consulta.where(MenuDieta.categoria == categoria)
    if franja_id is not None:
        consulta = consulta.where(
            MenuDieta.id.in_(
                select(MenuFranja.menu_dieta_id).where(MenuFranja.franja_id == franja_id)
            )
        )
    if vigente is not None and hoy is not None:
        if vigente:
            consulta = consulta.where(
                MenuDieta.disponible_desde <= hoy,
                (MenuDieta.disponible_hasta.is_(None)) | (MenuDieta.disponible_hasta >= hoy),
            )
        else:
            consulta = consulta.where(
                (MenuDieta.disponible_hasta < hoy) | (MenuDieta.disponible_desde > hoy)
            )
    if q and q.strip():
        q_limpio = q.strip().lower()
        consulta = consulta.where(
            (MenuDieta.nombre_normalizado.like(f"{q_limpio}%"))
            | (MenuDieta.codigo.ilike(f"{q_limpio}%"))
        )
    return consulta.order_by(MenuDieta.categoria, MenuDieta.nombre, MenuDieta.id)


def ids_de_items_por_nombre(db: Session, q: str) -> list[int]:
    """Ids de ítems cuyo nombre o código coincide con `q` (misma semántica de prefijo que
    el catálogo). Lectura transversal para la búsqueda `q` de P4 [API 8]."""
    limpio = (q or "").strip().lower()
    if not limpio:
        return []
    consulta = select(MenuDieta.id).where(
        (MenuDieta.nombre_normalizado.like(f"{limpio}%")) | (MenuDieta.codigo.ilike(f"{limpio}%"))
    )
    return list(db.scalars(consulta))


def costos_de_item(db: Session, menu_dieta_id: int) -> list[Costo]:
    """Historial de costos de un ítem (todas las franjas), más reciente primero."""
    return list(
        db.execute(
            select(Costo)
            .where(Costo.menu_dieta_id == menu_dieta_id)
            .order_by(Costo.vigente_desde.desc(), Costo.id.desc())
        )
        .scalars()
        .all()
    )


def costo_abierto(db: Session, menu_dieta_id: int, franja_id: int | None) -> Costo | None:
    """El costo sin fecha de fin (`vigente_hasta IS NULL`) de un ítem/franja, si lo
    hay. Es el que se cierra al registrar un costo nuevo."""
    consulta = select(Costo).where(
        Costo.menu_dieta_id == menu_dieta_id,
        Costo.vigente_hasta.is_(None),
    )
    consulta = (
        consulta.where(Costo.franja_id == franja_id)
        if franja_id is not None
        else consulta.where(Costo.franja_id.is_(None))
    )
    return db.execute(consulta).scalars().first()


def franjas_normales_de(db: Session, franja_ids: list[int]) -> list[Franja]:
    if not franja_ids:
        return []
    return list(db.execute(select(Franja).where(Franja.id.in_(franja_ids))).scalars().all())


def franjas_activas_con_horario_hasta(
    db: Session,
    contrato_ids: list[int],
    hasta: date,
    *,
    aplica_a: str | None = None,
) -> list[Franja]:
    """Franjas normales activas de los contratos dados que tengan al menos un
    `HorarioFranja` con `vigente_desde <= hasta`."""
    from sqlalchemy import exists

    if not contrato_ids:
        return []
    consulta = select(Franja).where(
        Franja.contrato_id.in_(contrato_ids),
        Franja.tipo == "normal",
        Franja.activa.is_(True),
        exists(
            select(HorarioFranja.id).where(
                HorarioFranja.franja_id == Franja.id,
                HorarioFranja.vigente_desde <= hasta,
            )
        ),
    )
    if aplica_a == "medicos":
        consulta = consulta.where(Franja.aplica_a.in_(("medicos", "ambos")))
    elif aplica_a == "pacientes":
        consulta = consulta.where(Franja.aplica_a.in_(("pacientes", "ambos")))
    elif aplica_a is not None:
        consulta = consulta.where(Franja.aplica_a == aplica_a)
    return list(db.execute(consulta.order_by(Franja.orden.asc(), Franja.id.asc())).scalars().all())


def costos_abiertos_del_contrato(
    db: Session,
    contrato_id: int,
    desde: date,
    categoria: str | None = None,
    bloquear: bool = False,
) -> list[tuple[Costo, MenuDieta]]:
    """Costos vigentes (sin fecha de fin) con `vigente_desde < desde` de los ítems
    vigentes a `desde`. Compartido por previsualizar y aplicar incremento."""
    consulta = (
        select(Costo, MenuDieta)
        .join(MenuDieta, Costo.menu_dieta_id == MenuDieta.id)
        .where(
            MenuDieta.contrato_id == contrato_id,
            MenuDieta.disponible_desde <= desde,
            (MenuDieta.disponible_hasta.is_(None)) | (MenuDieta.disponible_hasta >= desde),
            MenuDieta.sin_servicio.is_(False),
            Costo.vigente_hasta.is_(None),
            Costo.vigente_desde < desde,
        )
    )
    if categoria is not None:
        consulta = consulta.where(MenuDieta.categoria == categoria)
    consulta = consulta.order_by(MenuDieta.categoria, MenuDieta.nombre, Costo.franja_id)
    if bloquear:
        consulta = consulta.with_for_update()
    return list(db.execute(consulta).all())


# --- Impuestos ------------------------------------------------------------------


def impuesto_vigente(db: Session, concepto: str, fecha: date) -> Impuesto | None:
    return (
        db.execute(
            select(Impuesto)
            .where(
                Impuesto.concepto == concepto,
                Impuesto.vigente_desde <= fecha,
                (Impuesto.vigente_hasta.is_(None)) | (Impuesto.vigente_hasta >= fecha),
            )
            .order_by(Impuesto.vigente_desde.desc())
        )
        .scalars()
        .first()
    )


def impuesto_abierto(db: Session, concepto: str, bloquear: bool = False) -> Impuesto | None:
    consulta = (
        select(Impuesto)
        .where(Impuesto.concepto == concepto, Impuesto.vigente_hasta.is_(None))
        .order_by(Impuesto.vigente_desde.desc())
    )
    if bloquear:
        consulta = consulta.with_for_update()
    return db.execute(consulta).scalars().first()


def listar_impuestos_vigentes(db: Session, fecha: date) -> list[Impuesto]:
    """Impuestos vigentes a `fecha` o con vigencia futura programada."""
    return list(
        db.execute(
            select(Impuesto)
            .where((Impuesto.vigente_hasta.is_(None)) | (Impuesto.vigente_hasta >= fecha))
            .order_by(Impuesto.concepto, Impuesto.vigente_desde.desc(), Impuesto.id.desc())
        )
        .scalars()
        .all()
    )


# --- Franjas, horarios y reglas -------------------------------------------------


def obtener_franja(db: Session, franja_id: int) -> Franja | None:
    return db.get(Franja, franja_id)


def bloquear_franja(db: Session, franja_id: int) -> Franja | None:
    return db.execute(
        select(Franja).where(Franja.id == franja_id).with_for_update()
    ).scalar_one_or_none()


def franjas_normales_activas(
    db: Session, contrato_id: int, aplica_a: str | None = None
) -> list[Franja]:
    """Franjas normales activas del contrato (de un grupo si se indica), por orden.
    `aplica_a='pacientes'` incluye las de `ambos`; `aplica_a='ambos'` incluye todas."""
    consulta = select(Franja).where(
        Franja.contrato_id == contrato_id,
        Franja.tipo == "normal",
        Franja.activa.is_(True),
    )
    if aplica_a is not None and aplica_a != "ambos":
        consulta = consulta.where(Franja.aplica_a.in_([aplica_a, "ambos"]))
    return list(db.execute(consulta.order_by(Franja.orden)).scalars().all())


def todas_las_franjas(db: Session, contrato_id: int) -> list[Franja]:
    return list(
        db.execute(
            select(Franja)
            .where(Franja.contrato_id == contrato_id)
            .order_by(Franja.aplica_a, Franja.orden)
        )
        .scalars()
        .all()
    )


def franjas_intermedias(db: Session, contrato_id: int, solo_activas: bool = False) -> list[Franja]:
    consulta = select(Franja).where(Franja.contrato_id == contrato_id, Franja.tipo == "intermedia")
    if solo_activas:
        consulta = consulta.where(Franja.activa.is_(True))
    return list(db.execute(consulta).scalars().all())


def max_orden_normal(db: Session, contrato_id: int, aplica_a: str) -> int:
    """Mayor `orden` entre las franjas normales del grupo (0 si no hay)."""
    valor = db.execute(
        select(Franja.orden)
        .where(
            Franja.contrato_id == contrato_id,
            Franja.tipo == "normal",
            Franja.aplica_a.in_([aplica_a, "ambos"]),
        )
        .order_by(Franja.orden.desc())
        .limit(1)
    ).scalar_one_or_none()
    return valor or 0


def horarios_futuros(
    db: Session, franja_id: int, despues_de: date | None = None
) -> list[HorarioFranja]:
    """Horarios de la franja (con `vigente_desde > despues_de` si se indica), por fecha."""
    consulta = select(HorarioFranja).where(HorarioFranja.franja_id == franja_id)
    if despues_de is not None:
        consulta = consulta.where(HorarioFranja.vigente_desde > despues_de)
    return list(
        db.execute(consulta.order_by(HorarioFranja.vigente_desde, HorarioFranja.id)).scalars().all()
    )


def reglas_de_franja(db: Session, franja_id: int) -> list[ReglaFranja]:
    return list(
        db.execute(
            select(ReglaFranja)
            .where(ReglaFranja.franja_id == franja_id)
            .order_by(ReglaFranja.vigente_desde.desc())
        )
        .scalars()
        .all()
    )


def existe_regla_en(db: Session, franja_id: int, vigente_desde: date) -> bool:
    return (
        db.execute(
            select(ReglaFranja.id).where(
                ReglaFranja.franja_id == franja_id,
                ReglaFranja.vigente_desde == vigente_desde,
            )
        ).first()
        is not None
    )


def reemplazar_menu_franjas(db: Session, menu_dieta_id: int, franja_ids: list[int]) -> None:
    """Deja las franjas del ítem exactamente como la lista dada (tabla de relación,
    no de negocio: se pueden quitar filas)."""
    actuales = set(franjas_de_menu(db, menu_dieta_id))
    deseadas = set(franja_ids)
    for franja_id in deseadas - actuales:
        db.add(MenuFranja(menu_dieta_id=menu_dieta_id, franja_id=franja_id))
    for franja_id in actuales - deseadas:
        mf = db.get(MenuFranja, {"menu_dieta_id": menu_dieta_id, "franja_id": franja_id})
        if mf is not None:
            db.delete(mf)
    db.flush()


# --- Periodos -------------------------------------------------------------------


def obtener_periodo(db: Session, periodo_id: int) -> Periodo | None:
    return db.get(Periodo, periodo_id)


def periodo_de_fecha(
    db: Session, fecha: date, *, bloqueo_compartido: bool = False
) -> Periodo | None:
    """Periodo cuyo rango `[desde, hasta]` contiene `fecha` (no se traslapan, así
    que hay a lo sumo uno). Con `bloqueo_compartido=True` toma `FOR SHARE`."""
    consulta = select(Periodo).where(Periodo.desde <= fecha, Periodo.hasta >= fecha)
    if bloqueo_compartido:
        consulta = consulta.with_for_update(read=True)
    return db.execute(consulta).scalar_one_or_none()


def periodo_fuera_de_rango(
    db: Session, contrato_id: int, desde: date, hasta: date
) -> Periodo | None:
    """Primer periodo del contrato cuyo rango queda fuera de `[desde, hasta]`."""
    return db.execute(
        select(Periodo)
        .where(
            Periodo.contrato_id == contrato_id,
            (Periodo.desde < desde) | (Periodo.hasta > hasta),
        )
        .limit(1)
    ).scalar_one_or_none()


def periodos_que_traslapan(
    db: Session,
    desde: date,
    hasta: date,
    excluir_id: int | None = None,
    bloquear: bool = False,
) -> Periodo | None:
    """Primer periodo cuyo rango se traslapa con `[desde, hasta]` (si existe). Con
    `bloquear=True` usa `FOR UPDATE` para leer el estado actual (no el snapshot de
    REPEATABLE READ), necesario al abrir un periodo bajo concurrencia [LT 7.4]."""
    consulta = select(Periodo).where(Periodo.desde <= hasta, Periodo.hasta >= desde)
    if excluir_id is not None:
        consulta = consulta.where(Periodo.id != excluir_id)
    if bloquear:
        consulta = consulta.with_for_update()
    return db.execute(consulta.limit(1)).scalar_one_or_none()


def consulta_periodos(
    db: Session,
    estado: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    q: str | None = None,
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
    if q and q.strip():
        consulta = consulta.where(Periodo.nombre.ilike(f"{q.strip()}%"))
    return consulta.order_by(Periodo.desde.desc(), Periodo.id.desc())


def bloquear_periodo(db: Session, periodo_id: int, *, compartido: bool = False) -> Periodo | None:
    """Toma el periodo con `FOR UPDATE` para cambiar su estado, o con `FOR SHARE`
    (`compartido`) para escribir registros del periodo sin que cambie de estado [LT 7.4]."""
    return db.execute(
        select(Periodo).where(Periodo.id == periodo_id).with_for_update(read=compartido)
    ).scalar_one_or_none()


def bloquear_periodos_en_rango(
    db: Session,
    desde: date,
    hasta: date,
    *,
    bloqueo_compartido: bool = True,
) -> list[Periodo]:
    """Bloquea los periodos que traslapan `[desde, hasta]` en orden determinista por `id ASC`
    para cumplir `ORDEN_BLOQUEO` (`periodo -> registros`) [LT 7.4].

    Por defecto usa `FOR SHARE` (`bloqueo_compartido=True`) para serializar contra transiciones
    de estado de P9 (`FOR UPDATE`) sin provocar deadlocks por upgrade `S -> X` con otras
    escrituras concurrentes que ya tomaron `exigir_periodo_abierto` (`FOR SHARE`)."""
    consulta = (
        select(Periodo)
        .where(Periodo.desde <= hasta, Periodo.hasta >= desde)
        .order_by(Periodo.id.asc())
        .with_for_update(read=bloqueo_compartido)
    )
    return list(db.scalars(consulta).all())

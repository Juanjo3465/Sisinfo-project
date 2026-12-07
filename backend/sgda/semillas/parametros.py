"""Semillas del contrato 2026-2030 (paquete P2) [guía P2 T6], [API 6], [MD 6].

Crea el contrato con sus vigencias presupuestales, las franjas de pacientes y de
médicos con sus horarios y reglas (más las franjas intermedias automáticas de
pacientes), el impuesto al consumo de los menús de médicos, el catálogo base
(dietas, menús de médicos y adicionales) con sus costos, y un periodo inicial.

Idempotente por clave natural (`crear_si_falta`): correrla dos veces no duplica ni
pisa lo editado. Los costos y precios son **datos semilla representativos**, tomados
del prototipo y del anexo técnico, reemplazables al cargar la oferta económica
2026-2030 (S-22, decisión D4).
"""

from __future__ import annotations

from calendar import monthrange
from datetime import date, time
from decimal import Decimal

from sqlalchemy import select

from sgda.modulos.parametros import dominio
from sgda.modulos.parametros.modelos import (
    CambioPeriodo,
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
from sgda.semillas import ID_SISTEMA, Contexto, crear_si_falta, registrar_grupo

INICIO = date(2026, 12, 1)
FIN = date(2030, 7, 31)

# Presupuesto por vigencia anual (valores del prototipo · pantalla Contrato).
_VIGENCIAS = (
    (2026, "906000000.00"),
    (2027, "12067920000.00"),
    (2028, "13274712000.00"),
    (2029, "14602183200.00"),
    (2030, "9369734220.00"),
)

# Franjas de pacientes: (nombre, orden, desde, hasta, corte_min, ventana_min) [API 6].
_FRANJAS_PACIENTES = (
    ("Desayuno", 1, time(7, 0), time(8, 30), 30, 30),
    ("Nueves", 2, time(10, 0), time(10, 30), 30, 0),
    ("Almuerzo", 3, time(12, 0), time(13, 30), 30, 90),
    ("Onces", 4, time(15, 0), time(15, 30), 30, 0),
    ("Comida", 5, time(17, 30), time(19, 0), 30, 0),
    ("Refrigerio", 6, time(19, 30), time(20, 0), 30, 0),
)

# Franjas de médicos: (nombre, orden, desde, hasta) [API 6]. Sin corte ni ventana.
_FRANJAS_MEDICOS = (
    ("Desayuno", 1, time(6, 0), time(8, 30)),
    ("Almuerzo", 2, time(12, 0), time(14, 30)),
    ("Comida", 3, time(17, 30), time(19, 30)),
    ("Refrigerio", 4, time(20, 0), time(21, 0)),
)

# Dietas de pacientes: (nombre, código, descripción, {franja: costo}). El precio por
# tiempo de comida viene del prototipo (pantalla Dietas y menús). Nada vía oral tiene
# `sin_servicio=True` y no lleva costos.
_DIETAS = (
    (
        "Normal",
        "N",
        "Minuta patrón del hospital",
        {
            "Desayuno": "15415.09000",
            "Nueves": "6708.42000",
            "Almuerzo": "21675.92000",
            "Comida": "19825.93000",
        },
    ),
    (
        "Blanda",
        "BL",
        "Fácil digestión",
        {
            "Desayuno": "11899.44000",
            "Nueves": "5778.58000",
            "Almuerzo": "19716.45000",
            "Comida": "18308.53000",
        },
    ),
    (
        "Diabética II o hipocalórica",
        "DIAB II",
        "Seis tiempos: incluye onces y refrigerio nocturno",
        {
            "Desayuno": "13655.41000",
            "Nueves": "5559.22000",
            "Almuerzo": "16353.25000",
            "Onces": "4785.00000",
            "Comida": "14676.48000",
            "Refrigerio": "5248.00000",
        },
    ),
    (
        "Hiposódica",
        "S/S",
        "Sin sal",
        {
            "Desayuno": "13325.38000",
            "Nueves": "6507.48000",
            "Almuerzo": "22968.83000",
            "Comida": "22578.04000",
        },
    ),
    (
        "Hipograsa",
        "S/GR",
        "Sin grasa",
        {
            "Desayuno": "14555.92000",
            "Nueves": "5559.22000",
            "Almuerzo": "24171.64000",
            "Comida": "23133.72000",
        },
    ),
    (
        "Renal TRR",
        "RENAL",
        "Terapia de reemplazo renal",
        {
            "Desayuno": "15285.86000",
            "Nueves": "7479.36000",
            "Almuerzo": "13078.49000",
            "Comida": "16460.13000",
        },
    ),
    (
        "Líquida clara",
        "LIQ CL",
        "Caldos, gelatina y aromáticas",
        {
            "Desayuno": "13079.91000",
            "Nueves": "5123.13000",
            "Almuerzo": "13525.80000",
            "Comida": "13011.90000",
        },
    ),
    (
        "Normal todo cocido",
        "NTC",
        "Normal con verduras cocidas",
        {
            "Desayuno": "17299.71000",
            "Nueves": "7431.78000",
            "Almuerzo": "22465.79000",
            "Comida": "20456.46000",
        },
    ),
)

# Menús de médicos: (nombre, código, {franja: costo}). Incluye la variante
# vegetariana (S-06). Costos del prototipo.
_MENUS_MEDICOS = (
    ("Desayuno de médicos", "DM", {"Desayuno": "4900.00000"}),
    ("Almuerzo de médicos", "AM", {"Almuerzo": "7300.00000"}),
    ("Almuerzo de médicos vegetariano", "AMV", {"Almuerzo": "7600.00000"}),
    ("Comida de médicos", "CM", {"Comida": "7100.00000"}),
    ("Comida de médicos vegetariano", "CMV", {"Comida": "7400.00000"}),
    ("Refrigerio de médicos", "RM", {"Refrigerio": "5300.00000"}),
)

# Adicionales (productos de peticiones extra): (nombre, código, costo, cantidad_max).
_ADICIONALES = (
    ("Gelatina sin azúcar", "GEL", "3900.00000", 2),
    ("Yogur deslactosado", "YOG", "4200.00000", 2),
    ("Caldo desgrasado", "CALDO", "5600.00000", 2),
    ("Aromática sin azúcar", "ARO", "2800.00000", 2),
)

# Nada vía oral: sin servicio, sin costo.
_NADA_VIA_ORAL = ("Nada vía oral", "NVO", "No se prepara, no se envía ni se cobra")

_MOTIVO = "Contrato 2026-2030"


def _ahora():
    """Instante UTC sin zona, como se guardan los `_en` [MD 1]."""
    from sgda.core.tiempo import ahora_utc

    return ahora_utc().replace(tzinfo=None)


def _contrato(ctx: Contexto) -> Contrato:
    contrato, _ = crear_si_falta(
        ctx,
        Contrato,
        {"numero": "2026-2030"},
        {
            "contratista": "Contratista de alimentación",
            "nombre": "Contrato 2026-2030",
            "vigente_desde": INICIO,
            "vigente_hasta": FIN,
            "valor_total": Decimal("50220549420.00"),
            "version": 1,
        },
    )
    for anio, valor in _VIGENCIAS:
        crear_si_falta(
            ctx,
            VigenciaPresupuestal,
            {"contrato_id": contrato.id, "anio": anio},
            {"valor": Decimal(valor), "motivo": _MOTIVO},
        )
    return contrato


def _franja(ctx: Contexto, contrato_id: int, nombre: str, orden: int, aplica_a: str) -> Franja:
    franja, _ = crear_si_falta(
        ctx,
        Franja,
        {"contrato_id": contrato_id, "nombre": nombre, "aplica_a": aplica_a, "tipo": "normal"},
        {"orden": orden, "activa": True, "version": 1},
    )
    return franja


def _franjas(ctx: Contexto, contrato_id: int) -> dict[str, Franja]:
    """Crea las franjas normales con horario y regla. Devuelve {clave: Franja} donde
    la clave es «pacientes:Desayuno» o «medicos:Almuerzo»."""
    momento = _ahora()
    por_clave: dict[str, Franja] = {}
    for nombre, orden, desde, hasta, corte, ventana in _FRANJAS_PACIENTES:
        f = _franja(ctx, contrato_id, nombre, orden, "pacientes")
        por_clave[f"pacientes:{nombre}"] = f
        crear_si_falta(
            ctx,
            HorarioFranja,
            {"franja_id": f.id, "vigente_desde": INICIO},
            {
                "desde": desde,
                "hasta": hasta,
                "motivo": _MOTIVO,
                "registrado_por": ID_SISTEMA,
                "registrado_en": momento,
            },
        )
        crear_si_falta(
            ctx,
            ReglaFranja,
            {"franja_id": f.id, "vigente_desde": INICIO},
            {
                "antelacion_corte_min": corte,
                "ventana_dietas_min": ventana,
                "motivo": _MOTIVO,
                "registrado_por": ID_SISTEMA,
                "registrado_en": momento,
            },
        )
    for nombre, orden, desde, hasta in _FRANJAS_MEDICOS:
        f = _franja(ctx, contrato_id, nombre, orden, "medicos")
        por_clave[f"medicos:{nombre}"] = f
        crear_si_falta(
            ctx,
            HorarioFranja,
            {"franja_id": f.id, "vigente_desde": INICIO},
            {
                "desde": desde,
                "hasta": hasta,
                "motivo": _MOTIVO,
                "registrado_por": ID_SISTEMA,
                "registrado_en": momento,
            },
        )
    return por_clave


def _intermedias(ctx: Contexto, contrato_id: int) -> None:
    """Crea las franjas intermedias de pacientes solo si aún no existen intermedias
    activas para el contrato."""
    ya_hay = (
        ctx.db.execute(
            select(Franja.id)
            .where(
                Franja.contrato_id == contrato_id,
                Franja.tipo == "intermedia",
                Franja.activa.is_(True),
            )
            .limit(1)
        ).first()
        is not None
    )
    if ya_hay:
        return

    normales = (
        ctx.db.execute(
            select(Franja).where(
                Franja.contrato_id == contrato_id,
                Franja.tipo == "normal",
                Franja.aplica_a.in_(["pacientes", "ambos"]),
                Franja.activa.is_(True),
            )
        )
        .scalars()
        .all()
    )
    horarios = {
        f.id: ctx.db.execute(
            select(HorarioFranja)
            .where(HorarioFranja.franja_id == f.id)
            .order_by(HorarioFranja.vigente_desde.desc(), HorarioFranja.id.desc())
        )
        .scalars()
        .first()
        for f in normales
    }
    como_dominio = [
        dominio.FranjaNormal(f.id, f.nombre, f.orden, horarios[f.id].desde, horarios[f.id].hasta)
        for f in normales
        if horarios[f.id] is not None
    ]
    for i, inter in enumerate(dominio.calcular_intermedias(como_dominio)):
        crear_si_falta(
            ctx,
            Franja,
            {"contrato_id": contrato_id, "nombre": inter.nombre, "tipo": "intermedia"},
            {
                "orden": i,
                "aplica_a": "pacientes",
                "anterior_id": inter.anterior_id,
                "siguiente_id": inter.siguiente_id,
                "activa": True,
                "version": 1,
            },
        )


def _item_con_costos(
    ctx: Contexto,
    contrato_id: int,
    categoria: str,
    nombre: str,
    codigo: str,
    descripcion: str | None,
    franjas: dict[str, Franja],
    costos_por_franja: dict[str, str],
    grupo_franja: str,
) -> None:
    momento = _ahora()
    item, creado = crear_si_falta(
        ctx,
        MenuDieta,
        {"contrato_id": contrato_id, "categoria": categoria, "nombre": nombre},
        {
            "codigo": codigo,
            "descripcion": descripcion,
            "sin_servicio": False,
            "disponible_desde": INICIO,
            "motivo": _MOTIVO,
            "version": 1,
        },
    )
    if not creado:
        return
    for nombre_franja, valor in costos_por_franja.items():
        franja = franjas[f"{grupo_franja}:{nombre_franja}"]
        crear_si_falta(
            ctx,
            MenuFranja,
            {"menu_dieta_id": item.id, "franja_id": franja.id},
            {},
        )
        crear_si_falta(
            ctx,
            Costo,
            {"menu_dieta_id": item.id, "franja_id": franja.id, "vigente_desde": INICIO},
            {
                "valor": Decimal(valor),
                "motivo": _MOTIVO,
                "registrado_por": ID_SISTEMA,
                "registrado_en": momento,
            },
        )


def _catalogo(ctx: Contexto, contrato_id: int, franjas: dict[str, Franja]) -> None:
    momento = _ahora()
    for nombre, codigo, descripcion, costos in _DIETAS:
        _item_con_costos(
            ctx, contrato_id, "dieta", nombre, codigo, descripcion, franjas, costos, "pacientes"
        )
    for nombre, codigo, costos in _MENUS_MEDICOS:
        _item_con_costos(
            ctx, contrato_id, "menu_medico", nombre, codigo, None, franjas, costos, "medicos"
        )
    # Adicionales: costo único sin franja.
    for nombre, codigo, valor, cantidad_max in _ADICIONALES:
        item, _ = crear_si_falta(
            ctx,
            MenuDieta,
            {"contrato_id": contrato_id, "categoria": "adicional", "nombre": nombre},
            {
                "codigo": codigo,
                "cantidad_maxima": cantidad_max,
                "sin_servicio": False,
                "disponible_desde": INICIO,
                "motivo": _MOTIVO,
                "version": 1,
            },
        )
        crear_si_falta(
            ctx,
            Costo,
            {"menu_dieta_id": item.id, "franja_id": None, "vigente_desde": INICIO},
            {
                "valor": Decimal(valor),
                "motivo": _MOTIVO,
                "registrado_por": ID_SISTEMA,
                "registrado_en": momento,
            },
        )
    # Nada vía oral: sin servicio, sin costo ni franja.
    nombre, codigo, descripcion = _NADA_VIA_ORAL
    crear_si_falta(
        ctx,
        MenuDieta,
        {"contrato_id": contrato_id, "categoria": "dieta", "nombre": nombre},
        {
            "codigo": codigo,
            "descripcion": descripcion,
            "sin_servicio": True,
            "disponible_desde": INICIO,
            "motivo": _MOTIVO,
            "version": 1,
        },
    )


def _impuestos(ctx: Contexto) -> None:
    momento = _ahora()
    # 8 % al consumo para menús de médicos (S-23); dietas y adicionales sin impuesto.
    for concepto, nombre, porcentaje in (
        ("menu_medico", "Impuesto al consumo", "8.00"),
        ("dieta", "Sin impuesto", "0.00"),
        ("adicional", "Sin impuesto", "0.00"),
    ):
        existe = (
            ctx.db.execute(
                select(Impuesto.id).where(Impuesto.concepto == concepto).limit(1)
            ).first()
            is not None
        )
        if existe:
            continue
        ctx.db.add(
            Impuesto(
                concepto=concepto,
                nombre=nombre,
                porcentaje=Decimal(porcentaje),
                vigente_desde=INICIO,
                motivo=_MOTIVO,
                registrado_por=ID_SISTEMA,
                registrado_en=momento,
            )
        )
        ctx.creados += 1
    ctx.db.flush()


_MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def _periodo_inicial(ctx: Contexto, contrato_id: int) -> None:
    # Solo crear el periodo inicial si el contrato aún no tiene ningún periodo.
    ya_hay = (
        ctx.db.execute(
            select(Periodo.id).where(Periodo.contrato_id == contrato_id).limit(1)
        ).first()
        is not None
    )
    if ya_hay:
        return

    from sgda.core.tiempo import ahora_utc, fecha_local

    hoy = fecha_local(ahora_utc())
    ref = hoy if INICIO <= hoy <= FIN else INICIO
    desde = date(ref.year, ref.month, 1)
    hasta = date(ref.year, ref.month, monthrange(ref.year, ref.month)[1])
    nombre = f"{_MESES[ref.month - 1].capitalize()} {ref.year}"

    periodo = Periodo(
        contrato_id=contrato_id,
        nombre=nombre,
        tipo="mensual",
        desde=desde,
        hasta=hasta,
        estado="abierto",
        version=1,
    )
    ctx.db.add(periodo)
    ctx.db.flush()
    ctx.db.add(
        CambioPeriodo(
            periodo_id=periodo.id,
            en=_ahora(),
            de_estado="",
            a_estado="abierto",
            usuario_id=ID_SISTEMA,
        )
    )
    ctx.creados += 1
    ctx.db.flush()


def sembrar(ctx: Contexto) -> None:
    contrato = _contrato(ctx)
    franjas = _franjas(ctx, contrato.id)
    _intermedias(ctx, contrato.id)
    _catalogo(ctx, contrato.id, franjas)
    _impuestos(ctx)
    _periodo_inicial(ctx, contrato.id)


def _ya_aplicado(db) -> bool:
    return db.execute(select(Contrato).filter_by(numero="2026-2030")).first() is not None


registrar_grupo("parametros", sembrar, depende_de=("acceso",), ya_aplicado=_ya_aplicado)

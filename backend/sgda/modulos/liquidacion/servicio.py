"""Casos de uso de `liquidacion` [guía P10], [API 13].

Consultas sobre `servicio_prestado` y la foto de liquidación de un periodo. Todo el dinero se
suma como `Decimal` y se serializa como texto (convención de P2); solo el `total` final se
redondea a pesos, una vez [RNF-08].

Los nombres (área, servicio, franja…) se piden a los servicios públicos de `parametros` y
`programacion`: `liquidacion` no importa sus modelos [LT 5.2].
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy.orm import Session

from sgda.core import eventos, trabajos
from sgda.core.errores import NoEncontrado, SinPermiso
from sgda.core.paginacion import Pagina, paginar
from sgda.core.seguridad import PERMISO_NEGADO, UsuarioActual, notificar_evento_seguridad
from sgda.core.tiempo import ahora_utc
from sgda.modulos.liquidacion import dominio, puertos, repositorio
from sgda.modulos.liquidacion.esquemas import (
    FiltrosExportacionRango,
    FiltrosLiquidacion,
    FiltrosServiciosPrestados,
)
from sgda.modulos.parametros import servicio as parametros_servicio
from sgda.modulos.programacion import servicio as programacion_servicio

# Eventos cuyo procesamiento pendiente hace que un total aún pueda cambiar [API 13].
EVENTOS_DE_LIQUIDACION = (
    eventos.Evento.ENVIO_CONFIRMADO,
    eventos.Evento.ENTREGA_MARCADA,
    eventos.Evento.NOVEDAD_RESUELTA,
    eventos.Evento.COMIDA_REGISTRADA,
    eventos.Evento.COMIDA_MODIFICADA,
    eventos.Evento.CARGA_APLICADA,
    eventos.Evento.CONVENIO_ACTUALIZADO,
    eventos.Evento.AJUSTE_REGISTRADO,
    eventos.Evento.PERIODO_APROBADO,
)

# Filtros que acotan a un subconjunto: los ajustes de solo valor no tienen dimensiones y por
# eso solo entran al total cuando no hay ninguno.
_FILTROS_DE_DIMENSION = ("concepto", "area_id", "servicio_id", "franja_id", "solicitante")


def _exigir_hoteleria(usuario: UsuarioActual) -> None:
    """Liquidación es de la familia de hotelería (rol o rol base) [guía P10 sección 5]."""
    if usuario.rol_base == "hoteleria" or usuario.rol == "hoteleria":
        return
    notificar_evento_seguridad(usuario, PERMISO_NEGADO)
    raise SinPermiso()


def _texto(valor: Decimal) -> str:
    return format(valor, "f")


_CINCO_DECIMALES = Decimal("0.00001")


def _dinero(valor: Decimal) -> str:
    """Importes con los 5 decimales de las columnas `DECIMAL(16,5)` (RNF-08)."""
    return format(Decimal(valor).quantize(_CINCO_DECIMALES, rounding=ROUND_HALF_UP), "f")


def _total(valor: Decimal) -> str:
    """El total va redondeado a pesos, pero se escribe con 2 decimales (moneda)."""
    return format(Decimal(valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")


# --- Nombres de las dimensiones ----------------------------------------------------


@dataclass
class _Nombres:
    """Convierte ids de dimensiones en nombres, pidiéndolos en lote y una sola vez."""

    db: Session
    _cache: dict[str, dict[int, str]] | None = None

    def _servicios(self) -> dict[str, dict[int, str]]:
        if self._cache is None:
            areas: dict[int, str] = {}
            servicios: dict[int, str] = {}
            secciones: dict[int, str] = {}
            for area in programacion_servicio.listar_servicios(self.db).areas:
                areas[area.id] = area.nombre
                for servicio in area.servicios:
                    servicios[servicio.id] = servicio.nombre
                    for seccion in servicio.secciones:
                        secciones[seccion.id] = seccion.nombre
            self._cache = {"area": areas, "servicio": servicios, "seccion": secciones}
        return self._cache

    def resolver(self, dimension: str, ids: set[int]) -> dict[int, str]:
        if not ids:
            return {}
        if dimension in ("area", "servicio", "seccion"):
            mapa = self._servicios()[dimension]
            return {i: mapa[i] for i in ids if i in mapa}
        if dimension == "franja":
            franjas = parametros_servicio.obtener_franjas_por_ids(self.db, ids)
            return {i: f["nombre"] for i, f in franjas.items()}
        if dimension == "producto":
            items = parametros_servicio.obtener_items_por_ids(self.db, ids)
            return {i: it["nombre"] for i, it in items.items()}
        if dimension == "especialidad":
            especialidades = programacion_servicio.obtener_especialidades_por_ids(self.db, ids)
            return {i: e["nombre"] for i, e in especialidades.items()}
        return {}


# --- GET /liquidacion ---------------------------------------------------------------


def consultar_liquidacion(
    db: Session, usuario: UsuarioActual, filtros: FiltrosLiquidacion
) -> dict[str, Any]:
    """Totales de un rango de fechas, con grupos si se pide `agrupar_por` [API 13]."""
    _exigir_hoteleria(usuario)
    assert filtros.desde is not None and filtros.hasta is not None
    dimensiones = dominio.validar_rango_y_agrupacion(
        filtros.desde, filtros.hasta, filtros.agrupar_por
    )
    criterios = {
        "desde": filtros.desde,
        "hasta": filtros.hasta,
        "concepto": filtros.concepto,
        "area_id": filtros.area_id,
        "servicio_id": filtros.servicio_id,
        "franja_id": filtros.franja_id,
        "solicitante": filtros.solicitante,
    }
    cond = repositorio.condiciones(**criterios, liquidable=True)
    subtotal, impuestos, registros = repositorio.sumar(db, cond)

    sin_filtros = all(getattr(filtros, nombre) is None for nombre in _FILTROS_DE_DIMENSION)
    ajustes, cuantos = (
        puertos.ajustes_de_valor(db, filtros.desde, filtros.hasta)
        if sin_filtros
        else (dominio.CERO, 0)
    )
    totales = dominio.totales_desde_sumas(subtotal, impuestos, ajustes, registros)

    respuesta: dict[str, Any] = {
        "desde": filtros.desde.isoformat(),
        "hasta": filtros.hasta.isoformat(),
        **_totales_a_dict(totales),
        "ajustes_incluidos": cuantos,
        "pendientes": eventos.hay_pendientes(db, EVENTOS_DE_LIQUIDACION),
    }

    if filtros.incluir_no_liquidable:
        cond_no = repositorio.condiciones(**criterios, liquidable=False)
        valor_no, _, registros_no = repositorio.sumar(db, cond_no)
        respuesta["registros_no_liquidables"] = registros_no
        respuesta["valor_no_liquidable"] = _dinero(valor_no)

    if dimensiones:
        cond_grupos = repositorio.condiciones(
            **criterios, liquidable=None if filtros.incluir_no_liquidable else True
        )
        respuesta["agrupar_por"] = list(dimensiones)
        respuesta["grupos"] = _armar_grupos(
            db,
            repositorio.agrupar(db, cond_grupos, dimensiones),
            dimensiones,
            incluir_no_liquidable=filtros.incluir_no_liquidable,
        )
    return respuesta


def _totales_a_dict(totales: dominio.Totales) -> dict[str, Any]:
    return {
        "subtotal": _dinero(totales.subtotal),
        "impuestos": _dinero(totales.impuestos),
        "valor_ajustes": _dinero(totales.valor_ajustes),
        "total": _total(totales.total),
        "registros": totales.registros,
    }


def _armar_grupos(
    db: Session, filas: list, dimensiones: tuple[str, ...], *, incluir_no_liquidable: bool
) -> list[dict[str, Any]]:
    nombres = _Nombres(db)
    n = len(dimensiones)
    mapas = {
        d: nombres.resolver(d, {int(f[i]) for f in filas if f[i] is not None})
        for i, d in enumerate(dimensiones)
        if d in repositorio.DIMENSIONES_CON_ID
    }
    grupos: list[dict[str, Any]] = []
    for fila in filas:
        grupo: dict[str, Any] = {}
        for i, dimension in enumerate(dimensiones):
            valor = fila[i]
            if dimension in repositorio.DIMENSIONES_CON_ID:
                grupo[f"{dimension}_id"] = valor
                grupo[dimension] = mapas[dimension].get(valor) if valor is not None else None
            elif isinstance(valor, date):
                grupo[dimension] = valor.isoformat()
            else:
                grupo[dimension] = valor
        registros, valor, impuestos, _filas, valor_no = fila[n : n + 5]
        grupo["registros"] = int(registros)
        grupo["valor"] = _dinero(Decimal(valor))
        grupo["impuestos"] = _dinero(Decimal(impuestos))
        if incluir_no_liquidable:
            grupo["valor_no_liquidable"] = _dinero(Decimal(valor_no))
        grupos.append(grupo)
    return grupos


# --- GET /periodos/{id}/liquidacion --------------------------------------------------


def _calcular_periodo(db: Session, periodo) -> tuple[dominio.Totales, int, list]:
    """Totales y resumen de un periodo calculados ahora, sin guardar nada."""
    cond = repositorio.condiciones(periodo_id=periodo.id, liquidable=True)
    subtotal, impuestos, registros = repositorio.sumar(db, cond)
    ajustes, cuantos = puertos.ajustes_de_valor(db, periodo.desde, periodo.hasta)
    totales = dominio.totales_desde_sumas(subtotal, impuestos, ajustes, registros)
    resumen: list[tuple[str, str, int, Decimal]] = []
    for dimension in dominio.DIMENSIONES_RESUMEN:
        for valor, cuenta, suma in repositorio.resumen_por_dimension(db, periodo.id, dimension):
            clave = repositorio.SIN_DATO if valor is None else str(valor)
            resumen.append((dimension, clave, int(cuenta), Decimal(suma)))
    return totales, cuantos, resumen


def liquidacion_del_periodo(db: Session, periodo_id: int) -> dict[str, Any]:
    """Liquidación de un periodo (para otros módulos y para la API).

    - Periodo `aprobado` con foto `final`: devuelve la foto, sin recalcular (CL-02).
    - Periodo `aprobado` sin foto final (el evento aún no se procesó): cálculo en vivo,
      marcado `provisional` y `pendientes`; no guarda nada.
    - Cualquier otro: recalcula y guarda la foto `provisional` (CL-10).

    Quien escribe debe llamarla dentro de una transacción (`@caso_de_uso`)."""
    periodo = parametros_servicio.obtener_periodo(db, periodo_id)
    if periodo is None:
        raise NoEncontrado()

    if periodo.estado == "aprobado":
        final = repositorio.obtener_foto(db, periodo.id, "final")
        if final is not None:
            return _foto_a_dict(db, periodo, final, pendientes=False)
        totales, cuantos, resumen = _calcular_periodo(db, periodo)
        return _en_vivo_a_dict(db, periodo, totales, cuantos, resumen, pendientes=True)

    totales, cuantos, resumen = _calcular_periodo(db, periodo)
    foto = repositorio.guardar_foto(
        db,
        periodo_id=periodo.id,
        estado="provisional",
        calculada_en=ahora_utc(),
        subtotal=totales.subtotal,
        impuestos=totales.impuestos,
        valor_ajustes=totales.valor_ajustes,
        total=totales.total,
        registros=totales.registros,
        ajustes_incluidos=cuantos,
        resumen=resumen,
        sobrescribir=True,
    )
    return _foto_a_dict(
        db, periodo, foto, pendientes=eventos.hay_pendientes(db, EVENTOS_DE_LIQUIDACION)
    )


def total_actual_de_periodo(db: Session, periodo) -> tuple[dominio.Totales, str, bool]:
    """Totales del periodo **sin guardar nada** (para el resumen de Inicio): la foto `final`
    si ya existe; si no, el cálculo en vivo. Devuelve `(totales, estado, pendientes)`."""
    if periodo.estado == "aprobado":
        final = repositorio.obtener_foto(db, periodo.id, "final")
        if final is not None:
            totales = dominio.totales_desde_sumas(
                final.subtotal, final.impuestos, final.valor_ajustes, int(final.registros)
            )
            return totales, "final", False
    totales, _, _ = _calcular_periodo(db, periodo)
    return totales, "provisional", eventos.hay_pendientes(db, EVENTOS_DE_LIQUIDACION)


def congelar_liquidacion(db: Session, periodo_id: int) -> str:
    """Crea la foto `final` de un periodo aprobado (la llama el manejador de `PERIODO_APROBADO`).

    Idempotente (CL-02): si la foto final ya existe no la toca, ni siquiera si cambiaron los
    datos después. Un periodo que no está `aprobado` se ignora. Devuelve `creada`, `existente`
    o `ignorada`. Quien llama ya está en una transacción."""
    periodo = parametros_servicio.obtener_periodo(db, periodo_id)
    if periodo is None or periodo.estado != "aprobado":
        return "ignorada"
    if repositorio.obtener_foto(db, periodo.id, "final", bloquear=True) is not None:
        return "existente"
    totales, cuantos, resumen = _calcular_periodo(db, periodo)
    repositorio.guardar_foto(
        db,
        periodo_id=periodo.id,
        estado="final",
        calculada_en=ahora_utc(),
        subtotal=totales.subtotal,
        impuestos=totales.impuestos,
        valor_ajustes=totales.valor_ajustes,
        total=totales.total,
        registros=totales.registros,
        ajustes_incluidos=cuantos,
        resumen=resumen,
        sobrescribir=False,
    )
    return "creada"


def obtener_liquidacion_periodo(
    db: Session, usuario: UsuarioActual, periodo_id: int
) -> dict[str, Any]:
    _exigir_hoteleria(usuario)
    return liquidacion_del_periodo(db, periodo_id)


def _resumen_a_dict(db: Session, filas: list[tuple[str, str, int, Decimal]]) -> dict[str, Any]:
    nombres = _Nombres(db)
    por_dimension: dict[str, list[tuple[str, int, Decimal]]] = {}
    for dimension, clave, registros, valor in filas:
        por_dimension.setdefault(dimension, []).append((clave, registros, valor))
    salida: dict[str, Any] = {}
    for dimension, items in por_dimension.items():
        ids = (
            {int(c) for c, _, _ in items if c.isdigit()}
            if (dimension in repositorio.DIMENSIONES_CON_ID)
            else set()
        )
        mapa = nombres.resolver(dimension, ids)
        salida[dimension] = [
            {
                "valor": clave,
                "nombre": mapa.get(int(clave)) if clave.isdigit() and mapa else None,
                "registros": registros,
                "total": _dinero(valor),
            }
            for clave, registros, valor in items
        ]
    return salida


def _foto_a_dict(db: Session, periodo, foto, *, pendientes: bool) -> dict[str, Any]:
    filas = [
        (r.dimension, r.valor_dimension, int(r.registros), Decimal(r.valor))
        for r in repositorio.resumen_de_foto(db, foto.id)
    ]
    return {
        "periodo": {
            "id": periodo.id,
            "nombre": periodo.nombre,
            "desde": periodo.desde.isoformat(),
            "hasta": periodo.hasta.isoformat(),
            "estado": periodo.estado,
        },
        "estado": foto.estado,
        "calculada_en": foto.calculada_en.isoformat(),
        "subtotal": _dinero(Decimal(foto.subtotal)),
        "impuestos": _dinero(Decimal(foto.impuestos)),
        "valor_ajustes": _dinero(Decimal(foto.valor_ajustes)),
        "total": _total(Decimal(foto.total)),
        "registros": int(foto.registros),
        "ajustes_incluidos": int(foto.ajustes_incluidos),
        "pendientes": pendientes,
        "resumen": _resumen_a_dict(db, filas),
    }


def _en_vivo_a_dict(
    db: Session, periodo, totales: dominio.Totales, cuantos: int, resumen: list, *, pendientes: bool
) -> dict[str, Any]:
    return {
        "periodo": {
            "id": periodo.id,
            "nombre": periodo.nombre,
            "desde": periodo.desde.isoformat(),
            "hasta": periodo.hasta.isoformat(),
            "estado": periodo.estado,
        },
        "estado": "provisional",
        "calculada_en": ahora_utc().isoformat(),
        **_totales_a_dict(totales),
        "ajustes_incluidos": cuantos,
        "pendientes": pendientes,
        "resumen": _resumen_a_dict(db, resumen),
    }


# --- Exportaciones [API 13] --------------------------------------------------------------

TIPO_TRABAJO_EXPORTAR = "exportar_liquidacion"


def datos_exportacion(
    db: Session, desde: date, hasta: date, *, periodo_id: int | None = None
) -> dict[str, Any]:
    """Datos para armar un libro Excel: líneas de la factura, matriz diaria y totales.

    Con `periodo_id` se toma lo del periodo (igual que su foto); sin él, lo del rango. Solo lo
    liquidable y vigente. Sin datos personales."""
    cond = (
        repositorio.condiciones(periodo_id=periodo_id, liquidable=True)
        if periodo_id is not None
        else repositorio.condiciones(desde=desde, hasta=hasta, liquidable=True)
    )
    subtotal, impuestos, registros = repositorio.sumar(db, cond)
    ajustes, _ = puertos.ajustes_de_valor(db, desde, hasta)
    totales = dominio.totales_desde_sumas(subtotal, impuestos, ajustes, registros)

    lineas_bd = repositorio.lineas_agrupadas(db, cond)
    matriz_bd = repositorio.cantidades_por_dia(db, cond)
    nombres = _Nombres(db)
    productos = nombres.resolver(
        "producto", {int(f[1]) for f in lineas_bd} | {int(f[1]) for f in matriz_bd}
    )
    franjas = nombres.resolver(
        "franja",
        {int(f[2]) for f in lineas_bd if f[2] is not None}
        | {int(f[2]) for f in matriz_bd if f[2] is not None},
    )
    return {
        "desde": desde,
        "hasta": hasta,
        "total": totales.total,
        "valor_ajustes": totales.valor_ajustes,
        "lineas": [
            {
                "concepto": f[0],
                "producto_id": int(f[1]),
                "producto": productos.get(int(f[1])),
                "franja": franjas.get(int(f[2])) if f[2] is not None else None,
                "valor_unitario": Decimal(f[3]),
                "porcentaje": Decimal(f[4]),
                "cantidad": int(f[5]),
                "valor": Decimal(f[6]),
                "impuesto": Decimal(f[7]),
            }
            for f in lineas_bd
        ],
        "matriz": [
            {
                "concepto": f[0],
                "producto_id": int(f[1]),
                "franja_id": int(f[2]) if f[2] is not None else None,
                "fecha": f[3],
                "cantidad": int(f[4]),
            }
            for f in matriz_bd
        ],
        "etiquetas": {"producto": productos, "franja": franjas},
    }


def solicitar_exportacion_periodo(
    db: Session, usuario: UsuarioActual, periodo_id: int, plantilla: str
) -> Any:
    """Encola `exportar_liquidacion` de un periodo. Quien llama ya está en `@caso_de_uso`."""
    _exigir_hoteleria(usuario)
    periodo = parametros_servicio.obtener_periodo(db, periodo_id)
    if periodo is None:
        raise NoEncontrado()
    trabajo = trabajos.encolar(
        db,
        TIPO_TRABAJO_EXPORTAR,
        {
            "usuario_solicitante_id": usuario.id,
            "plantilla": plantilla,
            "periodo_id": periodo.id,
            "desde": periodo.desde.isoformat(),
            "hasta": periodo.hasta.isoformat(),
        },
        creado_por=usuario.id,
    )
    from sgda.modulos.auditoria import servicio as auditoria

    auditoria.registrar(
        db,
        usuario,
        "exportar",
        tabla="liquidacion",
        registro_id=periodo.id,
        despues={"plantilla": plantilla, "periodo_id": periodo.id, "modo": "asincrono"},
    )
    return trabajo


def solicitar_exportacion_rango(
    db: Session, usuario: UsuarioActual, filtros: FiltrosExportacionRango
) -> Any:
    _exigir_hoteleria(usuario)
    assert filtros.desde is not None and filtros.hasta is not None
    dominio.validar_rango(filtros.desde, filtros.hasta)
    trabajo = trabajos.encolar(
        db,
        TIPO_TRABAJO_EXPORTAR,
        {
            "usuario_solicitante_id": usuario.id,
            "plantilla": filtros.plantilla,
            "desde": filtros.desde.isoformat(),
            "hasta": filtros.hasta.isoformat(),
        },
        creado_por=usuario.id,
    )
    from sgda.modulos.auditoria import servicio as auditoria

    auditoria.registrar(
        db,
        usuario,
        "exportar",
        tabla="liquidacion",
        despues={
            "plantilla": filtros.plantilla,
            "desde": filtros.desde.isoformat(),
            "hasta": filtros.hasta.isoformat(),
            "modo": "asincrono",
        },
    )
    return trabajo


# --- GET /servicios-prestados -----------------------------------------------------------


def listar_servicios_prestados(
    db: Session, usuario: UsuarioActual, filtros: FiltrosServiciosPrestados
) -> dict[str, Any]:
    """Detalle paginado de lo servido; por defecto solo lo liquidable [API 13]."""
    _exigir_hoteleria(usuario)
    assert filtros.desde is not None and filtros.hasta is not None
    dominio.validar_rango(filtros.desde, filtros.hasta)
    cond = repositorio.condiciones(
        desde=filtros.desde,
        hasta=filtros.hasta,
        concepto=filtros.concepto,
        subcategoria=filtros.subcategoria,
        area_id=filtros.area_id,
        servicio_id=filtros.servicio_id,
        seccion_id=filtros.seccion_id,
        especialidad_id=filtros.especialidad_id,
        franja_id=filtros.franja_id,
        solicitante=filtros.solicitante,
        origen=filtros.origen,
        liquidable=filtros.liquidable,
    )
    pagina: Pagina = paginar(db, repositorio.consulta_detalle(cond), filtros)
    filas = pagina.elementos
    nombres = _Nombres(db)
    mapas = {
        dimension: nombres.resolver(
            dimension, {int(getattr(f, columna)) for f in filas if getattr(f, columna) is not None}
        )
        for dimension, columna in (
            ("area", "area_id"),
            ("servicio", "servicio_id"),
            ("seccion", "seccion_id"),
            ("especialidad", "especialidad_id"),
            ("franja", "franja_id"),
            ("producto", "menu_dieta_id"),
        )
    }
    elementos = [_servicio_prestado_a_dict(f, mapas) for f in filas]
    return {
        "elementos": elementos,
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def _servicio_prestado_a_dict(fila, mapas: dict[str, dict[int, str]]) -> dict[str, Any]:
    def nombre(dimension: str, id_: int | None) -> str | None:
        return None if id_ is None else mapas[dimension].get(id_)

    return {
        "id": fila.id,
        "fecha": fila.fecha.isoformat(),
        "periodo_id": fila.periodo_id,
        "franja_id": fila.franja_id,
        "franja": nombre("franja", fila.franja_id),
        "area_id": fila.area_id,
        "area": nombre("area", fila.area_id),
        "servicio_id": fila.servicio_id,
        "servicio": nombre("servicio", fila.servicio_id),
        "seccion_id": fila.seccion_id,
        "seccion": nombre("seccion", fila.seccion_id),
        "especialidad_id": fila.especialidad_id,
        "especialidad": nombre("especialidad", fila.especialidad_id),
        "concepto": fila.concepto,
        "subcategoria": fila.subcategoria,
        "producto_id": fila.menu_dieta_id,
        "producto": nombre("producto", fila.menu_dieta_id),
        "solicitante": fila.solicitante,
        "origen": fila.origen,
        "cantidad": int(fila.cantidad),
        "valor_unitario": _texto(Decimal(fila.valor_unitario)),
        "valor": _texto(Decimal(fila.valor)),
        "impuesto_porcentaje": _texto(Decimal(fila.impuesto_porcentaje)),
        "valor_impuesto": _texto(Decimal(fila.valor_impuesto)),
        "liquidable": bool(fila.liquidable),
        "motivo_no_liquidable": fila.motivo_no_liquidable,
        "tardio": bool(fila.tardio),
        "prioridad_orden": fila.prioridad_orden,
        "estado": fila.estado,
    }


# --- Lecturas de solo lectura para P11 (`reportes`, nivel 8) ------------------------------


def valores_servidos_para_reporte(db: Session, desde: date, hasta: date) -> list[dict[str, Any]]:
    """Consumo liquidable de `[desde, hasta]` agregado por día, franja, servicio, área y
    concepto (sin datos personales). Contrato con P11 (`reportes/adaptadores.py`)."""
    from sqlalchemy import func, select

    from sgda.modulos.liquidacion.modelos import ServicioPrestado

    filas = db.execute(
        select(
            ServicioPrestado.fecha,
            ServicioPrestado.franja_id,
            ServicioPrestado.servicio_id,
            ServicioPrestado.area_id,
            ServicioPrestado.concepto,
            func.coalesce(func.sum(ServicioPrestado.cantidad), 0),
            func.coalesce(func.sum(ServicioPrestado.valor), 0),
            func.coalesce(func.sum(ServicioPrestado.valor_impuesto), 0),
        )
        .where(
            ServicioPrestado.fecha.between(desde, hasta),
            ServicioPrestado.estado == "vigente",
            ServicioPrestado.liquidable.is_(True),
        )
        .group_by(
            ServicioPrestado.fecha,
            ServicioPrestado.franja_id,
            ServicioPrestado.servicio_id,
            ServicioPrestado.area_id,
            ServicioPrestado.concepto,
        )
        .order_by(ServicioPrestado.fecha.asc())
    ).all()
    if not filas:
        return []
    areas_codigos: dict[int, str] = {}
    servicios_nombres: dict[int, str] = {}
    for area in programacion_servicio.listar_servicios(db).areas:
        areas_codigos[area.id] = area.codigo
        for srv in area.servicios:
            servicios_nombres[srv.id] = srv.nombre
    salida = []
    for fecha, franja_id, servicio_id, area_id, concepto, cantidad, sub, imp in filas:
        subtotal = Decimal(str(sub))
        impuesto = Decimal(str(imp))
        salida.append(
            {
                "fecha": fecha,
                "franja_id": franja_id,
                "servicio_id": servicio_id,
                "area": areas_codigos.get(area_id, "otro") if area_id is not None else "otro",
                "concepto": concepto,
                "cantidad": int(cantidad),
                "subtotal": subtotal,
                "impuesto": impuesto,
                "total": subtotal + impuesto,
                "servicio_nombre": servicios_nombres.get(servicio_id) if servicio_id else None,
            }
        )
    return salida


def liquidaciones_de_periodos_para_reporte(
    db: Session, desde: date, hasta: date
) -> list[dict[str, Any]]:
    """Fotos `final` y `provisional` de los periodos que tocan `[desde, hasta]`, sin tope
    de 366 días (Presupuesto de P11, CL-05)."""
    from sqlalchemy import select

    from sgda.modulos.liquidacion.modelos import Liquidacion

    filas = list(db.scalars(select(Liquidacion).order_by(Liquidacion.periodo_id.asc())))
    salida = []
    cache: dict[int, object] = {}
    for liq in filas:
        pid = int(liq.periodo_id)
        if pid not in cache:
            cache[pid] = parametros_servicio.obtener_periodo(db, pid)
        periodo = cache[pid]
        if periodo is None or not (periodo.desde <= hasta and periodo.hasta >= desde):
            continue
        salida.append(
            {
                "periodo_id": pid,
                "anio": periodo.desde.year,
                "desde": periodo.desde,
                "hasta": periodo.hasta,
                "tipo": liq.estado,
                "total": Decimal(str(liq.total)),
            }
        )
    return salida

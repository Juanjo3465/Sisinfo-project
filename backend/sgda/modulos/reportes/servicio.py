"""Casos de uso de lectura de `reportes` [API 14], [guía P11 T2].

Desempeño, Consumo y Presupuesto se calculan al pedirlos sobre los puertos
(`puertos.py`) con las reglas puras de `dominio.py`. Son de la familia Hotelería
(`reportes.consultar`) y no tienen alcance por servicio: Hotelería ve todo el
hospital.

Fotos (`reporte`, T3): P11 guarda solo las de `desempeno` (D6); las de
`liquidacion` son de P10. Se guardan al cerrar y al aprobar el periodo (eventos) y,
mientras el periodo está abierto, al consultar su desempeño (foto «actual», sin
tarea programada). Solo una foto `vigente` por `(periodo_id, tipo)` (D8).

Si un puerto todavía no está conectado (su paquete no entró a `main`), su sección
sale en `null` y su nombre en `fuentes_pendientes`; el resto del reporte sigue.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from sgda.core import configuracion
from sgda.core.configuracion import Parametros
from sgda.core.errores import NoEncontrado, SinPermiso
from sgda.core.paginacion import paginar
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import ahora_utc, fecha_local
from sgda.modulos.reportes import dominio, exportacion, puertos, repositorio
from sgda.modulos.reportes.esquemas import FiltrosHistorial, FiltrosReportes
from sgda.modulos.reportes.modelos import Reporte

PERMISO_CONSULTAR = "reportes.consultar"


@dataclass(frozen=True)
class RangoReporte:
    desde: date
    hasta: date
    periodo_id: int | None = None
    periodo_estado: str | None = None


def _hoy() -> date:
    return fecha_local(ahora_utc())


def resolver_rango(db: Session, filtros: FiltrosReportes) -> RangoReporte:
    """El periodo da su propio rango; sin periodo, el `desde`..`hasta` ya validado.
    Un periodo inexistente (o sin el puerto de P2 conectado) responde 404."""
    if filtros.periodo_id is None:
        assert filtros.desde is not None and filtros.hasta is not None
        return RangoReporte(filtros.desde, filtros.hasta)
    puerto = puertos.puerto_parametros()
    periodo = puerto.periodo(db, filtros.periodo_id) if puerto is not None else None
    if periodo is None:
        raise NoEncontrado()
    return RangoReporte(periodo.desde, periodo.hasta, periodo.id, periodo.estado)


def a_json(valor: Any) -> Any:
    """Decimal → texto (sin pasar por `float`), fechas → ISO, dataclasses → dict."""
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, datetime | date):
        return valor.isoformat()
    if is_dataclass(valor) and not isinstance(valor, type):
        return a_json(asdict(valor))
    if isinstance(valor, dict):
        return {k: a_json(v) for k, v in valor.items()}
    if isinstance(valor, list | tuple):
        return [a_json(v) for v in valor]
    return valor


def _cabecera(rango: RangoReporte, pendientes: list[str]) -> dict:
    return {
        "periodo_id": rango.periodo_id,
        "periodo_estado": rango.periodo_estado,
        "desde": rango.desde,
        "hasta": rango.hasta,
        "dias": dominio.dias_del_rango(rango.desde, rango.hasta),
        "fuentes_pendientes": pendientes,
    }


# --- Desempeño ----------------------------------------------------------------------


def desempeno(db: Session, usuario: UsuarioActual, filtros: FiltrosReportes) -> dict:
    """`GET /reportes/desempeno` [API 14]. Con un periodo abierto, refresca además su
    foto «actual» (D6): el llamador abre la transacción (`@caso_de_uso`)."""
    exigir_permiso(usuario, PERMISO_CONSULTAR)
    rango = resolver_rango(db, filtros)
    datos = calcular_desempeno(db, rango)
    if rango.periodo_id is not None and rango.periodo_estado in dominio.ESTADOS_FOTO_ACTUAL:
        guardar_foto(db, rango, datos, dominio.MOMENTO_ACTUAL, generado_por=usuario.id)
    return datos


def calcular_desempeno(db: Session, rango: RangoReporte) -> dict:
    """Cifras del desempeño de un rango. Sin permisos: la usa también la foto (T3)."""
    desde, hasta = rango.desde, rango.hasta
    pendientes: list[str] = []
    datos: dict[str, Any] = {}

    programacion = puertos.puerto_programacion()
    if programacion is None:
        pendientes.append("programacion")
        datos["dietas_por_especialidad"] = None
    else:
        datos["dietas_por_especialidad"] = sorted(
            programacion.dietas_por_especialidad(db, desde, hasta),
            key=lambda c: c.especialidad,
        )

    envios = puertos.puerto_envios()
    lista_envios = []
    if envios is None:
        pendientes.append("envios")
        datos["envios"] = None
        datos["entregas_fallidas"] = None
    else:
        lista_envios = envios.envios_para_reporte(db, desde, hasta)
        datos["envios"] = dominio.cumplimiento_envios(lista_envios)
        datos["entregas_fallidas"] = dominio.entregas_fallidas_por_tipo(
            envios.entregas_fallidas(db, desde, hasta)
        )

    peticiones = puertos.puerto_peticiones()
    if peticiones is None or envios is None:
        if peticiones is None:
            pendientes.append("peticiones")
        datos["oportunidad_peticiones"] = None
        datos["peticiones_por_servicio_y_producto"] = None
    else:
        lista = peticiones.peticiones_para_reporte(db, desde, hasta)
        # S-16: se lee en cada consulta, sin caché; un cambio se ve de inmediato.
        plazo = int(configuracion.valor(db, Parametros.PETICIONES_PLAZO_ENTREGA_MIN))
        confirmaciones = {e.id: e.confirmado_en for e in lista_envios}
        datos["oportunidad_peticiones"] = dominio.oportunidad_peticiones(
            lista, confirmaciones, plazo
        )
        datos["peticiones_por_servicio_y_producto"] = dominio.peticiones_por_servicio_y_producto(
            lista
        )

    cierre = puertos.puerto_cierre()
    if cierre is None:
        pendientes.append("cierre")
        datos["novedades_por_tipo"] = None
        datos["contingencias_por_tipo"] = None
    else:
        datos["novedades_por_tipo"] = dict(
            sorted(cierre.novedades_por_tipo(db, desde, hasta).items())
        )
        datos["contingencias_por_tipo"] = dict(
            sorted(cierre.contingencias_por_tipo(db, desde, hasta).items())
        )

    medicos = puertos.puerto_medicos()
    if medicos is None:
        pendientes.append("medicos")
        datos["comidas_medicos"] = None
    else:
        datos["comidas_medicos"] = medicos.comidas_frente_a_convenios(db, desde, hasta)

    return a_json(_cabecera(rango, pendientes) | datos)


# --- Consumo --------------------------------------------------------------------------


def consumo(
    db: Session, usuario: UsuarioActual, filtros: FiltrosReportes, hoy: date | None = None
) -> dict:
    """`GET /reportes/consumo` [API 14], [MD 2.10 reportes 2 a 6]."""
    exigir_permiso(usuario, PERMISO_CONSULTAR)
    return calcular_consumo(db, resolver_rango(db, filtros), hoy or _hoy())


def calcular_consumo(db: Session, rango: RangoReporte, hoy: date) -> dict:
    desde, hasta = rango.desde, rango.hasta
    pendientes: list[str] = []
    datos: dict[str, Any] = {}

    liquidacion = puertos.puerto_liquidacion()
    programacion = puertos.puerto_programacion()
    if programacion is None:
        pendientes.append("programacion")
    if liquidacion is None:
        pendientes.append("liquidacion")
        for clave in (
            "totales_diarios",
            "promedio_diario_por_franja",
            "por_servicio",
            "por_area",
            "residentes_internos",
            "proyeccion_mes",
        ):
            datos[clave] = None
        valores = []
    else:
        valores = liquidacion.valores_servidos(db, desde, hasta)
        dias = dominio.dias_transcurridos(desde, hasta, hoy)
        datos["totales_diarios"] = dominio.totales_diarios(valores)
        datos["promedio_diario_por_franja"] = dominio.promedio_diario_por_franja(valores, dias)
        datos["por_servicio"] = dominio.agrupar_consumo(valores, "servicio_id")
        datos["por_area"] = dominio.agrupar_consumo(valores, "area")
        datos["residentes_internos"] = dominio.residentes_por_dia_y_comida(valores)
        datos["proyeccion_mes"] = dominio.proyeccion_mes(valores, desde, hasta, hoy)

    if liquidacion is None or programacion is None:
        datos["racion_paciente_dia"] = None
    else:
        camas = programacion.camas_ocupadas_por_dia(db, desde, hasta)
        datos["racion_paciente_dia"] = dominio.costo_racion_paciente_dia(
            valores, camas, desde, hasta
        )

    return a_json(_cabecera(rango, pendientes) | datos)


# --- Presupuesto ----------------------------------------------------------------------


def presupuesto(db: Session, usuario: UsuarioActual, filtros: FiltrosReportes) -> dict:
    """`GET /reportes/presupuesto` [API 14], CL-05. El contrato es el vigente en
    `hasta` (fin del periodo o del rango); cada vigencia muestra lo ejecutado en
    **todo** su año, no solo dentro del rango."""
    exigir_permiso(usuario, PERMISO_CONSULTAR)
    return calcular_presupuesto(db, resolver_rango(db, filtros))


def calcular_presupuesto(db: Session, rango: RangoReporte) -> dict:
    pendientes: list[str] = []
    parametros = puertos.puerto_parametros()
    liquidacion = puertos.puerto_liquidacion()
    if parametros is None:
        pendientes.append("parametros")
    if liquidacion is None:
        pendientes.append("liquidacion")

    datos: dict[str, Any] = {"contrato": None, "vigencias": None}
    contrato = parametros.contrato_vigente(db, rango.hasta) if parametros is not None else None
    if contrato is not None:
        datos["contrato"] = {
            "contrato_id": contrato.contrato_id,
            "valor_total": dominio.redondear_monto(contrato.valor_total),
        }
        if liquidacion is not None and contrato.vigencias:
            anios = [v.anio for v in contrato.vigencias]
            liquidaciones = liquidacion.liquidaciones_de_periodos(
                db, date(min(anios), 1, 1), date(max(anios), 12, 31)
            )
            datos["vigencias"] = dominio.ejecucion_presupuesto(contrato.vigencias, liquidaciones)
        elif liquidacion is not None:
            datos["vigencias"] = []
    return a_json(_cabecera(rango, pendientes) | datos)


# --- Fotos (CL-06, D6, D8) ------------------------------------------------------------

TIPO_DESEMPENO = "desempeno"


def _ahora() -> datetime:
    return ahora_utc().replace(tzinfo=None)


def guardar_foto(
    db: Session, rango: RangoReporte, datos: dict, momento: str, generado_por: int | None
) -> str:
    """Guarda la foto de desempeño del periodo de `rango` según `dominio.accion_foto`,
    con las fotos del periodo bloqueadas (`FOR UPDATE`, D8). Devuelve la acción."""
    assert rango.periodo_id is not None
    existentes = repositorio.bloquear_fotos(db, rango.periodo_id, TIPO_DESEMPENO)
    accion = dominio.accion_foto((f.datos.get("momento") for f in existentes), momento)
    datos = datos | {"momento": momento}
    if accion == dominio.ACTUALIZAR:
        foto = next(f for f in existentes if f.datos.get("momento") == momento)
        foto.datos = datos
        foto.desde, foto.hasta = rango.desde, rango.hasta
        foto.generado_por = generado_por
        foto.generado_en = _ahora()
        foto.vigente = True
    elif accion == dominio.INSERTAR:
        repositorio.quitar_vigencia(db, rango.periodo_id, TIPO_DESEMPENO)
        repositorio.agregar(
            db,
            Reporte(
                tipo=TIPO_DESEMPENO,
                periodo_id=rango.periodo_id,
                desde=rango.desde,
                hasta=rango.hasta,
                datos=datos,
                generado_por=generado_por,
                generado_en=_ahora(),
                vigente=True,
            ),
        )
    return accion


def guardar_foto_de_periodo(db: Session, periodo_id: int, momento: str) -> str:
    """Foto de desempeño de un periodo por evento (cierre o aprobación), generada por
    el sistema (`generado_por = NULL`). Sin transacción propia: la abre el
    manejador. Sin el puerto de P2 no se puede saber el rango: falla para que el
    evento se reintente y quede a la vista si no se corrige."""
    puerto = puertos.puerto_parametros()
    if puerto is None:
        raise RuntimeError("puerto 'parametros' sin conectar: no se puede guardar la foto")
    periodo = puerto.periodo(db, periodo_id)
    if periodo is None:
        raise RuntimeError(f"periodo {periodo_id} no encontrado al guardar la foto")
    rango = RangoReporte(periodo.desde, periodo.hasta, periodo.id, periodo.estado)
    return guardar_foto(db, rango, calcular_desempeno(db, rango), momento, generado_por=None)


def _resumen_foto(foto: Reporte) -> dict:
    return {
        "id": foto.id,
        "tipo": foto.tipo,
        "periodo_id": foto.periodo_id,
        "desde": foto.desde,
        "hasta": foto.hasta,
        "momento": (foto.datos or {}).get("momento"),
        "generado_por": foto.generado_por,
        "generado_en": foto.generado_en,
        "vigente": foto.vigente,
    }


def historial(db: Session, usuario: UsuarioActual, filtros: FiltrosHistorial) -> dict:
    """`GET /reportes` [API 14]: fotos guardadas, sin sus cifras."""
    exigir_permiso(usuario, PERMISO_CONSULTAR)
    con_periodo = filtros.periodo_id is not None
    consulta = repositorio.consulta_historial(
        tipo=filtros.tipo,
        periodo_id=filtros.periodo_id,
        desde=None if con_periodo else filtros.desde,
        hasta=None if con_periodo else filtros.hasta,
    )
    pagina = paginar(db, consulta, filtros)
    return a_json(
        {
            "elementos": [_resumen_foto(f) for f in pagina.elementos],
            "total": pagina.total,
            "pagina": pagina.pagina,
            "tamano": pagina.tamano,
        }
    )


def obtener_reporte(db: Session, usuario: UsuarioActual, reporte_id: int) -> dict:
    """`GET /reportes/{id}` [API 14]: una foto con sus cifras tal como se guardaron."""
    exigir_permiso(usuario, PERMISO_CONSULTAR)
    foto = repositorio.obtener(db, reporte_id)
    if foto is None:
        raise NoEncontrado()
    return a_json(_resumen_foto(foto) | {"datos": foto.datos})


# --- Exportación del desempeño (fuente de `reportes.exportacion`) -------------------

FUENTE_DESEMPENO = "reportes_desempeno"
_SIN_DATO = "Sin datos"


def _valor_celda(valor: Any) -> Any:
    """Cifras como número (`Decimal` desde su texto exacto); `None` → «Sin datos»."""
    if valor is None:
        return _SIN_DATO
    if isinstance(valor, str):
        try:
            return Decimal(valor)
        except ArithmeticError:
            return valor
    return valor


def _nombre(nombre: str | None, clase: str, id_: int | None) -> str:
    """El nombre que trae el puerto; solo si el adaptador no lo trae, «Servicio 4»."""
    return nombre if nombre else f"{clase} {id_}"


def filas_desempeno(datos: dict) -> list[tuple]:
    """Aplana el desempeño en filas (sección, concepto, indicador, valor). Una
    sección sin fuente conectada sale como una fila «Sin datos»."""
    filas: list[tuple] = []

    def seccion(nombre: str, contenido: Any, armar) -> None:
        if contenido is None:
            filas.append((nombre, "", "", _SIN_DATO))
        else:
            filas.extend(armar(contenido))

    seccion(
        "Dietas por especialidad",
        datos["dietas_por_especialidad"],
        lambda c: [
            ("Dietas por especialidad", e["especialidad"], "Cantidad", e["cantidad"]) for e in c
        ],
    )
    seccion(
        "Envíos",
        datos["envios"],
        lambda c: [
            (
                "Envíos",
                f"{_nombre(e['servicio'], 'Servicio', e['servicio_id'])} · "
                f"{_nombre(e['franja'], 'Franja', e['franja_id'])}",
                indicador,
                _valor_celda(e[clave]),
            )
            for e in c
            for indicador, clave in (
                ("Total", "total"),
                ("A tiempo", "a_tiempo"),
                ("Tarde", "tarde"),
                ("Sin confirmar", "sin_confirmar"),
                ("Cumplimiento (%)", "porcentaje_cumplimiento"),
                ("Tardanza promedio (min)", "tardanza_promedio_min"),
            )
        ],
    )
    seccion(
        "Entregas fallidas",
        datos["entregas_fallidas"],
        lambda c: [("Entregas fallidas", k, "Cantidad", v) for k, v in c.items()],
    )
    seccion(
        "Oportunidad de peticiones extra",
        datos["oportunidad_peticiones"],
        lambda c: [
            ("Oportunidad de peticiones extra", "", k, _valor_celda(v)) for k, v in c.items()
        ],
    )
    seccion(
        "Peticiones por servicio y producto",
        datos["peticiones_por_servicio_y_producto"],
        lambda c: [
            (
                "Peticiones por servicio y producto",
                f"{_nombre(p['servicio'], 'Servicio', p['servicio_id'])} · "
                f"{_nombre(p['producto'], 'Producto', p['menu_dieta_id'])}",
                "Cantidad",
                p["cantidad"],
            )
            for p in c
        ],
    )
    for nombre, clave in (
        ("Novedades", "novedades_por_tipo"),
        ("Contingencias", "contingencias_por_tipo"),
    ):
        seccion(
            nombre, datos[clave], lambda c, n=nombre: [(n, k, "Cantidad", v) for k, v in c.items()]
        )
    seccion(
        "Comidas de médicos",
        datos["comidas_medicos"],
        lambda c: [("Comidas de médicos", k, "Cantidad", v) for k, v in c.items()],
    )
    return filas


def _rango_exportado(db: Session, solicitante: exportacion.Solicitante, filtros: dict):
    # El trabajador no pasa por el endpoint: se vuelve a comprobar el permiso.
    if PERMISO_CONSULTAR not in solicitante.permisos:
        raise SinPermiso()
    return resolver_rango(
        db, FiltrosReportes(**{k: v for k, v in filtros.items() if v is not None})
    )


def _generar_desempeno(db, solicitante, filtros) -> exportacion.Tabla:
    rango = _rango_exportado(db, solicitante, filtros)
    datos = calcular_desempeno(db, rango)
    titulo = f"Desempeño {rango.desde.isoformat()} a {rango.hasta.isoformat()}"
    return exportacion.Tabla(
        titulo=titulo,
        columnas=("Sección", "Concepto", "Indicador", "Valor"),
        filas=filas_desempeno(datos),
    )


def _contar_desempeno(db, solicitante, filtros) -> int:
    return len(_generar_desempeno(db, solicitante, filtros).filas)


exportacion.registrar_fuente(
    exportacion.FuenteExportacion(
        FUENTE_DESEMPENO, "reporte-desempeno", _contar_desempeno, _generar_desempeno
    )
)


def exportar_desempeno(
    db: Session, usuario: UsuarioActual, filtros: FiltrosReportes, formato: str
) -> exportacion.ArchivoExportado | dict:
    """`GET /reportes/desempeno/exportar?formato=` [API 14]: mismo permiso que el
    reporte; 200 con el archivo o 202 (nunca en la práctica: son pocas filas)."""
    exigir_permiso(usuario, PERMISO_CONSULTAR)
    if filtros.periodo_id is not None:
        crudos: dict[str, Any] = {"periodo_id": filtros.periodo_id}
    else:
        crudos = {"desde": filtros.desde, "hasta": filtros.hasta}
    return exportacion.exportar_o_encolar(
        db, usuario, fuente=FUENTE_DESEMPENO, formato=formato, filtros=crudos
    )

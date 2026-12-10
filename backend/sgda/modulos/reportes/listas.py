"""Exportación de las listas de [API 16] y de la guía de Por despachar [API 7], CL-08.

Cada lista exportable lee **del servicio público de su dueño** (o de su puerto, si el
dueño aún no está en `main`), con el mismo `UsuarioActual` y los mismos filtros que
su `GET`: así hereda su permiso y su alcance sin repetirlos. El dueño responde 403 o
404 igual que en su lista. Las páginas se leen de `TAMANO_MAXIMO` en
`TAMANO_MAXIMO` y el archivo lo arma `reportes.exportacion` (200 hasta el umbral,
202 por encima; PDF nunca por encima).

Columnas explícitas por lista (Ley 1581): nunca la historia clínica ni el documento
de una persona; los textos clínicos (dieta escrita, observaciones, restricciones)
solo para quien ve datos de salud (`programacion.servicio.ve_datos_de_salud`), nunca
para Hotelería. Las franjas salen por nombre.

Fuera de alcance: la liquidación (`/liquidacion/exportar`,
`/periodos/{id}/liquidacion/exportar`) es de P10.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from sgda.core.errores import Codigos, ErrorDominio, SinPermiso
from sgda.core.paginacion import TAMANO_MAXIMO
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.modulos.acceso import servicio as acceso_servicio
from sgda.modulos.cargas import servicio as cargas_servicio
from sgda.modulos.consumos_medicos import servicio as consumos_medicos_servicio
from sgda.modulos.convenios import servicio as convenios_servicio
from sgda.modulos.parametros import servicio as parametros_servicio
from sgda.modulos.programacion import servicio as programacion_servicio
from sgda.modulos.reportes import esquemas, exportacion, puertos, servicio
from sgda.modulos.reportes.puertos import PaginaExportable

PERMISO_DESCARGAR_LISTA = "programacion.descargar_lista"


class FuenteNoDisponible(ErrorDominio):
    """503: la lista depende de un paquete cuyo puerto aún no está conectado."""

    http = 503
    codigo = Codigos.SERVICIO_NO_DISPONIBLE

    def __init__(self) -> None:
        super().__init__("Esta lista todavía no está disponible para exportar.")


# --- Columnas ---------------------------------------------------------------------


@dataclass(frozen=True)
class Columna:
    titulo: str
    extraer: Callable[[dict], Any]


def _tomar(elemento: dict, ruta: str) -> Any:
    valor: Any = elemento
    for parte in ruta.split("."):
        if not isinstance(valor, dict):
            return None
        valor = valor.get(parte)
    return valor


def _celda(valor: Any) -> Any:
    """Valor simple para la celda: un diccionario o lista va como JSON compacto (pasa
    igual por la protección contra fórmulas de `core.exportacion`)."""
    if isinstance(valor, dict | list):
        return json.dumps(valor, ensure_ascii=False, sort_keys=True, default=str)
    return valor


def c(titulo: str, ruta: str, *alternativas: str) -> Columna:
    """Columna que toma `ruta` (con puntos para anidados) o la primera alternativa con
    valor."""

    def extraer(elemento: dict) -> Any:
        for r in (ruta, *alternativas):
            valor = _tomar(elemento, r)
            if valor is not None:
                return _celda(valor)
        return None

    return Columna(titulo, extraer)


def _cantidad(titulo: str, ruta: str) -> Columna:
    return Columna(titulo, lambda e: len(_tomar(e, ruta) or []))


# --- Lista exportable -------------------------------------------------------------

Leer = Callable[[Session, UsuarioActual, BaseModel, dict], PaginaExportable]


@dataclass(frozen=True)
class ListaExportable:
    fuente: str
    nombre_archivo: str
    titulo: str
    espejo: type[BaseModel]
    leer: Leer
    columnas: Callable[[UsuarioActual], list[Columna]]
    ids_ruta: tuple[str, ...] = ()
    pagina_unica: bool = False  # la lista del dueño no pagina
    enriquecer: Callable[[Session, list[dict]], None] | None = None


def _pagina(resultado: Any) -> PaginaExportable:
    """El dueño devuelve un `dict` o un `Pagina` de pydantic; aquí, siempre lo mismo."""
    if isinstance(resultado, BaseModel):
        resultado = resultado.model_dump(mode="json")
    return PaginaExportable(list(resultado["elementos"]), int(resultado["total"]))


def _separar(lista: ListaExportable, filtros_json: dict) -> tuple[dict, dict]:
    ids = {k: int(filtros_json[k]) for k in lista.ids_ruta}
    resto = {k: v for k, v in filtros_json.items() if k not in lista.ids_ruta}
    return ids, resto


def _filtros(lista: ListaExportable, resto: dict, pagina: int, tamano: int) -> BaseModel:
    if lista.pagina_unica:
        return lista.espejo(**resto)
    return lista.espejo(**resto, pagina=pagina, tamano=tamano)


def _contar(lista: ListaExportable):
    def contar(db: Session, solicitante: exportacion.Solicitante, filtros_json: dict) -> int:
        ids, resto = _separar(lista, filtros_json)
        usuario = solicitante.como_usuario()
        return lista.leer(db, usuario, _filtros(lista, resto, 1, 1), ids).total

    return contar


def _generar(lista: ListaExportable):
    def generar(
        db: Session, solicitante: exportacion.Solicitante, filtros_json: dict
    ) -> exportacion.Tabla:
        ids, resto = _separar(lista, filtros_json)
        usuario = solicitante.como_usuario()
        elementos: list[dict] = []
        pagina = 1
        while True:
            leida = lista.leer(db, usuario, _filtros(lista, resto, pagina, TAMANO_MAXIMO), ids)
            elementos.extend(leida.elementos)
            if lista.pagina_unica or not leida.elementos or len(elementos) >= leida.total:
                break
            pagina += 1
        if lista.enriquecer is not None:
            lista.enriquecer(db, elementos)
        columnas = lista.columnas(usuario)
        return exportacion.Tabla(
            titulo=lista.titulo,
            columnas=tuple(col.titulo for col in columnas),
            filas=[tuple(col.extraer(e) for col in columnas) for e in elementos],
        )

    return generar


def exportar_lista(
    db: Session, usuario: UsuarioActual, lista: ListaExportable, filtros: BaseModel, **ids: int
) -> exportacion.ArchivoExportado | dict:
    """Lo que hace cada `…/exportar`: los filtros ya validados (sin `formato`,
    `pagina` ni `tamano`) más los ids de la ruta viajan como `filtros` de la
    exportación; el permiso y el alcance los comprueba el dueño al leer."""
    crudos = filtros.model_dump(exclude={"formato", "pagina", "tamano"}, exclude_none=True)
    if "periodo_id" in crudos and lista.espejo is esquemas.FiltrosHistorial:
        crudos.pop("desde", None), crudos.pop("hasta", None)  # no se combinan (400)
    return exportacion.exportar_o_encolar(
        db,
        usuario,
        fuente=lista.fuente,
        formato=filtros.formato,  # type: ignore[attr-defined]
        filtros=crudos | ids,
    )


# --- Ayudas de las columnas ---------------------------------------------------------


def _nombres_de_franjas(db: Session, elementos: list[dict]) -> None:
    """Agrega `franja_nombre` a los elementos que solo traen `franja_id`."""
    faltan = {
        e["franja_id"] for e in elementos if e.get("franja_id") and not e.get("franja_nombre")
    }
    if not faltan:
        return
    franjas = parametros_servicio.obtener_franjas_por_ids(db, faltan)
    for e in elementos:
        if e.get("franja_id") in franjas:
            e["franja_nombre"] = franjas[e["franja_id"]]["nombre"]


_FRANJA = c("Franja", "franja_nombre", "franja.nombre", "franja_id")


def _con_salud(usuario: UsuarioActual, base: list[Columna], clinicas: list[Columna]):
    """CL-08 / Ley 1581: los textos clínicos solo para quien ve datos de salud."""
    return base + (clinicas if programacion_servicio.ve_datos_de_salud(usuario) else [])


_CLINICAS = [
    c("Dieta ordenada", "dieta_texto"),
    c("Observaciones", "observaciones"),
    c("Restricciones", "restricciones"),
]


def _columnas_dietas(usuario: UsuarioActual) -> list[Columna]:
    return _con_salud(
        usuario,
        [
            c("Fecha", "fecha"),
            _FRANJA,
            c("Servicio", "servicio.piso"),
            c("Sección", "seccion.nombre"),
            c("Cama", "cama"),
            c("Paciente", "paciente.nombre"),
            c("Dieta", "dieta.nombre"),
            c("Prioridad", "prioridad.orden"),
            c("Criterio", "prioridad.criterio"),
            c("Estado", "estado"),
            c("Cambio", "cambio"),
            _cantidad("Adicionales", "adicionales"),
        ],
        _CLINICAS,
    )


def _columnas_consumos(usuario: UsuarioActual) -> list[Columna]:
    return _con_salud(
        usuario,
        [
            c("Fecha", "fecha"),
            _FRANJA,
            c("Servicio", "servicio.piso"),
            c("Sección", "seccion.nombre"),
            c("Cama", "cama"),
            c("Dieta", "dieta.nombre"),
            c("Estado", "estado"),
            _cantidad("Adicionales", "adicionales"),
        ],
        _CLINICAS,
    )


# --- Lectores sobre los servicios de los dueños ------------------------------------


def _de(funcion: Callable[..., Any]) -> Leer:
    return lambda db, usuario, filtros, ids: _pagina(funcion(db, usuario, filtros))


def _por_puerto(obtener: Callable[[], Any], metodo: str) -> Leer:
    def leer(db, usuario, filtros, ids):
        puerto = obtener()
        if puerto is None:
            raise FuenteNoDisponible()
        return getattr(puerto, metodo)(db, usuario, filtros)

    return leer


def _ajustes(db, usuario, filtros, ids) -> PaginaExportable:
    puerto = puertos.puerto_cierre()
    if puerto is None:
        raise FuenteNoDisponible()
    return puerto.ajustes_de_periodo(db, usuario, ids["periodo_id"])


def _historial(db, usuario, filtros, ids) -> PaginaExportable:
    return _pagina(servicio.historial(db, usuario, filtros))


# --- Catálogo ---------------------------------------------------------------------------

LISTAS: dict[str, ListaExportable] = {
    lista.fuente: lista
    for lista in (
        ListaExportable(
            "dietas_programadas",
            "dietas-programadas",
            "Historial de dietas",
            esquemas.EspejoDietas,
            _de(programacion_servicio.listar_dietas),
            _columnas_dietas,
            enriquecer=_nombres_de_franjas,
        ),
        ListaExportable(
            "versiones_programacion",
            "versiones-programacion",
            "Versiones publicadas",
            esquemas.EspejoVersiones,
            _de(programacion_servicio.listar_versiones),
            lambda u: [
                c("Fecha", "fecha"),
                _FRANJA,
                c("Versión", "numero"),
                c("Estado", "estado"),
                c("Tardía", "tardia"),
                c("Publicada en", "publicada_en"),
            ],
            enriquecer=_nombres_de_franjas,
        ),
        ListaExportable(
            "consumos_paciente",
            "consumos-paciente",
            "Historial de consumo del paciente",
            esquemas.EspejoConsumos,
            lambda db, u, f, ids: _pagina(
                programacion_servicio.consumos_paciente(db, u, ids["paciente_id"], f)
            ),
            _columnas_consumos,
            ids_ruta=("paciente_id",),
            enriquecer=_nombres_de_franjas,
        ),
        ListaExportable(
            "cargas",
            "cargas",
            "Historial de cargas",
            esquemas.EspejoCargas,
            _de(cargas_servicio.listar_cargas),
            lambda u: [
                c("Cargada en", "cargada_en"),
                c("Tipo", "tipo"),
                c("Subtipo", "subtipo"),
                c("Estado", "estado"),
                c("Fecha de servicio", "fecha_servicio"),
                c("Franja", "franja.nombre", "franja.id"),
                c("Periodo", "periodo.nombre"),
                c("Cargada por", "cargada_por.nombre"),
                c("Tardía", "tardia"),
                c("Filas leídas", "filas_leidas"),
                c("Filas válidas", "filas_validas"),
                c("Filas con error", "filas_con_error"),
                c("Filas con novedad", "filas_novedad"),
                c("Motivo de rechazo", "mensaje_rechazo"),
            ],
        ),
        ListaExportable(
            "cambios_convenio",
            "cambios-convenios",
            "Historial de convenios",
            esquemas.EspejoCambiosConvenio,
            _de(convenios_servicio.listar_cambios),
            lambda u: [
                c("Fecha", "en"),
                c("Mes", "mes"),
                c("Médico", "medico.nombre_completo"),
                c("Cambio", "cambio"),
                c("Antes", "antes"),
                c("Después", "despues"),
                c("Origen", "origen"),
                c("Usuario", "usuario_nombre"),
                c("Motivo", "motivo"),
            ],
        ),
        ListaExportable(
            "comidas_medico",
            "comidas-medico",
            "Comidas del médico",
            esquemas.EspejoComidasMedico,
            lambda db, u, f, ids: _pagina(
                consumos_medicos_servicio.listar_comidas_de_medico(db, u, ids["medico_id"], f)
            ),
            lambda u: [
                c("Fecha", "fecha"),
                _FRANJA,
                c("Menú", "menu_dieta_nombre"),
                c("Menú del convenio", "menu_de_convenio"),
                c("Estado frente al convenio", "estado_convenio"),
                c("Con marcación", "con_marcacion"),
                c("Marcada en", "marcacion.marcada_en"),
                c("Origen", "origen"),
            ],
            ids_ruta=("medico_id",),
        ),
        ListaExportable(
            "cambios_usuarios",
            "cambios-usuarios",
            "Historial de usuarios y permisos",
            esquemas.EspejoCambiosUsuarios,
            _de(acceso_servicio.listar_cambios_usuarios),
            lambda u: [
                c("Fecha", "en"),
                c("Acción", "accion"),
                c("Usuario", "usuario.nombre_completo"),
                c("Realizado por", "realizado_por.nombre_completo"),
                c("Detalle", "detalle"),
                c("Motivo", "motivo"),
            ],
        ),
        ListaExportable(
            "historial_reportes",
            "historial-reportes",
            "Historial de reportes",
            esquemas.FiltrosHistorial,
            _historial,
            lambda u: [
                c("Generado en", "generado_en"),
                c("Tipo", "tipo"),
                c("Momento", "momento"),
                c("Desde", "desde"),
                c("Hasta", "hasta"),
                c("Vigente", "vigente"),
            ],
        ),
        ListaExportable(
            "peticiones_extra",
            "peticiones-extra",
            "Historial de peticiones extra",
            esquemas.EspejoPeticiones,
            _por_puerto(puertos.puerto_peticiones, "pagina_peticiones"),
            lambda u: [
                c("Fecha", "fecha"),
                c("Franja", "franja.nombre", "franja_nombre", "franja_id"),
                c("Servicio", "servicio.nombre"),
                c("Sección", "seccion.nombre"),
                c("Cama", "cama.codigo"),
                c("Producto", "producto.nombre"),
                c("Cantidad", "cantidad"),
                c("Entrega", "entrega_tipo"),
                c("Estado", "estado"),
                c("Registrada en", "registrada_en"),
            ],
        ),
        ListaExportable(
            "envios",
            "envios",
            "Historial de envíos",
            esquemas.EspejoEnvios,
            _por_puerto(puertos.puerto_envios, "pagina_envios"),
            lambda u: [
                c("Fecha", "fecha"),
                c("Franja", "franja.nombre", "franja_nombre", "franja_id"),
                c("Servicio", "servicio.nombre"),
                c("Sección", "seccion.nombre"),
                c("Modo", "modo"),
                c("Origen", "origen"),
                c("Tardío", "tardio"),
                c("Confirmado en", "confirmado_en"),
                c("Elementos", "elementos"),
            ],
        ),
        ListaExportable(
            "novedades",
            "novedades",
            "Bandeja de novedades",
            esquemas.EspejoNovedades,
            _por_puerto(puertos.puerto_cierre, "pagina_novedades"),
            lambda u: [
                c("Fecha de servicio", "fecha_servicio"),
                c("Tipo", "tipo"),
                c("Momento", "momento"),
                c("Estado", "estado"),
                c("Qué pasó", "que_paso"),
                c("Servicio", "servicio.nombre", "servicio_nombre"),
                c("Valor en juego", "valor_en_juego"),
            ],
        ),
        ListaExportable(
            "ajustes_periodo",
            "ajustes-periodo",
            "Historial de ajustes",
            esquemas.EspejoAjustes,
            _ajustes,
            lambda u: [
                c("Registrado en", "registrado_en"),
                c("Acción", "accion"),
                c("Concepto", "concepto"),
                c("Observación", "observacion"),
                c("Valor", "valor"),
                _cantidad("Registros", "registros"),
            ],
            ids_ruta=("periodo_id",),
            pagina_unica=True,
        ),
    )
}

for _lista in LISTAS.values():
    exportacion.registrar_fuente(
        exportacion.FuenteExportacion(
            _lista.fuente, _lista.nombre_archivo, _contar(_lista), _generar(_lista)
        )
    )


# --- Por despachar: «Descargar lista» (CL-08) -------------------------------------------

FUENTE_POR_DESPACHAR = "por_despachar"


def _filas_despacho(db: Session, solicitante: exportacion.Solicitante, filtros: dict):
    if PERMISO_DESCARGAR_LISTA not in solicitante.permisos:
        raise SinPermiso()
    puerto = puertos.puerto_programacion()
    if puerto is None:
        raise FuenteNoDisponible()
    filas = puerto.lista_por_despachar(
        db,
        date.fromisoformat(filtros["fecha"]),
        int(filtros["franja_id"]),
        filtros.get("servicio_id"),
        filtros.get("seccion_id"),
    )
    return ordenar_despacho(filas)


def ordenar_despacho(filas: list) -> list:
    """Guía del carro (CL-08): agrupada por servicio y sección en el orden en que los
    trae P3 (el orden del hospital, no el alfabético: «Piso 10» no va antes que
    «Piso 4») y, dentro de cada grupo, en orden estricto de `prioridad_orden`."""
    grupos: dict[tuple[str, str], int] = {}
    for f in filas:
        grupos.setdefault((f.servicio, f.seccion), len(grupos))
    return sorted(filas, key=lambda f: (grupos[(f.servicio, f.seccion)], f.prioridad_orden))


def _generar_despacho(db, solicitante, filtros) -> exportacion.Tabla:
    filas = _filas_despacho(db, solicitante, filtros)
    clinico = programacion_servicio.ve_datos_de_salud(solicitante.como_usuario())
    columnas = ("Servicio", "Sección", "Prioridad", "Cama")
    if clinico:
        columnas += ("Dieta", "Observaciones", "Restricciones")
    datos = []
    for f in filas:
        fila: tuple = (f.servicio, f.seccion, f.prioridad_orden, f.cama)
        if clinico:  # CL-08: Hotelería nunca recibe los textos clínicos
            fila += (f.dieta, f.observaciones, f.restricciones)
        datos.append(fila)
    return exportacion.Tabla(
        titulo=f"Por despachar {filtros['fecha']}",
        columnas=columnas,
        filas=datos,
        nota="Guía de entrega del carro, en orden de prioridad.",
    )


exportacion.registrar_fuente(
    exportacion.FuenteExportacion(
        FUENTE_POR_DESPACHAR,
        "por-despachar",
        lambda db, s, f: len(_filas_despacho(db, s, f)),
        _generar_despacho,
    )
)


def exportar_por_despachar(
    db: Session, usuario: UsuarioActual, filtros: esquemas.ExportarPorDespachar
) -> exportacion.ArchivoExportado | dict:
    """`GET /programacion/exportar?formato=pdf` [API 7]: síncrono; más filas que el
    umbral → 400 (los PDF no van por trabajo)."""
    exigir_permiso(usuario, PERMISO_DESCARGAR_LISTA)
    crudos = filtros.model_dump(exclude={"formato"}, exclude_none=True)
    return exportacion.exportar_o_encolar(
        db, usuario, fuente=FUENTE_POR_DESPACHAR, formato=filtros.formato, filtros=crudos
    )

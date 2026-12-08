from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, ErrorDominio, NoEncontrado, RangoInvalido, SinPermiso
from sgda.core.paginacion import TAMANO_MAXIMO, FiltrosBase
from sgda.core.seguridad import (
    PERMISO_NEGADO,
    UsuarioActual,
    notificar_evento_seguridad,
    usuario_actual,
)
from sgda.core.tiempo import a_iso_utc
from sgda.modulos.acceso import servicio as acceso
from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.cierre.modelos import Ajuste, AjusteDetalle, Novedad
from sgda.modulos.consumos_medicos import servicio as consumos
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.programacion import servicio as programacion

FUENTES = ("programacion", "peticiones", "envios", "marcaciones", "comidas")

FILTROS_POR_FUENTE: dict[str, frozenset[str]] = {
    "programacion": frozenset(
        {"franja_id", "servicio_id", "seccion_id", "estado", "prioritaria", "criterio_prioridad_id"}
    ),
    "peticiones": frozenset(
        {"franja_id", "servicio_id", "seccion_id", "estado", "es_dieta", "entrega_tipo"}
    ),
    "envios": frozenset({"franja_id", "servicio_id", "seccion_id", "modo", "origen", "tardio"}),
    "marcaciones": frozenset({"medico_id", "con_comida"}),
    "comidas": frozenset(
        {
            "medico_id",
            "franja_id",
            "origen",
            "estado_convenio",
            "menu_de_convenio",
            "con_marcacion",
            "liquidable",
        }
    ),
}

TABLA_POR_FUENTE = {
    "programacion": "dieta_programada",
    "peticiones": "peticion_extra",
    "envios": "envio",
    "marcaciones": "marcacion",
    "comidas": "comida_medico",
}

COLUMNA_NOVEDAD = {
    "programacion": Novedad.dieta_programada_id,
    "peticiones": Novedad.peticion_extra_id,
    "comidas": Novedad.comida_medico_id,
}

TEXTOS_CLINICOS = frozenset(
    {
        "dieta_texto",
        "observaciones",
        "observaciones_texto",
        "restricciones",
        "numero_ingreso",
        "dietas_reconocidas",
    }
)

FAMILIA_HOTELERIA = "hoteleria"

router = APIRouter(tags=["cierre"])


class FiltroNoPermitido(ErrorDominio):
    codigo = Codigos.FILTRO_NO_PERMITIDO


class FiltrosRegistrosPeriodo(FiltrosBase):
    fuente: str = Field(max_length=20)
    desde: date | None = None
    hasta: date | None = None
    franja_id: int | None = Field(default=None, ge=1)
    servicio_id: int | None = Field(default=None, ge=1)
    seccion_id: int | None = Field(default=None, ge=1)
    medico_id: int | None = Field(default=None, ge=1)
    criterio_prioridad_id: int | None = Field(default=None, ge=1)
    estado: str | None = Field(default=None, max_length=30)
    origen: str | None = Field(default=None, max_length=20)
    modo: str | None = Field(default=None, max_length=20)
    entrega_tipo: str | None = Field(default=None, max_length=10)
    estado_convenio: str | None = Field(default=None, max_length=20)
    prioritaria: bool | None = None
    es_dieta: bool | None = None
    tardio: bool | None = None
    menu_de_convenio: bool | None = None
    con_marcacion: bool | None = None
    liquidable: bool | None = None
    con_comida: bool | None = None


class FiltrosDueno:
    def __init__(self, **campos: Any) -> None:
        self.__dict__.update(campos)

    def __getattr__(self, nombre: str) -> Any:
        if nombre.startswith("__"):
            raise AttributeError(nombre)
        return None

    @property
    def desplazamiento(self) -> int:
        return (self.pagina - 1) * self.tamano


@dataclass
class Periodo:
    id: int
    nombre: str
    desde: date
    hasta: date
    estado: str

    def salida(self) -> dict:
        return {
            "id": self.id,
            "nombre": self.nombre,
            "desde": self.desde.isoformat(),
            "hasta": self.hasta.isoformat(),
            "estado": self.estado,
        }


@dataclass
class Origen:
    registro: dict
    fecha: date
    fila_carga_id: int | None = None
    carga_ids: list[int] = field(default_factory=list)
    envio: Any = None
    extra: dict = field(default_factory=dict)
    usuario_ids: list[int | None] = field(default_factory=list)


def exigir_hoteleria(usuario: UsuarioActual) -> None:
    if (usuario.rol_base or usuario.rol) != FAMILIA_HOTELERIA:
        notificar_evento_seguridad(usuario, PERMISO_NEGADO)
        raise SinPermiso()


def obtener_periodo(db: Session, usuario: UsuarioActual, periodo_id: int) -> Periodo:
    pagina = 1
    while True:
        filtros = FiltrosDueno(
            estado=None, desde=None, hasta=None, q=None, pagina=pagina, tamano=TAMANO_MAXIMO
        )
        resultado = parametros.listar_periodos(db, usuario, filtros)
        for p in resultado["elementos"]:
            if p["id"] == periodo_id:
                return Periodo(p["id"], p["nombre"], p["desde"], p["hasta"], p["estado"])
        if pagina * TAMANO_MAXIMO >= resultado["total"]:
            raise NoEncontrado("El periodo no existe.")
        pagina += 1


def sin_textos_clinicos(valor: Any) -> Any:
    if isinstance(valor, dict):
        return {k: sin_textos_clinicos(v) for k, v in valor.items() if k not in TEXTOS_CLINICOS}
    if isinstance(valor, list):
        return [sin_textos_clinicos(v) for v in valor]
    return valor


def modulo_disponible(nombre: str, funciones: tuple[str, ...]) -> Any | None:
    try:
        modulo = importlib.import_module(f"sgda.modulos.{nombre}.servicio")
    except ModuleNotFoundError:
        return None
    if all(callable(getattr(modulo, f, None)) for f in funciones):
        return modulo
    return None


def peticiones() -> Any | None:
    return modulo_disponible("peticiones", ("listar", "detalle"))


def envios() -> Any | None:
    return modulo_disponible("envios", ("listar", "detalle"))


def rango(filtros: FiltrosRegistrosPeriodo, periodo: Periodo) -> tuple[date, date]:
    desde = filtros.desde or periodo.desde
    hasta = filtros.hasta or periodo.hasta
    if desde < periodo.desde or hasta > periodo.hasta:
        raise RangoInvalido(
            "Las fechas deben estar dentro del periodo.",
            {"desde": f"Entre {periodo.desde.isoformat()} y {periodo.hasta.isoformat()}."},
        )
    if desde > hasta:
        raise RangoInvalido(
            "La fecha 'desde' no puede ser posterior a 'hasta'.",
            {"desde": "Debe ser anterior o igual a 'hasta'."},
        )
    return desde, hasta


def filtros_del_dueno(filtros: FiltrosRegistrosPeriodo, periodo: Periodo) -> FiltrosDueno:
    if filtros.fuente not in FUENTES:
        raise FiltroNoPermitido(
            "Esa fuente no existe en los datos del periodo.",
            {"fuente": f"Usa una de: {', '.join(FUENTES)}."},
        )
    permitidos = FILTROS_POR_FUENTE[filtros.fuente]
    propios = filtros.model_dump(
        exclude={"fuente", "desde", "hasta", "pagina", "tamano", "q"}, exclude_none=True
    )
    sobrantes = sorted(set(propios) - permitidos)
    if sobrantes:
        raise FiltroNoPermitido(
            "Ese filtro no está permitido en esta lista.",
            dict.fromkeys(sobrantes, "Filtro no permitido"),
        )
    desde, hasta = rango(filtros, periodo)
    return FiltrosDueno(
        **propios,
        desde=desde,
        hasta=hasta,
        q=filtros.q,
        pagina=filtros.pagina,
        tamano=filtros.tamano,
    )


def listar_registros(
    db: Session, usuario: UsuarioActual, periodo_id: int, filtros: FiltrosRegistrosPeriodo
) -> dict:
    exigir_hoteleria(usuario)
    periodo = obtener_periodo(db, usuario, periodo_id)
    dueno = filtros_del_dueno(filtros, periodo)
    disponible = True
    if filtros.fuente == "programacion":
        pagina = programacion.listar_dietas(db, usuario, dueno)
    elif filtros.fuente == "comidas":
        pagina = consumos.listar_comidas(db, usuario, dueno)
    elif filtros.fuente == "marcaciones":
        pagina = consumos.listar_marcaciones(db, usuario, dueno)
    else:
        modulo = peticiones() if filtros.fuente == "peticiones" else envios()
        disponible = modulo is not None
        if modulo is None:
            pagina = {"elementos": [], "total": 0, "pagina": dueno.pagina, "tamano": dueno.tamano}
        else:
            pagina = modulo.listar(db, usuario, dueno)
    return sin_textos_clinicos(
        {
            "fuente": filtros.fuente,
            "periodo": periodo.salida(),
            "disponible": disponible,
            **pagina,
        }
    )


def origen_programacion(db: Session, usuario: UsuarioActual, registro_id: int) -> Origen:
    registro = programacion.obtener_dieta(db, usuario, registro_id)
    traza = programacion.trazabilidad_dieta(db, registro_id) or {}
    version = traza.get("version") or {}
    marca = traza.get("marca")
    return Origen(
        registro=registro,
        fecha=date.fromisoformat(registro["fecha"]),
        fila_carga_id=traza.get("fila_carga_id"),
        carga_ids=traza.get("carga_ids", []),
        envio=registro.get("envio"),
        extra={"version": version, "marca": marca},
        usuario_ids=[version.get("publicada_por"), marca and marca.get("por")],
    )


def origen_peticiones(db: Session, usuario: UsuarioActual, registro_id: int) -> Origen:
    modulo = peticiones()
    if modulo is None:
        raise NoEncontrado("Las peticiones extra aún no están disponibles.")
    registro = modulo.detalle(db, usuario, registro_id)
    envio_id = registro.get("envio_id")
    return Origen(
        registro=registro,
        fecha=date.fromisoformat(registro["fecha"]),
        fila_carga_id=registro.get("fila_carga_id"),
        envio={"id": envio_id} if envio_id is not None else None,
        extra={"seguimiento": registro.get("seguimiento", [])},
    )


def origen_envios(db: Session, usuario: UsuarioActual, registro_id: int) -> Origen:
    modulo = envios()
    if modulo is None:
        raise NoEncontrado("El registro de envíos aún no está disponible.")
    registro = modulo.detalle(db, usuario, registro_id)
    confirmado_por = registro.get("confirmado_por")
    return Origen(
        registro=registro,
        fecha=date.fromisoformat(registro["fecha"]),
        fila_carga_id=registro.get("fila_carga_id"),
        usuario_ids=[
            confirmado_por.get("id") if isinstance(confirmado_por, dict) else confirmado_por
        ],
    )


def buscar_marcacion(
    db: Session, usuario: UsuarioActual, periodo: Periodo, medico_id: int, marcacion_id: int
) -> dict | None:
    pagina = 1
    while True:
        filtros = FiltrosDueno(
            desde=periodo.desde,
            hasta=periodo.hasta,
            medico_id=medico_id,
            q=None,
            pagina=pagina,
            tamano=TAMANO_MAXIMO,
        )
        resultado = consumos.listar_marcaciones(db, usuario, filtros)
        for m in resultado["elementos"]:
            if m["id"] == marcacion_id:
                return m
        if pagina * TAMANO_MAXIMO >= resultado["total"]:
            return None
        pagina += 1


def origen_marcaciones(
    db: Session, usuario: UsuarioActual, registro_id: int, periodo: Periodo
) -> Origen:
    cruce = consumos.comidas_del_periodo_para_cruce(db, periodo.desde, periodo.hasta)
    medico_id = next(
        (m["medico_id"] for m in cruce["marcaciones_sin_comida"] if m["id"] == registro_id),
        None,
    )
    comida_id = None
    if medico_id is None:
        comida = next((c for c in cruce["comidas"] if c["marcacion_id"] == registro_id), None)
        if comida is not None:
            medico_id, comida_id = comida["medico_id"], comida["id"]
    registro = (
        buscar_marcacion(db, usuario, periodo, medico_id, registro_id)
        if medico_id is not None
        else None
    )
    if registro is None:
        raise NoEncontrado("El registro no pertenece a este periodo.")
    return Origen(
        registro=registro,
        fecha=date.fromisoformat(registro["fecha"]),
        fila_carga_id=registro.get("fila_carga_id"),
        extra={"comida_medico_id": comida_id or registro.get("comida_medico_id")},
    )


def origen_comidas(db: Session, usuario: UsuarioActual, registro_id: int) -> Origen:
    registro = consumos.obtener_comida(db, usuario, registro_id)
    return Origen(
        registro=registro,
        fecha=date.fromisoformat(registro["fecha"]),
        fila_carga_id=registro.get("fila_carga_id"),
        extra={"marcacion": registro.get("marcacion")},
    )


def novedades_de(db: Session, fuente: str, registro_id: int) -> list[dict]:
    columna = COLUMNA_NOVEDAD.get(fuente)
    if columna is None:
        return []
    novedades = db.scalars(select(Novedad).where(columna == registro_id).order_by(Novedad.id))
    return [
        {
            "id": n.id,
            "tipo": n.tipo,
            "estado": n.estado,
            "que_paso": n.que_paso,
            "fecha_servicio": n.fecha_servicio.isoformat(),
            "detectada_en": a_iso_utc(n.detectada_en),
            "resuelta_por": n.resuelta_por,
            "resuelta_en": a_iso_utc(n.resuelta_en),
            "ajuste_id": n.ajuste_id,
        }
        for n in novedades
    ]


def ajustes_de(db: Session, fuente: str, registro_id: int) -> list[dict]:
    filas = db.execute(
        select(Ajuste, AjusteDetalle)
        .join(AjusteDetalle, AjusteDetalle.ajuste_id == Ajuste.id)
        .where(
            AjusteDetalle.tabla == TABLA_POR_FUENTE[fuente],
            AjusteDetalle.registro_id == registro_id,
        )
        .order_by(Ajuste.id, AjusteDetalle.id)
    ).all()
    return [
        {
            "id": a.id,
            "accion": a.accion,
            "concepto": a.concepto,
            "observacion": a.observacion,
            "registrado_por": a.registrado_por,
            "registrado_en": a_iso_utc(a.registrado_en),
            "novedad_id": a.novedad_id,
            "antes": d.antes,
            "despues": d.despues,
        }
        for a, d in filas
    ]


def trazabilidad(
    db: Session, usuario: UsuarioActual, periodo_id: int, fuente: str, registro_id: int
) -> dict:
    exigir_hoteleria(usuario)
    periodo = obtener_periodo(db, usuario, periodo_id)
    if fuente not in FUENTES:
        raise NoEncontrado("Esa fuente no existe en los datos del periodo.")
    if fuente == "programacion":
        origen = origen_programacion(db, usuario, registro_id)
    elif fuente == "peticiones":
        origen = origen_peticiones(db, usuario, registro_id)
    elif fuente == "envios":
        origen = origen_envios(db, usuario, registro_id)
    elif fuente == "marcaciones":
        origen = origen_marcaciones(db, usuario, registro_id, periodo)
    else:
        origen = origen_comidas(db, usuario, registro_id)
    if not periodo.desde <= origen.fecha <= periodo.hasta:
        raise NoEncontrado("El registro no pertenece a este periodo.")

    novedades = novedades_de(db, fuente, registro_id)
    ajustes = ajustes_de(db, fuente, registro_id)
    usuario_ids = {
        i
        for i in (
            *origen.usuario_ids,
            *(n["resuelta_por"] for n in novedades),
            *(a["registrado_por"] for a in ajustes),
        )
        if isinstance(i, int)
    }
    usuarios = acceso.obtener_usuarios_resumen(db, usuario_ids) if usuario_ids else {}
    return sin_textos_clinicos(
        {
            "fuente": fuente,
            "periodo": periodo.salida(),
            "registro": origen.registro,
            "cargas": cargas.cargas_de_origen(db, origen.carga_ids, origen.fila_carga_id),
            "envio": origen.envio,
            **origen.extra,
            "novedades": novedades,
            "ajustes": ajustes,
            "usuarios": [
                {"id": u["id"], "nombre": u["nombre_completo"]}
                for u in sorted(usuarios.values(), key=lambda u: u["id"])
            ],
        }
    )


@router.get("/periodos/{periodo_id}/registros")
def get_registros_del_periodo(
    periodo_id: int,
    filtros: Annotated[FiltrosRegistrosPeriodo, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return listar_registros(db, usuario, periodo_id, filtros)


@router.get("/periodos/{periodo_id}/registros/{fuente}/{registro_id}")
def get_trazabilidad_registro(
    periodo_id: int,
    fuente: str,
    registro_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return trazabilidad(db, usuario, periodo_id, fuente, registro_id)

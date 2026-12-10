"""Dobles en memoria de los puertos de `reportes` (P2, P3, P4, P5, P7, P9, P10).

Cada doble guarda listas que la prueba llena y filtra por rango igual que lo haría
la lectura real. Datos sintéticos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from sgda.core.errores import SinPermiso
from sgda.modulos.reportes.puertos import (
    ConteoEntrega,
    ConteoEspecialidad,
    ContratoPresupuesto,
    EnvioReporte,
    FilaDespacho,
    LiquidacionPeriodo,
    PaginaExportable,
    PeriodoReporte,
    PeticionReporte,
    ResumenComidasMedicos,
    ValorServido,
)


def _en_rango(fecha: date, desde: date, hasta: date) -> bool:
    return desde <= fecha <= hasta


def _paginar(elementos: list[dict], filtros, usuario, permiso: str | None) -> PaginaExportable:
    """Como el `GET` del dueño: 403 sin su permiso y la página que piden los filtros.
    Filtra por igualdad los filtros simples que coincidan con una clave del elemento."""
    if permiso is not None and permiso not in usuario.permisos:
        raise SinPermiso()
    claves = ("estado", "servicio_id", "franja_id", "tipo", "momento", "modo", "origen")
    seleccion = [
        e
        for e in elementos
        if all(getattr(filtros, k, None) is None or e.get(k) == getattr(filtros, k) for k in claves)
    ]
    inicio = (filtros.pagina - 1) * filtros.tamano
    return PaginaExportable(seleccion[inicio : inicio + filtros.tamano], len(seleccion))


@dataclass
class DobleParametros:
    contrato: ContratoPresupuesto | None = None
    periodos: dict[int, PeriodoReporte] = field(default_factory=dict)

    def periodo(self, db, periodo_id):
        return self.periodos.get(periodo_id)

    def contrato_vigente(self, db, fecha):
        return self.contrato


@dataclass
class DobleProgramacion:
    camas: dict[date, int] = field(default_factory=dict)
    especialidades: list[ConteoEspecialidad] = field(default_factory=list)
    despacho: list[FilaDespacho] = field(default_factory=list)

    def camas_ocupadas_por_dia(self, db, desde, hasta):
        return {f: n for f, n in self.camas.items() if _en_rango(f, desde, hasta)}

    def dietas_por_especialidad(self, db, desde, hasta):
        return list(self.especialidades)

    def lista_por_despachar(self, db, fecha, franja_id, servicio_id=None, seccion_id=None):
        return sorted(self.despacho, key=lambda f: (f.servicio, f.seccion, f.prioridad_orden))


@dataclass
class DoblePeticiones:
    peticiones: list[PeticionReporte] = field(default_factory=list)
    lista: list[dict] = field(default_factory=list)
    llamadas: list = field(default_factory=list)

    def pagina_peticiones(self, db, usuario, filtros):
        self.llamadas.append(filtros)
        return _paginar(self.lista, filtros, usuario, "peticiones.consultar")

    def peticiones_para_reporte(self, db, desde, hasta):
        return [p for p in self.peticiones if _en_rango(p.fecha, desde, hasta)]


@dataclass
class DobleEnvios:
    envios: list[EnvioReporte] = field(default_factory=list)
    fallidas: list[ConteoEntrega] = field(default_factory=list)
    lista: list[dict] = field(default_factory=list)
    permiso: str = "envios.confirmar"  # P5 aún no define el permiso de su historial

    def pagina_envios(self, db, usuario, filtros):
        return _paginar(self.lista, filtros, usuario, self.permiso)

    def envios_para_reporte(self, db, desde, hasta):
        return [e for e in self.envios if _en_rango(e.fecha, desde, hasta)]

    def entregas_fallidas(self, db, desde, hasta):
        return [c for c in self.fallidas if _en_rango(c.fecha, desde, hasta)]


@dataclass
class DobleMedicos:
    resumen: ResumenComidasMedicos = field(default_factory=lambda: ResumenComidasMedicos(0, 0, 0))

    def comidas_frente_a_convenios(self, db, desde, hasta):
        return self.resumen


@dataclass
class DobleCierre:
    novedades: dict[str, int] = field(default_factory=dict)
    contingencias: dict[str, int] = field(default_factory=dict)
    lista_novedades: list[dict] = field(default_factory=list)
    ajustes: dict[int, list[dict]] = field(default_factory=dict)

    def pagina_novedades(self, db, usuario, filtros):
        if (usuario.rol_base or usuario.rol) == "admin_ti":  # como P9: admin_ti no recibe
            raise SinPermiso()
        return _paginar(self.lista_novedades, filtros, usuario, None)

    def ajustes_de_periodo(self, db, usuario, periodo_id):
        if (usuario.rol_base or usuario.rol) != "hoteleria":  # como P9
            raise SinPermiso()
        elementos = self.ajustes.get(periodo_id, [])
        return PaginaExportable(list(elementos), len(elementos))

    def novedades_por_tipo(self, db, desde, hasta):
        return dict(self.novedades)

    def contingencias_por_tipo(self, db, desde, hasta):
        return dict(self.contingencias)


@dataclass
class DobleLiquidacion:
    valores: list[ValorServido] = field(default_factory=list)
    liquidaciones: list[LiquidacionPeriodo] = field(default_factory=list)

    def valores_servidos(self, db, desde, hasta):
        return [v for v in self.valores if _en_rango(v.fecha, desde, hasta)]

    def liquidaciones_de_periodos(self, db, desde, hasta):
        return [x for x in self.liquidaciones if x.desde <= hasta and x.hasta >= desde]


def todos_los_dobles() -> dict[str, object]:
    """Un doble vacío por puerto, con el nombre con que se registra."""
    return {
        "parametros": DobleParametros(),
        "programacion": DobleProgramacion(),
        "peticiones": DoblePeticiones(),
        "envios": DobleEnvios(),
        "medicos": DobleMedicos(),
        "cierre": DobleCierre(),
        "liquidacion": DobleLiquidacion(),
    }

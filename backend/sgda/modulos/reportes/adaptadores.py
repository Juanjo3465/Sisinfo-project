"""Adaptadores reales de los puertos de `reportes` (P11) sobre los servicios públicos
de P2, P3, P4, P5, P7, P8/B2 y P9 [LT 5.3], [guía P11 §6B].

Solo P10 (`liquidacion`) queda sin adaptador hasta que se integre en `main`.
`reportes/manejadores.py` llama a `conectar()` al cargarse (web y trabajador) para que
en producción todos los puertos disponibles queden conectados; las pruebas pueden
sobrescribirlos con `puertos.registrar_puerto(...)` o desconectarlos con
`puertos.limpiar_puertos()`.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from sgda.core.paginacion import TAMANO_MAXIMO, FiltrosBase
from sgda.core.seguridad import UsuarioActual
from sgda.modulos.cargas import servicio as cargas_servicio
from sgda.modulos.cierre import servicio as cierre_servicio
from sgda.modulos.consumos_medicos import servicio as medicos_servicio
from sgda.modulos.envios import servicio as envios_servicio
from sgda.modulos.liquidacion import servicio as liquidacion_servicio
from sgda.modulos.parametros import servicio as parametros_servicio
from sgda.modulos.peticiones import servicio as peticiones_servicio
from sgda.modulos.programacion import servicio as programacion_servicio
from sgda.modulos.reportes import puertos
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
    VigenciaPresupuestal,
)


def _a_pagina(resultado: dict) -> PaginaExportable:
    elementos = list(resultado.get("elementos") or [])
    total = int(resultado.get("total", len(elementos)))
    return PaginaExportable(elementos=elementos, total=total)


class AdaptadorParametros:
    def periodo(self, db: Session, periodo_id: int) -> PeriodoReporte | None:
        p = parametros_servicio.obtener_periodo(db, periodo_id)
        if p is None:
            return None
        return PeriodoReporte(id=p.id, desde=p.desde, hasta=p.hasta, estado=p.estado)

    def contrato_vigente(self, db: Session, fecha: date) -> ContratoPresupuesto | None:
        datos = parametros_servicio.contrato_vigente_en_fecha(db, fecha)
        if datos is None:
            return None
        return ContratoPresupuesto(
            contrato_id=datos["contrato_id"],
            valor_total=datos["valor_total"],
            vigencias=tuple(VigenciaPresupuestal(anio=a, valor=v) for a, v in datos["vigencias"]),
        )


class AdaptadorProgramacion:
    def camas_ocupadas_por_dia(self, db: Session, desde: date, hasta: date) -> dict[date, int]:
        return programacion_servicio.camas_ocupadas_por_dia(db, desde, hasta)

    def dietas_por_especialidad(
        self, db: Session, desde: date, hasta: date
    ) -> list[ConteoEspecialidad]:
        return [
            ConteoEspecialidad(especialidad=f["especialidad"], cantidad=f["cantidad"])
            for f in programacion_servicio.dietas_por_especialidad(db, desde, hasta)
        ]

    def lista_por_despachar(
        self,
        db: Session,
        fecha: date,
        franja_id: int,
        servicio_id: int | None = None,
        seccion_id: int | None = None,
    ) -> list[FilaDespacho]:
        return [
            FilaDespacho(**f)
            for f in programacion_servicio.filas_para_despacho_pdf(
                db, fecha, franja_id, servicio_id=servicio_id, seccion_id=seccion_id
            )
        ]


class AdaptadorPeticiones:
    def peticiones_para_reporte(
        self, db: Session, desde: date, hasta: date
    ) -> list[PeticionReporte]:
        return [
            PeticionReporte(**f)
            for f in peticiones_servicio.peticiones_para_reporte(db, desde, hasta)
        ]

    def pagina_peticiones(
        self, db: Session, usuario: UsuarioActual, filtros: Any
    ) -> PaginaExportable:
        return _a_pagina(peticiones_servicio.listar(db, usuario, filtros))


class AdaptadorEnvios:
    def envios_para_reporte(self, db: Session, desde: date, hasta: date) -> list[EnvioReporte]:
        return [EnvioReporte(**f) for f in envios_servicio.envios_para_reporte(db, desde, hasta)]

    def entregas_fallidas(self, db: Session, desde: date, hasta: date) -> list[ConteoEntrega]:
        return [
            ConteoEntrega(**f)
            for f in envios_servicio.entregas_fallidas_para_reporte(db, desde, hasta)
        ]

    def pagina_envios(self, db: Session, usuario: UsuarioActual, filtros: Any) -> PaginaExportable:
        return _a_pagina(envios_servicio.listar(db, usuario, filtros))


class AdaptadorMedicos:
    def comidas_frente_a_convenios(
        self, db: Session, desde: date, hasta: date
    ) -> ResumenComidasMedicos:
        cruce = medicos_servicio.comidas_del_periodo_para_cruce(db, desde, hasta)
        comidas = [c for c in cruce["comidas"] if not c["anulada"]]
        dentro = sum(1 for c in comidas if c["estado_convenio"] == "dentro")
        fuera = sum(1 for c in comidas if c["estado_convenio"] != "dentro")
        sin_marc = sum(
            1 for c in comidas if c["estado_convenio"] == "dentro" and c["marcacion_id"] is None
        )
        return ResumenComidasMedicos(
            dentro_convenio=dentro, fuera_convenio=fuera, sin_marcacion=sin_marc
        )


class AdaptadorCierre:
    def novedades_por_tipo(self, db: Session, desde: date, hasta: date) -> dict[str, int]:
        return cierre_servicio.novedades_por_tipo_en_rango(db, desde, hasta)

    def contingencias_por_tipo(self, db: Session, desde: date, hasta: date) -> dict[str, int]:
        return cargas_servicio.contingencias_por_tipo_en_rango(db, desde, hasta)

    def pagina_novedades(
        self, db: Session, usuario: UsuarioActual, filtros: Any
    ) -> PaginaExportable:
        return _a_pagina(cierre_servicio.listar_novedades(db, usuario, filtros))

    def ajustes_de_periodo(
        self, db: Session, usuario: UsuarioActual, periodo_id: int
    ) -> PaginaExportable:
        elementos: list[dict] = []
        pagina = 1
        total = 0
        while True:
            res = cierre_servicio.listar_ajustes(
                db, usuario, periodo_id, FiltrosBase(pagina=pagina, tamano=TAMANO_MAXIMO)
            )
            lote = list(res.get("elementos") or [])
            total = int(res.get("total", len(lote)))
            elementos.extend(lote)
            if not lote or len(elementos) >= total:
                break
            pagina += 1
        return PaginaExportable(elementos=elementos, total=total)


class AdaptadorLiquidacion:
    def valores_servidos(self, db: Session, desde: date, hasta: date) -> list[ValorServido]:
        return [
            ValorServido(**f)
            for f in liquidacion_servicio.valores_servidos_para_reporte(db, desde, hasta)
        ]

    def liquidaciones_de_periodos(
        self, db: Session, desde: date, hasta: date
    ) -> list[LiquidacionPeriodo]:
        return [
            LiquidacionPeriodo(**f)
            for f in liquidacion_servicio.liquidaciones_de_periodos_para_reporte(db, desde, hasta)
        ]


_ADAPTADORES: dict[str, object] = {
    "parametros": AdaptadorParametros(),
    "programacion": AdaptadorProgramacion(),
    "peticiones": AdaptadorPeticiones(),
    "envios": AdaptadorEnvios(),
    "medicos": AdaptadorMedicos(),
    "cierre": AdaptadorCierre(),
    "liquidacion": AdaptadorLiquidacion(),
}


def conectar() -> None:
    """Registra los adaptadores reales de todos los módulos integrados en `main`."""
    for nombre, adaptador in _ADAPTADORES.items():
        puertos.registrar_puerto(nombre, adaptador)


__all__ = [
    "AdaptadorCierre",
    "AdaptadorEnvios",
    "AdaptadorLiquidacion",
    "AdaptadorMedicos",
    "AdaptadorParametros",
    "AdaptadorPeticiones",
    "AdaptadorProgramacion",
    "conectar",
]

"""Fixtures de las pruebas de `peticiones` contra MySQL 8 [guía P4 T2].

- Semillas reales de `core`, `acceso` (usuarios del prototipo) y `parametros` (contrato
  2026-2030, franjas S-24, catálogo y periodo).
- P3 real: un censo sintético cargado con `programacion.servicio.registrar_fila_censo`
  (como lo hace la carga del censo) y un criterio de prioridad «Adultos mayores».
  `programar_dieta` pone una versión vigente de la lista con sus dietas para el flujo
  de dieta (CL-09 a CL-11).
- Reloj fijo: `entorno.reloj.ahora` (UTC) sustituye `ahora_utc` del servicio.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from datetime import UTC, date, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import ParametroSistema
from sgda.core.seguridad import hash_contrasena
from sgda.core.tiempo import ZONA_LOCAL
from sgda.modulos.acceso.modelos import Usuario
from sgda.modulos.cargas.modelos import Carga, FilaCarga
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.parametros.modelos import MenuDieta, Periodo
from sgda.modulos.programacion import servicio as programacion
from sgda.modulos.programacion.modelos import (
    CriterioPrioridad,
    DietaProgramada,
    ObservacionDieta,
    VersionProgramacion,
)

# Día de prueba dentro del contrato (desde 2026-12-01). Bogotá = UTC-5.
DIA = date(2026, 12, 9)

_claves = itertools.count(1)


def bog(h: int, m: int = 0, dia: date = DIA) -> datetime:
    """Instante UTC (con zona) de una hora local de Bogotá."""
    return datetime(dia.year, dia.month, dia.day, h, m, tzinfo=ZONA_LOCAL).astimezone(UTC)


def iso(instante: datetime) -> str:
    return instante.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _fila_censo(cama: str, historia: str, nombre: str, edad: int) -> dict:
    return {
        "seccion_codigo": "12S", "seccion_nombre": "DOCE SUR", "cama": cama,
        "numero_ingreso": f"9{historia[-4:]}", "historia_clinica": historia, "nombre": nombre,
        "edad": str(edad), "fecha_ingreso": "", "especialidad": "",
    }  # fmt: skip


UNO = _fila_censo("122701", "9000000001", "Paciente Sintético Uno", 72)
DOS = _fila_censo("122702", "9000000002", "Paciente Sintético Dos", 30)
_GENERADO = "2026-12-09T05:00"


def _cargar_censo(db, usuario_id: int, filas: list[dict]) -> None:
    """Como la carga del censo de P8: una `fila_carga` por paciente y su registro en P3."""
    carga = Carga(
        tipo="censo_hospitalizacion", cargada_por=usuario_id,
        cargada_en=bog(5).replace(tzinfo=None), tardia=False, filas_leidas=len(filas),
        filas_validas=len(filas), filas_con_error=0, filas_novedad=0, estado="lista",
    )  # fmt: skip
    db.add(carga)
    db.flush()
    for numero, datos in enumerate(filas, start=1):
        con_hora = {**datos, "generado_en": _GENERADO}
        fila = FilaCarga(
            carga_id=carga.id, numero_fila=numero, datos_originales=con_hora, estado="valida"
        )
        db.add(fila)
        db.flush()
        programacion.registrar_fila_censo(db, "hospitalizacion", con_hora, fila.id)


@dataclass
class Reloj:
    ahora: datetime

    def __call__(self) -> datetime:
        return self.ahora


@dataclass
class Entorno:
    app: FastAPI
    fabrica: object
    sesion_de: object
    reloj: Reloj
    paciente_id: int
    paciente_sin_prioridad_id: int
    servicio_id: int
    seccion_id: int
    cama_id: int
    criterio_id: int
    franjas: dict[str, int]
    items: dict[str, int]

    def cliente(self, usuario: str) -> tuple[TestClient, str]:
        cliente = TestClient(self.app)
        csrf = self.sesion_de(cliente, usuario)
        return cliente, csrf

    def post(self, usuario_o_cliente, cuerpo: dict, clave: str | None = "auto"):
        if isinstance(usuario_o_cliente, str):
            cliente, csrf = self.cliente(usuario_o_cliente)
        else:
            cliente, csrf = usuario_o_cliente
        encabezados = {"X-CSRF-Token": csrf}
        if clave == "auto":
            clave = f"clave-prueba-{next(_claves):06d}"
        if clave is not None:
            encabezados["Idempotency-Key"] = clave
        return cliente.post("/peticiones-extra", json=cuerpo, headers=encabezados)

    def programar_dieta(
        self,
        dietas: list[tuple[str, str]],
        *,
        franja: str = "Almuerzo",
        paciente_id: int | None = None,
        observaciones: list[tuple[str, str]] = (),
    ) -> dict:
        """Lista vigente de P3 para la franja: `dietas` = [(código del ítem, estado)] en
        registros 1, 2…; `observaciones` (adicionales de la lista) cuelgan del registro 1.
        Devuelve los ids de dietas y observaciones."""
        paciente_id = paciente_id or self.paciente_id
        franja_id = self.franjas[franja]
        with self.fabrica() as db:
            version = db.scalar(
                select(VersionProgramacion).where(
                    VersionProgramacion.fecha == DIA, VersionProgramacion.franja_id == franja_id
                )
            )
            if version is None:
                version = VersionProgramacion(
                    fecha=DIA, franja_id=franja_id, numero=1, estado="vigente", tardia=False
                )
                db.add(version)
                db.flush()
            filas = [
                DietaProgramada(
                    version_id=version.id,
                    fecha=DIA,
                    franja_id=franja_id,
                    paciente_id=paciente_id,
                    registro=registro,
                    servicio_id=self.servicio_id,
                    seccion_id=self.seccion_id,
                    cama_id=self.cama_id,
                    menu_dieta_id=self.items[codigo],
                    sin_dieta=False,
                    cambio="sin_cambios",
                    estado=estado,
                )  # fmt: skip
                for registro, (codigo, estado) in enumerate(dietas, start=1)
            ]
            db.add_all(filas)
            db.flush()
            obs = [
                ObservacionDieta(
                    dieta_programada_id=filas[0].id,
                    menu_dieta_id=self.items[codigo],
                    cantidad=1,
                    texto_origen=codigo,
                    estado=estado,
                )  # fmt: skip
                for codigo, estado in observaciones
            ]
            db.add_all(obs)
            db.commit()
            return {"dietas": [f.id for f in filas], "observaciones": [o.id for o in obs]}

    def fijar_parametro(self, clave: str, valor: str) -> None:
        with self.fabrica() as db:
            db.execute(
                update(ParametroSistema).where(ParametroSistema.clave == clave).values(valor=valor)
            )
            db.commit()

    def fijar_estado_periodo(self, estado: str) -> None:
        """Deja el periodo que contiene `DIA` en `estado` (lo crea si no existe)."""
        with self.fabrica() as db:
            periodo = db.scalars(
                select(Periodo).where(Periodo.desde <= DIA, Periodo.hasta >= DIA)
            ).first()
            if periodo is None:
                contrato_id = db.scalar(select(MenuDieta.contrato_id).limit(1))
                periodo = Periodo(
                    contrato_id=contrato_id,
                    nombre="Diciembre 2026",
                    tipo="mensual",
                    desde=date(2026, 12, 1),
                    hasta=date(2026, 12, 31),
                    estado=estado,
                    version=1,
                )
                db.add(periodo)
            else:
                periodo.estado = estado
            db.commit()


@pytest.fixture
def entorno(fabrica_sesion_pruebas, esquema_creable, sesion_de, monkeypatch) -> Entorno:
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    import sgda.modulos.auditoria.manejadores  # noqa: F401 - gancho de bitácora
    import sgda.semillas  # noqa: F401 - registra los grupos
    from sgda.core.seguridad import registrar_resolutor_sesion
    from sgda.modulos.acceso import servicio as acceso_servicio
    from sgda.modulos.peticiones import api
    from sgda.modulos.peticiones import servicio as peticiones_servicio
    from sgda.semillas import Contexto, aplicar

    registrar_resolutor_sesion(acceso_servicio.resolver_sesion)

    with fabrica_sesion_pruebas() as db:
        ctx = Contexto(db=db, entorno="desarrollo", clave_hash=hash_contrasena("ClaveP4Pruebas"))
        aplicar(ctx, ["core", "acceso", "parametros"])

    # Censo sintético cargado por P3 real (último censo de hospitalización a las 05:00).
    with fabrica_sesion_pruebas() as db:
        db.add(
            CriterioPrioridad(
                codigo="adultos_mayores", nombre="Adultos mayores", tipo="edad", edad_desde=60,
                orden=2, activo=True,
            )
        )  # fmt: skip
        usuario_id = db.scalar(select(Usuario.id).order_by(Usuario.id).limit(1))
        _cargar_censo(db, usuario_id, [UNO, DOS])
        db.commit()
        uno = programacion.ubicacion_actual(
            db, programacion.pacientes_que_coinciden(db, UNO["historia_clinica"])[0]
        )
        dos_id = programacion.pacientes_que_coinciden(db, DOS["historia_clinica"])[0]
        criterio_id = programacion.prioridad_de(db, uno.paciente_id)[1]

        franjas = {
            f["nombre"]: f["id"]
            for f in parametros.obtener_franjas_del_dia(db, DIA)
            if f.get("aplica_a") != "medicos"
        }
        items = {}
        for m in db.scalars(select(MenuDieta)):
            if m.categoria == "menu_medico":
                items.setdefault("menu_medico", m.id)
                continue
            items[m.codigo] = m.id  # adicionales y dietas por código (GEL, N, BL…)
            if m.categoria == "dieta" and m.sin_servicio:
                items["nvo"] = m.id
            elif m.categoria == "dieta":
                items.setdefault("dieta", m.id)

    reloj = Reloj(bog(9))
    monkeypatch.setattr(peticiones_servicio, "ahora_utc", reloj)

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(api.router)

    def _db():
        with fabrica_sesion_pruebas() as s:
            yield s

    app.dependency_overrides[sesion_bd] = _db

    return Entorno(
        app=app,
        fabrica=fabrica_sesion_pruebas,
        sesion_de=sesion_de,
        reloj=reloj,
        paciente_id=uno.paciente_id,
        paciente_sin_prioridad_id=dos_id,
        servicio_id=uno.servicio_id,
        seccion_id=uno.seccion_id,
        cama_id=uno.cama_id,
        criterio_id=criterio_id,
        franjas=franjas,
        items=items,
    )

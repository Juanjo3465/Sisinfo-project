"""Fixtures de `envios` contra MySQL 8 [guía P5 T2a].

Reusa el censo sintético de P4 (dos pacientes de la sección 12S) y las semillas reales
de `core`, `acceso` y `parametros`. Reloj fijo: `entorno.reloj` sustituye `ahora_utc`
en `envios` y en `peticiones`. Día de prueba: 9 dic 2026 (Bogotá = UTC-5).
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from pruebas.modulos.peticiones.conftest import (
    DIA,
    DOS,
    UNO,
    Reloj,
    _cargar_censo,
    bog,
    iso,
)
from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.seguridad import hash_contrasena
from sgda.core.tiempo import ahora_utc  # noqa: F401 - referencia para el monkeypatch
from sgda.modulos.acceso import servicio as acceso_servicio
from sgda.modulos.acceso.modelos import Usuario
from sgda.modulos.envios import api as envios_api
from sgda.modulos.envios import dominio
from sgda.modulos.envios.modelos import Envio
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.parametros.modelos import MenuDieta, Periodo
from sgda.modulos.programacion import servicio as programacion
from sgda.modulos.programacion.modelos import (
    CriterioPrioridad,
    DietaProgramada,
    ObservacionDieta,
    VersionProgramacion,
)

__all__ = ["DIA", "UNO", "DOS", "bog", "iso", "Entorno"]

_claves = itertools.count(1)
CONTRATISTA = "jrios.ext"
ENFERMERIA = "dsuarez"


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
    franjas: dict[str, int]
    franjas_info: dict[str, dominio.FranjaEnvio]
    items: dict[str, int]

    def cliente(self, usuario: str) -> tuple[TestClient, str]:
        cliente = TestClient(self.app)
        return cliente, self.sesion_de(cliente, usuario)

    def post(self, usuario: str, cuerpo: dict, clave: str | None = "auto"):
        cliente, csrf = self.cliente(usuario)
        encabezados = {"X-CSRF-Token": csrf}
        if clave == "auto":
            clave = f"clave-envios-{next(_claves):06d}"
        if clave is not None:
            encabezados["Idempotency-Key"] = clave
        return cliente.post("/envios", json=cuerpo, headers=encabezados)

    def marcar(self, usuario: str, cuerpo: dict, clave: str | None = "auto"):
        """`POST /marcas-entrega` con la misma convención de cabeceras que `post`."""
        cliente, csrf = self.cliente(usuario)
        encabezados = {"X-CSRF-Token": csrf}
        if clave == "auto":
            clave = f"clave-marca-{next(_claves):06d}"
        if clave is not None:
            encabezados["Idempotency-Key"] = clave
        return cliente.post("/marcas-entrega", json=cuerpo, headers=encabezados)

    def peticion(self, usuario: str, cuerpo: dict):
        cliente, csrf = self.cliente(usuario)
        encabezados = {"X-CSRF-Token": csrf, "Idempotency-Key": f"pet-{next(_claves):06d}"}
        return cliente.post("/peticiones-extra", json=cuerpo, headers=encabezados)

    def programar(
        self,
        dietas: list[tuple[str, str, int]],
        *,
        franja: str = "Almuerzo",
        version_estado: str = "definitiva",
        observaciones: list[tuple[str, str]] = (),
        paciente_id: int | None = None,
        servicio_id: int | None = None,
        seccion_id: int | None = None,
    ) -> dict:
        """Versión de P3 para la franja con sus dietas `(item, estado, paciente_id)`, en
        registros 1, 2…; las observaciones cuelgan de la primera dieta."""
        franja_id = self.franjas[franja]
        with self.fabrica() as db:
            version = db.scalar(
                select(VersionProgramacion).where(
                    VersionProgramacion.fecha == DIA,
                    VersionProgramacion.franja_id == franja_id,
                )
            )
            if version is None:
                version = VersionProgramacion(
                    fecha=DIA, franja_id=franja_id, numero=1, estado=version_estado, tardia=False
                )
                db.add(version)
                db.flush()
            filas = [
                DietaProgramada(
                    version_id=version.id,
                    fecha=DIA,
                    franja_id=franja_id,
                    paciente_id=paciente or self.paciente_id,
                    registro=registro,
                    servicio_id=servicio_id or self.servicio_id,
                    seccion_id=seccion_id or self.seccion_id,
                    menu_dieta_id=self.items[codigo],
                    sin_dieta=False,
                    cambio="sin_cambios",
                    estado=estado,
                )
                for registro, (codigo, estado, paciente) in enumerate(dietas, start=1)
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
                )
                for codigo, estado in observaciones
            ]
            db.add_all(obs)
            db.commit()
            return {"dietas": [f.id for f in filas], "observaciones": [o.id for o in obs]}

    def fijar_estado_periodo(self, estado: str) -> None:
        with self.fabrica() as db:
            periodo = db.scalars(
                select(Periodo).where(Periodo.desde <= DIA, Periodo.hasta >= DIA)
            ).first()
            periodo.estado = estado
            db.commit()

    def envios(self) -> list[Envio]:
        with self.fabrica() as db:
            return list(db.scalars(select(Envio).order_by(Envio.id)))

    def dieta_estado(self, dieta_id: int) -> tuple[str, int | None]:
        with self.fabrica() as db:
            d = db.get(DietaProgramada, dieta_id)
            return d.estado, d.envio_id


@pytest.fixture
def entorno(fabrica_sesion_pruebas, esquema_creable, sesion_de, monkeypatch) -> Entorno:
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    import sgda.modulos.auditoria.manejadores  # noqa: F401 - gancho de bitácora
    import sgda.modulos.envios.manejadores  # noqa: F401 - ganchos de P5 hacia P3 y P4 (H-b)
    import sgda.semillas  # noqa: F401 - registra los grupos
    from sgda.core.seguridad import registrar_resolutor_sesion
    from sgda.modulos.peticiones import api as peticiones_api
    from sgda.modulos.peticiones import servicio as peticiones_servicio
    from sgda.semillas import Contexto, aplicar

    registrar_resolutor_sesion(acceso_servicio.resolver_sesion)

    with fabrica_sesion_pruebas() as db:
        ctx = Contexto(db=db, entorno="desarrollo", clave_hash=hash_contrasena("ClaveP5Pruebas"))
        aplicar(ctx, ["core", "acceso", "parametros"])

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
        franjas_dict = [
            f for f in parametros.obtener_franjas_del_dia(db, DIA) if f.get("aplica_a") != "medicos"
        ]  # fmt: skip
        franjas = {f["nombre"]: f["id"] for f in franjas_dict}
        franjas_info = {f.nombre: f for f in dominio.franjas_desde_parametros(franjas_dict, DIA)}
        items = {}
        for m in db.scalars(select(MenuDieta)):
            if m.categoria == "menu_medico":
                items.setdefault("menu_medico", m.id)
                continue
            items[m.codigo] = m.id
            if m.categoria == "dieta" and m.sin_servicio:
                items["nvo"] = m.id
            elif m.categoria == "dieta":
                items.setdefault("dieta", m.id)
        db.commit()

    reloj = Reloj(bog(9))
    monkeypatch.setattr(peticiones_servicio, "ahora_utc", reloj)
    monkeypatch.setattr("sgda.modulos.envios.servicio.ahora_utc", reloj)

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(peticiones_api.router)
    app.include_router(envios_api.router)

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
        franjas=franjas,
        franjas_info=franjas_info,
        items=items,
    )

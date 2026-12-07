from __future__ import annotations

import logging
import sys
from datetime import UTC, date, datetime

from sqlalchemy import select

from sgda.core.config import ajustes
from sgda.core.db import FabricaSesion, cerrar_lectura
from sgda.core.registro import configurar_registro
from sgda.core.tiempo import ZONA_LOCAL
from sgda.modulos.cargas.modelos import Carga, FilaCarga
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.parametros.modelos import Contrato, Franja, MenuDieta
from sgda.modulos.programacion import dominio
from sgda.modulos.programacion import servicio as programacion
from sgda.modulos.programacion.modelos import (
    Area,
    CriterioPrioridad,
    DietaProgramada,
    EquivalenciaTexto,
    Paciente,
    RegistroCenso,
    VersionProgramacion,
)
from sgda.semillas import ID_SISTEMA, Contexto, crear_si_falta, registrar_grupo

_AREAS = (("hospitalizacion", "Hospitalización"), ("urgencias", "Urgencias"))

_CRITERIOS = (
    ("ninos", "Niños", "edad", 18, None, None, 1),
    ("adultos_mayores", "Adultos mayores", "edad", None, 60, None, 2),
    ("maternidad", "Maternidad", "seccion", None, None, "Cuarto Sur%", 3),
    ("uci", "UCI", "seccion", None, None, "UCI%", 4),
    ("urgencias", "Urgencias", "seccion", None, None, "URG%", 5),
)

_DERIVACIONES = (
    "TODO COCIDO",
    "SUAVE",
    "TRASTORNO DE DEGLUCION",
    "ALTA EN FIBRA",
    "SIN SAL",
    "CON SAL",
)

_PREFIJOS_EXTRA = {"CENA": "COMIDA", "MEDIA MANANA": "NUEVES"}

_SECCIONES_EJEMPLO = (
    ("05C", "QUINTO CENTRAL"),
    ("12S", "DOCE SUR"),
    ("02C", "UCI POS QUIRURGICA"),
    ("04S", "CUARTO SUR"),
)

_PACIENTES_EJEMPLO = (
    ("05C", "50501", "9000000001", "PACIENTE EJEMPLO UNO", 45, "NORMAL"),
    ("05C", "50502", "9000000002", "PACIENTE EJEMPLO DOS", 72, "HIPOGLUCIDA"),
    ("12S", "122701", "9000000003", "PACIENTE EJEMPLO TRES", 8, "BLANDA"),
    ("02C", "CIPO16", "9000000004", "PACIENTE EJEMPLO CUATRO", 55, "BLANDA"),
    ("04S", "40301", "9000000005", "PACIENTE EJEMPLO CINCO", 30, "NORMAL"),
)


def _ahora() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)


def _equivalencia(
    ctx: Contexto,
    tipo: str,
    texto: str,
    menu_dieta_id: int | None = None,
    franja_id: int | None = None,
) -> None:
    normalizado = dominio.normalizar_texto(texto)
    if not normalizado:
        return
    crear_si_falta(
        ctx,
        EquivalenciaTexto,
        {"tipo": tipo, "texto_normalizado": normalizado},
        {
            "texto_ejemplo": texto,
            "menu_dieta_id": menu_dieta_id,
            "franja_id": franja_id,
            "activa": True,
            "creada_por": ID_SISTEMA,
            "creada_en": _ahora(),
        },
    )


def _catalogos(ctx: Contexto) -> None:
    for codigo, nombre in _AREAS:
        crear_si_falta(ctx, Area, {"codigo": codigo}, {"nombre": nombre})
    for codigo, nombre, tipo, menor, desde, patron, orden in _CRITERIOS:
        crear_si_falta(
            ctx,
            CriterioPrioridad,
            {"codigo": codigo},
            {
                "nombre": nombre,
                "tipo": tipo,
                "edad_menor_que": menor,
                "edad_desde": desde,
                "patron_nombre": patron,
                "orden": orden,
                "activo": True,
                "version": 1,
            },
        )


def _diccionario(ctx: Contexto) -> None:
    contrato = ctx.db.scalar(select(Contrato).order_by(Contrato.vigente_desde.desc()).limit(1))
    if contrato is None:
        return
    for item in ctx.db.scalars(
        select(MenuDieta)
        .where(
            MenuDieta.contrato_id == contrato.id, MenuDieta.categoria.in_(("dieta", "adicional"))
        )
        .order_by(MenuDieta.id)
    ):
        for texto in (item.nombre, item.codigo):
            if texto:
                _equivalencia(ctx, item.categoria, texto, menu_dieta_id=item.id)
    franjas = {
        dominio.normalizar_texto(f.nombre): f
        for f in ctx.db.scalars(
            select(Franja).where(
                Franja.contrato_id == contrato.id,
                Franja.tipo == "normal",
                Franja.aplica_a.in_(("pacientes", "ambos")),
            )
        )
    }
    for nombre, franja in franjas.items():
        _equivalencia(ctx, "franja", nombre, franja_id=franja.id)
    for alias, nombre in _PREFIJOS_EXTRA.items():
        if nombre in franjas:
            _equivalencia(ctx, "franja", alias, franja_id=franjas[nombre].id)
    for texto in _DERIVACIONES:
        _equivalencia(ctx, "derivacion", texto)


def _ejemplo(ctx: Contexto, hoy: date) -> None:
    generado = datetime.combine(hoy, datetime.min.time()).replace(hour=5, minute=30)
    if ctx.db.scalar(
        select(RegistroCenso.id).where(
            RegistroCenso.generado_en
            == generado.replace(tzinfo=ZONA_LOCAL).astimezone(UTC).replace(tzinfo=None)
        )
    ):
        return
    carga = Carga(
        tipo="censo_hospitalizacion",
        cargada_por=ID_SISTEMA,
        cargada_en=_ahora(),
        tardia=False,
        filas_leidas=len(_PACIENTES_EJEMPLO),
        filas_validas=len(_PACIENTES_EJEMPLO),
        filas_con_error=0,
        filas_novedad=0,
        estado="publicada",
    )
    ctx.db.add(carga)
    ctx.db.flush()
    nombres_seccion = dict(_SECCIONES_EJEMPLO)
    for numero, (seccion, cama, historia, nombre, edad, _dieta) in enumerate(
        _PACIENTES_EJEMPLO, start=1
    ):
        datos = {
            "seccion_codigo": seccion,
            "seccion_nombre": nombres_seccion[seccion],
            "cama": cama,
            "numero_ingreso": f"8{historia[-5:]}",
            "historia_clinica": historia,
            "nombre": nombre,
            "edad": str(edad),
            "fecha_ingreso": "",
            "especialidad": "MEDICINA INTERNA",
            "generado_en": generado.isoformat(timespec="minutes"),
            "numero_fila": numero,
        }
        fila = FilaCarga(
            carga_id=carga.id, numero_fila=numero, datos_originales=datos, estado="valida"
        )
        ctx.db.add(fila)
        ctx.db.flush()
        programacion.registrar_fila_censo(ctx.db, "hospitalizacion", datos, fila.id)
        ctx.creados += 1
    _version_ejemplo(ctx, hoy)


def _version_ejemplo(ctx: Contexto, hoy: date) -> None:
    almuerzo = next(
        (
            f
            for f in parametros.obtener_franjas_del_dia(ctx.db, hoy)
            if f["tipo"] == "normal"
            and dominio.normalizar_texto(f["nombre"]) == "ALMUERZO"
            and f.get("aplica_a") in ("pacientes", "ambos")
        ),
        None,
    )
    if almuerzo is None:
        return
    terminos = dominio.diccionario_de(programacion.diccionario_activo(ctx.db))
    momento = _ahora()
    version, creada = crear_si_falta(
        ctx,
        VersionProgramacion,
        {"fecha": hoy, "franja_id": almuerzo["id"], "numero": 1},
        {
            "estado": "definitiva",
            "tardia": False,
            "publicada_por": ID_SISTEMA,
            "publicada_en": momento,
            "definitiva_en": momento,
            "version": 1,
        },
    )
    if not creada:
        return
    for _seccion, _cama, historia, _nombre, _edad, dieta in _PACIENTES_EJEMPLO:
        termino = terminos.get(dieta)
        paciente_id = ctx.db.scalar(
            select(Paciente.id).where(Paciente.historia_clinica == historia)
        )
        if paciente_id is None:
            continue
        ubicacion = programacion.ubicacion_actual(ctx.db, paciente_id)
        prioridad = programacion.prioridad_para(ctx.db, ubicacion.edad, ubicacion.seccion_id)
        ctx.db.add(
            DietaProgramada(
                version_id=version.id,
                fecha=hoy,
                franja_id=almuerzo["id"],
                paciente_id=paciente_id,
                registro=1,
                servicio_id=ubicacion.servicio_id,
                seccion_id=ubicacion.seccion_id,
                cama_id=ubicacion.cama_id,
                menu_dieta_id=termino.menu_dieta_id if termino else None,
                dieta_texto=dieta,
                sin_dieta=termino is None,
                prioridad_orden=prioridad[0] if prioridad else None,
                criterio_prioridad_id=prioridad[1] if prioridad else None,
                cambio="ingreso",
                estado="programada",
            )
        )
        ctx.creados += 1
    ctx.db.flush()


def sembrar(ctx: Contexto) -> None:
    _catalogos(ctx)
    _diccionario(ctx)
    if ctx.entorno != "produccion":
        _ejemplo(ctx, parametros.fecha_hoy())


def _ya_aplicado(db) -> bool:
    return db.execute(select(CriterioPrioridad).filter_by(codigo="ninos")).first() is not None


registrar_grupo("programacion", sembrar, depende_de=("parametros",), ya_aplicado=_ya_aplicado)


def principal() -> int:
    configurar_registro()
    with FabricaSesion() as db:
        if not _parametros_aplicados(db):
            logging.getLogger("sgda.semillas").error(
                "faltan las semillas del contrato: corre primero `python -m sgda.semillas`"
            )
            return 2
        ctx = Contexto(db=db, entorno=ajustes.entorno, clave_hash="")
        cerrar_lectura(db)
        with db.begin():
            sembrar(ctx)
    logging.getLogger("sgda.semillas").info(
        "semillas de programacion aplicadas", extra={"creados": ctx.creados}
    )
    return 0


def _parametros_aplicados(db) -> bool:
    return db.scalar(select(Contrato.id).limit(1)) is not None


if __name__ == "__main__":
    sys.exit(principal())

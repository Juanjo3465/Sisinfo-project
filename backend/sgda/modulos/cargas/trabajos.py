"""Trabajo `validar_carga` [LT 8], [API 5], [guía B2 T4].

Lo lanza `POST /cargas` (estado `validando`). El trabajador abre el archivo, lo lee con el
lector del tipo, valida fila por fila y deja la carga en `rechazada`, `por_corregir` o
`lista`.

Reanudable: las filas se guardan por lotes y el punto de control (último `numero_fila`
guardado) va en la **misma transacción** del lote [LT 8.3]. Si el trabajo se interrumpe,
el siguiente intento vuelve a leer el archivo, salta lo ya guardado y sigue. Las filas
nunca se borran (RNF-07), por eso no se reinicia desde cero.

Lo que rechaza la carga (sin llegar a filas): archivo ilegible para su formato, sin filas
o con más de 5.000. Un error del propio lector al **validar** una fila no rechaza: el
trabajo falla, se reintenta y, si persiste, queda `fallido` (es un defecto del lector, no
del archivo).
"""

from __future__ import annotations

import json
import logging
from dataclasses import replace
from datetime import UTC, datetime
from itertools import islice
from typing import Any

from sqlalchemy.orm import Session

from sgda.core import bitacora, eventos, trabajos
from sgda.core.trabajos import TrabajoTomado
from sgda.modulos.archivos import servicio as archivos
from sgda.modulos.cargas import dominio, repositorio, servicio
from sgda.modulos.cargas.dominio import ArchivoIlegible, ContextoCarga, FilaLeida, Lectura
from sgda.modulos.cargas.modelos import Carga

_log = logging.getLogger("sgda.cargas")

LOTE = 200
MENSAJE_ILEGIBLE = (
    "No se pudo leer el archivo. Revisa que sea el formato correcto y vuelve a subirlo."
)
MENSAJE_VACIO = "El archivo no tiene filas para cargar."
MENSAJE_MUCHAS = f"El archivo tiene más de {dominio.MAX_FILAS:,} filas.".replace(",", ".")


def _contexto(carga: Carga, campos: dict[str, Any], generado_en: datetime | None) -> ContextoCarga:
    return ContextoCarga(
        carga_id=carga.id,
        tipo=carga.tipo,
        subtipo=carga.subtipo,
        cargada_por=carga.cargada_por,
        periodo_id=carga.periodo_id,
        fecha_servicio=carga.fecha_servicio,
        franja_id=carga.franja_id,
        tardia=carga.tardia,
        generado_en=generado_en,
        campos=campos,
    )


def _json_simple(datos: Any) -> dict[str, Any]:
    """Los datos crudos van a una columna JSON: todo lo que no sea JSON (fechas, Decimal)
    pasa a texto."""
    return json.loads(json.dumps(dict(datos), default=str))


def _sin_zona(instante: datetime | None) -> datetime | None:
    if instante is None or instante.tzinfo is None:
        return instante
    return instante.astimezone(UTC).replace(tzinfo=None)


def _al_fallar_validacion(db: Session, trabajo: TrabajoTomado, error: str) -> None:
    carga_id = int(trabajo.datos["carga_id"])
    carga = repositorio.obtener_bloqueada(db, carga_id)
    if carga is None or carga.estado != dominio.VALIDANDO:
        return
    dominio.exigir_transicion(carga.tipo, carga.estado, dominio.RECHAZADA)
    repositorio.poner_contadores(db, carga)
    carga.estado = dominio.RECHAZADA
    carga.mensaje_rechazo = (f"No se pudo validar la carga tras agotar los reintentos ({error}).")[
        :255
    ]
    bitacora.registrar(
        db,
        None,
        "fallo_validacion",
        tabla="carga",
        registro_id=carga_id,
        despues={
            "trabajo_id": trabajo.id,
            "estado_anterior": dominio.VALIDANDO,
            "estado": dominio.RECHAZADA,
            "error": error,
        },
    )


@trabajos.manejador("validar_carga", reanudable=True, al_fallar=_al_fallar_validacion)
def validar_carga(db: Session, trabajo: TrabajoTomado, yo: str) -> dict[str, Any]:
    carga_id = int(trabajo.datos["carga_id"])
    campos = dominio.campos_desde_json(trabajo.datos.get("campos", {}))

    with db.begin():
        carga = repositorio.obtener(db, carga_id)
        if carga is None:
            return {"estado": "no_encontrada"}
        if carga.estado != dominio.VALIDANDO:
            return {"estado": carga.estado}  # ya se validó (reintento tras confirmar)
        lector = servicio.obtener_lector(carga.tipo)
        archivo_id = repositorio.archivo_id_de(db, carga_id)
        if archivo_id is None:
            raise RuntimeError("La carga no tiene archivo.")
        info_archivo = archivos.obtener_info(db, archivo_id)
        tipo_archivo = info_archivo.tipo
        contexto = _contexto(carga, campos, None)

    try:
        contenido = archivos.abrir_desde_info(info_archivo)
    except archivos.AlmacenamientoNoDisponible:
        raise  # S3 caído: se reintenta; no es culpa del archivo

    with contenido:
        try:
            lectura = lector.leer(contenido.flujo, tipo_archivo)
            filas = list(islice(lectura.filas, dominio.MAX_FILAS + 1))
        except (ArchivoIlegible, archivos.FormulaSinValorCacheado) as error:
            return _rechazar(db, carga_id, error.mensaje)
        except Exception:  # noqa: BLE001 - un archivo roto que pasó la validación de formato
            _log.exception("el lector no pudo leer el archivo", extra={"carga": carga_id})
            return _rechazar(db, carga_id, MENSAJE_ILEGIBLE)

    if not filas:
        return _rechazar(db, carga_id, MENSAJE_VACIO)
    if len(filas) > dominio.MAX_FILAS:
        return _rechazar(db, carga_id, MENSAJE_MUCHAS)

    contexto = replace(contexto, generado_en=_sin_zona(lectura.generado_en))
    _guardar_filas(db, trabajo, yo, lector, contexto, filas)
    return _cerrar(db, carga_id, archivo_id, len(filas), lectura)


def _guardar_filas(
    db: Session,
    trabajo: TrabajoTomado,
    yo: str,
    lector: dominio.Lector,
    contexto: ContextoCarga,
    filas: list[FilaLeida],
) -> None:
    ultimo = int(trabajo.punto_control or 0)
    pendientes = [f for f in filas if f.numero_fila > ultimo]
    total = len(filas)
    hechas = total - len(pendientes)
    for inicio in range(0, len(pendientes), LOTE):
        lote = pendientes[inicio : inicio + LOTE]
        with db.begin():
            for fila in lote:
                _guardar_fila(db, contexto, lector, fila)
            db.flush()
            hechas += len(lote)
            trabajos.guardar_punto_control(db, trabajo.id, lote[-1].numero_fila)
            trabajos.avanzar(db, trabajo.id, hechas, total)
        trabajos.renovar(trabajo.id, yo)


def _guardar_fila(
    db: Session, contexto: ContextoCarga, lector: dominio.Lector, fila: FilaLeida
) -> None:
    resultado = lector.validar(db, contexto, fila)
    v = resultado.vinculos
    guardada = repositorio.guardar_fila(
        db,
        carga_id=contexto.carga_id,
        numero_fila=fila.numero_fila,
        datos_originales=_json_simple(fila.datos),
        seccion_id=v.get("seccion_id"),
        paciente_id=v.get("paciente_id"),
        cama_id=v.get("cama_id"),
        medico_id=v.get("medico_id"),
        fecha=v.get("fecha"),
        franja_id=v.get("franja_id"),
        menu_dieta_id=v.get("menu_dieta_id"),
        cantidad=v.get("cantidad"),
        resultado=resultado.resultado,
        estado=resultado.estado_fila,
    )
    if resultado.observaciones:
        db.flush()  # necesita el id de la fila
        for o in resultado.observaciones:
            repositorio.guardar_observacion(
                db,
                fila_carga_id=guardada.id,
                tipo=o.tipo,
                campo=o.campo,
                valor_archivo=o.valor_archivo,
                que_corregir=o.que_corregir,
                sugerencia=o.sugerencia,
                guardar_equivalencia=o.guardar_equivalencia,
            )


def _rechazar(db: Session, carga_id: int, mensaje: str) -> dict[str, Any]:
    with db.begin():
        carga = repositorio.obtener_bloqueada(db, carga_id)
        if carga is None or carga.estado != dominio.VALIDANDO:
            return {"estado": carga.estado if carga else "no_encontrada"}
        dominio.exigir_transicion(carga.tipo, carga.estado, dominio.RECHAZADA)
        repositorio.poner_contadores(db, carga)
        carga.estado = dominio.RECHAZADA
        carga.mensaje_rechazo = mensaje[:255]
    return {"estado": dominio.RECHAZADA}


def _cerrar(
    db: Session, carga_id: int, archivo_id: int, total: int, lectura: Lectura
) -> dict[str, Any]:
    with db.begin():
        carga = repositorio.obtener_bloqueada(db, carga_id)
        if carga is None or carga.estado != dominio.VALIDANDO:
            return {"estado": carga.estado if carga else "no_encontrada"}
        repositorio.poner_contadores(db, carga)
        carga.generado_en = _sin_zona(lectura.generado_en)
        repositorio.agregar_alcance(db, carga_id, repositorio.secciones_de_las_filas(db, carga_id))
        abiertas = repositorio.contar_observaciones_abiertas(db, carga_id)
        destino = dominio.POR_CORREGIR if abiertas else dominio.LISTA
        dominio.exigir_transicion(carga.tipo, carga.estado, destino)
        carga.estado = destino
        archivos.registrar_filas(db, archivo_id, total)
    return {"estado": destino, "filas": total, "observaciones_abiertas": abiertas}


# --- aplicar_carga [guía B2 T7] -------------------------------------------------


def _al_fallar_aplicacion(db: Session, trabajo: TrabajoTomado, error: str) -> None:
    carga_id = int(trabajo.datos["carga_id"])
    carga = repositorio.obtener_bloqueada(db, carga_id)
    if carga is None or carga.estado != dominio.APLICANDO:
        return
    dominio.exigir_transicion(carga.tipo, carga.estado, dominio.LISTA)
    carga.estado = dominio.LISTA
    bitacora.registrar(
        db,
        None,
        "fallo_aplicacion",
        tabla="carga",
        registro_id=carga_id,
        despues={
            "trabajo_id": trabajo.id,
            "estado_anterior": dominio.APLICANDO,
            "estado": dominio.LISTA,
            "error": error,
        },
    )


@trabajos.manejador("aplicar_carga", reanudable=True, al_fallar=_al_fallar_aplicacion)
def aplicar_carga(db: Session, trabajo: TrabajoTomado, yo: str) -> dict[str, Any]:
    """Aplica las filas válidas, corregidas y de novedad con el lector del tipo, por
    lotes. Cada lote es una transacción: lo que hace el lector, las filas marcadas
    `incluida` y el punto de control van juntos, así que un reintento retoma donde quedó
    sin repetir filas. Al final, en una última transacción, la carga pasa a `incluida` y
    se publican los eventos."""
    carga_id = int(trabajo.datos["carga_id"])
    with db.begin():
        carga = repositorio.obtener(db, carga_id)
        if carga is None:
            return {"estado": "no_encontrada"}
        if carga.estado != dominio.APLICANDO:
            return {"estado": carga.estado}  # ya terminó (reintento tras confirmar)
        lector = servicio.obtener_lector(carga.tipo)
        contexto = _contexto(
            carga, dominio.campos_desde_json(carga.campos or {}), carga.generado_en
        )
        por_estado = repositorio.filas_por_estado(db, carga_id)
        total = sum(por_estado.get(e, 0) for e in (*dominio.ESTADOS_FILA_APLICABLE, "incluida"))

    pendientes = sum(por_estado.get(e, 0) for e in dominio.ESTADOS_FILA_APLICABLE)
    detalle = _aplicar_por_lotes(db, trabajo, yo, lector, contexto, total - pendientes, total)
    return _terminar_aplicacion(db, carga_id, detalle)


def _aplicar_por_lotes(
    db: Session,
    trabajo: TrabajoTomado,
    yo: str,
    lector: dominio.Lector,
    contexto: ContextoCarga,
    hechas: int,
    total: int,
) -> dict[str, int]:
    detalle: dict[str, int] = {"filas_aplicadas": 0, "filas_omitidas": 0}
    ultimo_id = 0
    while True:
        with db.begin():
            filas = servicio.listar_filas_validas(
                db, contexto.carga_id, despues_de_id=ultimo_id, limite=LOTE
            )
            if not filas:
                return detalle
            resultado = lector.aplicar(db, contexto, filas)
            repositorio.marcar_filas_incluidas(db, [f.id for f in filas])
            ultimo_id = filas[-1].id
            hechas += len(filas)
            trabajos.guardar_punto_control(db, trabajo.id, filas[-1].numero_fila)
            trabajos.avanzar(db, trabajo.id, hechas, total)
            detalle["filas_aplicadas"] += resultado.filas_aplicadas
            detalle["filas_omitidas"] += resultado.filas_omitidas
            for concepto, cantidad in resultado.detalle.items():
                detalle[concepto] = detalle.get(concepto, 0) + cantidad
        trabajos.renovar(trabajo.id, yo)


def _terminar_aplicacion(db: Session, carga_id: int, detalle: dict[str, int]) -> dict[str, Any]:
    """La carga pasa a `incluida` y se publican `carga_aplicada` y, si es tardía,
    `datos_tardios_incluidos`: todo en la misma transacción. Los eventos llevan solo
    identificadores [LT 6]."""
    with db.begin():
        carga = repositorio.obtener_bloqueada(db, carga_id)
        if carga is None or carga.estado != dominio.APLICANDO:
            return {"estado": carga.estado if carga else "no_encontrada"}
        dominio.exigir_transicion(carga.tipo, carga.estado, dominio.INCLUIDA)
        carga.estado = dominio.INCLUIDA
        datos: dict[str, Any] = {"carga_id": carga.id}
        if carga.periodo_id is not None:
            datos["periodo_id"] = carga.periodo_id
        eventos.publicar(db, eventos.Evento.CARGA_APLICADA, {**datos, "tardia": carga.tardia})
        estado_periodo = servicio.estado_periodo_de_carga(db, carga)
        if (
            carga.tardia
            and carga.periodo_id is not None
            and (estado_periodo is None or estado_periodo == "en_revision")
        ):
            eventos.publicar(db, eventos.Evento.DATOS_TARDIOS_INCLUIDOS, datos)
    return {"estado": dominio.INCLUIDA, **detalle}

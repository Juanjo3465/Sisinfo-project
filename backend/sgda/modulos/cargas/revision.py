"""Revisión de una carga: corregir observaciones, aceptar sugerencias y descartar
[API 5], [guía B2 T6].

Cada caso de uso **bloquea la carga con `FOR UPDATE`**, vuelve a comprobar su estado y
recién entonces cambia algo [LT 7.4]: dos personas corrigiendo a la vez no se pisan, y la
segunda recibe un 409 que dice que ya no aplica.

Quién puede: cualquier usuario del rol de la carga, es decir, quien tiene el permiso que
el lector declara en `permiso_cargar` (decisión D3). Quien solo puede leer (`hoteleria`
con `cargas.consultar_todas`) recibe 403; quien no ve la carga, 404.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from sgda.core import bitacora
from sgda.core.db import caso_de_uso
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import a_iso_utc, ahora_utc
from sgda.modulos.acceso import servicio as acceso
from sgda.modulos.cargas import dominio, esquemas, repositorio, servicio
from sgda.modulos.cargas.dominio import (
    Lector,
    LectorConCorreccion,
    ObservacionCorregida,
    TransicionInvalida,
)
from sgda.modulos.cargas.modelos import Carga, ObservacionCarga

ACCION_CORREGIR = "corregir"
ACCION_ACEPTAR = "aceptar"
ACCION_ACEPTAR_SUGERENCIAS = "aceptar_sugerencias"
ACCION_DESCARTAR = "descartar"


def cargar_para_operar(db: Session, usuario: UsuarioActual, carga_id: int) -> tuple[Carga, Lector]:
    """La carga bloqueada y su lector, si la persona puede operarla. 404 si no existe o
    no la ve; 403 si solo puede leerla."""
    exigir_permiso(usuario, servicio.PERMISO_CONSULTAR)
    carga = repositorio.obtener_bloqueada(db, carga_id)
    if carga is None:
        raise NoEncontrado()
    lector = servicio.obtener_lector(carga.tipo)
    permiso = lector.permiso_cargar(carga.subtipo)
    if permiso not in usuario.permisos:
        if servicio.PERMISO_CONSULTAR_TODAS in usuario.permisos:
            exigir_permiso(usuario, permiso)  # 403 con evento de seguridad
        raise NoEncontrado()
    return carga, lector


def _exigir_revisable(carga: Carga) -> None:
    if carga.estado not in (dominio.POR_CORREGIR, dominio.LISTA):
        raise Conflicto(
            f"La carga ya no admite correcciones: está {carga.estado}.",
            Codigos.CAMBIO_CONCURRENTE,
        )


def _estado_actual(db: Session, carga: Carga) -> esquemas.EstadoActualCarga:
    """Reclasifica filas, recalcula contadores y, si ya no quedan observaciones que
    bloqueen, pasa la carga de `por_corregir` a `lista`."""
    repositorio.reclasificar_filas_corregidas(db, carga.id)
    repositorio.poner_contadores(db, carga)
    abiertas = repositorio.contar_observaciones_abiertas(db, carga.id)
    if abiertas == 0 and carga.estado == dominio.POR_CORREGIR:
        dominio.exigir_transicion(carga.tipo, carga.estado, dominio.LISTA)
        carga.estado = dominio.LISTA
    return esquemas.EstadoActualCarga(
        id=carga.id,
        estado=carga.estado,
        observaciones_abiertas=abiertas,
        filas_leidas=carga.filas_leidas,
        filas_validas=carga.filas_validas,
        filas_con_error=carga.filas_con_error,
        filas_novedad=carga.filas_novedad,
    )


def _resolver(
    db: Session,
    usuario: UsuarioActual,
    lector: Lector,
    carga: Carga,
    o: ObservacionCarga,
    *,
    estado: str,
    correccion: str | None,
    nota: str | None,
    guardar_equivalencia: bool,
) -> None:
    """Deja la observación resuelta y, si hay que guardar la equivalencia, avisa al
    lector en la misma transacción [decisión D2]."""
    o.estado = estado
    o.correccion = correccion
    o.nota = nota
    o.guardar_equivalencia = guardar_equivalencia
    o.corregida_por = usuario.id
    o.corregida_en = servicio.como_utc_sin_zona(ahora_utc())
    if guardar_equivalencia and isinstance(lector, LectorConCorreccion):
        lector.al_corregir_observacion(
            db,
            ObservacionCorregida(
                carga_id=carga.id,
                fila_carga_id=o.fila_carga_id,
                tipo=o.tipo,
                campo=o.campo,
                valor_archivo=o.valor_archivo,
                correccion=correccion or "",
                guardar_equivalencia=True,
                corregida_por=usuario.id,
            ),
        )


@caso_de_uso
def resolver_observacion(
    db: Session,
    usuario: UsuarioActual,
    carga_id: int,
    observacion_id: int,
    datos: esquemas.RevisionObservacion,
) -> esquemas.ResultadoObservacion:
    """`PATCH /cargas/{id}/observaciones/{observacion_id}`: corrige con un valor o acepta
    con una nota."""
    carga, lector = cargar_para_operar(db, usuario, carga_id)
    _exigir_revisable(carga)
    o = repositorio.obtener_observacion(db, carga_id, observacion_id)
    if o is None:
        raise NoEncontrado()
    errores = dominio.errores_de_revision(
        o.tipo, datos.accion, datos.correccion, datos.nota, datos.guardar_equivalencia
    )
    if errores:
        raise DatosInvalidos(errores, "Revisa la corrección.")
    if o.estado != "por_corregir":
        raise Conflicto(
            "Otra persona ya resolvió esta observación. Recarga la carga.",
            Codigos.CAMBIO_CONCURRENTE,
        )

    corrigiendo = datos.accion == dominio.ACCION_CORREGIR
    _resolver(
        db,
        usuario,
        lector,
        carga,
        o,
        estado="corregida" if corrigiendo else "aceptada",
        correccion=datos.correccion if corrigiendo else None,
        nota=datos.nota,
        guardar_equivalencia=datos.guardar_equivalencia and corrigiendo,
    )
    db.flush()
    bitacora.registrar(
        db,
        usuario,
        ACCION_CORREGIR if corrigiendo else ACCION_ACEPTAR,
        tabla="observacion_carga",
        registro_id=o.id,
        despues={
            "carga_id": carga.id,
            "tipo": o.tipo,
            "estado": o.estado,
            "guardar_equivalencia": o.guardar_equivalencia,
        },
    )
    estado = _estado_actual(db, carga)
    numero = repositorio.numeros_de_fila(db, [o.fila_carga_id])[o.fila_carga_id]
    nombre = acceso.nombres_de_usuarios(db, [usuario.id]).get(usuario.id)
    return esquemas.ResultadoObservacion(
        observacion=servicio.observacion_item(o, numero, nombre), carga=estado
    )


@caso_de_uso
def aceptar_sugerencias(
    db: Session, usuario: UsuarioActual, carga_id: int
) -> esquemas.ResultadoSugerencias:
    """`POST /cargas/{id}/sugerencias`: acepta, en una sola transacción, todas las
    observaciones pendientes que traen una sugerencia no vacía. Las que no la traen
    quedan como están."""
    carga, lector = cargar_para_operar(db, usuario, carga_id)
    _exigir_revisable(carga)
    pendientes = repositorio.observaciones_con_sugerencia(db, carga_id)
    for o in pendientes:
        _resolver(
            db,
            usuario,
            lector,
            carga,
            o,
            estado="aceptada",
            correccion=o.sugerencia,
            nota=None,
            guardar_equivalencia=o.guardar_equivalencia,
        )
    db.flush()
    if pendientes:
        bitacora.registrar(
            db,
            usuario,
            ACCION_ACEPTAR_SUGERENCIAS,
            tabla="carga",
            registro_id=carga.id,
            despues={"aceptadas": len(pendientes)},
        )
    return esquemas.ResultadoSugerencias(aceptadas=len(pendientes), carga=_estado_actual(db, carga))


@caso_de_uso
def descartar_carga(
    db: Session, usuario: UsuarioActual, carga_id: int
) -> esquemas.ResultadoDescarte:
    """`POST /cargas/{id}/descartar`: solo Dinámica y censo que no estén publicadas, y
    antes del corte de su franja (una carga tardía se descarta mientras no se publique).
    La carga sale del borrador y queda `descartada` con quién y cuándo; no se borra nada."""
    carga, _ = cargar_para_operar(db, usuario, carga_id)
    ahora = ahora_utc()
    if carga.estado == dominio.PUBLICADA:
        raise Conflicto("La carga ya fue publicada y no se puede descartar.", Codigos.YA_ENVIADO)
    try:
        dominio.exigir_transicion(carga.tipo, carga.estado, dominio.DESCARTADA)
    except TransicionInvalida as error:
        raise Conflicto(
            "Esta carga no se puede descartar en su estado actual.",
            Codigos.CAMBIO_CONCURRENTE,
        ) from error
    if (
        not carga.tardia
        and carga.fecha_servicio is not None
        and carga.franja_id is not None
        and servicio.corte_pasado(db, carga.fecha_servicio, carga.franja_id, ahora)
    ):
        raise Conflicto(
            "Ya pasó el corte de esta franja: la carga no se puede descartar.",
            Codigos.CORTE_PASADO,
        )

    anterior = carga.estado
    carga.estado = dominio.DESCARTADA
    carga.descartada_por = usuario.id
    carga.descartada_en = servicio.como_utc_sin_zona(ahora)
    repositorio.descartar_filas(db, carga.id)
    bitacora.registrar(
        db,
        usuario,
        ACCION_DESCARTAR,
        tabla="carga",
        registro_id=carga.id,
        antes={"estado": anterior},
        despues={"estado": carga.estado, "tipo": carga.tipo},
    )
    nombre = acceso.nombres_de_usuarios(db, [usuario.id]).get(usuario.id)
    return esquemas.ResultadoDescarte(
        id=carga.id,
        estado=carga.estado,
        descartada_por=esquemas.Ref(id=usuario.id, nombre=nombre),
        descartada_en=a_iso_utc(ahora) or "",
    )

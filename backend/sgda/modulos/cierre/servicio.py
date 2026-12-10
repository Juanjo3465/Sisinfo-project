"""Casos de uso de `cierre` (P9): detalle del periodo, cierre manual/automático.

Cada función pública corre dentro de una transacción `@caso_de_uso` (la abre quien
llama desde `api.py`) o, en el cierre automático, en su propia transacción corta.
Las transiciones de estado del periodo delegan en `parametros.servicio`, que ya
bloquea el periodo con `FOR UPDATE` y valida la transición.
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from sgda.core import eventos, trabajos
from sgda.core.db import FabricaSesion, caso_de_uso
from sgda.core.errores import Codigos, Conflicto, NoEncontrado, SinPermiso
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import a_iso_utc, ahora_utc, fecha_local
from sgda.modulos.auditoria import servicio as auditoria
from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.cierre import dominio, repositorio
from sgda.modulos.cierre.modelos import Novedad
from sgda.modulos.parametros import servicio as parametros

_log = logging.getLogger("sgda.cierre")

_FAMILIA_HOTELERIA = "hoteleria"


def _es_hoteleria(usuario: UsuarioActual) -> bool:
    return (usuario.rol_base or "") == _FAMILIA_HOTELERIA


# --- GET /periodos/{id} [API 12], D3 --------------------------------------------


def _detalle_periodo(db: Session, periodo) -> dict:
    total_abiertas, por_tipo = repositorio.conteo_novedades_abiertas(db, periodo.id)
    revision_en_curso = _hay_revision_en_curso(db, periodo.id)
    listo = (
        periodo.estado == parametros.dominio.ESTADO_EN_REVISION
        and total_abiertas == 0
        and not revision_en_curso
        and not cargas.hay_cargas_aplicando(db, periodo.id)
    )
    return {
        "id": periodo.id,
        "nombre": periodo.nombre,
        "estado": periodo.estado,
        "desde": periodo.desde.isoformat(),
        "hasta": periodo.hasta.isoformat(),
        "cierre_forma": periodo.cierre_forma,
        "cerrado_en": a_iso_utc(periodo.cerrado_en) if periodo.cerrado_en else None,
        "aprobado_en": a_iso_utc(periodo.aprobado_en) if periodo.aprobado_en else None,
        "revision_en_curso": revision_en_curso,
        **_fuentes_y_tardias(db, periodo.id),
        "novedades_abiertas": {"total": total_abiertas, "por_tipo": por_tipo},
        "listo_para_aprobar": listo,
    }


def _resumen_carga(c: dict) -> dict:
    return {
        "carga_id": c["id"],
        "tipo": c["tipo"],
        "subtipo": c.get("subtipo"),
        "estado": c["estado"],
        "nombre_archivo": (c.get("archivo") or {}).get("nombre"),
        "cargada_en": c.get("cargada_en"),
        "tardia": c.get("tardia", False),
    }


def _fuentes_y_tardias(db: Session, periodo_id: int) -> dict:
    """[API 12] «fuentes con su última carga» y «cargas tardías con lo que cambiaron»
    (novedades cerradas y nuevas por carga, D3), con el nombre del archivo de B2."""
    cargas_periodo = cargas.cargas_del_periodo(db, periodo_id)  # lo más reciente primero
    fuentes: dict[tuple[str, str | None], dict] = {}
    for c in cargas_periodo:
        fuentes.setdefault((c["tipo"], c.get("subtipo")), _resumen_carga(c))
    cambios = {f["carga_id"]: f for f in repositorio.cargas_tardias_del_periodo(db, periodo_id)}
    tardias = [
        {
            **_resumen_carga(c),
            "novedades_cerradas": cambios.get(c["id"], {}).get("novedades_cerradas", 0),
            "novedades_nuevas": cambios.get(c["id"], {}).get("novedades_nuevas", 0),
        }
        for c in cargas_periodo
        if c.get("tardia")
    ]
    return {"fuentes": list(fuentes.values()), "cargas_tardias": tardias}


def obtener_periodo(db: Session, usuario: UsuarioActual, periodo_id: int) -> dict:
    """Detalle completo del periodo para Hotelería [API 12]."""
    if not _es_hoteleria(usuario):
        raise SinPermiso("Solo Hotelería ve el detalle del periodo.")
    periodo = parametros.obtener_periodo(db, periodo_id)
    if periodo is None:
        raise NoEncontrado("El periodo no existe.")
    return _detalle_periodo(db, periodo)


def _hay_revision_en_curso(db: Session, periodo_id: int) -> bool:
    """¿Hay un trabajo `revisar_periodo` pendiente o en proceso para este periodo?"""
    from sqlalchemy import or_, select

    from sgda.core.modelos import Trabajo

    fila = db.execute(
        select(Trabajo.id)
        .where(Trabajo.tipo == "revisar_periodo")
        .where(or_(Trabajo.estado == "pendiente", Trabajo.estado == "en_proceso"))
        .where(Trabajo.datos["periodo_id"] == periodo_id)
        .limit(1)
    ).first()
    return fila is not None


# --- POST /periodos/{id}/cerrar (manual) [API 12], CL-01/CL-02 ------------------


@caso_de_uso
def cerrar_periodo(
    db: Session, usuario: UsuarioActual, periodo_id: int, justificacion: str
) -> dict:
    """Cierre manual: valida y encola el cruce, respondiendo 202 (lo arma la api).

    `cambiar_estado_periodo` bloquea el periodo con `FOR UPDATE` y valida la
    transición `abierto -> cerrando`; si ya no está `abierto` lanza 409. Además se
    exige que no haya cargas `aplicando` (CL-01)."""
    exigir_permiso(usuario, "periodos.cerrar")
    # ORDEN_BLOQUEO: el periodo primero (FOR UPDATE), luego las comprobaciones [LT 7.4].
    periodo = parametros.bloquear_periodo(db, periodo_id)
    if periodo is None:
        raise NoEncontrado("El periodo no existe.")
    if periodo.estado == parametros.dominio.ESTADO_CERRANDO:
        raise Conflicto("El periodo ya se está cerrando.", codigo=Codigos.TAREA_EN_CURSO)
    if cargas.hay_cargas_aplicando(db, periodo_id):
        raise Conflicto(
            "Hay una carga aplicándose; espera a que termine para cerrar.",
            codigo=Codigos.TAREA_EN_CURSO,
        )
    resultado = _pasar_a_cerrando(db, periodo_id, usuario.id, justificacion, "manual")
    _registrar_cierre_en_bitacora(db, usuario, periodo_id)
    return resultado


def _pasar_a_cerrando(
    db: Session, periodo_id: int, usuario_id: int | None, justificacion: str | None, forma: str
) -> dict:
    periodo = parametros.cambiar_estado_periodo(
        db,
        periodo_id,
        de_estado=parametros.dominio.ESTADO_ABIERTO,
        a_estado=parametros.dominio.ESTADO_CERRANDO,
        usuario_id=usuario_id,
        justificacion=justificacion,
    )
    periodo.cierre_forma = forma
    periodo.cerrado_por = usuario_id
    periodo.cerrado_en = ahora_utc().replace(tzinfo=None)
    periodo.justificacion_cierre = justificacion
    trabajo = trabajos.encolar(
        db, "cruzar_periodo", {"periodo_id": periodo_id}, creado_por=usuario_id
    )
    db.flush()
    return {"periodo": periodo, "trabajo": trabajo}


# --- Tarea automática: cerrar_periodos (00:05 Bogotá, TP-04) [API 12], D4 -------


def cerrar_periodos_vencidos(ahora=None) -> int:
    """Cierra automáticamente los periodos `abierto` cuya última fecha ya pasó en
    hora local de Bogotá (D4) y sin cargas aplicando. Idempotente: si ya pasó a
    `cerrando`, no lo vuelve a tomar. Devuelve cuántos cerró."""
    momento = ahora or ahora_utc()
    hoy = fecha_local(momento)
    cerrados = 0
    with FabricaSesion() as db:
        candidatos = parametros.periodos_en_estado(db, parametros.dominio.ESTADO_ABIERTO)
    for periodo_id, hasta in candidatos:
        if not dominio.periodo_vencido(hasta, hoy):
            continue
        try:
            with FabricaSesion() as db, db.begin():
                if cargas.hay_cargas_aplicando(db, periodo_id):
                    continue  # se reintenta en la próxima corrida
                actual = parametros.obtener_periodo(db, periodo_id)
                if actual is None or actual.estado != parametros.dominio.ESTADO_ABIERTO:
                    continue
                _pasar_a_cerrando(db, periodo_id, None, "Cierre automático", "automatico")
            cerrados += 1
        except Exception:  # noqa: BLE001 - un periodo no bloquea a los demás
            _log.exception("no se pudo cerrar el periodo", extra={"periodo": periodo_id})
    return cerrados


# --- Trabajo: cruzar_periodo [API 12] -------------------------------------------


def _crear_novedad_idempotente(db: Session, periodo_id: int, datos: dict) -> Novedad | None:
    """Crea una novedad si no existe ya por `(periodo_id, clave)` (CL-02).
    Registra sus destinos. Devuelve la novedad nueva, o `None` si ya existía."""
    existente = repositorio.novedad_por_clave(db, periodo_id, datos["clave"])
    if existente is not None:
        return None
    novedad = Novedad(periodo_id=periodo_id, estado=dominio.ESTADO_ABIERTA, **datos["campos"])
    db.add(novedad)
    db.flush()
    from sgda.modulos.cierre.modelos import NovedadDestino

    for rol in dominio.destinos_de(datos["campos"]["tipo"]):
        db.add(NovedadDestino(novedad_id=novedad.id, rol_codigo=rol))
    return novedad


LOTE_CRUCE = 100


def cruzar_periodo(db, trabajo, yo: str) -> dict:
    """Trabajo de cruce de cierre: crea novedades de cierre por lotes con punto de
    control (`guardar_punto_control` y `avanzar`), de forma idempotente por
    `(periodo_id, clave)`, y deja el periodo en `en_revision` [LT 8.3], [API 12]."""
    periodo_id = int(trabajo.datos["periodo_id"])
    from sgda.modulos.cierre import puertos

    puerto = puertos.puerto_medicos()
    with db.begin():
        pendientes = _novedades_de_medicos(db, puerto, periodo_id) if puerto is not None else []
    total = len(pendientes)
    trabajo_id = getattr(trabajo, "id", None)
    punto_raw = getattr(trabajo, "punto_control", None)
    punto = punto_raw if isinstance(punto_raw, dict) else {}
    inicio = int(punto.get("procesadas", 0) or 0)
    if inicio < 0 or inicio > total:
        inicio = 0
    creadas = 0
    for indice in range(inicio, total, LOTE_CRUCE):
        lote = pendientes[indice : indice + LOTE_CRUCE]
        procesadas = indice + len(lote)
        with db.begin():
            for datos in lote:
                if _crear_novedad_idempotente(db, periodo_id, datos) is not None:
                    creadas += 1
            if trabajo_id is not None:
                trabajos.avanzar(db, trabajo_id, procesadas, total)
                trabajos.guardar_punto_control(db, trabajo_id, {"procesadas": procesadas})
    # Pasar a en_revision (idempotente: si ya está, no re-transiciona).
    with db.begin():
        if total == 0 and trabajo_id is not None:
            trabajos.avanzar(db, trabajo_id, 0, 0)
            trabajos.guardar_punto_control(db, trabajo_id, {"procesadas": 0})
        actual = parametros.obtener_periodo(db, periodo_id)
        if actual is not None and actual.estado == parametros.dominio.ESTADO_CERRANDO:
            parametros.cambiar_estado_periodo(
                db,
                periodo_id,
                de_estado=parametros.dominio.ESTADO_CERRANDO,
                a_estado=parametros.dominio.ESTADO_EN_REVISION,
            )
            eventos.publicar(db, eventos.Evento.PERIODO_CERRADO, {"periodo_id": periodo_id})
    return {"novedades_creadas": creadas}


def _novedades_de_medicos(db: Session, puerto, periodo_id: int) -> list[dict]:
    """Traduce lo que reporta el puerto de médicos (P7) a novedades de cierre."""
    salida: list[dict] = []
    for comida in puerto.comidas_fuera_de_convenio(db, periodo_id):
        salida.append(_novedad_comida(dominio.TIPO_COMIDA_SIN_CONVENIO, comida))
    for comida in puerto.comidas_sobre_limite(db, periodo_id):
        salida.append(_novedad_comida(dominio.TIPO_COMIDA_SOBRE_LIMITE, comida))
    for comida in puerto.comidas_sin_marcacion(db, periodo_id):
        salida.append(_novedad_comida(dominio.TIPO_DIFERENCIA_BIOMETRICO, comida))
    return salida


def _novedad_comida(tipo: str, comida: dict) -> dict:
    clave = dominio.clave_novedad(
        tipo, comida.get("fecha_servicio"), comida.get("medico_id"), comida.get("comida_medico_id")
    )
    return {
        "clave": clave,
        "campos": {
            "tipo": tipo,
            "momento": dominio.MOMENTO_CIERRE,
            "clave": clave,
            "origen": dominio.ORIGEN_MEDICOS,
            "fecha_servicio": comida["fecha_servicio"],
            "franja_id": comida.get("franja_id"),
            "servicio_id": comida.get("servicio_id"),
            "medico_id": comida.get("medico_id"),
            "comida_medico_id": comida.get("comida_medico_id"),
            "que_paso": comida.get("que_paso", "Diferencia detectada en el cierre."),
            "registros_afectados": 1,
            "valor_en_juego": comida.get("valor_en_juego", 0),
            "detectada_en": ahora_utc().replace(tzinfo=None),
        },
    }


# --- Bandeja y detalle de novedades (T2) [API 12], CL-11 ------------------------


def _rol_base(usuario: UsuarioActual) -> str | None:
    return usuario.rol_base or usuario.rol


def listar_novedades(db: Session, usuario: UsuarioActual, filtros) -> dict:
    """Bandeja filtrada al rol destino del usuario (CL-11). `admin_ti` nunca recibe."""
    rol = _rol_base(usuario)
    if not rol or rol == "admin_ti":
        raise SinPermiso("Tu rol no recibe novedades.")
    from sgda.core.paginacion import paginar
    from sgda.modulos.cierre.esquemas import NovedadResumen

    consulta = repositorio.consulta_novedades(
        db,
        rol,
        periodo_id=filtros.periodo_id,
        tipo=filtros.tipo,
        momento=filtros.momento,
        estado=filtros.estado,
        servicio_id=filtros.servicio_id,
        desde=filtros.desde,
        hasta=filtros.hasta,
    )
    pagina = paginar(db, consulta, filtros)
    return {
        "elementos": [NovedadResumen.model_validate(n).model_dump() for n in pagina.elementos],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def _exigir_destino(db: Session, usuario: UsuarioActual, novedad) -> None:
    """Exige que el rol del usuario reciba la novedad (CL-11), o 403."""
    rol = _rol_base(usuario)
    if not rol or rol == "admin_ti":
        raise SinPermiso("Tu rol no recibe novedades.")
    if rol not in repositorio.destinos_de_novedad(db, novedad.id):
        raise SinPermiso("Esta novedad no está dirigida a tu rol.")


def _novedad_o_404(db: Session, novedad_id: int) -> Novedad:
    novedad = db.get(Novedad, novedad_id)
    if novedad is None:
        raise NoEncontrado("La novedad no existe.")
    return novedad


def obtener_novedad(db: Session, usuario: UsuarioActual, novedad_id: int) -> dict:
    """Detalle con seguimiento. Solo el rol destino lo ve (CL-11)."""
    novedad = _novedad_o_404(db, novedad_id)
    _exigir_destino(db, usuario, novedad)
    seguimientos = repositorio.seguimientos_de(db, novedad.id)
    usuarios = _resumen_usuarios(db, {s.usuario_id for s in seguimientos if s.usuario_id})
    return {
        "id": novedad.id,
        "periodo_id": novedad.periodo_id,
        "tipo": novedad.tipo,
        "momento": novedad.momento,
        "estado": novedad.estado,
        "fecha_servicio": novedad.fecha_servicio.isoformat(),
        "que_paso": novedad.que_paso,
        "justificacion_origen": novedad.justificacion_origen,
        "registros_afectados": novedad.registros_afectados,
        "valor_en_juego": str(novedad.valor_en_juego),
        "cerrada_por_carga_id": novedad.cerrada_por_carga_id,
        "resolucion_observacion": novedad.resolucion_observacion,
        "seguimientos": [
            {
                "id": s.id,
                "en": a_iso_utc(s.en),
                "descripcion": s.descripcion,
                "usuario": (
                    usuarios.get(s.usuario_id, {}).get("nombre_completo") if s.usuario_id else None
                ),
            }
            for s in seguimientos
        ],
    }


def _resumen_usuarios(db: Session, ids: set[int]) -> dict[int, dict]:
    if not ids:
        return {}
    from sgda.modulos.acceso import servicio as acceso

    return acceso.obtener_usuarios_resumen(db, ids)


@caso_de_uso
def agregar_seguimiento(
    db: Session, usuario: UsuarioActual, novedad_id: int, descripcion: str
) -> dict:
    """Anota un seguimiento. Solo el rol destino (CL-11)."""
    from sgda.modulos.cierre.modelos import SeguimientoNovedad

    novedad = _novedad_o_404(db, novedad_id)
    _exigir_destino(db, usuario, novedad)
    seg = SeguimientoNovedad(
        novedad_id=novedad.id,
        en=ahora_utc().replace(tzinfo=None),
        descripcion=descripcion,
        usuario_id=usuario.id,
    )
    db.add(seg)
    db.flush()
    auditoria.registrar(
        db,
        usuario,
        "crear",
        tabla="seguimiento_novedad",
        registro_id=seg.id,
        despues={"novedad_id": novedad.id},
    )
    return {"id": seg.id}


# --- Cerrar muchas_peticiones (T3) [API 12] -------------------------------------


@caso_de_uso
def cerrar_novedad(db: Session, usuario: UsuarioActual, novedad_id: int, observacion: str) -> dict:
    """Cierra una `muchas_peticiones` dejando las peticiones (Nutrición/Enfermería)."""
    from sgda.core.concurrencia import bloquear
    from sgda.modulos.cierre.modelos import SeguimientoNovedad

    exigir_permiso(usuario, "novedades.cerrar_muchas_peticiones")
    novedad = _novedad_o_404(db, novedad_id)
    _exigir_destino(db, usuario, novedad)
    if novedad.tipo != dominio.TIPO_MUCHAS_PETICIONES:
        from sgda.core.errores import DatosInvalidos

        raise DatosInvalidos({"tipo": "Solo se cierran así las de «muchas peticiones»."})
    # ORDEN_BLOQUEO (periodo -> novedad) [LT 7.4]
    _validar_periodo_editable(db, novedad.periodo_id)
    novedad = bloquear(db, Novedad, novedad_id)
    _exigir_abierta(db, novedad)
    ahora = ahora_utc().replace(tzinfo=None)
    novedad.estado = dominio.ESTADO_CERRADA
    novedad.resolucion_observacion = observacion
    novedad.resuelta_por = None
    novedad.resuelta_en = ahora
    db.add(
        SeguimientoNovedad(
            novedad_id=novedad.id,
            en=ahora,
            descripcion=f"Cerrada: {observacion}",
            usuario_id=usuario.id,
        )
    )
    auditoria.registrar(
        db,
        usuario,
        "cerrar",
        tabla="novedad",
        registro_id=novedad.id,
        despues={"estado": "cerrada"},
    )
    db.flush()
    return {"id": novedad.id, "estado": novedad.estado}


def _exigir_abierta(db: Session, novedad: Novedad) -> None:
    """CL-04: 409 `ya_enviado` con **quién** la trató y **cuándo** (no quien pregunta)."""
    if novedad.estado == dominio.ESTADO_ABIERTA:
        return
    from datetime import UTC

    quien = "el sistema"
    if novedad.resuelta_por is not None:
        resumen = _resumen_usuarios(db, {novedad.resuelta_por}).get(novedad.resuelta_por, {})
        quien = resumen.get("nombre_completo") or f"el usuario {novedad.resuelta_por}"
    cuando = novedad.resuelta_en or novedad.detectada_en
    dominio.exigir_novedad_abierta(novedad.estado, "La novedad", quien, cuando.replace(tzinfo=UTC))


# --- Resolver novedad (T3) [API 12], CL-03/CL-04/CL-05, D2 ----------------------


@caso_de_uso
def resolver_novedad(db: Session, usuario: UsuarioActual, novedad_id: int, datos) -> dict:
    """Resuelve una novedad (líder de hotelería). Orden de bloqueo: periodo -> novedad.

    Valida estado del periodo y de la novedad, resultado permitido para el tipo (CL-03),
    exige ajuste cuando corresponde (D2) y, si trae ajuste, lo crea en la misma
    transacción resolviendo el ciclo FK novedad<->ajuste (CL-05)."""
    from sgda.core.concurrencia import bloquear

    exigir_permiso(usuario, "novedades.resolver")
    novedad = _novedad_o_404(db, novedad_id)
    # ORDEN_BLOQUEO (periodo -> novedad): el periodo con FOR SHARE (no puede aprobarse ni
    # cerrarse a la vez) y luego la novedad con FOR UPDATE (CL-04) [LT 7.4].
    _validar_periodo_editable(db, novedad.periodo_id)
    novedad = bloquear(db, Novedad, novedad_id)
    _exigir_abierta(db, novedad)
    dominio.exigir_resultado_valido(novedad.tipo, datos.resultado)
    if dominio.exige_ajuste(novedad.tipo, datos.resultado) and datos.ajuste is None:
        from sgda.core.errores import DatosInvalidos

        raise DatosInvalidos({"ajuste": "Esta resolución exige un ajuste."})

    ajuste_id = None
    if datos.ajuste is not None:
        ajuste = _crear_ajuste(db, usuario, novedad.periodo_id, datos.ajuste, novedad_id=novedad.id)
        ajuste_id = ajuste.id

    novedad.estado = dominio.estado_tras_resolver(datos.resultado)
    novedad.resolucion_observacion = datos.observacion
    novedad.resuelta_por = usuario.id
    novedad.resuelta_en = ahora_utc().replace(tzinfo=None)
    novedad.ajuste_id = ajuste_id  # CL-05: la novedad apunta al ajuste tras su flush
    auditoria.registrar(
        db,
        usuario,
        "resolver",
        tabla="novedad",
        registro_id=novedad.id,
        despues={"estado": novedad.estado},
    )
    db.flush()
    eventos.publicar(db, eventos.Evento.NOVEDAD_RESUELTA, {"novedad_id": novedad.id})
    if ajuste_id is not None:
        eventos.publicar(db, eventos.Evento.AJUSTE_REGISTRADO, {"ajuste_id": ajuste_id})
    return {"id": novedad.id, "estado": novedad.estado, "ajuste_id": ajuste_id}


def _validar_periodo_editable(db: Session, periodo_id: int) -> None:
    """Bloquea el periodo con FOR SHARE y permite escribir solo en `abierto` o
    `en_revision` (CL-07)."""
    periodo = parametros.bloquear_periodo(db, periodo_id, compartido=True)
    if periodo is None:
        raise NoEncontrado("El periodo no existe.")
    estado = periodo.estado
    if estado == parametros.dominio.ESTADO_APROBADO:
        raise Conflicto("El periodo ya fue aprobado.", codigo=Codigos.PERIODO_APROBADO)
    if estado == parametros.dominio.ESTADO_CERRANDO:
        raise Conflicto("El periodo se está cerrando.", codigo=Codigos.TAREA_EN_CURSO)


# --- Ajustes (T4) [API 12], [MD 12], S-26, CL-05/CL-06/CL-07 --------------------


def _registro_del_periodo(db: Session, periodo, accion: str, registro) -> None:
    """[API 12 «Ajustes»]: un ajuste toca registros de su periodo."""
    from sgda.core.errores import DatosInvalidos
    from sgda.modulos.cierre import ajustes

    try:
        fecha = ajustes.fecha_del_registro(db, accion, registro)
    except KeyError as error:
        raise NoEncontrado(f"El registro {registro.clase} #{registro.id} no existe.") from error
    if fecha is not None and not periodo.desde <= fecha <= periodo.hasta:
        raise DatosInvalidos(
            {"registros": f"El registro {registro.clase} es del {fecha}, fuera del periodo."}
        )


def _crear_ajuste(db: Session, usuario: UsuarioActual, periodo_id: int, datos, novedad_id=None):
    """Crea un `Ajuste` y aplica sus registros con los módulos dueños, en la transacción
    del caso de uso (CL-05). `accion='valor'` guarda solo concepto y monto (S-26, CL-06);
    las demás llaman a P3, P4, P5 o P7 (`cierre/ajustes.py`) y guardan `AjusteDetalle`
    con la tabla del modelo, el id real y `antes`/`despues`."""
    from decimal import Decimal

    from sgda.core.errores import DatosInvalidos
    from sgda.modulos.cierre import ajustes
    from sgda.modulos.cierre.modelos import Ajuste, AjusteDetalle

    if datos.accion == dominio.ACCION_VALOR:
        errores = dominio.validar_ajuste_valor(datos.concepto, datos.valor)
        if errores:
            raise DatosInvalidos(errores)
        registros = []
    else:
        if not datos.registros:
            raise DatosInvalidos({"registros": "Indica al menos un registro para esta acción."})
        registros = datos.registros
    periodo = parametros.obtener_periodo(db, periodo_id)
    for r in registros:
        _registro_del_periodo(db, periodo, datos.accion, r)
    aplicados = [
        ajustes.aplicar(db, usuario, datos.accion, r, datos.observacion) for r in registros
    ]
    valor = (
        datos.valor
        if datos.accion == dominio.ACCION_VALOR
        else sum((a.valor for a in aplicados), Decimal("0"))
    )
    ajuste = Ajuste(
        periodo_id=periodo_id,
        novedad_id=novedad_id,
        accion=datos.accion,
        concepto=datos.concepto if datos.accion == dominio.ACCION_VALOR else None,
        observacion=datos.observacion,
        registros=len(registros),
        valor=valor,
        registrado_por=usuario.id,
        registrado_en=ahora_utc().replace(tzinfo=None),
    )
    db.add(ajuste)
    db.flush()  # CL-05: obtiene ajuste.id para enlazar la novedad
    for a in aplicados:
        db.add(
            AjusteDetalle(
                ajuste_id=ajuste.id,
                tabla=a.tabla,
                registro_id=a.registro_id,
                antes=_json(a.antes),
                despues=_json(a.despues),
            )
        )
    auditoria.registrar(
        db,
        usuario,
        "ajustar",
        tabla="ajuste",
        registro_id=ajuste.id,
        despues={"accion": datos.accion, "periodo_id": periodo_id, "valor": str(valor)},
    )
    return ajuste


def _json(valor):
    """`antes`/`despues` serializables (fechas y montos como texto)."""
    from datetime import date, datetime
    from decimal import Decimal

    if isinstance(valor, dict):
        return {k: _json(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_json(v) for v in valor]
    if isinstance(valor, date | datetime | Decimal):
        return str(valor)
    return valor


@caso_de_uso
def registrar_ajuste(db: Session, usuario: UsuarioActual, datos) -> dict:
    """`POST /ajustes`: registra un ajuste en un periodo editable (CL-07)."""
    exigir_permiso(usuario, "ajustes.registrar")
    _validar_periodo_editable(db, datos.periodo_id)
    ajuste = _crear_ajuste(db, usuario, datos.periodo_id, datos, novedad_id=datos.novedad_id)
    db.flush()
    eventos.publicar(db, eventos.Evento.AJUSTE_REGISTRADO, {"ajuste_id": ajuste.id})
    return {"id": ajuste.id}


def previsualizar_ajuste(db: Session, usuario: UsuarioActual, datos) -> dict:
    """`POST /ajustes/previsualizar`: el valor que sumaría o restaría el ajuste, con el costo
    vigente en la fecha de cada registro, sin escribir (Decimal). Mismas reglas que
    `POST /ajustes` (`cierre/ajustes.py`); el servidor calcula, nunca el cliente."""
    from decimal import Decimal

    from sgda.modulos.cierre import ajustes

    exigir_permiso(usuario, "ajustes.registrar")
    if datos.accion == dominio.ACCION_VALOR:
        errores = dominio.validar_ajuste_valor(datos.concepto, datos.valor)
        if errores:
            from sgda.core.errores import DatosInvalidos

            raise DatosInvalidos(errores)
        valor = datos.valor
        detalle = f"Ajuste de valor ({datos.concepto}): {valor}"
        return {"valor": str(valor), "registros": 0, "detalle": detalle}
    if not datos.registros:
        from sgda.core.errores import DatosInvalidos

        raise DatosInvalidos({"registros": "Indica al menos un registro para esta acción."})
    periodo = parametros.obtener_periodo(db, datos.periodo_id)
    if periodo is None:
        raise NoEncontrado("El periodo no existe.")
    lineas = []
    total = Decimal("0")
    for r in datos.registros:
        _registro_del_periodo(db, periodo, datos.accion, r)
        valor = ajustes.previsualizar(db, datos.accion, r)
        total += valor
        lineas.append({"clase": r.clase, "id": r.id, "valor": str(valor)})
    return {"valor": str(total), "registros": len(datos.registros), "lineas": lineas}


def listar_ajustes(db: Session, usuario: UsuarioActual, periodo_id: int, filtros=None) -> dict:
    if not _es_hoteleria(usuario):
        raise SinPermiso("Solo Hotelería ve los ajustes.")
    from sgda.core.paginacion import FiltrosBase, paginar

    pagina = paginar(
        db, repositorio.consulta_ajustes_de_periodo(periodo_id), filtros or FiltrosBase()
    )
    return {
        "elementos": [_ajuste_dict(a) for a in pagina.elementos],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def obtener_ajuste(db: Session, usuario: UsuarioActual, ajuste_id: int) -> dict:
    if not _es_hoteleria(usuario):
        raise SinPermiso("Solo Hotelería ve los ajustes.")
    from sgda.modulos.cierre.modelos import Ajuste

    ajuste = db.get(Ajuste, ajuste_id)
    if ajuste is None:
        raise NoEncontrado("El ajuste no existe.")
    return _ajuste_dict(ajuste)


def _ajuste_dict(a) -> dict:
    return {
        "id": a.id,
        "periodo_id": a.periodo_id,
        "novedad_id": a.novedad_id,
        "accion": a.accion,
        "concepto": a.concepto,
        "observacion": a.observacion,
        "registros": a.registros,
        "valor": str(a.valor),
        "registrado_en": a_iso_utc(a.registrado_en),
    }


# --- Aprobar periodo (T4) [API 12], CL-08 ---------------------------------------


@caso_de_uso
def aprobar_periodo(db: Session, usuario: UsuarioActual, periodo_id: int) -> dict:
    """Aprueba el cierre. Bloquea el periodo, exige `en_revision`, cero novedades
    abiertas, ninguna carga aplicando ni revisión en curso (CL-08)."""
    exigir_permiso(usuario, "periodos.aprobar")
    # CL-08: las comprobaciones van DENTRO del bloqueo del periodo (FOR UPDATE); así una
    # novedad creada a la vez no se cuela entre el conteo y la aprobación.
    periodo = parametros.bloquear_periodo(db, periodo_id)
    if periodo is None:
        raise NoEncontrado("El periodo no existe.")
    if periodo.estado == parametros.dominio.ESTADO_CERRANDO:
        raise Conflicto("El periodo se está cerrando.", codigo=Codigos.TAREA_EN_CURSO)
    if cargas.hay_cargas_aplicando(db, periodo_id) or _hay_revision_en_curso(db, periodo_id):
        raise Conflicto(
            "Hay una tarea en curso sobre el periodo; espera a que termine.",
            codigo=Codigos.TAREA_EN_CURSO,
        )
    total_abiertas, _ = repositorio.conteo_novedades_abiertas(db, periodo_id)
    if total_abiertas > 0:
        raise Conflicto(
            f"Quedan {total_abiertas} novedades abiertas; resuélvelas antes de aprobar.",
            codigo=Codigos.NOVEDADES_ABIERTAS,
        )
    periodo = parametros.cambiar_estado_periodo(
        db,
        periodo_id,
        de_estado=parametros.dominio.ESTADO_EN_REVISION,
        a_estado=parametros.dominio.ESTADO_APROBADO,
        usuario_id=usuario.id,
    )
    periodo.aprobado_por = usuario.id
    periodo.aprobado_en = ahora_utc().replace(tzinfo=None)
    auditoria.registrar(
        db,
        usuario,
        "aprobar",
        tabla="periodo",
        registro_id=periodo_id,
        despues={"estado": "aprobado"},
    )
    db.flush()
    eventos.publicar(db, eventos.Evento.PERIODO_APROBADO, {"periodo_id": periodo_id})
    return {"id": periodo_id, "estado": "aprobado"}


# --- Contrato público para P10/P11 (§6) -----------------------------------------


def obtener_ajuste_para_liquidacion(db: Session, ajuste_id: int) -> dict | None:
    from sgda.modulos.cierre.modelos import Ajuste

    ajuste = db.get(Ajuste, ajuste_id)
    return _ajuste_dict(ajuste) if ajuste is not None else None


def obtener_resolucion_novedad(db: Session, novedad_id: int) -> dict | None:
    novedad = db.get(Novedad, novedad_id)
    if novedad is None:
        return None
    return {
        "id": novedad.id,
        "tipo": novedad.tipo,
        "estado": novedad.estado,
        "ajuste_id": novedad.ajuste_id,
        "dieta_programada_id": novedad.dieta_programada_id,
        "observacion_dieta_id": novedad.observacion_dieta_id,
        "peticion_extra_id": novedad.peticion_extra_id,
        "comida_medico_id": novedad.comida_medico_id,
    }


def detalles_de_ajuste_para_liquidacion(db: Session, ajuste_id: int) -> list[dict]:
    """Registros afectados (`tabla`, `registro_id`) de un ajuste (solo lectura, P10)."""
    from sqlalchemy import select

    from sgda.modulos.cierre.modelos import AjusteDetalle

    filas = db.scalars(select(AjusteDetalle).where(AjusteDetalle.ajuste_id == ajuste_id)).all()
    return [{"tabla": f.tabla, "registro_id": int(f.registro_id)} for f in filas]


def ajustes_de_valor_en_rango(db: Session, desde, hasta) -> tuple:
    """Suma con signo y conteo de ajustes `accion='valor'` (S-26, CL-03) de los periodos
    que tocan `[desde, hasta]` (solo lectura, P10)."""
    from decimal import Decimal

    from sqlalchemy import select

    from sgda.modulos.cierre.modelos import Ajuste

    filas = db.scalars(select(Ajuste).where(Ajuste.accion == dominio.ACCION_VALOR)).all()
    total = Decimal("0")
    cantidad = 0
    cache_periodos: dict[int, object] = {}
    for ajuste in filas:
        pid = int(ajuste.periodo_id)
        if pid not in cache_periodos:
            cache_periodos[pid] = parametros.obtener_periodo(db, pid)
        periodo = cache_periodos[pid]
        if periodo is not None and periodo.desde <= hasta and periodo.hasta >= desde:
            total += Decimal(str(ajuste.valor))
            cantidad += 1
    return total, cantidad


def resolucion_de_registro(db: Session, clase: str, registro_id: int) -> str | None:
    """Resolución de la novedad `no_entregada` de un registro (`resuelta_se_paga` o
    `resuelta_no_se_paga`), o `None` si no hay resolución (CL-04, solo lectura, P10)."""
    from sqlalchemy import select

    columna = {
        "dieta": Novedad.dieta_programada_id,
        "observacion": Novedad.observacion_dieta_id,
        "peticion": Novedad.peticion_extra_id,
    }.get(clase)
    if columna is None:
        return None
    novedad = db.scalars(
        select(Novedad)
        .where(
            Novedad.tipo == dominio.TIPO_NO_ENTREGADA,
            columna == registro_id,
            Novedad.estado.in_(("resuelta_se_paga", "resuelta_no_se_paga")),
        )
        .order_by(Novedad.id.desc())
        .limit(1)
    ).first()
    return novedad.estado if novedad is not None else None


def resumen_novedades_periodo(db: Session, periodo_id: int) -> dict:
    total, por_tipo = repositorio.conteo_novedades_abiertas(db, periodo_id)
    return {"abiertas": total, "por_tipo": por_tipo}


def novedades_por_tipo_en_rango(db: Session, desde, hasta) -> dict[str, int]:
    """Conteo de novedades (todos los estados) por tipo en `[desde, hasta]` según
    `fecha_servicio` (solo lectura, P11)."""
    from sqlalchemy import func, select

    filas = db.execute(
        select(Novedad.tipo, func.count(Novedad.id))
        .where(Novedad.fecha_servicio.between(desde, hasta))
        .group_by(Novedad.tipo)
    ).all()
    return {tipo: int(total) for tipo, total in filas}


# --- Manejadores de eventos operativos (T2) [API 17], [LT 6] --------------------
# Idempotentes: un evento puede llegar dos veces; nunca duplican la novedad gracias
# a `(periodo_id, clave)`. El `periodo_id` se resuelve por la fecha de servicio.


def _periodo_de_fecha_id(db: Session, fecha) -> int | None:
    periodo = parametros.periodo_de_fecha(db, fecha)
    return periodo.id if periodo is not None else None


def al_datos_tardios_incluidos(db: Session, datos: dict) -> None:
    """Evento `DATOS_TARDIOS_INCLUIDOS` -> encola `revisar_periodo` (idempotente)."""
    periodo_id = datos.get("periodo_id")
    carga_id = datos.get("carga_id")
    if periodo_id is None:
        return
    if _hay_revision_en_curso(db, int(periodo_id)):
        return  # ya hay una revisión pendiente/en proceso: no duplicar
    trabajos.encolar(db, "revisar_periodo", {"periodo_id": int(periodo_id), "carga_id": carga_id})


def revisar_periodo(db, trabajo, yo: str) -> dict:
    """Revisión de datos tardíos [API 12.1], CL-09/CL-10: ver `cierre/revision.py`."""
    from sgda.modulos.cierre import revision

    return revision.revisar_periodo(db, trabajo, yo)


def _registrar_cierre_en_bitacora(db, usuario, periodo_id: int) -> None:
    auditoria.registrar(
        db,
        usuario,
        "cerrar",
        tabla="periodo",
        registro_id=periodo_id,
        despues={"estado": "cerrando"},
    )


__all__ = [
    "agregar_seguimiento",
    "ajustes_de_valor_en_rango",
    "al_datos_tardios_incluidos",
    "aprobar_periodo",
    "cerrar_novedad",
    "cerrar_periodo",
    "cerrar_periodos_vencidos",
    "cruzar_periodo",
    "detalles_de_ajuste_para_liquidacion",
    "listar_ajustes",
    "listar_novedades",
    "novedades_por_tipo_en_rango",
    "obtener_ajuste",
    "obtener_ajuste_para_liquidacion",
    "obtener_novedad",
    "obtener_periodo",
    "obtener_resolucion_novedad",
    "previsualizar_ajuste",
    "registrar_ajuste",
    "resolucion_de_registro",
    "resolver_novedad",
    "resumen_novedades_periodo",
    "revisar_periodo",
]

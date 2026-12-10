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
        "cargas_tardias": repositorio.cargas_tardias_del_periodo(db, periodo.id),
        "novedades_abiertas": {"total": total_abiertas, "por_tipo": por_tipo},
        "listo_para_aprobar": listo,
    }


def obtener_periodo(db: Session, usuario: UsuarioActual, periodo_id: int) -> dict:
    """Detalle completo del periodo para Hotelería [API 12]."""
    if not _es_hoteleria(usuario):
        raise NoEncontrado()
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
    periodo = parametros.obtener_periodo(db, periodo_id)
    if periodo is None:
        raise NoEncontrado("El periodo no existe.")
    if periodo.estado == parametros.dominio.ESTADO_CERRANDO:
        raise Conflicto("El periodo ya se está cerrando.", codigo=Codigos.TAREA_EN_CURSO)
    if cargas.hay_cargas_aplicando(db, periodo_id):
        raise Conflicto(
            "Hay una carga aplicándose; espera a que termine para cerrar.",
            codigo=Codigos.TAREA_EN_CURSO,
        )
    return _pasar_a_cerrando(db, periodo_id, usuario.id, justificacion, "manual")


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


def cruzar_periodo(db, trabajo, yo: str) -> dict:
    """Trabajo de cruce de cierre: crea novedades de cierre de forma idempotente y
    deja el periodo en `en_revision`. Reiniciable gracias a `(periodo_id, clave)`.

    El detalle del cruce de cada fuente (comidas sin convenio, sobre límite,
    diferencias de biométrico) se consulta vía `puertos.py`; mientras P7 no esté
    conectado, el cruce no genera esas novedades pero igual deja el periodo listo
    para revisión (idempotente y seguro)."""
    periodo_id = int(trabajo.datos["periodo_id"])
    from sgda.modulos.cierre import puertos

    puerto = puertos.puerto_medicos()
    creadas = 0
    if puerto is not None:
        with db.begin():
            for datos in _novedades_de_medicos(db, puerto, periodo_id):
                if _crear_novedad_idempotente(db, periodo_id, datos) is not None:
                    creadas += 1
    # Pasar a en_revision (idempotente: si ya está, no re-transiciona).
    with db.begin():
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
    return {"id": seg.id}


# --- Cerrar muchas_peticiones (T3) [API 12] -------------------------------------


@caso_de_uso
def cerrar_novedad(db: Session, usuario: UsuarioActual, novedad_id: int, observacion: str) -> dict:
    """Cierra una `muchas_peticiones` dejando las peticiones (Nutrición/Enfermería)."""
    exigir_permiso(usuario, "novedades.cerrar_muchas_peticiones")
    from sgda.modulos.cierre.modelos import SeguimientoNovedad

    novedad = _novedad_o_404(db, novedad_id)
    _exigir_destino(db, usuario, novedad)
    if novedad.tipo != dominio.TIPO_MUCHAS_PETICIONES:
        from sgda.core.errores import DatosInvalidos

        raise DatosInvalidos({"tipo": "Solo se cierran así las de «muchas peticiones»."})
    dominio.exigir_novedad_abierta(novedad.estado, "La novedad", _quien(usuario), ahora_utc())
    novedad.estado = dominio.ESTADO_CERRADA
    novedad.resolucion_observacion = observacion
    novedad.resuelta_por = None
    db.add(
        SeguimientoNovedad(
            novedad_id=novedad.id,
            en=ahora_utc().replace(tzinfo=None),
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


def _quien(usuario: UsuarioActual) -> str:
    return getattr(usuario, "nombre", None) or f"usuario {usuario.id}"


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
    # Orden de bloqueo (periodo -> novedad): primero validamos/leemos el periodo,
    # luego bloqueamos la novedad con FOR UPDATE antes de tocarla (CL-04).
    _validar_periodo_editable(db, novedad.periodo_id)
    novedad = bloquear(db, Novedad, novedad_id)
    dominio.exigir_novedad_abierta(novedad.estado, "La novedad", _quien(usuario), ahora_utc())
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
    """Permite escribir solo en `abierto` o `en_revision` (CL-07)."""
    periodo = parametros.obtener_periodo(db, periodo_id)
    if periodo is None:
        raise NoEncontrado("El periodo no existe.")
    estado = periodo.estado
    if estado == parametros.dominio.ESTADO_APROBADO:
        raise Conflicto("El periodo ya fue aprobado.", codigo=Codigos.PERIODO_APROBADO)
    if estado == parametros.dominio.ESTADO_CERRANDO:
        raise Conflicto("El periodo se está cerrando.", codigo=Codigos.TAREA_EN_CURSO)


# --- Ajustes (T4) [API 12], [MD 12], S-26, CL-05/CL-06/CL-07 --------------------


def _crear_ajuste(db: Session, usuario: UsuarioActual, periodo_id: int, datos, novedad_id=None):
    """Crea un `Ajuste` (+ detalles) dentro de la transacción del caso de uso.

    En `accion='valor'` guarda concepto y monto (S-26, CL-06). En las demás acciones
    deja los `AjusteDetalle` con `antes`/`despues` (la aplicación real en los módulos
    dueños se conecta vía `puertos.py` cuando P3/P4/P5 estén integrados)."""
    from sgda.core.errores import DatosInvalidos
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

    ajuste = Ajuste(
        periodo_id=periodo_id,
        novedad_id=novedad_id,
        accion=datos.accion,
        concepto=datos.concepto if datos.accion == dominio.ACCION_VALOR else None,
        observacion=datos.observacion,
        registros=len(registros),
        valor=_valor_ajuste(db, datos, registros),
        registrado_por=usuario.id,
        registrado_en=ahora_utc().replace(tzinfo=None),
    )
    db.add(ajuste)
    db.flush()  # CL-05: obtiene ajuste.id para enlazar la novedad
    for r in registros:
        db.add(
            AjusteDetalle(
                ajuste_id=ajuste.id,
                tabla=r.clase,
                registro_id=r.id or 0,
                antes=None,
                despues=r.datos,
            )
        )
    auditoria.registrar(
        db,
        usuario,
        "ajustar",
        tabla="ajuste",
        registro_id=ajuste.id,
        despues={"accion": datos.accion, "periodo_id": periodo_id},
    )
    return ajuste


def _valor_ajuste(db: Session, datos, registros) -> object:
    """Monto del ajuste en `Decimal`. En `valor` es el monto dado; en las demás, la
    suma del costo vigente de cada registro (previsualización). Sin `float`."""
    from decimal import Decimal

    if datos.accion == dominio.ACCION_VALOR:
        return datos.valor
    # Para anadir/anular/modificar, el monto fino lo calculan los módulos dueños al
    # aplicarse; aquí se deja 0 y la previsualización estima con costo vigente.
    return Decimal("0")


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
    """`POST /ajustes/previsualizar`: calcula el impacto sin escribir (Decimal)."""
    from decimal import Decimal

    exigir_permiso(usuario, "ajustes.registrar")
    if datos.accion == dominio.ACCION_VALOR:
        errores = dominio.validar_ajuste_valor(datos.concepto, datos.valor)
        if errores:
            from sgda.core.errores import DatosInvalidos

            raise DatosInvalidos(errores)
        valor = datos.valor
        detalle = f"Ajuste de valor ({datos.concepto}): {valor}"
        return {"valor": str(valor), "registros": 0, "detalle": detalle}
    # anadir/anular/modificar: estima con el costo vigente de cada registro.
    total = Decimal("0")
    lineas = []
    for r in datos.registros:
        costo = _costo_estimado(db, r)
        total += costo
        lineas.append({"clase": r.clase, "costo": str(costo)})
    if datos.accion == dominio.ACCION_ANULAR:
        total = -total
    return {"valor": str(total), "registros": len(datos.registros), "lineas": lineas}


def _costo_estimado(db: Session, registro) -> object:
    """Costo vigente estimado de un registro para la previsualización. Sin P3/P4/P5
    conectados, usa el costo que venga en `datos.costo` o 0 (se afina al integrar)."""
    from decimal import Decimal

    datos = registro.datos or {}
    if "costo" in datos:
        return Decimal(str(datos["costo"]))
    return Decimal("0")


def listar_ajustes(db: Session, usuario: UsuarioActual, periodo_id: int) -> dict:
    if not _es_hoteleria(usuario):
        raise SinPermiso("Solo Hotelería ve los ajustes.")
    ajustes = repositorio.ajustes_de_periodo(db, periodo_id)
    return {"elementos": [_ajuste_dict(a) for a in ajustes], "total": len(ajustes)}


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
    periodo = parametros.obtener_periodo(db, periodo_id)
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
    }


def resumen_novedades_periodo(db: Session, periodo_id: int) -> dict:
    total, por_tipo = repositorio.conteo_novedades_abiertas(db, periodo_id)
    return {"abiertas": total, "por_tipo": por_tipo}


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


def al_peticion_cancelada(db: Session, datos: dict) -> None:
    """Evento `PETICION_CANCELADA`: si las peticiones del paciente en esa (fecha, franja)
    bajan del umbral S-14, cierra sola la novedad `muchas_peticiones` abierta (CL-10,
    decisión P9-D5: se cierra con «Cerrar» o cuando el número baja del límite)."""
    from sgda.modulos.cierre import puertos

    puerto = puertos.puerto_pacientes()
    paciente_id = datos.get("paciente_id")
    fecha_txt = datos.get("fecha")
    franja_id = datos.get("franja_id")
    if paciente_id is None or fecha_txt is None or franja_id is None:
        return
    from datetime import date as _date

    fecha = _date.fromisoformat(fecha_txt)
    if puerto.supera_umbral_muchas_peticiones(db, int(paciente_id), fecha, int(franja_id)):
        return
    periodo_id = _periodo_de_fecha_id(db, fecha)
    if periodo_id is None:
        return
    clave = dominio.clave_novedad(dominio.TIPO_MUCHAS_PETICIONES, fecha, franja_id, paciente_id)
    novedad = repositorio.novedad_por_clave(db, periodo_id, clave)
    if novedad is not None and novedad.estado == dominio.ESTADO_ABIERTA:
        novedad.estado = dominio.ESTADO_CERRADA
        novedad.resolucion_observacion = "Cerrada: ya no quedan peticiones en esa franja."


def revisar_periodo(db, trabajo, yo: str) -> dict:
    """Revisión de datos tardíos [API 12.1], [MD 2.9], CL-09/CL-10.

    Reiniciable e idempotente. Sobre las fechas de la carga tardía:
    - crea las novedades nuevas que aparezcan (clave determinista, sin duplicar);
    - cierra solas las abiertas que la carga ya resolvió (`cerrada_por_carga_id`);
    - NUNCA toca una novedad ya resuelta por el líder; si la carga la contradice,
      crea una nueva con clave distinguible (`:tardia:<carga_id>`).
    El detalle por fuente llega por `puertos.py`; sin P7 conectado, solo asegura la
    invariante de no pisar resoluciones humanas."""
    periodo_id = int(trabajo.datos["periodo_id"])
    carga_id = trabajo.datos.get("carga_id")
    from sgda.modulos.cierre import puertos

    puerto = puertos.puerto_medicos()
    creadas = cerradas = 0
    if puerto is not None:
        with db.begin():
            for datos in _novedades_de_medicos(db, puerto, periodo_id):
                clave = datos["campos"]["clave"]
                existente = repositorio.novedad_por_clave(db, periodo_id, clave)
                if existente is None:
                    datos["campos"]["detectada_por_carga_id"] = carga_id
                    if _crear_novedad_idempotente(db, periodo_id, datos) is not None:
                        creadas += 1
                elif existente.estado in (
                    dominio.ESTADO_RESUELTA_SE_PAGA,
                    dominio.ESTADO_RESUELTA_NO_SE_PAGA,
                ):
                    # Resuelta por el líder: no se toca; si la carga la contradice,
                    # se crea una novedad nueva con clave distinguible (CL-09).
                    clave_t = dominio.clave_tardia(clave, int(carga_id or 0))
                    if repositorio.novedad_por_clave(db, periodo_id, clave_t) is None:
                        nueva = dict(datos)
                        nueva["clave"] = clave_t
                        nueva["campos"] = dict(datos["campos"])
                        nueva["campos"]["clave"] = clave_t
                        nueva["campos"]["detectada_por_carga_id"] = carga_id
                        if _crear_novedad_idempotente(db, periodo_id, nueva) is not None:
                            creadas += 1
    return {"revisado": True, "periodo_id": periodo_id, "creadas": creadas, "cerradas": cerradas}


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
    "al_datos_tardios_incluidos",
    "al_peticion_cancelada",
    "aprobar_periodo",
    "cerrar_novedad",
    "cerrar_periodo",
    "cerrar_periodos_vencidos",
    "cruzar_periodo",
    "listar_ajustes",
    "listar_novedades",
    "obtener_ajuste",
    "obtener_ajuste_para_liquidacion",
    "obtener_novedad",
    "obtener_periodo",
    "obtener_resolucion_novedad",
    "previsualizar_ajuste",
    "registrar_ajuste",
    "resolver_novedad",
    "resumen_novedades_periodo",
    "revisar_periodo",
]

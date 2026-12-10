"""Despacho y envíos (P5) [API 9]. Un caso de uso por transacción [LT 7.2].

Orden de bloqueo fijo [LT 7.4]: periodo (`exigir_periodo_abierto`) → versión
(`bloquear_version_para_envio`) → elementos (lo bloquea P3 y P4 por id, en orden).
Todas las validaciones van antes de escribir: un solo elemento que no cuadre deja el
envío completo sin crear (CL-07).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from sgda.core import eventos
from sgda.core.concurrencia import mensaje_conflicto
from sgda.core.db import caso_de_uso
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado
from sgda.core.modelos import EventoPendiente
from sgda.core.paginacion import paginar
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import a_iso_utc, ahora_utc, fecha_local
from sgda.modulos.acceso import servicio as acceso
from sgda.modulos.auditoria import servicio as auditoria
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.peticiones import servicio as peticiones
from sgda.modulos.programacion import servicio as programacion

from . import dominio, repositorio
from .dominio import FranjaEnvio
from .esquemas import EnvioIndividual, EnvioNuevo, EnvioSeccion, MarcaEntregaNueva
from .modelos import Envio

TABLA = "envio"
PERMISO_CONFIRMAR = "envios.confirmar"
PERMISO_MARCAR = "entregas.marcar"
PROGRAMADA = "programada"
REGISTRADA = "registrada"
ENVIADA = "enviada"
MARCAS = ("no_elaborada", "no_entregada")


def _sin_zona(instante: datetime) -> datetime:
    """Los instantes se guardan en UTC sin zona [MD 1]."""
    return instante.astimezone(UTC).replace(tzinfo=None) if instante.tzinfo else instante


def _nombre(db: Session, usuario_id: int | None) -> str | None:
    if usuario_id is None:
        return None
    resumen = acceso.obtener_usuarios_resumen(db, [usuario_id]).get(usuario_id)
    return resumen["nombre_completo"] if resumen else None


def _quien_cuando(db: Session, envio: Envio) -> tuple[str, datetime]:
    return _nombre(db, envio.confirmado_por) or "otra persona", envio.confirmado_en


def _franjas(db: Session, fecha: date) -> list[FranjaEnvio]:
    return dominio.franjas_desde_parametros(parametros.obtener_franjas_del_dia(db, fecha), fecha)


def _franja(franjas: list[FranjaEnvio], franja_id: int) -> FranjaEnvio:
    for franja in franjas:
        if franja.id == franja_id:
            return franja
    raise DatosInvalidos({"franja_id": "La franja no existe ese día."})


def _tardio(
    db: Session, fecha: date, franja: FranjaEnvio, franjas: list[FranjaEnvio], ahora: datetime
) -> bool:
    """S-15: `tardio` o `409 envio_vencido`, según el límite de la franja (CL-03)."""
    limite = _limite(db, fecha, franja, franjas, _franjas(db, fecha + timedelta(days=1)))
    return dominio.evaluar_oportunidad_envio(ahora, franja, limite)


def _limite(
    db: Session,
    fecha: date,
    franja: FranjaEnvio,
    franjas: list[FranjaEnvio],
    siguiente_dia: list[FranjaEnvio],
) -> FranjaEnvio:
    """Límite de envío tardío de una franja (S-15, CL-03). Lo usan `_tardio` y la tarea."""
    normales = [f for f in franjas if f.tipo == dominio.FRANJA_NORMAL]
    primera_manana = min(
        (f for f in siguiente_dia if f.tipo == dominio.FRANJA_NORMAL),
        key=lambda f: f.inicio,
        default=None,
    )
    return dominio.limite_envio(franja, normales, primera_manana)


def _ya_enviado(db: Session, que: str, envio_id: int) -> Conflicto:
    envio = repositorio.envio_por_id(db, envio_id)
    if envio is None:  # no debería pasar: el id viene de un envío existente
        return Conflicto(f"{que} ya fue enviada.", Codigos.YA_ENVIADO)
    quien, cuando = _quien_cuando(db, envio)
    return Conflicto(mensaje_conflicto(que, quien, cuando, accion="enviada"), Codigos.YA_ENVIADO)


def _ya_marcado(
    db: Session, que: str, marca: str, usuario_id: int | None, cuando: datetime | None
) -> Conflicto:
    texto = f"{que} ya fue marcada como {marca.replace('_', ' ')}."
    if usuario_id is not None and cuando is not None:
        texto = mensaje_conflicto(
            que, _nombre(db, usuario_id) or "otra persona", cuando,
            accion=f"marcada como {marca.replace('_', ' ')}",
        )  # fmt: skip
    return Conflicto(texto, Codigos.YA_ENVIADO)


def _dieta_pendiente(db: Session, dieta: dict, que: str) -> None:
    estado = dieta["estado"]
    if estado == PROGRAMADA:
        return
    if estado in MARCAS:
        raise _ya_marcado(db, que, estado, dieta["marcada_por"], dieta["marcada_en"])
    if dieta["envio_id"] is not None:
        raise _ya_enviado(db, que, dieta["envio_id"])
    raise Conflicto(f"{que} ya no está programada.", Codigos.OPERACION_NO_PERMITIDA)


def _peticion_pendiente(db: Session, peticion: dict) -> None:
    estado = peticion["estado"]
    if estado == REGISTRADA:
        return
    que = "Esta petición"
    if estado in MARCAS:
        raise _ya_marcado(db, que, estado, peticion["marcada_por"], peticion["marcada_en"])
    if peticion["envio_id"] is not None:
        raise _ya_enviado(db, que, peticion["envio_id"])
    raise Conflicto("La petición ya no está registrada.", Codigos.OPERACION_NO_PERMITIDA)


def _mismo_envio(fecha: date, franja_id: int, datos: EnvioIndividual) -> None:
    if fecha != datos.fecha or franja_id != datos.franja_id:
        raise DatosInvalidos(
            {"elementos": "Todos los elementos deben ser de la misma fecha y franja del envío."}
        )


def _plan_seccion(db: Session, datos: EnvioSeccion) -> dict:
    base = programacion.elementos_de_seccion_para_envio(
        db, datos.fecha, datos.franja_id, datos.seccion_id
    )
    dieta_por_id = {d["id"]: d for d in base["dietas"]}
    dietas = [d for d in base["dietas"] if d["estado"] == PROGRAMADA and not d["sin_servicio"]]
    observaciones = [
        o
        for o in base["observaciones"]
        if o["estado"] == PROGRAMADA and dieta_por_id[o["dieta_id"]]["estado"] == PROGRAMADA
    ]
    pendientes_peticion = peticiones.peticiones_pendientes_de_envio(
        db, datos.fecha, datos.franja_id, datos.seccion_id
    )
    if not (dietas or observaciones or pendientes_peticion):
        return {"vacio": True}
    servicios = {d["servicio"]["id"] for d in dietas}
    servicios |= {dieta_por_id[o["dieta_id"]]["servicio"]["id"] for o in observaciones}
    servicios |= {p["servicio_id"] for p in pendientes_peticion}
    return {
        "vacio": False,
        "dietas": [d["id"] for d in dietas],
        "observaciones": [o["id"] for o in observaciones],
        "peticiones": [p["id"] for p in pendientes_peticion],
        "versiones": {d["version_id"] for d in dietas}
        | {dieta_por_id[o["dieta_id"]]["version_id"] for o in observaciones},
        "servicios": servicios,
        "secciones": {datos.seccion_id},
    }


def _plan_individual(db: Session, datos: EnvioIndividual) -> dict:
    claves = [(e.clase, e.id) for e in datos.elementos]
    if len(set(claves)) != len(claves):
        raise DatosInvalidos({"elementos": "Hay elementos repetidos en el envío."})
    dieta_ids = [e.id for e in datos.elementos if e.clase == "dieta"]
    observacion_ids = [e.id for e in datos.elementos if e.clase == "observacion"]
    peticion_ids = [e.id for e in datos.elementos if e.clase == "peticion"]

    base = programacion.elementos_por_ids_para_envio(db, dieta_ids, observacion_ids)
    dietas = {d["id"]: d for d in base["dietas"]}
    observaciones = {o["id"]: o for o in base["observaciones"]}
    peticiones_por_id = peticiones.estado_para_envio(db, peticion_ids)
    if (
        any(i not in dietas for i in dieta_ids)
        or any(i not in observaciones for i in observacion_ids)
        or any(i not in peticiones_por_id for i in peticion_ids)
    ):
        raise NoEncontrado("Alguno de los elementos no existe.")

    servicios: set[int] = set()
    secciones: set[int] = set()
    versiones: set[int] = set()
    for i in dieta_ids:
        d = dietas[i]
        _mismo_envio(d["fecha"], d["franja_id"], datos)
        if d["sin_servicio"]:  # S-33: nada vía oral no se envía ni se marca (CL-08)
            raise DatosInvalidos({"elementos": "«Nada vía oral» no se envía ni se marca."})
        _dieta_pendiente(db, d, "Esta dieta")
        servicios.add(d["servicio"]["id"])
        secciones.add(d["seccion"]["id"])
        versiones.add(d["version_id"])
    for i in observacion_ids:
        o = observaciones[i]
        d = dietas[o["dieta_id"]]
        _mismo_envio(d["fecha"], d["franja_id"], datos)
        if d["estado"] != PROGRAMADA:
            raise Conflicto(
                "La dieta de esta observación ya no está programada.",
                Codigos.OPERACION_NO_PERMITIDA,
            )
        if o["estado"] != PROGRAMADA:
            if o["estado"] in MARCAS:
                raise _ya_marcado(
                    db, "Esta observación", o["estado"], o["marcada_por"], o["marcada_en"]
                )
            if o["envio_id"] is not None:
                raise _ya_enviado(db, "Esta observación", o["envio_id"])
            raise Conflicto("La observación ya no está programada.", Codigos.OPERACION_NO_PERMITIDA)
        servicios.add(d["servicio"]["id"])
        secciones.add(d["seccion"]["id"])
        versiones.add(d["version_id"])
    for i in peticion_ids:
        p = peticiones_por_id[i]
        _mismo_envio(p["fecha"], p["franja_id"], datos)
        _peticion_pendiente(db, p)
        servicios.add(p["servicio_id"])
        secciones.add(p["seccion_id"])

    if len(servicios) > 1:  # D1: un envío individual es de un solo piso
        raise DatosInvalidos({"elementos": "Un envío individual debe ser de un solo piso."})
    return {
        "vacio": False,
        "dietas": dieta_ids,
        "observaciones": observacion_ids,
        "peticiones": peticion_ids,
        "versiones": versiones,
        "servicios": servicios,
        "secciones": secciones,
    }


def _sin_pendientes_en_seccion(db: Session, datos: EnvioSeccion) -> Conflicto:
    """CL-01: nada pendiente en la sección; el 409 dice quién confirmó el último envío."""
    ultimo = repositorio.ultimo_envio_de_seccion(db, datos.fecha, datos.franja_id, datos.seccion_id)
    if ultimo is None:
        return Conflicto("No queda nada pendiente de envío en esta sección.", Codigos.YA_ENVIADO)
    quien, cuando = _quien_cuando(db, ultimo)
    return Conflicto(
        mensaje_conflicto("Esta sección", quien, cuando, accion="confirmada"), Codigos.YA_ENVIADO
    )


def _exigir_version(version: dict | None, franja: FranjaEnvio, plan: dict) -> None:
    """CL-02: con dietas u observaciones, la versión tiene que ser definitiva y vigente."""
    if not (plan["dietas"] or plan["observaciones"]):
        return
    dominio.exigir_version_definitiva(version, franja.nombre, franja.corte)
    if plan["versiones"] != {version["id"]}:
        raise Conflicto(
            "Esa lista ya no es la vigente; recarga Por despachar.",
            Codigos.VERSION_NO_VIGENTE,
        )


def _respuesta(
    db: Session,
    envio: Envio,
    franja: FranjaEnvio,
    version: dict | None,
    plan: dict,
    usuario: UsuarioActual,
) -> dict:
    return {
        "id": envio.id,
        "modo": envio.modo,
        "fecha": envio.fecha.isoformat(),
        "franja": {"id": franja.id, "nombre": franja.nombre},
        "servicio": {
            "id": envio.servicio_id,
            "nombre": programacion.nombre_de_servicio(db, envio.servicio_id),
        },
        "seccion": (
            programacion.resumen_de_seccion(db, envio.seccion_id) if envio.seccion_id else None
        ),
        "version": _version_salida(version, plan),
        "elementos": {
            "dietas": len(plan["dietas"]),
            "observaciones": len(plan["observaciones"]),
            "peticiones": len(plan["peticiones"]),
        },
        "tardio": envio.tardio,
        "confirmado_por": {"id": usuario.id, "nombre": _nombre(db, usuario.id)},
        "confirmado_en": a_iso_utc(envio.confirmado_en),
    }


def _version_salida(version: dict | None, plan: dict) -> dict | None:
    if version is None or not plan["versiones"]:
        return None
    return {"id": version["id"], "numero": version["numero"]}


@caso_de_uso
def confirmar(
    db: Session, usuario: UsuarioActual, datos: EnvioNuevo, ahora: datetime | None = None
) -> dict:
    """`POST /envios` [API 9]: confirma lo pendiente de una sección o elementos concretos."""
    exigir_permiso(usuario, PERMISO_CONFIRMAR)
    ahora = ahora or ahora_utc()

    parametros.exigir_periodo_abierto(db, datos.fecha)  # periodo (CL-09)
    franjas = _franjas(db, datos.fecha)
    franja = _franja(franjas, datos.franja_id)
    version = programacion.obtener_version_definitiva(db, datos.fecha, franja.id)
    if version is not None:
        programacion.bloquear_version_para_envio(db, version["id"])  # versión
    tardio = _tardio(db, datos.fecha, franja, franjas, ahora)  # S-15 y CL-03

    if isinstance(datos, EnvioSeccion):
        plan = _plan_seccion(db, datos)
        if plan["vacio"]:
            raise _sin_pendientes_en_seccion(db, datos)
    else:
        plan = _plan_individual(db, datos)
    _exigir_version(version, franja, plan)

    total = len(plan["dietas"]) + len(plan["observaciones"]) + len(plan["peticiones"])
    if len(plan["servicios"]) != 1:
        raise DatosInvalidos({"elementos": "No hay un piso único para este envío."})
    envio = repositorio.crear_envio(
        db,
        fecha=datos.fecha,
        franja_id=franja.id,
        servicio_id=next(iter(plan["servicios"])),
        seccion_id=next(iter(plan["secciones"])) if len(plan["secciones"]) == 1 else None,
        modo=datos.modo,
        version_id=version["id"] if plan["versiones"] and version else None,
        origen="sistema",
        fila_carga_id=None,
        elementos=total,
        tardio=tardio,
        confirmado_por=usuario.id,
        confirmado_en=_sin_zona(ahora),
    )
    if plan["dietas"] or plan["observaciones"]:
        programacion.marcar_enviadas(db, envio.id, plan["dietas"], plan["observaciones"])
    if plan["peticiones"]:
        peticiones.marcar_enviadas(db, plan["peticiones"], envio.id)

    auditoria.registrar(
        db,
        usuario,
        "confirmar",
        tabla=TABLA,
        registro_id=envio.id,
        despues={"modo": datos.modo, "elementos": total, "tardio": tardio},
    )
    eventos.publicar(
        db,
        eventos.Evento.ENVIO_CONFIRMADO,
        {
            "envio_id": envio.id,
            "fecha": datos.fecha.isoformat(),
            "franja_id": franja.id,
            "tardio": tardio,
        },
        ahora=ahora,
    )
    return _respuesta(db, envio, franja, version, plan, usuario)


TABLA_POR_CLASE = {
    "dieta": "dieta_programada",
    "observacion": "observacion_dieta",
    "peticion": "peticion_extra",
}


def _elemento_para_marca(db: Session, datos: MarcaEntregaNueva) -> dict:
    """Estado, ubicación y versión del elemento, sin bloquear (P3 y P4 bloquean al marcar)."""
    if datos.clase == "peticion":
        peticion = peticiones.estado_para_envio(db, [datos.id]).get(datos.id)
        if peticion is None:
            raise NoEncontrado("El elemento no existe.")
        return {
            "estado": peticion["estado"],
            "fecha": peticion["fecha"],
            "franja_id": peticion["franja_id"],
            "seccion_id": peticion["seccion_id"],
            "version_id": None,
            "sin_servicio": False,
        }
    base = programacion.elementos_por_ids_para_envio(
        db,
        [datos.id] if datos.clase == "dieta" else [],
        [datos.id] if datos.clase == "observacion" else [],
    )
    if datos.clase == "dieta":
        dieta = next((d for d in base["dietas"] if d["id"] == datos.id), None)
        if dieta is None:
            raise NoEncontrado("El elemento no existe.")
        return {
            "estado": dieta["estado"],
            "fecha": dieta["fecha"],
            "franja_id": dieta["franja_id"],
            "seccion_id": dieta["seccion"]["id"],
            "version_id": dieta["version_id"],
            "sin_servicio": dieta["sin_servicio"],
        }
    observacion = next((o for o in base["observaciones"] if o["id"] == datos.id), None)
    if observacion is None:
        raise NoEncontrado("El elemento no existe.")
    dieta = next(d for d in base["dietas"] if d["id"] == observacion["dieta_id"])
    return {
        "estado": observacion["estado"],
        "fecha": dieta["fecha"],
        "franja_id": dieta["franja_id"],
        "seccion_id": dieta["seccion"]["id"],
        "version_id": dieta["version_id"],
        "sin_servicio": False,
    }


@caso_de_uso
def marcar_entrega(
    db: Session, usuario: UsuarioActual, datos: MarcaEntregaNueva, ahora: datetime | None = None
) -> dict:
    """`POST /marcas-entrega` [API 9]: no elaborada (antes de enviar) o no entregada (después)."""
    exigir_permiso(usuario, PERMISO_MARCAR)
    ahora = ahora or ahora_utc()
    elemento = _elemento_para_marca(db, datos)
    if elemento["sin_servicio"]:  # S-33: nada vía oral no se envía ni se marca
        raise DatosInvalidos({"elementos": "«Nada vía oral» no se envía ni se marca."})

    parametros.exigir_periodo_abierto(db, elemento["fecha"])  # periodo (CL-09)
    if elemento["version_id"] is not None:
        programacion.bloquear_version_para_envio(db, elemento["version_id"])  # versión
    dominio.validar_marca_entrega(datos.marca, elemento["estado"], datos.justificacion)  # CL-05

    if datos.clase == "peticion":
        peticiones.marcar_entrega(db, datos.id, datos.marca, usuario, datos.justificacion, ahora)
    else:
        programacion.marcar_entrega(
            db,
            datos.marca,
            [datos.id] if datos.clase == "dieta" else [],
            [datos.id] if datos.clase == "observacion" else [],
            usuario.id,
            datos.justificacion,
            ahora,
        )
    auditoria.registrar(
        db,
        usuario,
        "marcar_entrega",
        tabla=TABLA_POR_CLASE[datos.clase],
        registro_id=datos.id,
        antes={"estado": elemento["estado"]},
        despues={"estado": datos.marca},
    )
    eventos.publicar(
        db,
        eventos.Evento.ENTREGA_MARCADA,
        {
            f"{datos.clase}_id": datos.id,
            "fecha": elemento["fecha"].isoformat(),
            "franja_id": elemento["franja_id"],
            "seccion_id": elemento["seccion_id"],
            "no_elaborada": datos.marca == "no_elaborada",
        },
        ahora=ahora,
    )
    return {
        "clase": datos.clase,
        "id": datos.id,
        "estado": datos.marca,
        "marcada_por": {"id": usuario.id, "nombre": _nombre(db, usuario.id)},
        "marcada_en": a_iso_utc(ahora),
    }


# --- Consultas (T3a) y servicios que P8 espera -----------------------------------------

PERMISO_CONSULTAR = "envios.consultar"


def _nombres(db: Session, ids: list[int | None]) -> dict[int, str]:
    validos = [i for i in ids if i is not None]
    if not validos:
        return {}
    resumen = acceso.obtener_usuarios_resumen(db, validos)
    return {uid: r["nombre_completo"] for uid, r in resumen.items()}


def _lugares(db: Session, envios: list[Envio]) -> dict:
    """Nombres de franja, piso y sección de una página de envíos (para la lista y el detalle)."""
    return {
        "franjas": {
            f: parametros.obtener_franja(db, f).nombre for f in {e.franja_id for e in envios}
        },
        "servicios": {
            s: programacion.nombre_de_servicio(db, s) for s in {e.servicio_id for e in envios}
        },
        "secciones": {
            s: programacion.resumen_de_seccion(db, s)
            for s in {e.seccion_id for e in envios if e.seccion_id is not None}
        },
    }


def _resumen_envio(envio: Envio, nombres: dict[int, str], lugares: dict) -> dict:
    seccion = lugares["secciones"].get(envio.seccion_id) if envio.seccion_id else None
    return {
        "id": envio.id,
        "fecha": envio.fecha.isoformat(),
        "franja": {"id": envio.franja_id, "nombre": lugares["franjas"].get(envio.franja_id)},
        "servicio": {
            "id": envio.servicio_id,
            "nombre": lugares["servicios"].get(envio.servicio_id),
        },
        "seccion": seccion,
        "franja_id": envio.franja_id,
        "servicio_id": envio.servicio_id,
        "seccion_id": envio.seccion_id,
        "modo": envio.modo,
        "origen": envio.origen,
        "tardio": envio.tardio,
        "elementos": envio.elementos,
        "confirmado_por": {
            "id": envio.confirmado_por,
            "nombre": nombres.get(envio.confirmado_por),
        },
        "confirmado_en": a_iso_utc(envio.confirmado_en),
    }


def listar(db: Session, usuario: UsuarioActual, filtros) -> dict:
    """`GET /envios` [API 9]: historial con lista blanca de filtros. Lo usa también P8 con
    su propio objeto de filtros (mismos nombres de atributo)."""
    exigir_permiso(usuario, PERMISO_CONSULTAR)
    secciones_q = (
        programacion.secciones_que_coinciden(db, filtros.q) if getattr(filtros, "q", None) else None
    )
    pagina = paginar(db, repositorio.consulta_listado(filtros, secciones_q), filtros)
    nombres = _nombres(db, [e.confirmado_por for e in pagina.elementos])
    lugares = _lugares(db, pagina.elementos)
    return {
        "elementos": [_resumen_envio(e, nombres, lugares) for e in pagina.elementos],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def detalle(db: Session, usuario: UsuarioActual, envio_id: int) -> dict:
    """`GET /envios/{id}` [API 9]: elementos que incluye, quién y cuándo, si fue tardío."""
    exigir_permiso(usuario, PERMISO_CONSULTAR)
    envio = repositorio.envio_por_id(db, envio_id)
    if envio is None:
        raise NoEncontrado("El envío no existe.")
    elementos = programacion.elementos_de_envio(db, envio.id)
    nombres = _nombres(db, [envio.confirmado_por])
    resumen = _resumen_envio(envio, nombres, _lugares(db, [envio]))
    return {
        **resumen,
        "servicio": {
            "id": envio.servicio_id,
            "nombre": programacion.nombre_de_servicio(db, envio.servicio_id),
        },
        "seccion": (
            programacion.resumen_de_seccion(db, envio.seccion_id) if envio.seccion_id else None
        ),
        "version": {"id": envio.version_id} if envio.version_id else None,
        "elementos": {
            "dietas": elementos["dietas"],
            "observaciones": elementos["observaciones"],
            "peticiones": peticiones.peticiones_de_envio(db, envio.id),
        },
        "fila_carga_id": envio.fila_carga_id,
    }


def envio_registrado(
    db: Session,
    *,
    fecha: date,
    franja_id: int,
    seccion_id: int,
    paciente_id: int | None,
) -> bool:
    """Contrato con P8 (PC-02, `ya_registrado`): con paciente, ¿hay una dieta suya enviada
    en la franja, o una petición suya? Sin paciente, ¿hay un envío de la sección en esa franja?"""
    if paciente_id is not None:
        return programacion.hay_dieta_enviada(
            db, fecha, franja_id, paciente_id
        ) or peticiones.hay_peticion_enviada(db, fecha, franja_id, paciente_id)
    return repositorio.ultimo_envio_de_seccion(db, fecha, franja_id, seccion_id) is not None


def crear_envio_contingencia(
    db: Session,
    *,
    fecha: date,
    franja_id: int,
    seccion_id: int,
    paciente_id: int | None,
    enviado_en: datetime,
    usuario_id: int,
    fila_carga_id: int,
) -> int:
    """Contrato con P8 (PC-02): registra un envío que el contratista anotó en papel.

    Marca como enviado lo que estaba pendiente de la sección (o del paciente), igual que
    un envío normal, con `origen = 'contingencia'` y `tardio = True` [API 9]. No exige
    periodo abierto: PC-02 también se sube con el periodo en revisión."""
    # Periodo (F-P5-1): PC-02 también se sube con el periodo en revisión, pero no con el
    # periodo aprobado ni mientras el cierre corre. Se bloquea igual que P2 (FOR SHARE).
    periodos = parametros.bloquear_periodos_en_rango(db, fecha, fecha)
    estado_periodo = periodos[0].estado if periodos else None
    if estado_periodo == "aprobado":
        raise Conflicto(
            "El periodo ya está aprobado; el envío de contingencia no se puede registrar.",
            Codigos.PERIODO_APROBADO,
        )
    if estado_periodo == "cerrando":
        raise Conflicto(
            "El periodo se está cerrando; el envío de contingencia se registra cuando termine.",
            Codigos.TAREA_EN_CURSO,
        )
    servicio_id = programacion.servicio_de_seccion(db, seccion_id)
    if servicio_id is None:
        raise NoEncontrado("La sección no existe.")
    base = programacion.elementos_de_seccion_para_envio(db, fecha, franja_id, seccion_id)
    dieta_por_id = {d["id"]: d for d in base["dietas"]}

    def del_paciente(paciente: int) -> bool:
        return paciente_id is None or paciente == paciente_id

    dietas = [
        d["id"]
        for d in base["dietas"]
        if d["estado"] == PROGRAMADA and not d["sin_servicio"] and del_paciente(d["paciente_id"])
    ]
    observaciones = [
        o["id"]
        for o in base["observaciones"]
        if o["estado"] == PROGRAMADA
        and dieta_por_id[o["dieta_id"]]["estado"] == PROGRAMADA
        and del_paciente(dieta_por_id[o["dieta_id"]]["paciente_id"])
    ]
    peticiones_ids = [
        p["id"]
        for p in peticiones.peticiones_pendientes_de_envio(db, fecha, franja_id, seccion_id)
        if del_paciente(p["paciente_id"])
    ]
    versiones = {dieta_por_id[i]["version_id"] for i in dietas}
    total = len(dietas) + len(observaciones) + len(peticiones_ids)
    envio = repositorio.crear_envio(
        db,
        fecha=fecha,
        franja_id=franja_id,
        servicio_id=servicio_id,
        seccion_id=seccion_id,
        modo="individual" if paciente_id is not None else "seccion",
        version_id=next(iter(versiones)) if len(versiones) == 1 else None,
        origen="contingencia",
        fila_carga_id=fila_carga_id,
        elementos=total,
        tardio=True,
        confirmado_por=usuario_id,
        confirmado_en=_sin_zona(enviado_en),
    )
    if dietas or observaciones:
        programacion.marcar_enviadas(db, envio.id, dietas, observaciones)
    if peticiones_ids:
        peticiones.marcar_enviadas(db, peticiones_ids, envio.id)
    auditoria.registrar(
        db,
        SimpleNamespace(id=usuario_id),
        "confirmar",
        tabla=TABLA,
        registro_id=envio.id,
        despues={"modo": envio.modo, "origen": "contingencia", "elementos": total},
    )
    eventos.publicar(
        db,
        eventos.Evento.ENVIO_CONFIRMADO,
        {"envio_id": envio.id, "fecha": fecha.isoformat(), "franja_id": franja_id, "tardio": True},
        ahora=enviado_en,
    )
    return envio.id


# --- Tarea de límites, enriquecedor, liquidación y resumen (T3b) -----------------------

# Supuesto S-45 [SUP]: ventana de la tarea [CL-10]. Solo cuentan las franjas cuyo límite
# venció en estas últimas horas. Una ejecución repetida no vuelve a publicar lo mismo
# (ver `_limite_ya_publicado`).
VENTANA_REVISION = timedelta(hours=2)


def envios_de_dietas(db: Session, dieta_ids: list[int]) -> dict[int, dict]:
    """Enriquecedor de P3 (`enriquecedor_envios`): `{dieta_id: envío}` de cada dieta enviada."""
    base = programacion.elementos_por_ids_para_envio(db, dieta_ids, [])
    envio_ids = {d["envio_id"] for d in base["dietas"] if d["envio_id"]}
    por_id = {e.id: e for e in repositorio.envios_por_ids(db, envio_ids)}
    return {
        d["id"]: {
            "id": d["envio_id"],
            "tardio": por_id[d["envio_id"]].tardio,
            "confirmado_en": a_iso_utc(por_id[d["envio_id"]].confirmado_en),
        }
        for d in base["dietas"]
        if d["envio_id"] in por_id
    }


def _secciones_con_pendientes(db: Session, fecha: date, franja_id: int) -> list[int]:
    """Secciones con algo por enviar ni marcar en una franja (S-33: nada vía oral no cuenta)."""
    pendientes = peticiones.peticiones_pendientes_de_envio(db, fecha, franja_id)
    candidatas = set(programacion.secciones_con_dietas_de_franja(db, fecha, franja_id))
    candidatas |= {p["seccion_id"] for p in pendientes}
    con_pendientes = []
    for seccion_id in sorted(candidatas):
        base = programacion.elementos_de_seccion_para_envio(db, fecha, franja_id, seccion_id)
        dieta_por_id = {d["id"]: d for d in base["dietas"]}
        hay = (
            any(d["estado"] == PROGRAMADA and not d["sin_servicio"] for d in base["dietas"])
            or any(
                o["estado"] == PROGRAMADA and dieta_por_id[o["dieta_id"]]["estado"] == PROGRAMADA
                for o in base["observaciones"]
            )
            or any(p["seccion_id"] == seccion_id for p in pendientes)
        )
        if hay:
            con_pendientes.append(seccion_id)
    return con_pendientes


def _limite_ya_publicado(
    db: Session, ahora: datetime, fecha: date, franja_id: int, seccion_id: int
) -> bool:
    """¿Ya hay un `limite_envio_pasado` de esta sección y franja? La tarea corre cada minuto
    dentro de su ventana; sin esta comprobación cada sección generaría ~120 eventos (F-P5-2).
    Los eventos no se borran, así que la comprobación aguanta los reintentos."""
    datos = {"fecha": fecha.isoformat(), "franja_id": franja_id, "seccion_id": seccion_id}
    desde = ahora.replace(tzinfo=None) - timedelta(days=3)
    filas = db.scalars(
        select(EventoPendiente).where(
            EventoPendiente.nombre == eventos.Evento.LIMITE_ENVIO_PASADO,
            EventoPendiente.creado_en >= desde,
        )
    )
    return any(f.datos == datos for f in filas)


def revisar_limites_envio(db: Session, ahora: datetime) -> int:
    """Tarea `revisar_limites_envio` (TP-04, CL-10): cuando empieza el límite de una franja,
    publica `LIMITE_ENVIO_PASADO` por cada sección con algo sin enviar ni marcar. Devuelve
    cuántos eventos publicó. Cierre deduplica por (periodo, clave) en el consumidor."""
    publicados = 0
    hoy = fecha_local(ahora)
    for fecha in (hoy - timedelta(days=1), hoy):
        franjas = _franjas(db, fecha)
        siguiente = _franjas(db, fecha + timedelta(days=1))
        for franja in franjas:
            limite = _limite(db, fecha, franja, franjas, siguiente)
            if not (limite.inicio <= ahora < limite.inicio + VENTANA_REVISION):
                continue
            for seccion_id in _secciones_con_pendientes(db, fecha, franja.id):
                if _limite_ya_publicado(db, ahora, fecha, franja.id, seccion_id):
                    continue
                eventos.publicar(
                    db,
                    eventos.Evento.LIMITE_ENVIO_PASADO,
                    {"fecha": fecha.isoformat(), "franja_id": franja.id, "seccion_id": seccion_id},
                    ahora=ahora,
                )
                publicados += 1
    return publicados


def obtener_envio_para_liquidacion(db: Session, envio_id: int) -> dict:
    """Contrato con P10 (`liquidacion`): lo que se paga de un envío (ids y ubicación)."""
    envio = repositorio.envio_por_id(db, envio_id)
    if envio is None:
        raise NoEncontrado("El envío no existe.")
    elementos = programacion.elementos_de_envio(db, envio.id)
    return {
        "id": envio.id,
        "fecha": envio.fecha.isoformat(),
        "franja_id": envio.franja_id,
        "servicio_id": envio.servicio_id,
        "seccion_id": envio.seccion_id,
        "origen": envio.origen,
        "tardio": envio.tardio,
        "confirmado_en": a_iso_utc(envio.confirmado_en),
        "dietas": elementos["dietas"],
        "observaciones": elementos["observaciones"],
        "peticiones": peticiones.peticiones_de_envio(db, envio.id),
    }


def resumen_envios_periodo(db: Session, desde: date, hasta: date) -> dict:
    """Contrato con P9 y P11: métricas de envíos de un rango de fechas de servicio."""
    total = repositorio.resumen_del_rango(db, desde, hasta)
    envios_n = total["envios"]
    return {
        **total,
        "porcentaje_tardios": round(100 * total["tardios"] / envios_n, 1) if envios_n else 0.0,
    }


# --- H-b (T5): quién confirmó o marcó, para los 409 `ya_enviado` de P4 ----------------


def _texto_envio(
    db: Session, que: str, envio_id, marcada_por, marcada_en, estado: str
) -> str | None:
    if envio_id is not None:
        envio = repositorio.envio_por_id(db, envio_id)
        if envio is None:
            return None
        quien, cuando = _quien_cuando(db, envio)
        return mensaje_conflicto(que, quien, cuando, accion="enviada")
    if estado in MARCAS and marcada_por is not None and marcada_en is not None:
        return mensaje_conflicto(
            que,
            _nombre(db, marcada_por) or "otra persona",
            marcada_en,
            accion=f"marcada como {estado.replace('_', ' ')}",
        )
    return None


def describir_envio(db: Session, tipo: str, elemento_id: int) -> str | None:
    """Gancho de P4 (y de P3, si se registra): el texto del 409 `ya_enviado` con quién y
    cuándo. Devuelve `None` si el elemento no tiene envío ni marca."""
    if tipo == "peticion":
        peticion = peticiones.estado_para_envio(db, [elemento_id]).get(elemento_id)
        if peticion is None:
            return None
        return _texto_envio(
            db,
            "Esta petición",
            peticion["envio_id"],
            peticion["marcada_por"],
            peticion["marcada_en"],
            peticion["estado"],
        )
    base = programacion.elementos_por_ids_para_envio(db, [elemento_id], [])
    dieta = next((d for d in base["dietas"] if d["id"] == elemento_id), None)
    if dieta is None:
        return None
    return _texto_envio(
        db,
        "Esta dieta",
        dieta["envio_id"],
        dieta["marcada_por"],
        dieta["marcada_en"],
        dieta["estado"],
    )


# --- Ajustes de P9 (cierre) sobre envíos [API 12], [MD 12] --------------------------------


def _elementos_de_envio(db: Session, envio_id: int) -> dict:
    ids = programacion.elementos_de_envio(db, envio_id)
    return {**ids, "peticiones": peticiones.peticiones_de_envio(db, envio_id)}


def aplicar_ajuste_envio(
    db: Session,
    *,
    accion: str,
    usuario_id: int,
    envio_id: int | None = None,
    datos: dict | None = None,
) -> dict:
    """Contrato con P9 (`POST /ajustes`): aplica un ajuste del líder de hotelería sobre un
    envío en la transacción del llamador.

    - «Añadir»: registra el envío que faltó y marca enviado lo pendiente de la sección
      (igual que una contingencia de envíos), con `confirmado_en` del ajuste.
    - «Anular»: sin `DELETE` [LT 9.1]: sus dietas, observaciones y peticiones vuelven a
      pendientes y el envío queda con 0 elementos (decisión P9-D6: `envio` no tiene estado).
    - «Modificar»: cambia `confirmado_en` (la hora en que se envió).

    Devuelve los elementos que cambiaron para que `cierre` calcule el valor del ajuste."""
    from sgda.core.concurrencia import bloquear

    autor = SimpleNamespace(id=usuario_id)
    if accion == "anadir":
        d = datos or {}
        faltan = [
            c for c in ("fecha", "franja_id", "seccion_id", "confirmado_en") if d.get(c) is None
        ]
        if faltan:
            raise DatosInvalidos({"registros": f"Faltan datos del envío: {', '.join(faltan)}."})
        enviado_en = datetime.fromisoformat(str(d["confirmado_en"]).replace("Z", "+00:00"))
        nuevo_id = crear_envio_contingencia(
            db,
            fecha=date.fromisoformat(str(d["fecha"])),
            franja_id=int(d["franja_id"]),
            seccion_id=int(d["seccion_id"]),
            paciente_id=d.get("paciente_id"),
            enviado_en=enviado_en,
            usuario_id=usuario_id,
            fila_carga_id=None,
        )
        envio = repositorio.envio_por_id(db, nuevo_id)
        return {
            "tabla": TABLA,
            "registro_id": nuevo_id,
            "antes": None,
            "despues": {"elementos": envio.elementos},
            "elementos_enviados": _elementos_de_envio(db, nuevo_id),
            "elementos_liberados": None,
        }
    if envio_id is None:
        raise DatosInvalidos({"registros": "Indica el id del envío."})
    envio = bloquear(db, Envio, envio_id)
    parametros.validar_fecha_no_en_periodo_aprobado(db, envio.fecha)
    if accion == "anular":
        if envio.elementos == 0:
            raise Conflicto("El envío ya está anulado.", Codigos.YA_EXISTE)
        antes = {"elementos": envio.elementos}
        liberados = _elementos_de_envio(db, envio.id)
        programacion.liberar_envio(db, envio.id)
        peticiones.liberar_envio(db, envio.id)
        envio.elementos = 0
        despues = {"elementos": 0}
    elif accion == "modificar":
        nuevo = (datos or {}).get("confirmado_en")
        if nuevo is None:
            raise DatosInvalidos({"registros": "Indica la hora nueva del envío (confirmado_en)."})
        antes = {"confirmado_en": a_iso_utc(envio.confirmado_en)}
        envio.confirmado_en = _sin_zona(datetime.fromisoformat(str(nuevo).replace("Z", "+00:00")))
        despues = {"confirmado_en": a_iso_utc(envio.confirmado_en)}
        liberados = None
    else:
        raise DatosInvalidos({"accion": "La acción debe ser anadir, anular o modificar."})
    db.flush()
    auditoria.registrar(
        db, autor, "ajustar", tabla=TABLA, registro_id=envio.id, antes=antes, despues=despues
    )
    return {
        "tabla": TABLA,
        "registro_id": envio.id,
        "antes": antes,
        "despues": despues,
        "elementos_enviados": None,
        "elementos_liberados": liberados,
    }


def fecha_de_envio(db: Session, envio_id: int) -> date:
    """Fecha de servicio de un envío (P9 valida que un ajuste sea de su periodo)."""
    envio = repositorio.envio_por_id(db, envio_id)
    if envio is None:
        raise NoEncontrado("El envío no existe.")
    return envio.fecha


def valor_base_de_envio(db: Session, envio_id: int) -> dict:
    """Ids de lo que incluye un envío (P9 previsualiza anularlo)."""
    return _elementos_de_envio(db, envio_id)


def envios_para_reporte(db: Session, desde: date, hasta: date) -> list[dict]:
    """Envíos de `[desde, hasta]` sin datos personales, con nombres de servicio y franja
    y el límite de la franja en UTC sin zona (solo lectura, P11)."""
    from sqlalchemy import select

    filas = list(
        db.scalars(
            select(Envio)
            .where(Envio.fecha.between(desde, hasta))
            .order_by(Envio.fecha.asc(), Envio.id.asc())
        )
    )
    if not filas:
        return []
    servicios = {
        s.id: s.nombre for area in programacion.listar_servicios(db).areas for s in area.servicios
    }
    franjas_meta = parametros.obtener_franjas_por_ids(db, {e.franja_id for e in filas})
    cache_franjas: dict[date, list[FranjaEnvio]] = {}

    def _franjas_dia(dia: date) -> list[FranjaEnvio]:
        if dia not in cache_franjas:
            cache_franjas[dia] = _franjas(db, dia)
        return cache_franjas[dia]

    salida = []
    for e in filas:
        del_dia = _franjas_dia(e.fecha)
        franja = next((f for f in del_dia if f.id == e.franja_id), None)
        limite_en = _sin_zona(franja.fin) if franja is not None else None
        salida.append(
            {
                "id": e.id,
                "fecha": e.fecha,
                "franja_id": e.franja_id,
                "servicio_id": e.servicio_id,
                "limite_en": limite_en,
                "confirmado_en": e.confirmado_en,
                "servicio_nombre": servicios.get(e.servicio_id),
                "franja_nombre": (franjas_meta.get(e.franja_id) or {}).get("nombre"),
            }
        )
    return salida


def entregas_fallidas_para_reporte(db: Session, desde: date, hasta: date) -> list[dict]:
    """Conteo agrupado de entregas marcadas `no_elaborada` / `no_entregada` en `[desde, hasta]`
    (solo lectura, P11)."""
    from collections import Counter

    conteo: Counter[tuple[date, int, int, str]] = Counter()
    for p in peticiones.peticiones_para_reporte(db, desde, hasta):
        if p["estado"] in ("no_elaborada", "no_entregada"):
            conteo[(p["fecha"], p["franja_id"], p["servicio_id"], p["estado"])] += p["cantidad"]
    return [
        {
            "fecha": fecha,
            "franja_id": franja_id,
            "servicio_id": servicio_id,
            "estado": estado,
            "cantidad": cantidad,
        }
        for (fecha, franja_id, servicio_id, estado), cantidad in sorted(conteo.items())
    ]

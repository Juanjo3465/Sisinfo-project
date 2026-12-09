"""Ayudas de las pruebas de `peticiones` (T3–T5) sobre la fixture `entorno`."""

from __future__ import annotations

import itertools
from datetime import date

from sqlalchemy import select

from sgda.core.modelos import EventoPendiente
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.envios.modelos import Envio
from sgda.modulos.parametros.modelos import MenuDieta, Periodo
from sgda.modulos.peticiones.modelos import PeticionExtra

from .conftest import DIA, bog

_claves = itertools.count(1)


def clave() -> str:
    return f"clave-t345-{next(_claves):06d}"


def cuerpo(e, item="GEL", tipo="franja", franja="Almuerzo", **extra) -> dict:
    datos = {
        "paciente_id": e.paciente_id,
        "menu_dieta_id": e.items[item],
        "cantidad": 1,
        "entrega_tipo": tipo,
    }
    if tipo == "franja":
        datos["franja_id"] = e.franjas[franja]
    datos.update(extra)
    return datos


def crear(e, usuario="dsuarez", **kw) -> dict:
    r = e.post(usuario, cuerpo(e, **kw))
    assert r.status_code == 201, r.text
    return r.json()


def patch(e, usuario, peticion_id, datos):
    cliente, csrf = e.cliente(usuario)
    return cliente.patch(
        f"/peticiones-extra/{peticion_id}", json=datos, headers={"X-CSRF-Token": csrf}
    )


def accion(e, usuario_o_cliente, peticion_id, nombre, llave="auto"):
    cliente, csrf = (
        e.cliente(usuario_o_cliente) if isinstance(usuario_o_cliente, str) else usuario_o_cliente
    )
    encabezados = {"X-CSRF-Token": csrf}
    if llave is not None:
        encabezados["Idempotency-Key"] = clave() if llave == "auto" else llave
    return cliente.post(f"/peticiones-extra/{peticion_id}/{nombre}", headers=encabezados)


def get(e, usuario, ruta="", **params):
    cliente, _ = e.cliente(usuario)
    return cliente.get(f"/peticiones-extra{ruta}", params=params)


def forzar(e, peticion_id, **campos) -> None:
    """Fija columnas a mano (estados que dan otros módulos: envío, marcas)."""
    with e.fabrica() as db:
        p = db.get(PeticionExtra, peticion_id)
        for k, v in campos.items():
            setattr(p, k, v)
        db.commit()


def leer(e, peticion_id) -> PeticionExtra:
    with e.fabrica() as db:
        p = db.get(PeticionExtra, peticion_id)
        db.expunge(p)
        return p


def bitacora(e, peticion_id, accion_=None) -> list[Bitacora]:
    with e.fabrica() as db:
        consulta = select(Bitacora).where(
            Bitacora.tabla == "peticion_extra", Bitacora.registro_id == peticion_id
        )
        if accion_:
            consulta = consulta.where(Bitacora.accion == accion_)
        return list(db.scalars(consulta.order_by(Bitacora.id)))


def eventos(e, nombre) -> list[dict]:
    with e.fabrica() as db:
        return [
            ev.datos
            for ev in db.scalars(
                select(EventoPendiente)
                .where(EventoPendiente.nombre == nombre)
                .order_by(EventoPendiente.id)
            )
        ]


def insertar_dieta(e, franja="Almuerzo", editable_hasta=None) -> int:
    """Petición de dieta puesta a mano (el registro por API es la parte 2 de T2).
    `editable_hasta` acepta un `datetime` aware para fijar ventanas de edición atípicas."""
    limite = (editable_hasta or bog(11, 30)).replace(tzinfo=None)
    with e.fabrica() as db:
        p = PeticionExtra(
            paciente_id=e.paciente_id, servicio_id=e.servicio_id, seccion_id=e.seccion_id,
            cama_id=e.cama_id, menu_dieta_id=e.items["dieta"], es_dieta=True, cantidad=1,
            fecha=DIA, entrega_tipo="franja", hora_entrega=bog(12).replace(tzinfo=None),
            editable_hasta=limite, franja_id=e.franjas[franja],
            estado="registrada", registrada_por=1, registrada_en=bog(9).replace(tzinfo=None),
        )  # fmt: skip
        db.add(p)
        db.commit()
        return p.id


def insertar_volumen(e, cantidad: int = 200) -> None:
    """Rellena `peticion_extra` para que `EXPLAIN` tenga estadísticas reales (sin volumen,
    el optimizador hace table scan y `key` sale NULL). Todas `cancelada`: las columnas
    generadas `clave_unica`/`clave_cambio_dieta` quedan NULL (CL-12) → sin choques de
    unicidad. Se reparten entre las franjas del día para dar cardinalidad al índice
    `fecha_franja_estado`."""
    franja_ids = list(e.franjas.values())
    with e.fabrica() as db:
        db.add_all(
            [
                PeticionExtra(
                    paciente_id=e.paciente_id, servicio_id=e.servicio_id,
                    seccion_id=e.seccion_id, cama_id=e.cama_id, menu_dieta_id=e.items["GEL"],
                    es_dieta=False, cantidad=1, fecha=DIA, entrega_tipo="franja",
                    hora_entrega=bog(12).replace(tzinfo=None),
                    franja_id=franja_ids[i % len(franja_ids)], estado="cancelada",
                    motivo_cancelacion="usuario", cancelada_por=1,
                    cancelada_en=bog(10).replace(tzinfo=None),
                    registrada_por=1, registrada_en=bog(9).replace(tzinfo=None),
                )
                for i in range(cantidad)
            ]
        )  # fmt: skip
        db.commit()


def crear_envio(e, franja="Almuerzo") -> int:
    with e.fabrica() as db:
        envio = Envio(
            fecha=DIA, franja_id=e.franjas[franja], servicio_id=e.servicio_id, modo="seccion",
            origen="sistema", elementos=1, tardio=False, confirmado_por=1,
            confirmado_en=bog(12).replace(tzinfo=None),
        )  # fmt: skip
        db.add(envio)
        db.commit()
        return envio.id


def periodo(e, desde: date, hasta: date, estado: str) -> None:
    with e.fabrica() as db:
        contrato_id = db.scalar(select(MenuDieta.contrato_id).limit(1))
        db.add(
            Periodo(
                contrato_id=contrato_id, nombre=f"Prueba {desde:%m-%Y}", tipo="mensual",
                desde=desde, hasta=hasta, estado=estado, version=1,
            )
        )  # fmt: skip
        db.commit()


def error(r) -> dict:
    return r.json()["error"]

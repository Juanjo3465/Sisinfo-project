"""Semillas del sistema [LT 13.6], [guía B1 T20].

`python -m sgda.semillas [--grupo core|acceso|todo]`, **idempotente**: correrla dos
veces no cambia nada ni sube `version`. Cada grupo siembra por **clave natural**
(`codigo`, `usuario`, `clave`), no por `id`, y **crea lo que falta sin pisar lo
editado**: puede corregir catálogos fijos (roles, permisos), nunca valores
configurables (p. ej. un `parametro_sistema` que Administración TI cambió).

Cada módulo registra sus semillas en `semillas/<modulo>.py`. B1 trae `core`
(parámetros, tareas) y `acceso` (roles, permisos, usuarios del prototipo). Las
semillas del contrato (franjas, catálogo, impuestos, festivos…) son de P2/P3/P6.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from sgda.core.db import cerrar_lectura

_log = logging.getLogger("sgda.semillas")

# Usuario de sistema (D8): se crea primero, es `creado_por` de lo demás.
ID_SISTEMA = 1


class ErrorSemilla(RuntimeError):
    """Problema al sembrar (dependencia que falta, secreto ausente, etc.)."""


@dataclass
class Contexto:
    db: Session
    entorno: str
    clave_hash: str  # contraseña de desarrollo YA hasheada (nunca en claro ni en el repo)
    con_volumen: bool = False
    tamano_volumen: int = 0
    creados: int = 0  # cuántas filas se crearon (para la entrada de bitácora)


@dataclass
class _Grupo:
    nombre: str
    sembrar: Callable[[Contexto], None]
    depende_de: tuple[str, ...] = ()
    ya_aplicado: Callable[[Session], bool] | None = None


_grupos: dict[str, _Grupo] = {}
_volumen: dict[str, Callable[[Contexto], None]] = {}


def registrar_grupo(
    nombre: str,
    sembrar: Callable[[Contexto], None],
    *,
    depende_de: tuple[str, ...] = (),
    ya_aplicado: Callable[[Session], bool] | None = None,
) -> None:
    _grupos[nombre] = _Grupo(nombre, sembrar, depende_de, ya_aplicado)


def registrar_volumen(grupo: str, funcion: Callable[[Contexto], None]) -> None:
    """Gancho `--volumen`: datos ficticios reproducibles (semilla fija). No corre por
    defecto y nunca usa datos reales [LT 11.5]."""
    _volumen[grupo] = funcion


# --- Helpers de upsert por clave natural ----------------------------------------


def crear_si_falta(
    ctx: Contexto, modelo: type, filtros: dict[str, Any], valores: dict[str, Any]
) -> tuple[Any, bool]:
    """Crea la fila si no existe (por su clave natural, `filtros`). No pisa una
    existente (p. ej. un parámetro editado o un usuario con su contraseña)."""
    obj = ctx.db.execute(select(modelo).filter_by(**filtros)).scalar_one_or_none()
    if obj is not None:
        return obj, False
    obj = modelo(**filtros, **valores)
    ctx.db.add(obj)
    ctx.db.flush()
    ctx.creados += 1
    return obj, True


def corregir_catalogo(
    ctx: Contexto, modelo: type, filtros: dict[str, Any], fijos: dict[str, Any]
) -> Any:
    """Catálogo fijo (roles, permisos): crea si falta; si existe, corrige solo los
    campos fijos que difieran (no toca nada editable). En una re-corrida idéntica no
    escribe nada."""
    obj = ctx.db.execute(select(modelo).filter_by(**filtros)).scalar_one_or_none()
    if obj is None:
        obj = modelo(**filtros, **fijos)
        ctx.db.add(obj)
        ctx.db.flush()
        ctx.creados += 1
        return obj
    for campo, valor in fijos.items():
        if getattr(obj, campo) != valor:
            setattr(obj, campo, valor)
    return obj


# --- Aplicación -----------------------------------------------------------------

_TODOS = (
    "core",
    "acceso",
    "parametros",
    "programacion",
    "convenios",
    "consumos_medicos",
    "peticiones",
    "cierre",
    "liquidacion",
    "reportes",
)


def _ordenar(grupos: list[str]) -> list[str]:
    """Ordena los grupos pedidos respetando dependencias (orden fijo de `_TODOS`)."""
    return [g for g in _TODOS if g in grupos]


def aplicar(ctx: Contexto, grupos: list[str]) -> None:
    pedidos = _ordenar(grupos)
    for nombre in pedidos:
        grupo = _grupos[nombre]
        for dep in grupo.depende_de:
            aplicado = _grupos[dep].ya_aplicado
            if dep not in pedidos and not (aplicado and aplicado(ctx.db)):
                raise ErrorSemilla(
                    f"el grupo {nombre!r} depende de {dep!r}: corre primero "
                    f"`--grupo {dep}` (o `--grupo todo`)."
                )
        cerrar_lectura(ctx.db)
        with ctx.db.begin():
            grupo.sembrar(ctx)
            if ctx.con_volumen and nombre in _volumen:
                _volumen[nombre](ctx)
    if ctx.creados:
        _registrar_en_bitacora(ctx, pedidos)
    _log.info("semillas aplicadas", extra={"grupos": pedidos, "creados": ctx.creados})


def _registrar_en_bitacora(ctx: Contexto, grupos: list[str]) -> None:
    """Una sola entrada «semillas aplicadas» por corrida que creó algo."""
    from types import SimpleNamespace

    from sgda.modulos.auditoria import servicio

    sistema = SimpleNamespace(id=ID_SISTEMA, rol="sistema", ip="")
    with ctx.db.begin():
        servicio.registrar(
            ctx.db,
            sistema,
            "semillas_aplicadas",
            despues={"grupos": grupos, "creados": ctx.creados},
        )


# Registro de los grupos de B1 (al importarse el paquete).
from sgda.semillas import acceso as _acceso  # noqa: E402,F401
from sgda.semillas import cierre as _cierre  # noqa: E402,F401

# Grupos de contrato (P2), convenios/festivos (P6) y consumos médicos (P7).
from sgda.semillas import consumos_medicos as _consumos_medicos  # noqa: E402,F401
from sgda.semillas import convenios as _convenios  # noqa: E402,F401
from sgda.semillas import core as _core  # noqa: E402,F401
from sgda.semillas import envios as _envios  # noqa: E402,F401
from sgda.semillas import liquidacion as _liquidacion  # noqa: E402,F401
from sgda.semillas import parametros as _parametros  # noqa: E402,F401
from sgda.semillas import peticiones as _peticiones  # noqa: E402,F401
from sgda.semillas import programacion as _programacion  # noqa: E402,F401

# Fotos de reportes (P11).
from sgda.semillas import reportes as _reportes  # noqa: E402,F401

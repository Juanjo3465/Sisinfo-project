"""CLI de las semillas: `python -m sgda.semillas [--grupo core|acceso|todo]`
[guía B1 T20]."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from sgda.core.config import ajustes
from sgda.core.db import FabricaSesion
from sgda.core.registro import configurar_registro
from sgda.core.seguridad import hash_contrasena
from sgda.semillas import Contexto, ErrorSemilla, aplicar

_RUTA_SECRETO = Path("/run/secrets/semillas_clave")


def _clave_desarrollo() -> str:
    """Contraseña común de los usuarios de demostración, de un **secreto** (nunca del
    repositorio ni del README). Si falta, se falla (no hay valor por defecto)."""
    if _RUTA_SECRETO.is_file():
        return _RUTA_SECRETO.read_text(encoding="utf-8").strip()
    de_entorno = os.environ.get("SGDA_SEMILLAS_CLAVE")
    if de_entorno:
        return de_entorno
    raise ErrorSemilla(
        "falta el secreto de la contraseña de desarrollo "
        "(/run/secrets/semillas_clave o SGDA_SEMILLAS_CLAVE)."
    )


def principal(argumentos: list[str] | None = None) -> int:
    analizador = argparse.ArgumentParser(prog="python -m sgda.semillas")
    analizador.add_argument(
        "--grupo",
        choices=(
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
            "todo",
        ),
        default="todo",
    )
    analizador.add_argument("--volumen", action="store_true", help="datos ficticios de volumen")
    analizador.add_argument("--tamano", type=int, default=0)
    args = analizador.parse_args(argumentos)
    configurar_registro()

    grupos = (
        [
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
        ]
        if args.grupo == "todo"
        else [args.grupo]
    )
    # La contraseña solo hace falta si se crean usuarios de demostración.
    necesita_clave = "acceso" in grupos and ajustes.entorno != "produccion"

    try:
        clave_hash = hash_contrasena(_clave_desarrollo()) if necesita_clave else "sin-acceso"
        with FabricaSesion() as db:
            ctx = Contexto(
                db=db,
                entorno=ajustes.entorno,
                clave_hash=clave_hash,
                con_volumen=args.volumen,
                tamano_volumen=args.tamano,
            )
            aplicar(ctx, grupos)
    except ErrorSemilla as error:
        logging.getLogger("sgda.semillas").error("%s", error)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(principal())

"""Entorno de Alembic [LT 9.2], [guía B1 T7].

Punto ÚNICO (y exceptuado del import-linter, porque vive fuera de `sgda`) que
importa todos los `modelos.py` para que Alembic vea las 70 tablas. La URL sale de
`SGDA_ALEMBIC_URL` (pruebas/CI) o de `core.config` (producción: usuario
`sgda_migraciones`).
"""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

# --- Importar todos los modelos (registra las tablas en Base.metadata) ---
import sgda.core.modelos  # noqa: E402,F401
import sgda.modulos.acceso.modelos  # noqa: E402,F401
import sgda.modulos.archivos.modelos  # noqa: E402,F401
import sgda.modulos.auditoria.modelos  # noqa: E402,F401
import sgda.modulos.cargas.modelos  # noqa: E402,F401
import sgda.modulos.cierre.modelos  # noqa: E402,F401
import sgda.modulos.consumos_medicos.modelos  # noqa: E402,F401
import sgda.modulos.convenios.modelos  # noqa: E402,F401
import sgda.modulos.envios.modelos  # noqa: E402,F401
import sgda.modulos.liquidacion.modelos  # noqa: E402,F401
import sgda.modulos.parametros.modelos  # noqa: E402,F401
import sgda.modulos.peticiones.modelos  # noqa: E402,F401
import sgda.modulos.programacion.modelos  # noqa: E402,F401
import sgda.modulos.reportes.modelos  # noqa: E402,F401
from sgda.core.config import ajustes
from sgda.core.db import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _url() -> str:
    return os.environ.get("SGDA_ALEMBIC_URL") or ajustes.url_bd


def run_migrations_offline() -> None:
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=False,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    motor = create_engine(_url())
    with motor.connect() as conexion:
        context.configure(connection=conexion, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    motor.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

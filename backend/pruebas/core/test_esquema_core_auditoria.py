"""Verifica la forma de las tablas de `core` y `auditoria` [MD 14].

A nivel de metadata (sin crear las tablas): varias FK apuntan a `usuario`, que se
define en el grupo de `acceso`; la creación y la migración única van al final.
"""

from sqlalchemy import UniqueConstraint
from sqlalchemy.dialects.mysql import BIGINT

import sgda.core.modelos  # noqa: F401 - registra las tablas en Base.metadata
import sgda.modulos.auditoria.modelos  # noqa: F401
from sgda.core.db import Base

TABLAS_ESPERADAS = {
    "parametro_sistema",
    "clave_idempotencia",
    "trabajo",
    "evento_pendiente",
    "latido_trabajador",
    "tarea_programada",
    "bitacora",
}


def test_tablas_registradas_en_metadata():
    assert TABLAS_ESPERADAS <= set(Base.metadata.tables)


def test_parametro_sistema_tiene_version_y_pk_clave():
    tabla = Base.metadata.tables["parametro_sistema"]
    assert "version" in tabla.columns
    assert [c.name for c in tabla.primary_key.columns] == ["clave"]


def test_clave_idempotencia_unica_por_usuario_y_clave():
    tabla = Base.metadata.tables["clave_idempotencia"]
    unicas = {
        tuple(c.name for c in uc.columns)
        for uc in tabla.constraints
        if isinstance(uc, UniqueConstraint)
    }
    assert ("usuario_id", "clave") in unicas


def test_tablas_de_alto_volumen_usan_bigint():
    for nombre in ("trabajo", "evento_pendiente", "bitacora"):
        columna_id = Base.metadata.tables[nombre].c.id
        assert isinstance(columna_id.type, BIGINT)


def test_bitacora_tiene_los_indices_esperados():
    tabla = Base.metadata.tables["bitacora"]
    indices = {tuple(c.name for c in ix.columns) for ix in tabla.indexes}
    assert ("tabla", "registro_id") in indices
    assert ("usuario_id", "en") in indices
    assert ("en",) in indices

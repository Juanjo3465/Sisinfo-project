"""Esquema de `programacion` [MD 7]. A nivel de metadata: varias FK apuntan a
tablas de grupos posteriores (`fila_carga`, `peticion_extra`, `envio`, `carga`),
así que la creación real va en la migración única final (grupo 9).
"""

from __future__ import annotations

from sqlalchemy.dialects.mysql import BIGINT

import sgda.core.modelos  # noqa: F401
import sgda.modulos.acceso.modelos  # noqa: F401
import sgda.modulos.auditoria.modelos  # noqa: F401
import sgda.modulos.parametros.modelos  # noqa: F401
import sgda.modulos.programacion.modelos  # noqa: F401
from sgda.core.db import Base

TABLAS_PROGRAMACION = {
    "area",
    "servicio",
    "seccion",
    "criterio_prioridad",
    "cambio_prioridad",
    "cama",
    "especialidad",
    "area_servicio",
    "equivalencia_texto",
    "paciente",
    "registro_censo",
    "version_programacion",
    "version_carga",
    "dieta_programada",
    "observacion_dieta",
}


def test_tablas_registradas():
    assert TABLAS_PROGRAMACION <= set(Base.metadata.tables)


def test_alto_volumen_usa_bigint():
    for nombre in ("paciente", "registro_censo", "dieta_programada", "observacion_dieta"):
        assert isinstance(Base.metadata.tables[nombre].c.id.type, BIGINT)


def test_dieta_programada_unica_por_version_paciente_registro():
    tabla = Base.metadata.tables["dieta_programada"]
    unicas = {
        tuple(c.name for c in uc.columns)
        for uc in tabla.constraints
        if uc.__class__.__name__ == "UniqueConstraint"
    }
    assert ("version_id", "paciente_id", "registro") in unicas


def test_el_subconjunto_creable_incluye_las_tablas_base(esquema_creable):
    # El subconjunto creable incluye al menos las tablas base; una vez definidos
    # los grupos posteriores (fila_carga, peticion_extra, envio), programacion
    # también entra. El create_all de las 70 se verifica en test_esquema_completo.
    assert "usuario" in esquema_creable
    assert "periodo" in esquema_creable

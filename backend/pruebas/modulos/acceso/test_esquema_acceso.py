"""Crea las tablas de core + auditoria + acceso contra MySQL y prueba que las FK
(ON DELETE RESTRICT), los únicos y los CHECK se cumplen [MD 4], [MD 14], [MD 15].

Con `usuario` definido, las FK de `core` (editado_por, usuario_id, creado_por) ya
se resuelven, así que `create_all` funciona.
"""

from __future__ import annotations

from datetime import date, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError

# Registra las tablas en Base.metadata.
import sgda.core.modelos  # noqa: F401
import sgda.modulos.acceso.modelos  # noqa: F401
import sgda.modulos.auditoria.modelos  # noqa: F401
from sgda.core.db import Base
from sgda.modulos.acceso.modelos import Rol, Usuario

TABLAS_ACCESO = {
    "rol",
    "permiso",
    "rol_permiso",
    "usuario_permiso",
    "usuario",
    "sesion",
    "cambio_usuario",
    "enlace_recuperacion",
    "contrasena_anterior",
}


@pytest.fixture
def esquema(motor_mysql):
    Base.metadata.drop_all(motor_mysql)
    Base.metadata.create_all(motor_mysql)
    yield
    Base.metadata.drop_all(motor_mysql)


def _rol(**kw):
    base = {
        "codigo": "nutricion",
        "nombre": "Nutrición",
        "es_lider": False,
        "descripcion": "—",
        "alcance": "Todos los pacientes",
        "pantalla_inicio": "/inicio",
    }
    return Rol(**{**base, **kw})


def _usuario(rol_id: int, **kw):
    base = {
        "usuario": "npardo",
        "nombre_completo": "N. Pardo",
        "documento": "1000001",
        "correo": "npardo@example.test",
        "rol_id": rol_id,
        "estado": "activo",
        "acceso_desde": date(2026, 1, 1),
        "contrasena_hash": "argon2id$...",
        "contrasena_cambiada_en": datetime(2026, 1, 1),
        "debe_cambiar_contrasena": False,
        "creado_en": datetime(2026, 1, 1),
        "version": 1,
    }
    return Usuario(**{**base, **kw})


def test_create_all_crea_las_tablas_de_acceso(esquema):
    assert TABLAS_ACCESO <= set(Base.metadata.tables)


def test_fk_restrict_impide_borrar_un_rol_referenciado(fabrica_sesion_pruebas, esquema):
    with fabrica_sesion_pruebas() as db:
        rol = _rol()
        db.add(rol)
        db.flush()
        db.add(_usuario(rol_id=rol.id))
        db.commit()
        rol_id = rol.id

    with fabrica_sesion_pruebas() as db, pytest.raises(IntegrityError):
        db.execute(text("DELETE FROM rol WHERE id = :i"), {"i": rol_id})
        db.commit()


def test_usuario_unico_por_usuario(fabrica_sesion_pruebas, esquema):
    with fabrica_sesion_pruebas() as db:
        rol = _rol()
        db.add(rol)
        db.flush()
        db.add(_usuario(rol_id=rol.id))
        db.commit()
        rol_id = rol.id

    with fabrica_sesion_pruebas() as db, pytest.raises(IntegrityError):
        db.add(_usuario(rol_id=rol_id, documento="1000002"))  # mismo `usuario`
        db.commit()


def test_check_rechaza_un_estado_no_permitido(fabrica_sesion_pruebas, esquema):
    # MySQL reporta una violación de CHECK como OperationalError (código 3819).
    with fabrica_sesion_pruebas() as db:
        rol = _rol()
        db.add(rol)
        db.flush()
        with pytest.raises(OperationalError):
            db.add(_usuario(rol_id=rol.id, estado="invalido"))
            db.commit()

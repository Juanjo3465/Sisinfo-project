"""Esquemas de entrada/salida de `acceso` (Pydantic)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from sgda.core.paginacion import FiltrosBase


class LoginEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    usuario: str = Field(min_length=1, max_length=40)
    clave: str = Field(min_length=1, max_length=255)


class RecuperarContrasenaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correo_o_usuario: str = Field(min_length=1, max_length=120)


class RestablecerContrasenaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1, max_length=255)
    contrasena_nueva: str = Field(min_length=1, max_length=255)


class CuentaActualizarEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correo: str = Field(min_length=3, max_length=120)
    telefono: str | None = Field(default=None, max_length=20)
    cargo: str | None = Field(default=None, max_length=80)
    version: int = Field(ge=1)


class CuentaContrasenaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contrasena_actual: str = Field(min_length=1, max_length=255)
    contrasena_nueva: str = Field(min_length=1, max_length=255)


class FiltrosUsuarios(FiltrosBase):
    rol: str | None = Field(default=None, max_length=30)
    estado: Literal["activo", "desactivado"] | None = None
    sin_actividad: int | None = Field(default=None, ge=1, le=3650)


class UsuarioCrearEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    usuario: str = Field(min_length=3, max_length=40)
    nombre_completo: str = Field(min_length=2, max_length=120)
    documento: str = Field(min_length=3, max_length=20)
    correo: str = Field(min_length=3, max_length=120)
    telefono: str | None = Field(default=None, max_length=20)
    cargo: str | None = Field(default=None, max_length=80)
    rol: str = Field(min_length=1, max_length=30)
    dependencia: str | None = Field(default=None, max_length=80)
    acceso_desde: date
    acceso_hasta: date | None = None
    permisos_extra: list[str] = Field(default_factory=list)
    motivo: str = Field(min_length=3, max_length=255)

"""Esquemas de entrada/salida de `acceso` (Pydantic)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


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

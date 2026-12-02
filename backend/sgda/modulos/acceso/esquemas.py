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

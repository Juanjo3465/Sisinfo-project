"""Esquemas de entrada/salida de `acceso` (Pydantic)."""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from sgda.core.paginacion import FiltrosBase, RangoFechas

_PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validar_correo(valor: str) -> str:
    limpio = valor.strip()
    if not _PATRON_CORREO.match(limpio):
        raise ValueError("Ingresa un correo electrónico válido.")
    return limpio


def _strip_si_str(valor: object) -> object:
    return valor.strip() if isinstance(valor, str) else valor


class LoginEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    usuario: str = Field(min_length=1, max_length=40)
    clave: str = Field(min_length=1, max_length=255)


class RecuperarContrasenaEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correo_o_usuario: str = Field(min_length=1, max_length=120)

    @field_validator("correo_o_usuario")
    @classmethod
    def _limpiar_identificador(cls, v: str) -> str:
        limpio = v.strip()
        if not limpio:
            raise ValueError("Ingresa tu usuario o correo electrónico.")
        return limpio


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

    @field_validator("correo")
    @classmethod
    def _validar_correo_cuenta(cls, v: str) -> str:
        return _validar_correo(v)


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

    @field_validator("usuario", "nombre_completo", "documento", "rol", "motivo", mode="before")
    @classmethod
    def _limpiar_campos_crear(cls, v: object) -> object:
        return _strip_si_str(v)

    @field_validator("documento")
    @classmethod
    def _validar_documento(cls, v: str) -> str:
        if "." in v or any(c.isspace() for c in v):
            raise ValueError("El documento no puede contener espacios ni puntos.")
        return v

    @field_validator("correo")
    @classmethod
    def _validar_correo_crear(cls, v: str) -> str:
        return _validar_correo(v)


class UsuarioEditarEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre_completo: str | None = Field(default=None, min_length=2, max_length=120)
    correo: str | None = Field(default=None, min_length=3, max_length=120)
    telefono: str | None = Field(default=None, max_length=20)
    cargo: str | None = Field(default=None, max_length=80)
    dependencia: str | None = Field(default=None, max_length=80)
    rol: str | None = Field(default=None, min_length=1, max_length=30)
    acceso_desde: date | None = None
    acceso_hasta: date | None = None
    limpiar_acceso_hasta: bool = False
    permisos_extra: list[str] | None = None
    version: int = Field(ge=1)
    motivo: str = Field(min_length=3, max_length=255)

    @field_validator("nombre_completo", "rol", "motivo", mode="before")
    @classmethod
    def _limpiar_campos_editar(cls, v: object) -> object:
        return _strip_si_str(v)

    @field_validator("correo")
    @classmethod
    def _validar_correo_editar(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _validar_correo(v)


class MotivoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motivo: str = Field(min_length=3, max_length=255)

    @field_validator("motivo", mode="before")
    @classmethod
    def _limpiar_motivo(cls, v: object) -> object:
        return _strip_si_str(v)


class MotivoOpcionalEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motivo: str = Field(default="Reactivación de cuenta", min_length=3, max_length=255)

    @field_validator("motivo", mode="before")
    @classmethod
    def _limpiar_motivo_opc(cls, v: object) -> object:
        return _strip_si_str(v)


class AdminRestablecerEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    modo: Literal["enlace", "temporal"]
    motivo: str = Field(min_length=3, max_length=255)

    @field_validator("motivo", mode="before")
    @classmethod
    def _limpiar_motivo_res(cls, v: object) -> object:
        return _strip_si_str(v)


class FiltrosCambiosUsuarios(FiltrosBase, RangoFechas):
    accion: (
        Literal[
            "creacion",
            "edicion",
            "cambio_de_rol",
            "cambio_de_permisos",
            "desactivacion",
            "reactivacion",
            "restablecimiento",
        ]
        | None
    ) = None

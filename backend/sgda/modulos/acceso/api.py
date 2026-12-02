"""Rutas de `acceso`: ingreso mínimo, salida y /auth/me [API 3], [D1]."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from sgda.core.db import caso_de_uso, sesion_bd
from sgda.core.seguridad import (
    CIERRE_SESION,
    UsuarioActual,
    borrar_cookies_sesion,
    notificar_evento_seguridad,
    poner_cookies_sesion,
    usuario_actual,
)
from sgda.modulos.acceso import servicio
from sgda.modulos.acceso.esquemas import (
    LoginEntrada,
    RecuperarContrasenaEntrada,
    RestablecerContrasenaEntrada,
)

router = APIRouter(prefix="/auth", tags=["acceso"])


@router.post("/login")
def login(
    entrada: LoginEntrada,
    request: Request,
    respuesta: Response,
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    ip = request.client.host if request.client else ""

    @caso_de_uso
    def _hacer(db: Session):
        return servicio.autenticar(db, entrada.usuario, entrada.clave, ip)

    usuario, sesion_valor, csrf_valor = _hacer(db)
    poner_cookies_sesion(respuesta, sesion_valor, csrf_valor)
    return {
        "id": usuario.id,
        "usuario": usuario.usuario,
        "debe_cambiar_contrasena": usuario.debe_cambiar_contrasena,
    }


@router.post("/logout")
def logout(
    respuesta: Response,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        servicio.cerrar_sesion(db, usuario.sesion_id)

    _hacer(db)
    # Se registra FUERA de la transacción (ya cerrada): el hook escribe en su propia
    # sesión y un reintento por deadlock del caso de uso no lo duplicaría.
    notificar_evento_seguridad(usuario, CIERRE_SESION, ip=usuario.ip)
    borrar_cookies_sesion(respuesta)
    return {"ok": True}


@router.get("/me")
def me(usuario: Annotated[UsuarioActual, Depends(usuario_actual)]) -> dict:
    return servicio.datos_me(usuario)


@router.post("/recuperar-contrasena", status_code=202)
def recuperar_contrasena(
    entrada: RecuperarContrasenaEntrada,
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        servicio.solicitar_recuperacion(db, entrada.correo_o_usuario)

    _hacer(db)
    return {"mensaje": "Si la cuenta existe, enviamos un enlace al correo registrado."}


@router.post("/restablecer-contrasena")
def restablecer_contrasena(
    entrada: RestablecerContrasenaEntrada,
    request: Request,
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    ip = request.client.host if request.client else ""

    @caso_de_uso
    def _hacer(db: Session):
        servicio.restablecer_contrasena(db, entrada.token, entrada.contrasena_nueva, ip=ip)

    _hacer(db)
    return {"ok": True}

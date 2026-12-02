"""Rutas de `acceso`: autenticación, recuperación y Mi cuenta [API 3], [guía P1]."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from sgda.core.db import caso_de_uso, sesion_bd
from sgda.core.idempotencia import con_idempotencia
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
    CuentaActualizarEntrada,
    CuentaContrasenaEntrada,
    FiltrosUsuarios,
    LoginEntrada,
    RecuperarContrasenaEntrada,
    RestablecerContrasenaEntrada,
    UsuarioCrearEntrada,
)

router_auth = APIRouter(prefix="/auth", tags=["acceso"])
router_cuenta = APIRouter(prefix="/cuenta", tags=["cuenta"])
router_usuarios = APIRouter(prefix="/usuarios", tags=["usuarios"])


@router_auth.post("/login")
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


@router_auth.post("/logout")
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


@router_auth.get("/me")
def me(usuario: Annotated[UsuarioActual, Depends(usuario_actual)]) -> dict:
    return servicio.datos_me(usuario)


@router_auth.post("/recuperar-contrasena", status_code=202)
def recuperar_contrasena(
    entrada: RecuperarContrasenaEntrada,
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        servicio.solicitar_recuperacion(db, entrada.correo_o_usuario)

    _hacer(db)
    return {"mensaje": "Si la cuenta existe, enviamos un enlace al correo registrado."}


@router_auth.post("/restablecer-contrasena")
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


@router_cuenta.get("")
def obtener_cuenta(
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.obtener_cuenta(db, usuario)


@router_cuenta.patch("")
def actualizar_cuenta(
    entrada: CuentaActualizarEntrada,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.actualizar_cuenta(
            db,
            usuario,
            correo=entrada.correo,
            telefono=entrada.telefono,
            cargo=entrada.cargo,
            version=entrada.version,
        )

    return _hacer(db)


@router_cuenta.patch("/contrasena")
def cambiar_contrasena(
    entrada: CuentaContrasenaEntrada,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        servicio.cambiar_contrasena_propia(
            db,
            usuario,
            contrasena_actual=entrada.contrasena_actual,
            contrasena_nueva=entrada.contrasena_nueva,
        )

    _hacer(db)
    return {"ok": True}


@router_usuarios.get("")
def listar_usuarios(
    filtros: Annotated[FiltrosUsuarios, Query()],
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.listar_usuarios(db, usuario, filtros)


@router_usuarios.get("/{usuario_id}")
def obtener_usuario(
    usuario_id: int,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.obtener_usuario_detalle(db, usuario, usuario_id)


@router_usuarios.post("", status_code=201)
@con_idempotencia
def crear_usuario(
    entrada: UsuarioCrearEntrada,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session):
        return servicio.crear_usuario(db, usuario, entrada)

    return _hacer(db)


router = APIRouter()
router.include_router(router_auth)
router.include_router(router_cuenta)
router.include_router(router_usuarios)

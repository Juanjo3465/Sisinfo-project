"""Manejadores de eventos de `acceso` (envío de correos en segundo plano) [API 17], [D1]."""

from __future__ import annotations

import secrets
from datetime import timedelta

from sgda.core import eventos
from sgda.core.config import ajustes
from sgda.core.eventos import Evento
from sgda.core.seguridad import hash_contrasena, hash_token
from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso import dominio, repositorio
from sgda.modulos.acceso.correo import correo_servicio
from sgda.modulos.acceso.dominio import MINUTOS_VIGENCIA_ENLACE


def _generar_enlace_recuperacion(db, usuario_id: int) -> str:
    momento = ahora_utc().replace(tzinfo=None)
    repositorio.invalidar_enlaces_activos_usuario(db, usuario_id, momento)
    token_plano = secrets.token_urlsafe(32)
    repositorio.crear_enlace_recuperacion(
        db,
        usuario_id=usuario_id,
        token_hash=hash_token(token_plano),
        creado_en=momento,
        vence_en=momento + timedelta(minutes=MINUTOS_VIGENCIA_ENLACE),
    )
    return token_plano


@eventos.al(Evento.CONTRASENA_SOLICITADA)
def enviar_correo_recuperacion(db, datos: dict) -> None:
    usuario = repositorio.obtener_usuario_por_id_bloqueado(db, datos["usuario_id"])
    if usuario is None:
        return
    if datos.get("es_temporal"):
        clave_temp = dominio.generar_contrasena_temporal()
        momento = ahora_utc().replace(tzinfo=None)
        usuario.contrasena_hash = hash_contrasena(clave_temp)
        usuario.contrasena_cambiada_en = momento
        usuario.debe_cambiar_contrasena = True
        cuerpo = (
            f"Hola {usuario.nombre_completo},\n\n"
            "Administración TI restableció tu contraseña en el SGDA.\n"
            f"Tu contraseña temporal (debes cambiarla al ingresar): {clave_temp}\n"
        )
        correo_servicio.enviar(
            destinatario=usuario.correo,
            asunto="SGDA · Contraseña temporal",
            cuerpo=cuerpo,
        )
        return
    token_plano = _generar_enlace_recuperacion(db, usuario.id)
    base = ajustes.origen_publico.rstrip("/")
    enlace = f"{base}/restablecer-contrasena?token={token_plano}"
    cuerpo = (
        f"Hola {usuario.nombre_completo},\n\n"
        "Recibimos una solicitud para restablecer tu contraseña en el SGDA.\n"
        f"Usa el siguiente enlace (válido por 30 minutos):\n{enlace}\n\n"
        "Si no solicitaste este cambio, ignora este mensaje."
    )
    correo_servicio.enviar(
        destinatario=usuario.correo,
        asunto="SGDA · Restablecer contraseña",
        cuerpo=cuerpo,
    )


@eventos.al(Evento.USUARIO_CREADO)
def enviar_correo_bienvenida(db, datos: dict) -> None:
    usuario = repositorio.obtener_usuario_por_id(db, datos["usuario_id"])
    if usuario is None:
        return
    token_plano = _generar_enlace_recuperacion(db, usuario.id)
    base = ajustes.origen_publico.rstrip("/")
    enlace = f"{base}/restablecer-contrasena?token={token_plano}"
    cuerpo = (
        f"Hola {usuario.nombre_completo},\n\n"
        f"Se creó tu cuenta en el SGDA (usuario: {usuario.usuario}).\n"
        "Activa tu contraseña inicial en el siguiente enlace "
        f"(válido por 30 minutos):\n{enlace}\n"
    )
    correo_servicio.enviar(
        destinatario=usuario.correo,
        asunto="SGDA · Creación de usuario",
        cuerpo=cuerpo,
    )

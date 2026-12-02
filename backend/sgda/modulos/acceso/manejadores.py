"""Manejadores de eventos de `acceso` (envío de correos en segundo plano) [API 17], [D1]."""

from __future__ import annotations

from sgda.core import eventos
from sgda.core.config import ajustes
from sgda.core.eventos import Evento
from sgda.modulos.acceso import repositorio, servicio
from sgda.modulos.acceso.correo import correo_servicio


@eventos.al(Evento.CONTRASENA_SOLICITADA)
def enviar_correo_recuperacion(db, datos: dict) -> None:
    usuario = repositorio.obtener_usuario_por_id(db, datos["usuario_id"])
    if usuario is None:
        return
    if datos.get("es_temporal"):
        clave_temp = servicio.consumir_clave_temporal_pendiente(usuario.id)
        cuerpo = (
            f"Hola {usuario.nombre_completo},\n\n"
            "Administración TI restableció tu contraseña en el SGDA.\n"
            + (
                f"Tu contraseña temporal (debes cambiarla al ingresar): {clave_temp}\n"
                if clave_temp
                else "Usa la contraseña temporal asignada y cámbiala al ingresar.\n"
            )
        )
        correo_servicio.enviar(
            destinatario=usuario.correo,
            asunto="SGDA · Contraseña temporal",
            cuerpo=cuerpo,
        )
        return
    enlace_id = datos.get("enlace_id")
    token_plano = (
        servicio.consumir_token_enlace_pendiente(enlace_id) if enlace_id is not None else None
    )
    base = ajustes.origen_publico.rstrip("/")
    if token_plano:
        enlace = f"{base}/restablecer-contrasena?token={token_plano}"
        cuerpo = (
            f"Hola {usuario.nombre_completo},\n\n"
            "Recibimos una solicitud para restablecer tu contraseña en el SGDA.\n"
            f"Usa el siguiente enlace (válido por 30 minutos):\n{enlace}\n\n"
            "Si no solicitaste este cambio, ignora este mensaje."
        )
    else:
        cuerpo = (
            f"Hola {usuario.nombre_completo},\n\n"
            "Recibimos una solicitud para restablecer tu contraseña en el SGDA."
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
    enlace_id = datos.get("enlace_id")
    token_plano = (
        servicio.consumir_token_enlace_pendiente(enlace_id) if enlace_id is not None else None
    )
    base = ajustes.origen_publico.rstrip("/")
    if token_plano:
        enlace = f"{base}/restablecer-contrasena?token={token_plano}"
        cuerpo = (
            f"Hola {usuario.nombre_completo},\n\n"
            f"Se creó tu cuenta en el SGDA (usuario: {usuario.usuario}).\n"
            "Activa tu contraseña inicial en el siguiente enlace "
            f"(válido por 30 minutos):\n{enlace}\n"
        )
    else:
        cuerpo = (
            f"Hola {usuario.nombre_completo},\n\n"
            f"Se creó tu cuenta en el SGDA (usuario: {usuario.usuario}).\n"
            "Usa la opción 'Recuperar contraseña' en la pantalla de ingreso si necesitas "
            "definir tu contraseña."
        )
    correo_servicio.enviar(
        destinatario=usuario.correo,
        asunto="SGDA · Creación de usuario",
        cuerpo=cuerpo,
    )

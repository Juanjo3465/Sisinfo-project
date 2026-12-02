"""Adaptador de envío de correo para `acceso` [D1], [API 17].

- Si `SMTP_HOST` está vacío (desarrollo/CI): guarda los correos en un buzón en memoria
  (`buzon_pruebas`) sin escribir tokens ni direcciones en logs.
- Si `SMTP_HOST` está configurado: envía por SMTP leyendo la contraseña desde
  `/run/secrets/correo_saliente`.
"""

from __future__ import annotations

import os
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path

from sgda.core.config import ajustes

_RUTA_SECRETO_CORREO = Path("/run/secrets/correo_saliente")


@dataclass(frozen=True)
class MensajeCorreo:
    destinatario: str
    asunto: str
    cuerpo: str


class CorreoServicio:
    def __init__(self) -> None:
        self.buzon_pruebas: list[MensajeCorreo] = []

    def limpiar_buzon(self) -> None:
        self.buzon_pruebas.clear()

    def enviar(self, destinatario: str, asunto: str, cuerpo: str) -> None:
        smtp_host = os.environ.get("SMTP_HOST", "").strip()
        if not smtp_host:
            self.buzon_pruebas.append(
                MensajeCorreo(destinatario=destinatario, asunto=asunto, cuerpo=cuerpo)
            )
            return

        smtp_puerto = int(os.environ.get("SMTP_PORT", "587"))
        smtp_usuario = os.environ.get("SMTP_USUARIO", "").strip()
        remitente = os.environ.get("SMTP_REMITENTE", "no-responder@sgda.local").strip()
        clave = (
            _RUTA_SECRETO_CORREO.read_text(encoding="utf-8").strip()
            if _RUTA_SECRETO_CORREO.is_file()
            else ""
        )

        msg = EmailMessage()
        msg["Subject"] = asunto
        msg["From"] = remitente
        msg["To"] = destinatario
        msg.set_content(cuerpo)

        with smtplib.SMTP(smtp_host, smtp_puerto, timeout=10) as servidor:
            if not ajustes.es_desarrollo:
                servidor.starttls()
            if smtp_usuario and clave:
                servidor.login(smtp_usuario, clave)
            servidor.send_message(msg)


correo_servicio = CorreoServicio()

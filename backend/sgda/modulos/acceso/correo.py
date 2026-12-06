"""Adaptador de envío de correo para `acceso` [D1], [API 17].

- Si `ajustes.smtp_host` está vacío (desarrollo/CI): guarda los correos en un buzón en
  memoria (`buzon_pruebas`) para pytest y, si `ajustes.smtp_buzon_archivo` está definido,
  los registra en ese archivo para inspección manual en dev (nunca en logs de aplicación).
- Si `ajustes.smtp_host` está configurado: envía por SMTP leyendo la contraseña desde
  `ajustes.correo_saliente` (`/run/secrets/correo_saliente`).
"""

from __future__ import annotations

import json
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path

from sgda.core.config import ajustes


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

    def _escribir_buzon_archivo(self, ruta: str, mensaje: MensajeCorreo) -> None:
        destino = Path(ruta)
        destino.parent.mkdir(parents=True, exist_ok=True)
        linea = json.dumps(
            {
                "destinatario": mensaje.destinatario,
                "asunto": mensaje.asunto,
                "cuerpo": mensaje.cuerpo,
            },
            ensure_ascii=False,
        )
        with destino.open("a", encoding="utf-8") as archivo:
            archivo.write(linea + "\n")

    def enviar(self, destinatario: str, asunto: str, cuerpo: str) -> None:
        smtp_host = ajustes.smtp_host.strip()
        if not smtp_host:
            mensaje = MensajeCorreo(destinatario=destinatario, asunto=asunto, cuerpo=cuerpo)
            self.buzon_pruebas.append(mensaje)
            ruta_archivo = ajustes.smtp_buzon_archivo.strip()
            if ruta_archivo:
                self._escribir_buzon_archivo(ruta_archivo, mensaje)
            return

        smtp_usuario = ajustes.smtp_usuario.strip()
        remitente = ajustes.smtp_remitente.strip() or "no-responder@sgda.local"
        clave = ajustes.correo_saliente.strip()

        msg = EmailMessage()
        msg["Subject"] = asunto
        msg["From"] = remitente
        msg["To"] = destinatario
        msg.set_content(cuerpo)

        with smtplib.SMTP(smtp_host, ajustes.smtp_port, timeout=10) as servidor:
            servidor.ehlo()
            if ajustes.smtp_tls:
                servidor.starttls()
                servidor.ehlo()
            if smtp_usuario and clave:
                servidor.login(smtp_usuario, clave)
            servidor.send_message(msg)


correo_servicio = CorreoServicio()

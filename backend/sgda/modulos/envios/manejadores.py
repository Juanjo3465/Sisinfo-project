"""Ganchos de P5 hacia P3: el envío de cada dieta en la lista de programación [API 7].

`sgda.main` importa este submódulo al arrancar; el registro es idempotente."""

from __future__ import annotations

from sgda.modulos.peticiones import servicio as peticiones
from sgda.modulos.programacion import servicio as programacion

from . import servicio

programacion.registrar_enriquecedor_envios(servicio.envios_de_dietas)
peticiones.registrar_descriptor_envio(servicio.describir_envio)

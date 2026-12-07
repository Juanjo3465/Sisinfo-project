"""Manejadores de `cargas` que se registran al arrancar [LT 8.4].

La web y el trabajador importan este archivo solos (`main._cargar_modulos`,
`trabajador.registrar_manejadores`). Importar `trabajos` registra `validar_carga`."""

from __future__ import annotations

from sgda.modulos.archivos import servicio as archivos
from sgda.modulos.cargas import (  # noqa: F401 - registra @manejador("validar_carga")
    servicio,
    trabajos,
)

archivos.registrar_verificador_acceso(archivos.CLASE_CARGA, servicio.puede_descargar_archivo_carga)

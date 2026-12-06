"""Manejadores de `cargas` que se registran al arrancar [LT 8.4].

La web y el trabajador importan este archivo solos (`main._cargar_modulos`,
`trabajador.registrar_manejadores`). Importar `trabajos` registra `validar_carga`."""

from __future__ import annotations

from sgda.modulos.cargas import trabajos  # noqa: F401 - registra @manejador("validar_carga")

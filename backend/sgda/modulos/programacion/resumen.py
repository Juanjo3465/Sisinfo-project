from __future__ import annotations

from sgda.modulos.inicio import servicio as inicio
from sgda.modulos.programacion import servicio

inicio.registrar_resumen("nutricion", servicio.resumen_nutricion)

from __future__ import annotations

from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.programacion import servicio

cargas.registrar_verificador_corte(servicio.corte_ya_paso)

from __future__ import annotations

import re
import unicodedata

from sgda.core.errores import DatosInvalidos

TIPOS_EQUIVALENCIA = ("dieta", "derivacion", "adicional", "franja")
_ESPACIOS = re.compile(r"\s+")


def normalizar_texto(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return _ESPACIOS.sub(" ", sin_tildes).strip().upper()


def validar_destino_equivalencia(
    tipo: str, menu_dieta_id: int | None, franja_id: int | None
) -> None:
    errores: dict[str, str] = {}
    if tipo in ("dieta", "adicional"):
        if menu_dieta_id is None:
            errores["menu_dieta_id"] = "Elige el ítem del catálogo al que corresponde."
        if franja_id is not None:
            errores["franja_id"] = "Solo aplica a las equivalencias de franja."
    elif tipo == "franja":
        if franja_id is None:
            errores["franja_id"] = "Elige la franja a la que corresponde."
        if menu_dieta_id is not None:
            errores["menu_dieta_id"] = "Solo aplica a las dietas y adicionales."
    else:
        if menu_dieta_id is not None:
            errores["menu_dieta_id"] = "Una derivación no se cobra: va sin ítem del catálogo."
        if franja_id is not None:
            errores["franja_id"] = "Solo aplica a las equivalencias de franja."
    if errores:
        raise DatosInvalidos(errores)

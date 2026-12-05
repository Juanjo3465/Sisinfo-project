from __future__ import annotations

import re
import unicodedata
from datetime import datetime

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


_DIGITOS_INICIALES = re.compile(r"^(\d+)")
_NO_ALFANUMERICO = re.compile(r"[^a-z0-9]+")
LARGO_CODIGO_CRITERIO = 30


def piso_desde_codigo(codigo: str) -> int | None:
    encontrado = _DIGITOS_INICIALES.match(codigo.strip())
    return int(encontrado.group(1)) if encontrado else None


def patron_coincide(patron: str, nombre: str) -> bool:
    partes = []
    for caracter in normalizar_texto(patron):
        if caracter == "%":
            partes.append(".*")
        elif caracter == "_":
            partes.append(".")
        else:
            partes.append(re.escape(caracter))
    return re.fullmatch("".join(partes), normalizar_texto(nombre)) is not None


def criterio_para_seccion_nueva(nombre: str, criterios: list) -> int | None:
    for criterio in sorted(criterios, key=lambda c: c.orden):
        if (
            criterio.activo
            and criterio.tipo == "seccion"
            and criterio.patron_nombre
            and patron_coincide(criterio.patron_nombre, nombre)
        ):
            return criterio.id
    return None


def _aplica_por_edad(criterio, edad: int | None) -> bool:
    if edad is None:
        return False
    if criterio.edad_menor_que is not None and edad < criterio.edad_menor_que:
        return True
    return criterio.edad_desde is not None and edad >= criterio.edad_desde


def criterio_aplicable(
    edad: int | None, criterio_de_la_seccion: int | None, criterios: list
) -> tuple[int, int] | None:
    for criterio in sorted(criterios, key=lambda c: c.orden):
        if not criterio.activo:
            continue
        if criterio.tipo == "edad" and _aplica_por_edad(criterio, edad):
            return criterio.orden, criterio.id
        if criterio.tipo == "seccion" and criterio.id == criterio_de_la_seccion:
            return criterio.orden, criterio.id
    return None


def codigo_para_criterio(nombre: str, ocupados: set[str]) -> str:
    base = _NO_ALFANUMERICO.sub("_", normalizar_texto(nombre).lower()).strip("_") or "criterio"
    base = base[:LARGO_CODIGO_CRITERIO]
    codigo, numero = base, 2
    while codigo in ocupados:
        sufijo = f"_{numero}"
        codigo = base[: LARGO_CODIGO_CRITERIO - len(sufijo)] + sufijo
        numero += 1
    return codigo


def validar_nuevo_orden(ids: list[int]) -> None:
    if len(ids) != len(set(ids)):
        raise DatosInvalidos({"ids": "Hay criterios repetidos en el orden."})


EDAD_MAXIMA = 130
_LARGOS_CENSO = {
    "cama": 12,
    "numero_ingreso": 20,
    "historia_clinica": 20,
    "nombre": 120,
    "especialidad": 120,
}


def edad_desde_texto(texto: str) -> int | None:
    if not texto:
        return None
    try:
        return int(float(texto))
    except ValueError:
        return None


def validar_fila_censo(fila: dict) -> list[dict[str, str]]:
    observaciones = []
    for campo, mensaje in (
        ("nombre", "Falta el nombre del paciente."),
        ("numero_ingreso", "Falta el número de ingreso."),
    ):
        if not fila.get(campo):
            observaciones.append({"campo": campo, "mensaje": mensaje})
    for campo, largo in _LARGOS_CENSO.items():
        if len(fila.get(campo) or "") > largo:
            observaciones.append({"campo": campo, "mensaje": f"Tiene más de {largo} caracteres."})
    texto_edad = fila.get("edad") or ""
    edad = edad_desde_texto(texto_edad)
    if texto_edad and (edad is None or not 0 <= edad <= EDAD_MAXIMA):
        observaciones.append({"campo": "edad", "mensaje": f"«{texto_edad}» no es una edad válida."})
    texto_fecha = fila.get("fecha_ingreso") or ""
    if texto_fecha:
        try:
            datetime.fromisoformat(texto_fecha)
        except ValueError:
            observaciones.append(
                {
                    "campo": "fecha_ingreso",
                    "mensaje": f"«{texto_fecha}» no es una fecha válida (dd/mm/aaaa hh:mm).",
                }
            )
    return observaciones


def evento_censo(anterior: dict | None, hay_censo_anterior: bool, actual: dict) -> str:
    if not hay_censo_anterior:
        return "sin_cambios"
    if anterior is None or anterior["numero_ingreso"] != actual["numero_ingreso"]:
        return "ingreso"
    if anterior["cama_id"] != actual["cama_id"]:
        return "traslado"
    return "sin_cambios"

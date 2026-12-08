from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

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
    limpio = normalizar_texto(patron)
    if "%" not in limpio and "_" not in limpio:
        limpio = f"%{limpio}%"
    partes = []
    for caracter in limpio:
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
    if edad is None or (criterio.edad_desde is None and criterio.edad_menor_que is None):
        return False
    if criterio.edad_desde is not None and edad < criterio.edad_desde:
        return False
    if criterio.edad_menor_que is not None and edad >= criterio.edad_menor_que:
        return False
    return True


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


@dataclass(frozen=True)
class Termino:
    texto: str
    tipo: str
    menu_dieta_id: int | None = None
    franja_id: int | None = None


@dataclass(frozen=True)
class TerminoDesconocido:
    texto: str
    sugerencia: str | None


@dataclass
class DietaReconocida:
    dietas: list[int] = field(default_factory=list)
    derivaciones: list[str] = field(default_factory=list)
    desconocidos: list[TerminoDesconocido] = field(default_factory=list)


@dataclass(frozen=True)
class AdicionalDetectado:
    menu_dieta_id: int
    cantidad: int
    texto: str


@dataclass(frozen=True)
class ParteObservacion:
    franjas: frozenset[int] | None
    texto: str


_SEPARADOR = "/"
_SEPARADORES_TEXTO = re.compile(r"[,.;()+]+")
_CANTIDAD_ANTES = re.compile(r"(\d+)\s*(?:X\s*)?$")
_LARGO_MAXIMO_TERMINO = 8


def diccionario_de(terminos: list[Termino]) -> dict[str, Termino]:
    return {normalizar_texto(t.texto): t for t in terminos if normalizar_texto(t.texto)}


def _palabras(texto: str) -> list[str]:
    limpio = _SEPARADORES_TEXTO.sub(" ", texto.replace("/", f" {_SEPARADOR} "))
    normalizado = normalizar_texto(limpio)
    return normalizado.split(" ") if normalizado else []


def _sugerencia(texto: str, diccionario: dict[str, Termino]) -> str | None:
    parecidos = difflib.get_close_matches(texto, list(diccionario), n=1, cutoff=0.6)
    return parecidos[0] if parecidos else None


def reconocer_dietas(texto: str, diccionario: dict[str, Termino]) -> DietaReconocida:
    resultado = DietaReconocida()
    palabras = _palabras(texto)
    desconocido: list[str] = []

    def cerrar_desconocido() -> None:
        if desconocido:
            suelto = " ".join(desconocido)
            resultado.desconocidos.append(
                TerminoDesconocido(texto=suelto, sugerencia=_sugerencia(suelto, diccionario))
            )
            desconocido.clear()

    i = 0
    while i < len(palabras):
        if palabras[i] == _SEPARADOR:
            cerrar_desconocido()
            i += 1
            continue
        encontrado = None
        for fin in range(min(len(palabras), i + _LARGO_MAXIMO_TERMINO), i, -1):
            candidato = " ".join(palabras[i:fin])
            termino = diccionario.get(candidato)
            if termino is not None and termino.tipo in ("dieta", "derivacion"):
                encontrado = (termino, fin, candidato)
                break
        if encontrado is None:
            desconocido.append(palabras[i])
            i += 1
            continue
        cerrar_desconocido()
        termino, fin, candidato = encontrado
        if termino.tipo == "dieta" and termino.menu_dieta_id is not None:
            if termino.menu_dieta_id not in resultado.dietas:
                resultado.dietas.append(termino.menu_dieta_id)
        elif candidato not in resultado.derivaciones:
            resultado.derivaciones.append(candidato)
        i = fin
    cerrar_desconocido()
    return resultado


def dieta_que_se_cobra(
    dietas: list[int], costos: dict[int, Decimal | None], sin_servicio: set[int]
) -> int | None:
    mejor: int | None = None
    mejor_costo: Decimal | None = None
    for dieta in dietas:
        if dieta in sin_servicio:
            continue
        costo = costos.get(dieta)
        if costo is None:
            continue
        if mejor_costo is None or costo > mejor_costo:
            mejor, mejor_costo = dieta, costo
    if mejor is not None:
        return mejor
    return next((d for d in dietas if d in sin_servicio), None)


def aviso_nada_via_oral(dietas: list[int], sin_servicio: set[int]) -> bool:
    return any(d in sin_servicio for d in dietas) and any(d not in sin_servicio for d in dietas)


def _patron_prefijos(prefijos: dict[str, int]) -> re.Pattern[str]:
    nombres = "|".join(re.escape(p) for p in sorted(prefijos, key=len, reverse=True))
    return re.compile(rf"\b((?:{nombres})(?:\s*(?:,|Y)\s*(?:{nombres}))*)\s*:")


def partir_observaciones(texto: str, prefijos: dict[str, int]) -> list[ParteObservacion]:
    limpio = normalizar_texto(texto)
    if not limpio:
        return []
    prefijos = {normalizar_texto(p): f for p, f in prefijos.items() if normalizar_texto(p)}
    if not prefijos:
        return [ParteObservacion(franjas=None, texto=limpio)]
    patron = _patron_prefijos(prefijos)
    nombres = sorted(prefijos, key=len, reverse=True)
    partes: list[ParteObservacion] = []
    coincidencias = list(patron.finditer(limpio))
    general = limpio[: coincidencias[0].start()] if coincidencias else limpio
    if general.strip(" .,;-"):
        partes.append(ParteObservacion(franjas=None, texto=general.strip(" .,;-")))
    for n, coincidencia in enumerate(coincidencias):
        fin = coincidencias[n + 1].start() if n + 1 < len(coincidencias) else len(limpio)
        contenido = limpio[coincidencia.end() : fin].strip(" .,;-")
        franjas = frozenset(
            prefijos[nombre]
            for nombre in nombres
            if re.search(rf"\b{re.escape(nombre)}\b", coincidencia.group(1))
        )
        if contenido:
            partes.append(ParteObservacion(franjas=franjas, texto=contenido))
    return partes


def observaciones_de_la_franja(partes: list[ParteObservacion], franja_id: int) -> list[str]:
    return [p.texto for p in partes if p.franjas is None or franja_id in p.franjas]


def detectar_adicionales(
    textos: list[str], diccionario: dict[str, Termino]
) -> list[AdicionalDetectado]:
    adicionales = {
        n: t for n, t in diccionario.items() if t.tipo == "adicional" and t.menu_dieta_id
    }
    if not adicionales:
        return []
    nombres = sorted(adicionales, key=len, reverse=True)
    patron = re.compile(r"\b(" + "|".join(re.escape(n) for n in nombres) + r")\b")
    encontrados: list[AdicionalDetectado] = []
    vistos: set[int] = set()
    for texto in textos:
        limpio = normalizar_texto(texto)
        for coincidencia in patron.finditer(limpio):
            termino = adicionales[coincidencia.group(1)]
            if termino.menu_dieta_id in vistos:
                continue
            cantidad = _CANTIDAD_ANTES.search(limpio[: coincidencia.start()].rstrip())
            encontrados.append(
                AdicionalDetectado(
                    menu_dieta_id=termino.menu_dieta_id,
                    cantidad=int(cantidad.group(1)) if cantidad else 1,
                    texto=coincidencia.group(1),
                )
            )
            vistos.add(termino.menu_dieta_id)
    return encontrados


def pide_onces(partes: list[ParteObservacion], franja_onces_id: int) -> bool:
    for parte in partes:
        if parte.franjas is not None and franja_onces_id in parte.franjas:
            return True
        if parte.franjas is None and re.search(r"\bDAR ONCES\b", parte.texto):
            return True
    return False


_MESES = {
    "ENERO": 1,
    "FEBRERO": 2,
    "MARZO": 3,
    "ABRIL": 4,
    "MAYO": 5,
    "JUNIO": 6,
    "JULIO": 7,
    "AGOSTO": 8,
    "SEPTIEMBRE": 9,
    "SETIEMBRE": 9,
    "OCTUBRE": 10,
    "NOVIEMBRE": 11,
    "DICIEMBRE": 12,
}
_FECHA_EN_LETRAS = re.compile(r"(\d{1,2}) DE ([A-Z]+) DE (\d{4})(?:\s+(\d{1,2}):(\d{2}))?")


def fecha_de_orden(texto: str) -> datetime | None:
    limpio = normalizar_texto(texto)
    encontrada = _FECHA_EN_LETRAS.search(limpio)
    if encontrada:
        dia, mes, anio, hora, minuto = encontrada.groups()
        numero_mes = _MESES.get(mes)
        if numero_mes is None:
            return None
        try:
            return datetime(int(anio), numero_mes, int(dia), int(hora or 0), int(minuto or 0))
        except ValueError:
            return None
    numerica = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+(\d{1,2}):(\d{2}))?", limpio)
    if not numerica:
        return None
    dia, mes, anio, hora, minuto = numerica.groups()
    try:
        return datetime(int(anio), int(mes), int(dia), int(hora or 0), int(minuto or 0))
    except ValueError:
        return None


@dataclass(frozen=True)
class Ubicacion:
    paciente_id: int
    area_id: int
    area_codigo: str
    servicio_id: int
    piso: int
    seccion_id: int
    seccion_codigo: str
    seccion_nombre: str
    cama_id: int | None
    cama_codigo: str | None
    edad: int | None
    generado_en: datetime

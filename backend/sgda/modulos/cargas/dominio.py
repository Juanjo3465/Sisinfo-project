"""Reglas puras de `cargas` [LT 5.4], [MD 5], [API 5]: contrato del lector y estados.

Módulo **puro**: no toca la base de datos ni S3 (los tipos de `Session` solo se usan para
anotar), así que se prueba sin infraestructura.

`cargas` no conoce ningún formato de archivo ni reglas de otros módulos. Cada dueño de
una fuente (P3 Dinámica y censo, P6 convenios, P7 biométrico, P8 contingencia) escribe un
`Lector` y lo registra con `servicio.registrar_lector`. Los demás módulos importan estos
tipos **desde `cargas.servicio`**, que los reexporta (`import-linter` solo les permite
importar ese archivo).

Qué hace cada pieza del lector
------------------------------
- `leer`: abre el archivo y entrega las filas crudas (más metadatos del archivo).
- `validar`: revisa **una** fila y devuelve a qué registros se vincula y qué observaciones
  tiene. Solo lee de la base; no escribe.
- `aplicar`: crea los registros de la carga con los servicios de su dueño. Recibe un lote
  de filas ya válidas; el flujo común guarda el punto de control en la misma transacción.
- `al_corregir_observacion` (opcional): gancho para, por ejemplo, guardar una equivalencia
  de texto al corregir una `dieta_no_reconocida` [decisión D2].
- `resumen`: datos propios del tipo para `GET /cargas/{id}`.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import TYPE_CHECKING, Any, BinaryIO, Protocol, runtime_checkable

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

# --- Tipos de carga [API 5] -----------------------------------------------------

TIPOS_SIN_APLICAR = (
    "dinamica_hospitalizacion",
    "dinamica_urgencias",
    "censo_hospitalizacion",
    "censo_urgencias",
)
"""No se aplican: entran al borrador de su fecha y franja (o actualizan el censo) y se
publican con la versión que las incluye."""

TIPOS_CON_APLICAR = ("convenios", "biometrico", "contingencia")
"""Se aplican con `POST /cargas/{id}/aplicar`: `lista` → `aplicando` → `incluida`."""

TIPOS = (*TIPOS_SIN_APLICAR, *TIPOS_CON_APLICAR)

SUBTIPOS_CONTINGENCIA = ("pc01", "pc02", "pc03")  # [API 5]: dietas, envíos, comidas de médicos

TIPOS_ARCHIVO = ("xls", "xlsx", "csv")

MAX_FILAS = 5000  # [API 5]: más filas que esto y la carga se rechaza

# Campos del formulario de `POST /cargas` que un lector puede pedir en `campos_requeridos`
# [API 5, tabla de tipos]. `tipo` y `archivo` van siempre.
CAMPOS_CONOCIDOS = ("fecha_servicio", "franja_id", "mes", "modo", "motivo")
MODOS_CONVENIOS = ("novedades", "reemplazar")


def se_aplica(tipo: str) -> bool:
    """¿La carga de este tipo pasa por `/aplicar`?"""
    _exigir_tipo(tipo)
    return tipo in TIPOS_CON_APLICAR


def _exigir_tipo(tipo: str) -> None:
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de carga desconocido: {tipo!r}")


# --- Estados de la carga [API 5 «Estados de una carga»] -------------------------

VALIDANDO = "validando"
RECHAZADA = "rechazada"
POR_CORREGIR = "por_corregir"
LISTA = "lista"
APLICANDO = "aplicando"
INCLUIDA = "incluida"
PUBLICADA = "publicada"
DESCARTADA = "descartada"

ESTADOS_FILA_APLICABLE = ("valida", "corregida", "novedad")
"""Filas que `aplicar` procesa: las válidas, las corregidas y las de novedad."""

ESTADOS = (VALIDANDO, RECHAZADA, POR_CORREGIR, LISTA, APLICANDO, INCLUIDA, PUBLICADA, DESCARTADA)

_COMUNES: dict[str, frozenset[str]] = {
    VALIDANDO: frozenset({RECHAZADA, POR_CORREGIR, LISTA}),
    POR_CORREGIR: frozenset({LISTA}),
}
_SIN_APLICAR: dict[str, frozenset[str]] = {
    **_COMUNES,
    POR_CORREGIR: frozenset({LISTA, DESCARTADA}),
    LISTA: frozenset({POR_CORREGIR, PUBLICADA, DESCARTADA}),
}
_CON_APLICAR: dict[str, frozenset[str]] = {
    **_COMUNES,
    LISTA: frozenset({POR_CORREGIR, APLICANDO}),
    APLICANDO: frozenset({LISTA, INCLUIDA}),
}


class TransicionInvalida(ValueError):
    """La carga no puede pasar de un estado a otro. Es un error de programación o de
    concurrencia: el servicio lo traduce al 409 que corresponda."""

    def __init__(self, tipo: str, origen: str, destino: str) -> None:
        self.tipo = tipo
        self.origen = origen
        self.destino = destino
        super().__init__(f"Una carga de tipo {tipo} no puede pasar de {origen} a {destino}.")


def transiciones_permitidas(tipo: str, estado: str) -> frozenset[str]:
    """Estados a los que puede pasar una carga de `tipo` que está en `estado`. Los
    estados finales (`rechazada`, `incluida`, `publicada`, `descartada`) no tienen salida."""
    _exigir_tipo(tipo)
    if estado not in ESTADOS:
        raise ValueError(f"Estado de carga desconocido: {estado!r}")
    tabla = _CON_APLICAR if tipo in TIPOS_CON_APLICAR else _SIN_APLICAR
    return tabla.get(estado, frozenset())


def puede_pasar(tipo: str, origen: str, destino: str) -> bool:
    return destino in transiciones_permitidas(tipo, origen)


def exigir_transicion(tipo: str, origen: str, destino: str) -> None:
    """Lanza `TransicionInvalida` si la carga no puede pasar de `origen` a `destino`.
    Quien cambia el estado lo llama **dentro del bloqueo `FOR UPDATE`** [LT 7.4]."""
    if not puede_pasar(tipo, origen, destino):
        raise TransicionInvalida(tipo, origen, destino)


def es_final(tipo: str, estado: str) -> bool:
    return not transiciones_permitidas(tipo, estado)


# --- Datos que viajan entre `cargas` y los lectores -----------------------------

TIPOS_OBSERVACION = (
    "error",
    "inconsistencia",
    "diferencia_censo",
    "dieta_no_reconocida",
    "aviso_nada_via_oral",
    "fuera_del_periodo",
    "seccion_ya_enviada",
    "ya_registrado",
)
TIPOS_QUE_NO_BLOQUEAN = frozenset({"aviso_nada_via_oral"})
"""Observaciones que se muestran pero no impiden pasar a `lista` [API 5, S-31]."""

# Columnas de `fila_carga` que un lector puede llenar al validar [MD 5].
VINCULOS_PERMITIDOS = (
    "seccion_id",
    "paciente_id",
    "cama_id",
    "medico_id",
    "fecha",
    "franja_id",
    "menu_dieta_id",
    "cantidad",
)
RESULTADOS_FILA = ("nuevo", "modificado", "terminado", "sin_cambios")

_MAX_CAMPO = 60
_MAX_TEXTO = 255


def _recortar(texto: str | None, maximo: int) -> str | None:
    if texto is None:
        return None
    return texto if len(texto) <= maximo else texto[: maximo - 1] + "…"


@dataclass(frozen=True)
class FilaLeida:
    """Una fila del archivo, tal como la entrega `leer`. `datos` se guarda en
    `fila_carga.datos_originales` (JSON): solo valores simples (texto, número, fecha en
    texto, nulo). `seccion` es el título de sección bajo el que venía, si el formato las
    tiene (listas y censo)."""

    numero_fila: int
    datos: Mapping[str, Any]
    seccion: str | None = None

    def __post_init__(self) -> None:
        if self.numero_fila < 1:
            raise ValueError("`numero_fila` empieza en 1.")


@dataclass(frozen=True)
class Lectura:
    """Resultado de `leer`: las filas y los datos del archivo que no son filas.
    `generado_en` es la fecha y hora de generación que traen el censo y otros formatos
    (UTC sin zona, como la base)."""

    filas: Iterable[FilaLeida]
    generado_en: datetime | None = None


class ArchivoIlegible(Exception):
    """`leer` no pudo interpretar el archivo (falta una columna, formato distinto). La
    carga queda `rechazada` con este mensaje [API 5 «Archivo no válido»]. El mensaje se
    muestra al usuario: sin datos personales."""

    def __init__(self, mensaje: str) -> None:
        self.mensaje = mensaje
        super().__init__(mensaje)


@dataclass(frozen=True)
class ObservacionDetectada:
    """Algo que revisar en una fila [MD 5 `observacion_carga`]. Los textos se recortan a
    lo que cabe en la columna."""

    tipo: str
    campo: str
    que_corregir: str
    valor_archivo: str | None = None
    sugerencia: str | None = None
    guardar_equivalencia: bool = False

    def __post_init__(self) -> None:
        if self.tipo not in TIPOS_OBSERVACION:
            raise ValueError(f"Tipo de observación desconocido: {self.tipo!r}")
        for nombre, maximo in (
            ("campo", _MAX_CAMPO),
            ("que_corregir", _MAX_TEXTO),
            ("valor_archivo", _MAX_TEXTO),
            ("sugerencia", _MAX_TEXTO),
        ):
            valor = getattr(self, nombre)
            if valor is not None:
                object.__setattr__(self, nombre, _recortar(valor, maximo))

    @property
    def bloquea(self) -> bool:
        """¿Impide que la carga pase a `lista` mientras siga abierta?"""
        return self.tipo not in TIPOS_QUE_NO_BLOQUEAN


@dataclass(frozen=True)
class ResultadoFila:
    """Lo que devuelve `validar` por fila: a qué se vincula, qué resultado tendría y qué
    observaciones tiene. Sin observaciones que bloqueen, la fila queda `valida`; con
    alguna, `con_error`; `novedad` si el lector lo marca (`es_novedad`)."""

    observaciones: Sequence[ObservacionDetectada] = ()
    vinculos: Mapping[str, Any] = field(default_factory=dict)
    resultado: str | None = None
    es_novedad: bool = False

    def __post_init__(self) -> None:
        desconocidos = set(self.vinculos) - set(VINCULOS_PERMITIDOS)
        if desconocidos:
            raise ValueError(f"Vínculos no permitidos: {sorted(desconocidos)}")
        if self.resultado is not None and self.resultado not in RESULTADOS_FILA:
            raise ValueError(f"Resultado de fila desconocido: {self.resultado!r}")

    @property
    def estado_fila(self) -> str:
        """Estado de `fila_carga` que corresponde [MD 5]."""
        if any(o.bloquea for o in self.observaciones):
            return "con_error"
        return "novedad" if self.es_novedad else "valida"


@dataclass(frozen=True)
class PeriodoInfo:
    """Lo que `parametros` responde al verificador de periodo [decisión D1]."""

    id: int
    estado: str  # 'abierto' | 'cerrando' | 'en_revision' | 'aprobado' [MD 5]


@dataclass(frozen=True)
class ContextoCarga:
    """Datos de la carga que el lector necesita para validar y aplicar."""

    carga_id: int
    tipo: str
    subtipo: str | None
    cargada_por: int
    periodo_id: int | None = None
    fecha_servicio: date | None = None
    franja_id: int | None = None
    tardia: bool = False
    generado_en: datetime | None = None
    campos: Mapping[str, Any] = field(default_factory=dict)  # los `campos_requeridos`


@dataclass(frozen=True)
class FilaParaAplicar:
    """Una fila ya válida (o corregida), lista para `aplicar`."""

    id: int
    numero_fila: int
    datos: Mapping[str, Any]
    vinculos: Mapping[str, Any]
    resultado: str | None
    correcciones: Mapping[str, str] = field(default_factory=dict)  # campo → valor corregido


@dataclass(frozen=True)
class ResultadoAplicacion:
    """Lo que devuelve `aplicar` por lote. `detalle` solo lleva conteos por concepto
    (p. ej. `{"convenios_creados": 3}`), nunca datos personales [LT 11.5]."""

    filas_aplicadas: int
    filas_omitidas: int = 0
    detalle: Mapping[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ObservacionCorregida:
    """Lo que recibe `al_corregir_observacion` cuando alguien corrige una observación."""

    carga_id: int
    fila_carga_id: int
    tipo: str
    campo: str
    valor_archivo: str | None
    correccion: str
    guardar_equivalencia: bool
    corregida_por: int


# --- Contrato del lector [LT 5.4] -----------------------------------------------


@runtime_checkable
class Lector(Protocol):
    """Lo que implementa el dueño de una fuente. Un lector atiende **un** `tipo` de
    carga (los 7 de `TIPOS`); si el mismo formato sirve a dos tipos (hospitalización y
    urgencias), se registra una instancia por tipo."""

    tipo: str
    """Uno de `TIPOS`."""
    subtipos: tuple[str, ...]
    """Subtipos admitidos (solo `contingencia`: `pc01`, `pc02`, `pc03`); `()` si no hay."""
    campos_requeridos: tuple[str, ...]
    """Campos del formulario de `POST /cargas`, además de `tipo` y `archivo`
    (p. ej. `fecha_servicio`, `franja_id`, `mes`, `modo`, `motivo`)."""

    def permiso_cargar(self, subtipo: str | None) -> str:
        """Código del permiso que exige subir, revisar y aplicar este tipo [decisión D3]."""
        ...

    def validar_campos(self, db: Session, campos: Mapping[str, Any]) -> Mapping[str, str]:
        """Revisa los campos del formulario que solo el dueño puede juzgar (p. ej. que la
        franja exista y sea «normal»). `campos` ya viene con sus tipos (`fecha_servicio`
        como `date`, `franja_id` como `int`, `mes` como `date` del día 1). Devuelve
        `{campo: mensaje}`; vacío si todo está bien."""
        ...

    def leer(self, flujo: BinaryIO, tipo_archivo: str) -> Lectura:
        """Interpreta el archivo (`tipo_archivo`: `xls`, `xlsx` o `csv`, ya validado por
        contenido). Lanza `ArchivoIlegible` si no corresponde al formato. Las celdas con
        fórmula se leen con su valor guardado [LT 11.4]."""
        ...

    def validar(self, db: Session, carga: ContextoCarga, fila: FilaLeida) -> ResultadoFila:
        """Revisa una fila. Solo lee de la base."""
        ...

    def aplicar(
        self, db: Session, carga: ContextoCarga, filas: Sequence[FilaParaAplicar]
    ) -> ResultadoAplicacion:
        """Crea los registros de un lote de filas con los servicios de su dueño, en la
        transacción del lote. Los tipos de `TIPOS_SIN_APLICAR` pueden dejarla vacía."""
        ...

    def resumen(self, db: Session, carga_id: int) -> Mapping[str, Any]:
        """Resumen propio del tipo para `GET /cargas/{id}` (sin datos personales)."""
        ...


@runtime_checkable
class LectorConCorreccion(Lector, Protocol):
    """`Lector` que además quiere enterarse de las correcciones [decisión D2]."""

    def al_corregir_observacion(self, db: Session, observacion: ObservacionCorregida) -> None: ...


def validar_declaracion(lector: object) -> None:
    """Revisa que un lector declare lo que `cargas` necesita. Lanza `ValueError` con qué
    falta; `registrar_lector` lo llama para fallar al arrancar y no en la primera carga."""
    if not isinstance(lector, Lector):
        raise ValueError("El lector no cumple el contrato `Lector` (faltan atributos o métodos).")
    _exigir_tipo(lector.tipo)
    subtipos = tuple(lector.subtipos)
    if lector.tipo == "contingencia":
        if not subtipos:
            raise ValueError("El lector de `contingencia` debe declarar sus subtipos.")
        invalidos = set(subtipos) - set(SUBTIPOS_CONTINGENCIA)
        if invalidos:
            raise ValueError(f"Subtipos de contingencia desconocidos: {sorted(invalidos)}")
    elif subtipos:
        raise ValueError(f"Solo `contingencia` tiene subtipos, no {lector.tipo!r}.")
    campos = tuple(lector.campos_requeridos)
    if len(set(campos)) != len(campos):
        raise ValueError("`campos_requeridos` repite un campo.")
    if "subtipo" in campos:
        raise ValueError(
            "`subtipo` se declara en `subtipos` (para `contingencia`), no en `campos_requeridos`."
        )
    desconocidos_campos = set(campos) - set(CAMPOS_CONOCIDOS)
    if desconocidos_campos:
        raise ValueError(f"Campos de formulario desconocidos: {sorted(desconocidos_campos)}")


# --- Campos del formulario [API 5] ----------------------------------------------

_CAMPOS_FECHA = ("fecha_servicio", "mes")


def campos_a_json(campos: Mapping[str, Any]) -> dict[str, Any]:
    """Pasa los campos ya tipados (fechas como `date`) a valores JSON para guardarlos en
    el `datos` del trabajo."""
    return {
        nombre: valor.isoformat() if isinstance(valor, date) else valor
        for nombre, valor in campos.items()
    }


def campos_desde_json(datos: Mapping[str, Any]) -> dict[str, Any]:
    """Inverso de `campos_a_json`."""
    return {
        nombre: date.fromisoformat(valor) if nombre in _CAMPOS_FECHA and valor else valor
        for nombre, valor in datos.items()
    }


# --- Alcance de lectura por rol [API 5], [API 1.4] ------------------------------

Alcance = frozenset[tuple[str, str | None]]
"""Pares `(tipo, subtipo)` que una persona puede ver. `subtipo` es `None` en los tipos
que no tienen subtipos (se ven completos)."""


def alcance_de(permisos: Collection[str], lectores: Iterable[Lector]) -> Alcance:
    """Tipos de carga que ve quien tiene `permisos`: los mismos que puede subir (el
    permiso de cada lector, decisión D3). Así el contratista solo ve su contingencia
    `pc02` sin escribir el nombre de ningún rol [LT 11.3]."""
    resultado: set[tuple[str, str | None]] = set()
    for lector in lectores:
        if lector.subtipos:
            resultado.update(
                (lector.tipo, subtipo)
                for subtipo in lector.subtipos
                if lector.permiso_cargar(subtipo) in permisos
            )
        elif lector.permiso_cargar(None) in permisos:
            resultado.add((lector.tipo, None))
    return frozenset(resultado)


def en_alcance(alcance: Alcance, tipo: str, subtipo: str | None) -> bool:
    return (tipo, None) in alcance or (tipo, subtipo) in alcance


# --- Revisión de observaciones [API 5 «Correcciones»], [guía B2 T6] -------------

ACCION_CORREGIR = "corregir"
ACCION_ACEPTAR = "aceptar"

TIPOS_SOLO_ACEPTAR = ("fuera_del_periodo", "seccion_ya_enviada", "ya_registrado")
"""Observaciones propias de los datos tardíos: no se corrigen para que entren, se aceptan
con una nota y la fila queda fuera [API 12.1]."""

TIPOS_CON_EQUIVALENCIA = ("dieta_no_reconocida",)
"""Al corregirlas se puede guardar la equivalencia del texto [decisión D2]."""


def errores_de_revision(
    tipo_observacion: str,
    accion: str,
    correccion: str | None,
    nota: str | None,
    guardar_equivalencia: bool,
) -> dict[str, str]:
    """Reglas de qué puede decir quien revisa una observación. Devuelve `{campo: mensaje}`
    (vacío si es válido): `corregir` pide un valor y `aceptar` pide una nota; las
    observaciones de datos tardíos solo se aceptan; la equivalencia solo aplica a
    `dieta_no_reconocida` y al corregir."""
    errores: dict[str, str] = {}
    hay_correccion = bool((correccion or "").strip())
    hay_nota = bool((nota or "").strip())
    if accion == ACCION_CORREGIR:
        if tipo_observacion in TIPOS_SOLO_ACEPTAR:
            errores["accion"] = "Esta observación no se corrige: acéptala con una nota."
        elif not hay_correccion:
            errores["correccion"] = "Escribe el valor corregido."
        if guardar_equivalencia and tipo_observacion not in TIPOS_CON_EQUIVALENCIA:
            errores["guardar_equivalencia"] = "Solo se guarda la equivalencia de una dieta."
    elif accion == ACCION_ACEPTAR:
        if not hay_nota:
            errores["nota"] = "Escribe una nota para aceptar la observación."
        if hay_correccion:
            errores["correccion"] = "Al aceptar no se escribe una corrección."
        if guardar_equivalencia:
            errores["guardar_equivalencia"] = (
                "La equivalencia se guarda al corregir, no al aceptar."
            )
    else:
        errores["accion"] = "Debe ser «corregir» o «aceptar»."
    return errores

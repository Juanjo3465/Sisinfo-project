"""Servicio público de `cargas` (nivel 2) [LT 5.4], [guía B2 T3].

Es lo único de este módulo que otros módulos pueden importar (`import-linter`), por eso
**reexporta** los tipos del contrato del lector (`Lector`, `FilaLeida`, ...). Los dueños de
las fuentes escriben, en su `lector.py`:

    from sgda.modulos.cargas import servicio as cargas

    class LectorBiometrico: ...
    cargas.registrar_lector(LectorBiometrico())

`main.py` y `trabajador.py` importan los `lector.py` de cada módulo al arrancar, así que
los lectores quedan registrados en la web y en el trabajador.

Ganchos entre niveles [decisión D1]
-----------------------------------
`cargas` necesita saber en qué estado está un periodo y si el corte de una franja ya pasó,
pero eso vive en `parametros` y `programacion`, que `cargas` no puede importar. Cada dueño
registra su verificador:

- `registrar_verificador_periodo(fn)`: `fn(db, fecha) -> PeriodoInfo(id, estado)` o `None`.
- `registrar_verificador_corte(fn)`: `fn(db, fecha_servicio, franja_id, ahora) -> bool`.

Si se pregunta antes de que el dueño registre su verificador es un error de arranque
(`RuntimeError`), no un permiso silencioso: lo que no se puede verificar no se permite.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, BinaryIO

from sqlalchemy.orm import Session

from sgda.core import bitacora, trabajos
from sgda.core.db import caso_de_uso
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, ErrorDominio
from sgda.core.modelos import Trabajo
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import ahora_utc
from sgda.modulos.archivos import servicio as archivos
from sgda.modulos.cargas import dominio, repositorio
from sgda.modulos.cargas.dominio import (
    ESTADOS,
    TIPOS,
    TIPOS_CON_APLICAR,
    TIPOS_SIN_APLICAR,
    ArchivoIlegible,
    ContextoCarga,
    FilaLeida,
    FilaParaAplicar,
    Lector,
    LectorConCorreccion,
    Lectura,
    ObservacionCorregida,
    ObservacionDetectada,
    PeriodoInfo,
    ResultadoAplicacion,
    ResultadoFila,
    TransicionInvalida,
)


class LectorNoRegistrado(ErrorDominio):
    """No hay lector para ese tipo de carga. Llega al usuario solo si un módulo olvidó
    registrar el suyo, por eso es 400 con mensaje genérico (sin nombres internos)."""

    http = 400

    def __init__(self, tipo: str) -> None:
        self.tipo = tipo
        super().__init__("Ese tipo de carga no está disponible.", {"tipo": "Tipo no disponible."})


# --- Registro de lectores [LT 5.4] ----------------------------------------------

_lectores: dict[str, Lector] = {}


def registrar_lector(lector: Lector) -> None:
    """Registra el lector de un tipo de carga. Lanza `ValueError` si no cumple el
    contrato o si ya hay otro lector para ese tipo (dos módulos peleando por el mismo
    tipo es un error de programación y debe verse al arrancar)."""
    dominio.validar_declaracion(lector)
    if lector.tipo in _lectores:
        raise ValueError(f"Ya hay un lector registrado para el tipo {lector.tipo!r}")
    _lectores[lector.tipo] = lector


def obtener_lector(tipo: str) -> Lector:
    """Lector del tipo, o `LectorNoRegistrado` (400)."""
    lector = _lectores.get(tipo)
    if lector is None:
        raise LectorNoRegistrado(tipo)
    return lector


def tipos_registrados() -> tuple[str, ...]:
    """Tipos con lector registrado, en el orden de `TIPOS`."""
    return tuple(tipo for tipo in TIPOS if tipo in _lectores)


# --- Ganchos de periodo y corte [D1] --------------------------------------------

VerificadorPeriodo = Callable[[Session, date], PeriodoInfo | None]
VerificadorCorte = Callable[[Session, date, int, datetime], bool]

_verificador_periodo: VerificadorPeriodo | None = None
_verificador_corte: VerificadorCorte | None = None


def registrar_verificador_periodo(funcion: VerificadorPeriodo) -> None:
    """`parametros` registra cómo saber el periodo que contiene una fecha: su `id` y su
    estado (`abierto`, `cerrando`, `en_revision`, `aprobado`); `None` si ninguno la contiene."""
    global _verificador_periodo
    if _verificador_periodo is not None:
        raise ValueError("Ya hay un verificador de periodo registrado")
    _verificador_periodo = funcion


def registrar_verificador_corte(funcion: VerificadorCorte) -> None:
    """`programacion` registra cómo saber si el corte de una franja, para una fecha de
    servicio, ya pasó en el instante dado."""
    global _verificador_corte
    if _verificador_corte is not None:
        raise ValueError("Ya hay un verificador de corte registrado")
    _verificador_corte = funcion


def periodo_de(db: Session, fecha: date) -> PeriodoInfo | None:
    if _verificador_periodo is None:
        raise RuntimeError("Falta registrar el verificador de periodo (lo pone `parametros`).")
    return _verificador_periodo(db, fecha)


def corte_pasado(db: Session, fecha_servicio: date, franja_id: int, ahora: datetime) -> bool:
    if _verificador_corte is None:
        raise RuntimeError("Falta registrar el verificador de corte (lo pone `programacion`).")
    return _verificador_corte(db, fecha_servicio, franja_id, ahora)


# --- Subir una carga: `POST /cargas` [API 5] -------------------------------------

TRABAJO_VALIDAR = "validar_carga"
ACCION_CREAR = "crear"  # [MD 14]; `cargas` no puede importar `auditoria` por nombre


@dataclass(frozen=True)
class CargaCreada:
    carga_id: int
    trabajo: Trabajo


def _fecha(valor: str) -> date:
    return date.fromisoformat(valor)


def _mes(valor: str) -> date:
    anio, _, mes = valor.partition("-")
    if len(anio) != 4 or len(mes) != 2:
        raise ValueError(valor)
    return date(int(anio), int(mes), 1)


def _franja(valor: str) -> int:
    numero = int(valor)
    if numero < 1:
        raise ValueError(valor)
    return numero


def _modo(valor: str) -> str:
    if valor not in dominio.MODOS_CONVENIOS:
        raise ValueError(valor)
    return valor


def _motivo(valor: str) -> str:
    if len(valor) > 255:
        raise ValueError(valor)
    return valor


# nombre -> (conversión, mensaje si el formato no sirve)
_CONVERSORES: dict[str, tuple[Callable[[str], Any], str]] = {
    "fecha_servicio": (_fecha, "Usa una fecha con formato AAAA-MM-DD."),
    "franja_id": (_franja, "Debe ser el número de una franja."),
    "mes": (_mes, "Usa el mes con formato AAAA-MM."),
    "modo": (_modo, "Debe ser «novedades» o «reemplazar»."),
    "motivo": (_motivo, "Máximo 255 caracteres."),
}


def interpretar_campos(lector: Lector, crudos: Mapping[str, str | None]) -> dict[str, Any]:
    """Convierte los campos del formulario que pide el lector a sus tipos. Un campo
    requerido ausente o mal formado da `DatosInvalidos` (400) con el campo señalado.
    `motivo` es opcional salvo que el lector lo pida."""
    errores: dict[str, str] = {}
    campos: dict[str, Any] = {}
    nombres = list(lector.campos_requeridos)
    if "motivo" not in nombres:
        nombres.append("motivo")
    for nombre in nombres:
        crudo = (crudos.get(nombre) or "").strip()
        if not crudo:
            if nombre in lector.campos_requeridos:
                errores[nombre] = "Requerido para este tipo de carga."
            continue
        conversor, mensaje = _CONVERSORES[nombre]
        try:
            campos[nombre] = conversor(crudo)
        except ValueError:
            errores[nombre] = mensaje
    if errores:
        raise DatosInvalidos(errores, "Revisa los datos de la carga.")
    return campos


def _interpretar_subtipo(lector: Lector, crudo: str | None) -> str | None:
    subtipo = (crudo or "").strip() or None
    if lector.subtipos:
        if subtipo not in lector.subtipos:
            raise DatosInvalidos(
                {"subtipo": f"Debe ser uno de: {', '.join(lector.subtipos)}."},
                "Revisa los datos de la carga.",
            )
        return subtipo
    if subtipo is not None:
        raise DatosInvalidos(
            {"subtipo": "Este tipo de carga no tiene subtipos."}, "Revisa los datos de la carga."
        )
    return None


def _como_utc_sin_zona(instante: datetime) -> datetime:
    return instante if instante.tzinfo is None else instante.astimezone(UTC).replace(tzinfo=None)


@caso_de_uso
def crear_carga(
    db: Session,
    usuario: UsuarioActual,
    *,
    tipo: str,
    nombre_archivo: str | None,
    flujo: BinaryIO,
    subtipo: str | None = None,
    campos_crudos: Mapping[str, str | None] | None = None,
) -> CargaCreada:
    """`POST /cargas`: comprueba permiso y datos, guarda el archivo, crea la carga en
    `validando`, la deja en la bitácora y encola `validar_carga`. Todo en una
    transacción; el trabajo lo toma el trabajador después de confirmar.

    Orden de las comprobaciones: tipo → permiso (un 403 no revela nada más) → datos del
    formulario → periodo → contenido del archivo. Un periodo `aprobado` da 409
    `periodo_aprobado`; uno `en_revision` marca la carga como tardía [API 12.1]. El
    periodo solo se revisa aquí si el formulario trae una fecha (`fecha_servicio` o
    `mes`); en el censo y el biométrico las fechas vienen en el archivo y las revisa el
    lector fila por fila."""
    lector = obtener_lector(tipo)
    subtipo = _interpretar_subtipo(lector, subtipo)
    exigir_permiso(usuario, lector.permiso_cargar(subtipo))
    campos = interpretar_campos(lector, campos_crudos or {})

    errores = lector.validar_campos(db, campos)
    if errores:
        raise DatosInvalidos(dict(errores), "Revisa los datos de la carga.")

    periodo = None
    referencia = campos.get("fecha_servicio") or campos.get("mes")
    if referencia is not None:
        periodo = periodo_de(db, referencia)
        if periodo is not None and periodo.estado == "aprobado":
            raise Conflicto(
                "El periodo de esa fecha ya está aprobado y no admite cargas.",
                Codigos.PERIODO_APROBADO,
            )
    tardia = periodo is not None and periodo.estado == "en_revision"

    info = archivos.guardar_archivo(
        db,
        nombre_original=nombre_archivo or "archivo",
        clase=archivos.CLASE_CARGA,
        flujo=flujo,
        subido_por=usuario.id,
    )
    carga = repositorio.crear_carga(
        db,
        tipo=tipo,
        subtipo=subtipo,
        cargada_por=usuario.id,
        cargada_en=_como_utc_sin_zona(ahora_utc()),
        periodo_id=periodo.id if periodo else None,
        fecha_servicio=campos.get("fecha_servicio"),
        franja_id=campos.get("franja_id"),
        tardia=tardia,
        motivo=campos.get("motivo"),
    )
    repositorio.vincular_archivo(db, carga.id, info.id)
    bitacora.registrar(
        db,
        usuario,
        ACCION_CREAR,
        tabla="carga",
        registro_id=carga.id,
        despues={
            "tipo": tipo,
            "subtipo": subtipo,
            "tardia": tardia,
            "archivo_id": info.id,
            "tamano_bytes": info.tamano_bytes,
        },
    )
    trabajo = trabajos.encolar(
        db,
        TRABAJO_VALIDAR,
        {"carga_id": carga.id, "campos": dominio.campos_a_json(campos)},
        creado_por=usuario.id,
    )
    return CargaCreada(carga_id=carga.id, trabajo=trabajo)


__all__ = [
    "CargaCreada",
    "TRABAJO_VALIDAR",
    "crear_carga",
    "interpretar_campos",
    "ESTADOS",
    "TIPOS",
    "TIPOS_CON_APLICAR",
    "TIPOS_SIN_APLICAR",
    "ArchivoIlegible",
    "ContextoCarga",
    "FilaLeida",
    "FilaParaAplicar",
    "Lectura",
    "Lector",
    "LectorConCorreccion",
    "LectorNoRegistrado",
    "ObservacionCorregida",
    "ObservacionDetectada",
    "PeriodoInfo",
    "ResultadoAplicacion",
    "ResultadoFila",
    "TransicionInvalida",
    "corte_pasado",
    "periodo_de",
    "obtener_lector",
    "registrar_lector",
    "registrar_verificador_corte",
    "registrar_verificador_periodo",
    "tipos_registrados",
]

"""Parámetros del sistema y `/configuracion` [API 2], [MD 14], [D2], [guía B1 T15].

`valor(db, clave)` es la **única** forma de leer un parámetro (nadie consulta la
tabla directo), con conversión por tipo y **sin caché** (regla 5: con varios workers
un valor cacheado quedaría distinto tras un PATCH). Las claves son constantes
(`Parametros.*`), como `Codigos`.

`GET /configuracion`: cada rol ve solo las claves de su familia (un rol sin permiso
no ve ni su existencia). `PATCH /configuracion/{clave}`: edita **solo** claves
sembradas (desconocida → 404, nunca crea), con `exigir_permiso(usuario,
fila.permiso_edicion)`, validación por clave (no solo por tipo), control de
concurrencia por `version` (D2) y registro en la bitácora con `motivo` (antes/después,
no en la tabla).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from sgda.core import bitacora
from sgda.core.db import caso_de_uso, sesion_bd
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado
from sgda.core.modelos import ParametroSistema
from sgda.core.seguridad import UsuarioActual, exigir_permiso, usuario_actual
from sgda.core.tiempo import ahora_utc

INACTIVIDAD_SESION_MAX = 720  # 12 h en minutos: tope de `sesion_inactividad_min`


class Parametros:
    """Claves de `parametro_sistema` [API 2], [MD 14]. Nadie escribe la cadena suelta."""

    SESION_INACTIVIDAD_MIN = "sesion_inactividad_min"
    PETICIONES_ANTELACION_MIN = "peticiones_antelacion_min"
    MUCHAS_PETICIONES_UMBRAL = "muchas_peticiones_umbral"
    PETICIONES_PLAZO_ENTREGA_MIN = "peticiones_plazo_entrega_min"
    PERIODO_DURACION_PREDETERMINADA = "periodo_duracion_predeterminada"


class ErrorConfiguracion(RuntimeError):
    """Parámetro ausente o ilegible: falla clara (500 con id de petición), nunca un
    valor por defecto silencioso que oculte el problema."""


# --- Validadores por clave (no solo por tipo) -----------------------------------


def _entero(minimo: int, maximo: int | None = None) -> Callable[[Any], str]:
    def validar(valor: Any) -> str:
        try:
            n = int(valor)
        except (TypeError, ValueError):
            raise DatosInvalidos({"valor": "Debe ser un número entero."}) from None
        if n < minimo or (maximo is not None and n > maximo):
            tope = maximo if maximo is not None else "sin tope"
            raise DatosInvalidos({"valor": f"Fuera de rango (mínimo {minimo}, máximo {tope})."})
        return str(n)

    return validar


def _opciones(*permitidas: str) -> Callable[[Any], str]:
    def validar(valor: Any) -> str:
        if valor not in permitidas:
            raise DatosInvalidos({"valor": f"Valor no permitido (use: {', '.join(permitidas)})."})
        return valor

    return validar


_VALIDADORES: dict[str, Callable[[Any], str]] = {
    Parametros.SESION_INACTIVIDAD_MIN: _entero(1, INACTIVIDAD_SESION_MAX),
    Parametros.PETICIONES_ANTELACION_MIN: _entero(1),
    Parametros.MUCHAS_PETICIONES_UMBRAL: _entero(1),
    Parametros.PETICIONES_PLAZO_ENTREGA_MIN: _entero(1),
    Parametros.PERIODO_DURACION_PREDETERMINADA: _opciones("mensual"),
}

# Qué claves ve cada familia de rol (propuesta S-27): un rol sin permiso no ve ni su
# existencia. La familia es `rol_base` (p. ej. nutricion_lider -> nutricion) o el rol.
_VISIBLES: dict[str, frozenset[str]] = {
    "admin_ti": frozenset({Parametros.SESION_INACTIVIDAD_MIN}),
    "nutricion": frozenset(
        {Parametros.PETICIONES_ANTELACION_MIN, Parametros.MUCHAS_PETICIONES_UMBRAL}
    ),
    "hoteleria": frozenset(
        {Parametros.PETICIONES_PLAZO_ENTREGA_MIN, Parametros.PERIODO_DURACION_PREDETERMINADA}
    ),
}


# --- Lectura (fuente única) -----------------------------------------------------


def _convertir(crudo: str, tipo: str) -> Any:
    if tipo == "entero":
        try:
            return int(crudo)
        except (TypeError, ValueError):
            raise ErrorConfiguracion(f"parámetro no convertible a entero: {crudo!r}") from None
    return crudo


def valor(db: Session, clave: str) -> Any:
    """Valor del parámetro, convertido por su `tipo`. Única forma de leer; sin caché.
    Si falta o no es legible, falla claro (no devuelve un default silencioso)."""
    fila = db.execute(
        select(ParametroSistema.valor, ParametroSistema.tipo).where(ParametroSistema.clave == clave)
    ).first()
    if fila is None:
        raise ErrorConfiguracion(f"parámetro ausente: {clave}")
    return _convertir(fila.valor, fila.tipo)


# --- GET / PATCH ----------------------------------------------------------------


def _familia(usuario: UsuarioActual) -> str:
    return usuario.rol_base or usuario.rol


def listar_visibles(db: Session, usuario: UsuarioActual) -> list[dict]:
    """Parámetros que el usuario puede ver, con valor, quién y cuándo se cambió."""
    claves = _VISIBLES.get(_familia(usuario), frozenset())
    if not claves:
        return []
    filas = (
        db.execute(select(ParametroSistema).where(ParametroSistema.clave.in_(claves)))
        .scalars()
        .all()
    )
    return [
        {
            "clave": f.clave,
            "valor": _convertir(f.valor, f.tipo),
            "tipo": f.tipo,
            "version": f.version,
            "editado_por": f.editado_por,
            "editado_en": f.editado_en.isoformat() + "Z" if f.editado_en else None,
            "puede_editar": f.permiso_edicion in usuario.permisos,
        }
        for f in sorted(filas, key=lambda f: f.clave)
    ]


def editar(
    db: Session, usuario: UsuarioActual, clave: str, valor_nuevo: Any, motivo: str, version: int
) -> dict:
    """Cambia un parámetro sembrado. 404 si la clave no existe (nunca crea); 403 si no
    tiene el permiso de la fila; 409 si la `version` no es la vigente (D2). El `motivo`
    va a la bitácora (antes/después), no a la tabla."""
    fila = db.get(ParametroSistema, clave)
    if fila is None:
        raise NoEncontrado()  # clave desconocida: no se crea por PATCH
    exigir_permiso(usuario, fila.permiso_edicion)
    if fila.version != version:
        raise Conflicto(
            "Otra persona cambió este parámetro; recarga para ver el valor actual.",
            Codigos.CAMBIO_CONCURRENTE,
        )
    validador = _VALIDADORES.get(clave, lambda v: str(v))
    valor_canon = validador(valor_nuevo)
    antes = {"clave": clave, "valor": fila.valor}
    fila.valor = valor_canon
    fila.editado_por = usuario.id
    fila.editado_en = ahora_utc().replace(tzinfo=None)
    db.flush()  # fuerza el UPDATE y el incremento de version (D2); StaleDataError -> 409
    bitacora.registrar(
        db,
        usuario,
        "modificar",
        tabla="parametro_sistema",
        antes=antes,
        despues={"clave": clave, "valor": valor_canon, "motivo": motivo},
    )
    return {"clave": clave, "valor": _convertir(valor_canon, fila.tipo), "version": fila.version}


class CambioConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valor: str | int
    motivo: str = Field(min_length=1, max_length=500)
    version: int


router = APIRouter(prefix="/configuracion", tags=["configuracion"])


@router.get("")
def listar(
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return {"elementos": listar_visibles(db, usuario)}


@router.patch("/{clave}")
def editar_endpoint(
    clave: str,
    entrada: CambioConfig,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    @caso_de_uso
    def _hacer(db: Session) -> dict:
        return editar(db, usuario, clave, entrada.valor, entrada.motivo, entrada.version)

    return _hacer(db)


__all__ = ["Parametros", "editar", "listar_visibles", "router", "valor"]

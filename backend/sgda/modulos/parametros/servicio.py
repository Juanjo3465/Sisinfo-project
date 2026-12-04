"""Casos de uso de `parametros`: periodos, contrato, catálogo, costos, incrementos,
impuestos y franjas [guía P2], [API 6], [MD 6].

`parametros` es nivel 2: solo importa `core` (y `auditoria`/`acceso`/`archivos`/
`inicio` si hiciera falta). No importa `cargas` ni módulos de nivel ≥ 3 [LT 5.1].

La bitácora va por `core.bitacora` (gancho), en la misma transacción del caso de uso.
Toda escritura exige `parametros.editar` (líder de hotelería), salvo las reglas de
franja, que exigen `franjas.reglas_editar` (líder de Nutrición, S-27).

Funciones públicas para los demás módulos (sin `@caso_de_uso`: corren dentro de la
transacción de quien las llama):
- `periodo_de_fecha`, `validar_fecha_no_en_periodo_aprobado`;
- `cambiar_estado_periodo` (lo usa `cierre`, P9);
- `estado_periodo_de_fecha` (lo usan T2–T5 de este mismo paquete).
"""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from sgda.core import bitacora
from sgda.core.configuracion import Parametros, valor
from sgda.core.errores import Conflicto, DatosInvalidos, NoEncontrado
from sgda.core.paginacion import Pagina, paginar
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import ahora_utc
from sgda.modulos.parametros import dominio, repositorio
from sgda.modulos.parametros.esquemas import (
    FiltrosPeriodos,
    PeriodoNuevo,
    PeriodoSalida,
    PeriodoSalidaReducida,
)
from sgda.modulos.parametros.modelos import CambioPeriodo, Periodo

PERMISO_EDITAR = "parametros.editar"
_MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def _instante_naive():
    """Instante actual UTC sin zona, como se guardan los `_en` en la base."""
    return ahora_utc().replace(tzinfo=None)


def _familia(usuario: UsuarioActual) -> str:
    return usuario.rol_base or usuario.rol


# --- Funciones públicas (sin transacción propia) --------------------------------


def periodo_de_fecha(db: Session, fecha: date) -> Periodo | None:
    """Periodo cuyo rango contiene `fecha`, o `None` si no hay ninguno."""
    return repositorio.periodo_de_fecha(db, fecha)


def estado_periodo_de_fecha(db: Session, fecha: date) -> str | None:
    """Estado del periodo de `fecha` (`abierto`/`cerrando`/`en_revision`/`aprobado`)
    o `None` si la fecha no cae en ningún periodo."""
    periodo = repositorio.periodo_de_fecha(db, fecha)
    return periodo.estado if periodo is not None else None


def validar_fecha_no_en_periodo_aprobado(db: Session, fecha: date) -> None:
    """Lanza 409 `periodo_aprobado` si `fecha` cae en un periodo aprobado. La usan
    las escrituras de P3–P9 y el gancho de B2, y las propias escrituras de P2
    (cambios de costo, incremento, impuesto, horario, regla)."""
    periodo = repositorio.periodo_de_fecha(db, fecha)
    estado = periodo.estado if periodo is not None else None
    descripcion = periodo.nombre if periodo is not None else "del día"
    dominio.exigir_fecha_no_en_periodo_aprobado(estado, descripcion)


def cambiar_estado_periodo(
    db: Session,
    periodo_id: int,
    de_estado: str,
    a_estado: str,
    usuario_id: int,
    justificacion: str | None = None,
) -> Periodo:
    """Transición de estado de un periodo, con bloqueo y registro en `cambio_periodo`.
    La usa `cierre` (P9) para `abierto→cerrando→en_revision→aprobado`. Corre dentro
    de la transacción del caso de uso del que llama (no abre una nueva)."""
    periodo = repositorio.bloquear_periodo(db, periodo_id)
    if periodo is None:
        raise NoEncontrado("El periodo no existe.")
    if periodo.estado != de_estado:
        raise Conflicto(
            f"El periodo {periodo.nombre} ya no está en estado «{de_estado}» "
            f"(ahora es «{periodo.estado}»).",
            codigo="cambio_concurrente",
        )
    if a_estado not in dominio.ESTADOS_PERIODO:
        raise DatosInvalidos({"estado": f"Estado no válido: {a_estado}."})
    periodo.estado = a_estado
    db.add(
        CambioPeriodo(
            periodo_id=periodo.id,
            en=_instante_naive(),
            de_estado=de_estado,
            a_estado=a_estado,
            usuario_id=usuario_id,
            justificacion=justificacion,
        )
    )
    db.flush()
    return periodo


# --- GET /periodos --------------------------------------------------------------


def listar_periodos(db: Session, usuario: UsuarioActual, filtros: FiltrosPeriodos) -> dict:
    """Lista de periodos. `hoteleria` ve todos los campos; `nutricion` y `docencia`
    reciben solo nombre, fechas y estado [API 6].

    Lectura abierta a cualquier usuario autenticado (no hay un permiso nombrado para
    consultar periodos en el catálogo de B1): la protección es la sesión válida y el
    alcance de datos (reducido fuera de hotelería)."""
    consulta = repositorio.consulta_periodos(db, filtros.estado, filtros.desde, filtros.hasta)
    pagina: Pagina[Periodo] = paginar(db, consulta, filtros)
    reducido = _familia(usuario) != "hoteleria"
    esquema = PeriodoSalidaReducida if reducido else PeriodoSalida
    return {
        "elementos": [esquema.model_validate(p).model_dump() for p in pagina.elementos],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


# --- POST /periodos (abrir periodo) ---------------------------------------------


def _nombre_periodo(desde: date, hasta: date, tipo: str) -> str:
    """Nombre legible del periodo. Mensual: «Noviembre 2026»; si no, el rango."""
    if tipo == "mensual" and desde.month == hasta.month and desde.year == hasta.year:
        return f"{_MESES[desde.month - 1].capitalize()} {desde.year}"
    return f"{desde.isoformat()} a {hasta.isoformat()}"


def abrir_periodo(db: Session, usuario: UsuarioActual, datos: PeriodoNuevo) -> dict:
    """Abre un periodo: valida no traslape (409 `ya_existe`), lo asocia al contrato
    vigente para el rango, lo crea en estado `abierto` y registra `cambio_periodo` y
    bitácora [API 6], [MD 6]."""
    exigir_permiso(usuario, PERMISO_EDITAR)

    traslape = repositorio.periodos_que_traslapan(db, datos.desde, datos.hasta)
    if traslape is not None:
        raise Conflicto(
            f"El periodo se traslapa con «{traslape.nombre}» "
            f"({traslape.desde.isoformat()} a {traslape.hasta.isoformat()}).",
            codigo="ya_existe",
        )

    # El periodo pertenece al contrato vigente al inicio del rango (o al más reciente).
    contrato = repositorio.contrato_vigente_en(
        db, datos.desde
    ) or repositorio.contrato_mas_reciente(db)
    if contrato is None:
        raise Conflicto(
            "No hay un contrato registrado para asociar el periodo; crea el contrato primero.",
            codigo="ya_existe",
        )

    tipo = datos.tipo or valor(db, Parametros.PERIODO_DURACION_PREDETERMINADA)
    nombre = datos.nombre or _nombre_periodo(datos.desde, datos.hasta, tipo)
    periodo = Periodo(
        contrato_id=contrato.id,
        nombre=nombre,
        tipo=tipo,
        desde=datos.desde,
        hasta=datos.hasta,
        observacion=datos.observacion,
        estado=dominio.ESTADO_ABIERTO,
        version=1,
    )
    db.add(periodo)
    db.flush()
    db.add(
        CambioPeriodo(
            periodo_id=periodo.id,
            en=_instante_naive(),
            de_estado="",
            a_estado=dominio.ESTADO_ABIERTO,
            usuario_id=usuario.id,
            justificacion=datos.observacion,
        )
    )
    bitacora.registrar(
        db,
        usuario,
        "crear",
        tabla="periodo",
        registro_id=periodo.id,
        despues={
            "nombre": nombre,
            "tipo": tipo,
            "desde": datos.desde.isoformat(),
            "hasta": datos.hasta.isoformat(),
        },
    )
    return PeriodoSalida.model_validate(periodo).model_dump()

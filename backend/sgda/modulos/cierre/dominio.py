"""Reglas puras de cierre, novedades y ajustes (P9) [API 12], [MD 2.7-2.9], [MD 12].

Sin acceso a base de datos ni efectos: solo mapas canónicos y funciones puras que se
prueban en aislamiento. El servicio (`servicio.py`) y los manejadores las usan para
decidir destinos, validar resoluciones y generar claves deterministas de novedad.
"""

from __future__ import annotations

from datetime import date

from sgda.core.errores import Codigos, Conflicto, DatosInvalidos

# --- Catálogo de tipos de novedad [API 12] --------------------------------------

TIPO_MUCHAS_PETICIONES = "muchas_peticiones"
TIPO_CAMBIO_DIETA_ENVIADA = "cambio_dieta_enviada"
TIPO_NO_ELABORADA = "no_elaborada"
TIPO_NO_ENTREGADA = "no_entregada"
TIPO_ENVIO_SIN_CONFIRMAR = "envio_sin_confirmar"
TIPO_COMIDA_SIN_CONVENIO = "comida_sin_convenio"
TIPO_COMIDA_SOBRE_LIMITE = "comida_sobre_limite"
TIPO_DIFERENCIA_BIOMETRICO = "diferencia_biometrico"

TIPOS = frozenset(
    {
        TIPO_MUCHAS_PETICIONES,
        TIPO_CAMBIO_DIETA_ENVIADA,
        TIPO_NO_ELABORADA,
        TIPO_NO_ENTREGADA,
        TIPO_ENVIO_SIN_CONFIRMAR,
        TIPO_COMIDA_SIN_CONVENIO,
        TIPO_COMIDA_SOBRE_LIMITE,
        TIPO_DIFERENCIA_BIOMETRICO,
    }
)

# Momento en que surge cada novedad (operativa durante el periodo, o en el cierre).
MOMENTO_OPERATIVA = "operativa"
MOMENTO_CIERRE = "cierre"

MOMENTO_POR_TIPO: dict[str, str] = {
    TIPO_MUCHAS_PETICIONES: MOMENTO_OPERATIVA,
    TIPO_CAMBIO_DIETA_ENVIADA: MOMENTO_OPERATIVA,
    TIPO_NO_ELABORADA: MOMENTO_OPERATIVA,
    TIPO_NO_ENTREGADA: MOMENTO_OPERATIVA,
    TIPO_ENVIO_SIN_CONFIRMAR: MOMENTO_OPERATIVA,
    TIPO_COMIDA_SIN_CONVENIO: MOMENTO_CIERRE,
    TIPO_COMIDA_SOBRE_LIMITE: MOMENTO_CIERRE,
    TIPO_DIFERENCIA_BIOMETRICO: MOMENTO_CIERRE,
}

# Origen (pacientes / médicos) de cada tipo, para el campo `novedad.origen`.
ORIGEN_PACIENTES = "pacientes"
ORIGEN_MEDICOS = "medicos"

ORIGEN_POR_TIPO: dict[str, str] = {
    TIPO_MUCHAS_PETICIONES: ORIGEN_PACIENTES,
    TIPO_CAMBIO_DIETA_ENVIADA: ORIGEN_PACIENTES,
    TIPO_NO_ELABORADA: ORIGEN_PACIENTES,
    TIPO_NO_ENTREGADA: ORIGEN_PACIENTES,
    TIPO_ENVIO_SIN_CONFIRMAR: ORIGEN_PACIENTES,
    TIPO_COMIDA_SIN_CONVENIO: ORIGEN_MEDICOS,
    TIPO_COMIDA_SOBRE_LIMITE: ORIGEN_MEDICOS,
    TIPO_DIFERENCIA_BIOMETRICO: ORIGEN_MEDICOS,
}

# --- Destinos por tipo [API 12 «Novedades»] -------------------------------------
# Conjunto de `rol_codigo` (rol base) que recibe cada tipo en su bandeja.

DESTINOS_POR_TIPO: dict[str, frozenset[str]] = {
    TIPO_MUCHAS_PETICIONES: frozenset({"nutricion", "enfermeria", "hoteleria"}),
    TIPO_CAMBIO_DIETA_ENVIADA: frozenset({"nutricion", "contratista", "hoteleria"}),
    TIPO_NO_ELABORADA: frozenset({"nutricion", "hoteleria"}),
    TIPO_NO_ENTREGADA: frozenset({"nutricion", "hoteleria"}),
    TIPO_ENVIO_SIN_CONFIRMAR: frozenset({"contratista", "hoteleria"}),
    TIPO_COMIDA_SIN_CONVENIO: frozenset({"docencia", "hoteleria"}),
    TIPO_COMIDA_SOBRE_LIMITE: frozenset({"docencia", "hoteleria"}),
    TIPO_DIFERENCIA_BIOMETRICO: frozenset({"hoteleria"}),
}

# --- Resultados permitidos al resolver [API 12 «Resolver»], D2 -------------------

RESULTADO_SE_PAGA = "se_paga"
RESULTADO_NO_SE_PAGA = "no_se_paga"
RESULTADO_INFORMATIVA = "informativa"

# Qué resultados admite `POST /novedades/{id}/resolver` según el tipo (CL-03).
RESULTADOS_PERMITIDOS_POR_TIPO: dict[str, frozenset[str]] = {
    # `muchas_peticiones` NO se resuelve por aquí: se cierra con /cerrar.
    TIPO_CAMBIO_DIETA_ENVIADA: frozenset({RESULTADO_SE_PAGA, RESULTADO_NO_SE_PAGA}),
    TIPO_NO_ELABORADA: frozenset({RESULTADO_INFORMATIVA}),
    TIPO_NO_ENTREGADA: frozenset({RESULTADO_SE_PAGA, RESULTADO_NO_SE_PAGA}),
    TIPO_ENVIO_SIN_CONFIRMAR: frozenset({RESULTADO_SE_PAGA, RESULTADO_NO_SE_PAGA}),
    TIPO_COMIDA_SIN_CONVENIO: frozenset({RESULTADO_INFORMATIVA}),
    TIPO_COMIDA_SOBRE_LIMITE: frozenset({RESULTADO_INFORMATIVA}),
    TIPO_DIFERENCIA_BIOMETRICO: frozenset({RESULTADO_SE_PAGA, RESULTADO_NO_SE_PAGA}),
}

# Tipos en que `se_paga` exige acompañar un ajuste (D2): "se paga (con ajuste)".
TIPOS_SE_PAGA_EXIGE_AJUSTE: frozenset[str] = frozenset(
    {TIPO_ENVIO_SIN_CONFIRMAR, TIPO_DIFERENCIA_BIOMETRICO}
)

# --- Estados de novedad ---------------------------------------------------------

ESTADO_ABIERTA = "abierta"
ESTADO_RESUELTA_SE_PAGA = "resuelta_se_paga"
ESTADO_RESUELTA_NO_SE_PAGA = "resuelta_no_se_paga"
ESTADO_CERRADA = "cerrada"

ESTADO_RESUELTA_POR_RESULTADO: dict[str, str] = {
    RESULTADO_SE_PAGA: ESTADO_RESUELTA_SE_PAGA,
    RESULTADO_NO_SE_PAGA: ESTADO_RESUELTA_NO_SE_PAGA,
    RESULTADO_INFORMATIVA: ESTADO_CERRADA,
}

# --- Acciones de ajuste [API 12 «Ajustes»], S-26 --------------------------------

ACCION_ANADIR = "anadir"
ACCION_ANULAR = "anular"
ACCION_MODIFICAR = "modificar"
ACCION_VALOR = "valor"

ACCIONES_AJUSTE = frozenset({ACCION_ANADIR, ACCION_ANULAR, ACCION_MODIFICAR, ACCION_VALOR})
CONCEPTOS_VALOR = frozenset({"dieta", "adicional", "menu_medico", "otro"})


# --- Funciones puras ------------------------------------------------------------


def destinos_de(tipo: str) -> frozenset[str]:
    """Roles base que reciben una novedad de `tipo`. Vacío si el tipo es desconocido."""
    return DESTINOS_POR_TIPO.get(tipo, frozenset())


def rol_es_destino(tipo: str, rol_base: str | None) -> bool:
    """¿El `rol_base` recibe este tipo de novedad? `admin_ti` nunca (CL-11)."""
    if not rol_base or rol_base == "admin_ti":
        return False
    return rol_base in destinos_de(tipo)


def exigir_resultado_valido(tipo: str, resultado: str) -> None:
    """Valida que `resultado` sea admitido para `tipo` al resolver (CL-03).
    Lanza 400 `datos_invalidos` si no. `muchas_peticiones` no se resuelve aquí."""
    permitidos = RESULTADOS_PERMITIDOS_POR_TIPO.get(tipo)
    if permitidos is None:
        raise DatosInvalidos(
            {"resultado": "Este tipo de novedad no se resuelve con esta acción."}
        )
    if resultado not in permitidos:
        opciones = ", ".join(sorted(permitidos))
        raise DatosInvalidos(
            {"resultado": f"No es válido para «{tipo}». Opciones: {opciones}."}
        )


def exige_ajuste(tipo: str, resultado: str) -> bool:
    """¿La resolución exige traer `ajuste`? (D2) Solo `se_paga` de envío/biométrico."""
    return resultado == RESULTADO_SE_PAGA and tipo in TIPOS_SE_PAGA_EXIGE_AJUSTE


def estado_tras_resolver(resultado: str) -> str:
    """Estado final de la novedad según el resultado de la resolución."""
    estado = ESTADO_RESUELTA_POR_RESULTADO.get(resultado)
    if estado is None:
        raise DatosInvalidos({"resultado": "Resultado de resolución no reconocido."})
    return estado


def exigir_novedad_abierta(estado: str, que: str, quien: str, cuando) -> None:
    """Exige que la novedad esté `abierta` antes de resolver/cerrar (CL-04).
    Si ya fue tratada, lanza 409 `ya_enviado` con quién y cuándo."""
    if estado == ESTADO_ABIERTA:
        return
    from sgda.core.concurrencia import mensaje_conflicto

    raise Conflicto(
        mensaje_conflicto(que, quien, cuando, accion="resuelta"),
        codigo=Codigos.YA_ENVIADO,
    )


def validar_ajuste_valor(concepto: str | None, valor) -> dict[str, str]:
    """Reglas del ajuste de solo monto (`accion='valor'`, S-26, CL-06).
    Devuelve un dict de errores de campo (vacío si es válido)."""
    errores: dict[str, str] = {}
    if concepto not in CONCEPTOS_VALOR:
        errores["concepto"] = "Elige un concepto válido (dieta, adicional, menu_medico, otro)."
    if valor is None or valor == 0:
        errores["valor"] = "El monto debe ser distinto de cero."
    return errores


def clave_novedad(tipo: str, *partes: object) -> str:
    """Clave determinista y única por `(periodo_id, clave)` [API 12], CL-02/CL-09.

    Igual entrada -> igual clave, para que re-ejecutar el cruce o la revisión no
    duplique novedades. Las `partes` identifican el hecho (fecha, franja, registro)."""
    cuerpo = ":".join("" if p is None else str(p) for p in partes)
    return f"{tipo}:{cuerpo}"


def clave_tardia(clave_base: str, carga_id: int) -> str:
    """Clave de una novedad nacida al revisar datos tardíos que contradicen una ya
    resuelta (CL-09): distinta de la original para no chocar con ella."""
    return f"{clave_base}:tardia:{carga_id}"


def periodo_vencido(hasta: date, hoy_local: date) -> bool:
    """¿La última fecha del periodo ya pasó en hora local de Bogotá? (D4)."""
    return hoy_local > hasta


__all__ = [
    "ACCIONES_AJUSTE",
    "ACCION_ANADIR",
    "ACCION_ANULAR",
    "ACCION_MODIFICAR",
    "ACCION_VALOR",
    "CONCEPTOS_VALOR",
    "DESTINOS_POR_TIPO",
    "ESTADO_ABIERTA",
    "ESTADO_CERRADA",
    "ESTADO_RESUELTA_NO_SE_PAGA",
    "ESTADO_RESUELTA_SE_PAGA",
    "MOMENTO_CIERRE",
    "MOMENTO_OPERATIVA",
    "MOMENTO_POR_TIPO",
    "ORIGEN_MEDICOS",
    "ORIGEN_PACIENTES",
    "ORIGEN_POR_TIPO",
    "RESULTADOS_PERMITIDOS_POR_TIPO",
    "RESULTADO_INFORMATIVA",
    "RESULTADO_NO_SE_PAGA",
    "RESULTADO_SE_PAGA",
    "TIPOS",
    "TIPOS_SE_PAGA_EXIGE_AJUSTE",
    "clave_novedad",
    "clave_tardia",
    "destinos_de",
    "estado_tras_resolver",
    "exige_ajuste",
    "exigir_novedad_abierta",
    "exigir_resultado_valido",
    "periodo_vencido",
    "rol_es_destino",
    "validar_ajuste_valor",
]

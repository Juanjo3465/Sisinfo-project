"""Trabajo `revisar_periodo`: revisión de datos tardíos (P9) [API 12.1 paso 5], [MD 2.9].

Corre al llegar `DATOS_TARDIOS_INCLUIDOS` (B2, al aplicar una carga tardía) y mira solo
las fechas de esa carga. Según la fuente:

- **Médicos** (biométrico, `PC-03`, Excel de convenios): recalcula las novedades de cierre
  con P7. Crea las que aparecen (`detectada_por_carga_id`), cierra solas las abiertas que
  ya no aplican (`cerrada_por_carga_id`) y, si una ya resuelta por el líder dejó de
  aplicar, crea una novedad nueva para que decida (CL-09). Nunca toca una resuelta.
- **Envíos** (`PC-02`): cierra sola `envio_sin_confirmar` cuando la sección ya no tiene
  nada pendiente (CL-10). Si estaba resuelta como «no se paga», crea una novedad nueva.

Es reiniciable e idempotente: las claves son deterministas por `(periodo_id, clave)`.
"""

from __future__ import annotations

from datetime import date

from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.cierre import dominio, operativas, puertos, repositorio
from sgda.modulos.cierre.modelos import Novedad
from sgda.modulos.parametros import servicio as parametros

TIPOS_MEDICOS = (
    dominio.TIPO_COMIDA_SIN_CONVENIO,
    dominio.TIPO_COMIDA_SOBRE_LIMITE,
    dominio.TIPO_DIFERENCIA_BIOMETRICO,
)
ESTADOS_RESUELTA = (dominio.ESTADO_RESUELTA_SE_PAGA, dominio.ESTADO_RESUELTA_NO_SE_PAGA)
CONTRADICE = (
    "La carga tardía #{carga} cambió una situación que ya resolviste (novedad #{novedad}); "
    "revisa la resolución."
)
_CAMPOS_COPIADOS = (
    "franja_id",
    "servicio_id",
    "seccion_id",
    "paciente_id",
    "medico_id",
    "dieta_programada_id",
    "observacion_dieta_id",
    "peticion_extra_id",
    "comida_medico_id",
    "registros_afectados",
    "valor_en_juego",
)


def _fuentes(carga: dict | None) -> set[str]:
    """Qué reglas aplica una carga tardía. Sin datos de la carga, todas."""
    if carga is None:
        return {"medicos", "envios"}
    tipo, subtipo = carga.get("tipo"), carga.get("subtipo")
    if tipo in ("biometrico", "convenios") or (tipo == "contingencia" and subtipo == "pc03"):
        return {"medicos"}
    if tipo == "contingencia" and subtipo == "pc02":
        return {"envios"}
    return set()


def _cerrada_por_carga(carga_id: int | None) -> str:
    return (
        f"Resuelta por la carga tardía #{carga_id}." if carga_id else "Resuelta por datos tardíos."
    )


def _contradiccion(db, novedad: Novedad, carga_id: int | None) -> bool:
    """Crea una novedad nueva, con clave distinguible, para que el líder revise (CL-09)."""
    clave = dominio.clave_tardia(novedad.clave, int(carga_id or 0))
    nueva = operativas.crear_novedad(
        db,
        novedad.tipo,
        clave,
        novedad.fecha_servicio,
        que_paso=CONTRADICE.format(carga=carga_id or "-", novedad=novedad.id)[:255],
        detectada_por_carga_id=carga_id,
        **{c: getattr(novedad, c) for c in _CAMPOS_COPIADOS},
    )
    return nueva is not None


def _revisar_medicos(db, periodo_id: int, desde: date, hasta: date, carga_id) -> dict:
    from sgda.modulos.cierre import servicio  # evita ciclo: servicio importa este módulo

    actuales = [
        d
        for d in servicio._novedades_de_medicos(db, puertos.puerto_medicos(), periodo_id)
        if desde <= d["campos"]["fecha_servicio"] <= hasta
    ]
    claves = {d["clave"] for d in actuales}
    creadas = cerradas = contradichas = 0
    for datos in actuales:
        if repositorio.novedad_por_clave(db, periodo_id, datos["clave"]) is None:
            datos["campos"]["detectada_por_carga_id"] = carga_id
            if servicio._crear_novedad_idempotente(db, periodo_id, datos) is not None:
                creadas += 1
    for novedad in repositorio.novedades_por_tipos_en_rango(
        db, periodo_id, TIPOS_MEDICOS, desde, hasta
    ):
        if novedad.clave in claves or ":tardia:" in novedad.clave:
            continue
        if operativas.cerrar_sola(db, novedad, _cerrada_por_carga(carga_id), carga_id=carga_id):
            cerradas += 1
        elif novedad.estado in ESTADOS_RESUELTA and _contradiccion(db, novedad, carga_id):
            contradichas += 1
    return {"creadas": creadas, "cerradas": cerradas, "contradichas": contradichas}


def _revisar_envios(db, periodo_id: int, desde: date, hasta: date, carga_id) -> dict:
    cerradas = contradichas = 0
    for novedad in repositorio.novedades_por_tipos_en_rango(
        db, periodo_id, (dominio.TIPO_ENVIO_SIN_CONFIRMAR,), desde, hasta
    ):
        if ":tardia:" in novedad.clave or novedad.seccion_id is None:
            continue
        pendientes = operativas.pendientes_de_seccion(
            db, novedad.fecha_servicio, novedad.franja_id, novedad.seccion_id
        )
        if pendientes["dietas"] or pendientes["peticiones"]:
            continue
        if operativas.cerrar_sola(db, novedad, _cerrada_por_carga(carga_id), carga_id=carga_id):
            cerradas += 1
        elif novedad.estado == dominio.ESTADO_RESUELTA_NO_SE_PAGA and _contradiccion(
            db, novedad, carga_id
        ):
            contradichas += 1
    return {"creadas": 0, "cerradas": cerradas, "contradichas": contradichas}


def revisar_periodo(db, trabajo, yo: str) -> dict:
    periodo_id = int(trabajo.datos["periodo_id"])
    carga_id = trabajo.datos.get("carga_id")
    totales = {"creadas": 0, "cerradas": 0, "contradichas": 0}
    with db.begin():
        periodo = parametros.obtener_periodo(db, periodo_id)
        if periodo is None:
            return {"revisado": False, "periodo_id": periodo_id, **totales}
        carga = None
        desde, hasta = periodo.desde, periodo.hasta
        if carga_id is not None:
            carga = next(iter(cargas.cargas_de_origen(db, [int(carga_id)])), None)
            minimo, maximo = cargas.rango_fechas_validas_carga(db, int(carga_id))
            # El Excel de convenios no trae fecha por fila: se revisa todo el periodo.
            if minimo is not None and maximo is not None:
                desde, hasta = max(minimo, periodo.desde), min(maximo, periodo.hasta)
        fuentes = _fuentes(carga)
        for fuente, revisar in (("medicos", _revisar_medicos), ("envios", _revisar_envios)):
            if fuente in fuentes:
                for clave, n in revisar(db, periodo_id, desde, hasta, carga_id).items():
                    totales[clave] += n
    return {"revisado": True, "periodo_id": periodo_id, "carga_id": carga_id, **totales}


__all__ = ["revisar_periodo"]

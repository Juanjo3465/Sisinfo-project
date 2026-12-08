"""Lector del reporte biométrico registrado en `cargas` (B2) con `tipo = "biometrico"`
[API 5], [API 11], [API 12.1], [LT 5.4], [SUP S-17, S-41].

Al importarse (lo hacen `main.py` y `trabajador.py`), registra `LectorBiometrico()` en
`cargas.servicio.registrar_lector`.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, time
from typing import Any, BinaryIO
from zoneinfo import ZoneInfo

import openpyxl
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from sgda.core import eventos
from sgda.modulos.cargas import servicio as cargas_servicio
from sgda.modulos.cargas.servicio import (
    ArchivoIlegible,
    ContextoCarga,
    FilaLeida,
    FilaParaAplicar,
    Lectura,
    ObservacionDetectada,
    ResultadoAplicacion,
    ResultadoFila,
)
from sgda.modulos.consumos_medicos import dominio, repositorio
from sgda.modulos.consumos_medicos.modelos import Marcacion
from sgda.modulos.convenios import servicio as convenios_servicio
from sgda.modulos.parametros import servicio as parametros_servicio

PERMISO_CARGAR_BIOMETRICO = "cargas.biometrico"
_ZONA_BOGOTA = ZoneInfo("America/Bogota")
_RE_ESPACIOS = re.compile(r"\s+")
_RE_AM_ES = re.compile(r"(?<=\d|\s)a\.?\s*m\.?(?=\s|$)", re.IGNORECASE)
_RE_PM_ES = re.compile(r"(?<=\d|\s)p\.?\s*m\.?(?=\s|$)", re.IGNORECASE)

# Encabezados normalizados admitidos para el archivo del biométrico [D2, SUP S-17].
_ALIAS_COLUMNAS: dict[str, str] = {
    "documento": "documento",
    "documento de identidad": "documento",
    "numero de documento": "documento",
    "no. documento": "documento",
    "no documento": "documento",
    "cedula": "documento",
    "identificacion": "documento",
    "id": "documento",
    "id usuario": "documento",
    "codigo": "documento",
    "cc": "documento",
    "fecha y hora": "fecha_hora",
    "fecha/hora": "fecha_hora",
    "fecha_hora": "fecha_hora",
    "fecha hora": "fecha_hora",
    "marcacion": "fecha_hora",
    "hora marcacion": "fecha_hora",
    "timestamp": "fecha_hora",
    "fecha": "fecha",
    "dia": "fecha",
    "fecha marcacion": "fecha",
    "hora": "hora",
    "tiempo": "hora",
    "nombre": "nombre",
    "nombres": "nombre",
    "nombre completo": "nombre",
    "nombres y apellidos": "nombre",
    "usuario": "nombre",
    "empleado": "nombre",
    "medico": "nombre",
}

_FORMATOS_FECHA_HORA = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d-%m-%Y %H:%M:%S",
    "%d-%m-%Y %H:%M",
    "%Y/%m/%d %H:%M:%S",
    "%Y/%m/%d %H:%M",
    "%Y-%m-%d %I:%M:%S %p",
    "%Y-%m-%d %I:%M %p",
    "%d/%m/%Y %I:%M:%S %p",
    "%d/%m/%Y %I:%M %p",
    "%d-%m-%Y %I:%M:%S %p",
    "%d-%m-%Y %I:%M %p",
)

_FORMATOS_FECHA = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%Y/%m/%d",
)

_FORMATOS_HORA = (
    "%H:%M:%S",
    "%H:%M",
    "%I:%M:%S %p",
    "%I:%M %p",
)


def _normalizar_encabezado(valor: Any) -> str:
    if valor is None:
        return ""
    limpio = _RE_ESPACIOS.sub(" ", str(valor).strip())
    descompuesto = unicodedata.normalize("NFKD", limpio)
    sin_marcas = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return sin_marcas.lower()


def _normalizar_am_pm(texto: str) -> str:
    limpio = _RE_ESPACIOS.sub(" ", texto.strip())
    limpio = _RE_AM_ES.sub(" AM", limpio)
    limpio = _RE_PM_ES.sub(" PM", limpio)
    return _RE_ESPACIOS.sub(" ", limpio).strip()


def _texto_documento(valor: Any) -> str:
    """Lee el documento siempre como texto, preservando ceros a la izquierda [D2]."""
    if valor is None or isinstance(valor, bool):
        return ""
    if isinstance(valor, int):
        return str(valor)
    if isinstance(valor, float):
        if valor.is_integer():
            return str(int(valor))
        return str(valor).strip()
    return str(valor).strip()


def _parsear_fecha_hora_local(
    valor_fh: Any, valor_fecha: Any = None, valor_hora: Any = None
) -> datetime | None:
    """Interpreta fecha y hora local (Bogotá) desde celdas Excel o texto CSV.

    Soporta 24 h, 12 h AM/PM (incluyendo `a. m.` / `p. m.` y formatos pegados como `12:30p.m.`)
    y `datetime` con `tzinfo` (convertido a `America/Bogota`).

    Si `valor_fecha` y `valor_hora` están presentes y producen un instante distinto a `valor_fh`
    (p. ej., tras corregir `fecha` o `hora` en B2 manteniendo un `fecha_hora` previo), prevalece
    la recomposición desde `fecha + hora`.
    """
    dt_fh: datetime | None = None
    if isinstance(valor_fh, datetime):
        if valor_fh.tzinfo is not None:
            dt_fh = valor_fh.astimezone(_ZONA_BOGOTA).replace(tzinfo=None)
        else:
            dt_fh = valor_fh
    elif valor_fh is not None and str(valor_fh).strip():
        texto = _normalizar_am_pm(str(valor_fh))
        try:
            iso = datetime.fromisoformat(texto.replace("Z", "+00:00"))
            dt_fh = iso.astimezone(_ZONA_BOGOTA).replace(tzinfo=None) if iso.tzinfo else iso
        except ValueError:
            for fmt in _FORMATOS_FECHA_HORA:
                try:
                    dt_fh = datetime.strptime(texto, fmt)
                    break
                except ValueError:
                    continue

    # Combinación de columnas separadas `Fecha` + `Hora` (o corrección parcial en B2).
    fecha_parsed: date | None = None
    hora_parsed: time | None = None

    if isinstance(valor_fecha, datetime):
        dt_f = (
            valor_fecha.astimezone(_ZONA_BOGOTA) if valor_fecha.tzinfo is not None else valor_fecha
        )
        fecha_parsed = dt_f.date()
    elif isinstance(valor_fecha, date):
        fecha_parsed = valor_fecha
    elif valor_fecha is not None and str(valor_fecha).strip():
        texto_f = str(valor_fecha).strip()
        for fmt in _FORMATOS_FECHA:
            try:
                fecha_parsed = datetime.strptime(texto_f, fmt).date()
                break
            except ValueError:
                continue

    if isinstance(valor_hora, datetime):
        dt_h = valor_hora.astimezone(_ZONA_BOGOTA) if valor_hora.tzinfo is not None else valor_hora
        hora_parsed = dt_h.time().replace(tzinfo=None)
    elif isinstance(valor_hora, time):
        hora_parsed = valor_hora.replace(tzinfo=None)
    elif valor_hora is not None and str(valor_hora).strip():
        texto_h = _normalizar_am_pm(str(valor_hora))
        for fmt in _FORMATOS_HORA:
            try:
                hora_parsed = datetime.strptime(texto_h, fmt).time()
                break
            except ValueError:
                continue

    if fecha_parsed is not None and hora_parsed is not None:
        dt_compuesto = datetime.combine(fecha_parsed, hora_parsed)
        if dt_fh is None or dt_compuesto != dt_fh:
            return dt_compuesto
        return dt_fh

    if dt_fh is not None:
        if fecha_parsed is not None and fecha_parsed != dt_fh.date():
            dt_fh = datetime.combine(fecha_parsed, dt_fh.time())
        if hora_parsed is not None and hora_parsed != dt_fh.time():
            dt_fh = datetime.combine(dt_fh.date(), hora_parsed)
        return dt_fh

    return None


def _local_a_utc_naive(dt_local: datetime) -> datetime:
    return dt_local.replace(tzinfo=_ZONA_BOGOTA).astimezone(UTC).replace(tzinfo=None)


def _leer_matriz_csv(flujo: BinaryIO) -> list[list[Any]]:
    crudo = flujo.read()
    try:
        texto = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = crudo.decode("latin-1")
    muestra = texto[:4096]
    delimitador = ";" if muestra.count(";") > muestra.count(",") else ","
    lector_csv = csv.reader(io.StringIO(texto), delimiter=delimitador)
    return [list(fila) for fila in lector_csv]


def _leer_matriz_xlsx(flujo: BinaryIO) -> list[list[Any]]:
    try:
        libro = openpyxl.load_workbook(flujo, data_only=True, read_only=True)
    except Exception as exc:
        raise ArchivoIlegible("No se pudo abrir el archivo Excel del biométrico.") from exc
    try:
        hoja = libro.active
        if hoja is None:
            raise ArchivoIlegible("El archivo Excel del biométrico no tiene hojas.")
        return [list(fila) for fila in hoja.iter_rows(values_only=True)]
    finally:
        libro.close()


def _detectar_encabezados(matriz: Sequence[Sequence[Any]]) -> tuple[int, dict[str, int]]:
    """Ubica la fila de encabezados dentro de las primeras 10 filas del archivo."""
    for idx, fila in enumerate(matriz[:10]):
        mapa: dict[str, int] = {}
        for col_idx, celda in enumerate(fila):
            canon = _ALIAS_COLUMNAS.get(_normalizar_encabezado(celda))
            if canon and canon not in mapa:
                mapa[canon] = col_idx
        if "documento" in mapa and ("fecha_hora" in mapa or ("fecha" in mapa and "hora" in mapa)):
            return idx, mapa
    raise ArchivoIlegible(
        "El archivo del biométrico debe incluir encabezados de «Documento» y "
        "«Fecha y hora» (o «Fecha» y «Hora»)."
    )


def _fecha_hora_de_fila_aplicar(fila: FilaParaAplicar) -> datetime | None:
    fh_raw = fila.correcciones.get("fecha_hora", fila.datos.get("fecha_hora"))
    f_raw = fila.correcciones.get("fecha", fila.datos.get("fecha"))
    h_raw = fila.correcciones.get("hora", fila.datos.get("hora"))
    if "fecha_hora" in fila.correcciones and (
        "fecha" not in fila.correcciones and "hora" not in fila.correcciones
    ):
        return _parsear_fecha_hora_local(fh_raw, None, None)
    return _parsear_fecha_hora_local(fh_raw, f_raw, h_raw)


class LectorBiometrico:
    """Lector B2 para el reporte del reloj biométrico (`tipo = "biometrico"`) [SUP S-17]."""

    tipo: str = "biometrico"
    subtipos: tuple[str, ...] = ()
    campos_requeridos: tuple[str, ...] = ()

    def permiso_cargar(self, subtipo: str | None) -> str:
        return PERMISO_CARGAR_BIOMETRICO

    def validar_campos(self, db: Session, campos: Mapping[str, Any]) -> Mapping[str, str]:
        return {}

    def leer(self, flujo: BinaryIO, tipo_archivo: str) -> Lectura:
        if tipo_archivo == "csv":
            matriz = _leer_matriz_csv(flujo)
        elif tipo_archivo == "xlsx":
            matriz = _leer_matriz_xlsx(flujo)
        elif tipo_archivo == "xls":
            raise ArchivoIlegible(
                "El formato .xls antiguo no es compatible; guarde el reporte del biométrico "
                "como .xlsx o .csv."
            )
        else:
            raise ArchivoIlegible(f"Tipo de archivo no admitido para biométrico: {tipo_archivo}.")

        if not matriz:
            raise ArchivoIlegible("El archivo del biométrico está vacío.")

        idx_enc, mapa = _detectar_encabezados(matriz)
        filas: list[FilaLeida] = []
        for num_fila, raw in enumerate(matriz[idx_enc + 1 :], start=idx_enc + 2):
            if not any(c is not None and str(c).strip() != "" for c in raw):
                continue

            def _celda(clave: str, _raw=raw) -> Any:
                pos = mapa.get(clave)
                if pos is None or pos >= len(_raw):
                    return None
                return _raw[pos]

            doc = _texto_documento(_celda("documento"))
            val_fh = _celda("fecha_hora")
            val_f = _celda("fecha")
            val_h = _celda("hora")
            val_nombre = _celda("nombre")
            dt_local = _parsear_fecha_hora_local(val_fh, val_f, val_h)

            datos: dict[str, Any] = {"documento": doc}
            if "fecha_hora" in mapa:
                # Columna combinada: no duplicar `fecha`/`hora` para que una corrección de
                # `fecha_hora` en B2 no sea sobrescrita por `fecha + hora` viejos.
                datos["fecha_hora"] = (
                    dt_local.strftime("%Y-%m-%dT%H:%M:%S")
                    if dt_local is not None
                    else (str(val_fh).strip() if val_fh is not None else "")
                )
            else:
                # Columnas separadas `Fecha` + `Hora`: preservar ambas sin duplicar `fecha_hora`.
                if dt_local is not None:
                    datos["fecha"] = dt_local.date().isoformat()
                    datos["hora"] = dt_local.time().strftime("%H:%M:%S")
                else:
                    datos["fecha"] = str(val_f).strip() if val_f is not None else ""
                    datos["hora"] = str(val_h).strip() if val_h is not None else ""

            # Columna `nombre` opcional solo en `datos_originales` para revisión en B2 (CL-10);
            # nunca se registra en logs, eventos ni mensajes de error.
            if val_nombre is not None and str(val_nombre).strip():
                datos["nombre"] = _RE_ESPACIOS.sub(" ", str(val_nombre).strip())[:120]

            filas.append(FilaLeida(numero_fila=num_fila, datos=datos))

        if not filas:
            raise ArchivoIlegible("El archivo del biométrico no contiene marcaciones.")

        return Lectura(filas=filas)

    def validar(self, db: Session, carga: ContextoCarga, fila: FilaLeida) -> ResultadoFila:
        obs: list[ObservacionDetectada] = []
        vinculos: dict[str, Any] = {}

        doc = _texto_documento(fila.datos.get("documento"))
        medico: dict[str, Any] | None = None
        if not doc:
            obs.append(
                ObservacionDetectada(
                    tipo="error",
                    campo="documento",
                    valor_archivo=None,
                    que_corregir="El documento del médico está vacío.",
                )
            )
        else:
            medico = convenios_servicio.buscar_medico_por_documento(db, doc)
            if medico is None:
                obs.append(
                    ObservacionDetectada(
                        tipo="inconsistencia",
                        campo="documento",
                        valor_archivo=doc,
                        que_corregir=(
                            "El documento no corresponde a un médico registrado en convenios."
                        ),
                    )
                )
            else:
                vinculos["medico_id"] = int(medico["id"])

        dt_local = _parsear_fecha_hora_local(
            fila.datos.get("fecha_hora"),
            fila.datos.get("fecha"),
            fila.datos.get("hora"),
        )
        marcada_en_utc: datetime | None = None
        if dt_local is None:
            obs.append(
                ObservacionDetectada(
                    tipo="error",
                    campo="fecha_hora",
                    valor_archivo=str(fila.datos.get("fecha_hora") or ""),
                    que_corregir="La fecha y hora de marcación no tiene un formato válido.",
                )
            )
        else:
            fecha_fila = dt_local.date()
            vinculos["fecha"] = fecha_fila
            marcada_en_utc = _local_a_utc_naive(dt_local)

            # Validación de periodo [CL-08, API 12.1]: exige periodo existente en `abierto` o
            # `en_revision`, sin mezclar periodos distintos dentro del mismo archivo.
            periodo = parametros_servicio.periodo_de_fecha(db, fecha_fila)
            if periodo is None:
                obs.append(
                    ObservacionDetectada(
                        tipo="fuera_del_periodo",
                        campo="fecha",
                        valor_archivo=fecha_fila.isoformat(),
                        que_corregir=(
                            "No existe un periodo abierto o en revisión que cubra esta fecha."
                        ),
                    )
                )
            elif periodo.estado in ("aprobado", "cerrando"):
                obs.append(
                    ObservacionDetectada(
                        tipo="fuera_del_periodo",
                        campo="fecha",
                        valor_archivo=fecha_fila.isoformat(),
                        que_corregir=(
                            f"La fecha pertenece a un periodo en estado «{periodo.estado}» "
                            "y no admite nuevas marcaciones."
                        ),
                    )
                )
            elif carga.periodo_id is not None and periodo.id != carga.periodo_id:
                obs.append(
                    ObservacionDetectada(
                        tipo="fuera_del_periodo",
                        campo="fecha",
                        valor_archivo=fecha_fila.isoformat(),
                        que_corregir="La fecha no pertenece al periodo de la carga.",
                    )
                )
            else:
                # Comprobar en O(1) contra el rango `(min_fecha, max_fecha)` de filas válidas
                # ya guardadas en BD para esta carga: como los periodos no se traslapan, si todo
                # el rango cae dentro de `[periodo.desde, periodo.hasta]`, no hay mezcla.
                min_f, max_f = cargas_servicio.rango_fechas_validas_carga(
                    db, carga.carga_id, excluir_numero_fila=fila.numero_fila
                )
                if min_f is not None and max_f is not None:
                    if min_f < periodo.desde or max_f > periodo.hasta:
                        obs.append(
                            ObservacionDetectada(
                                tipo="fuera_del_periodo",
                                campo="fecha",
                                valor_archivo=fecha_fila.isoformat(),
                                que_corregir=(
                                    "El archivo mezcla fechas de periodos distintos "
                                    "(o de un periodo abierto y otro en revisión)."
                                ),
                            )
                        )

            # Detección de franja de médicos [CL-04, CL-07, S-08, S-41].
            # Si queda fuera de horario → franja_id = None (no es error).
            franjas_dia = parametros_servicio.obtener_franjas_del_dia(db, fecha_fila)
            franja_id = dominio.franja_de_marcacion(dt_local, franjas_dia)
            if franja_id is not None:
                vinculos["franja_id"] = franja_id

        # Duplicado en BD o dentro de las filas ya guardadas de la misma carga → `ya_registrado`.
        if medico is not None and marcada_en_utc is not None and dt_local is not None:
            mid = int(medico["id"])
            if repositorio.existe_marcacion(db, mid, marcada_en_utc):
                obs.append(
                    ObservacionDetectada(
                        tipo="ya_registrado",
                        campo="fecha_hora",
                        valor_archivo=dt_local.strftime("%Y-%m-%d %H:%M:%S"),
                        que_corregir="Esta marcación ya se encuentra registrada en el sistema.",
                    )
                )
            else:
                # Consulta puntual por `(carga_id, medico_id, fecha)` en O(1) (evita O(N^2)).
                filas_mismo_dia = cargas_servicio.filas_de_carga_por_medico_fecha(
                    db,
                    carga.carga_id,
                    mid,
                    dt_local.date(),
                    excluir_numero_fila=fila.numero_fila,
                )
                for fp in filas_mismo_dia:
                    dt_prev = _fecha_hora_de_fila_aplicar(fp)
                    if dt_prev is not None and _local_a_utc_naive(dt_prev) == marcada_en_utc:
                        obs.append(
                            ObservacionDetectada(
                                tipo="ya_registrado",
                                campo="fecha_hora",
                                valor_archivo=dt_local.strftime("%Y-%m-%d %H:%M:%S"),
                                que_corregir=(
                                    f"Marcación duplicada dentro del mismo archivo "
                                    f"(fila {fp.numero_fila})."
                                ),
                            )
                        )
                        break

        return ResultadoFila(
            observaciones=obs,
            vinculos=vinculos,
            resultado="nuevo" if not obs else None,
        )

    def aplicar(
        self, db: Session, carga: ContextoCarga, filas: Sequence[FilaParaAplicar]
    ) -> ResultadoAplicacion:
        creadas = 0
        omitidas = 0
        enlazadas = 0
        fuera_de_franja = 0

        for fila in filas:
            doc = _texto_documento(fila.correcciones.get("documento", fila.datos.get("documento")))
            medico_id = fila.vinculos.get("medico_id")
            if "documento" in fila.correcciones or medico_id is None:
                medico = convenios_servicio.buscar_medico_por_documento(db, doc)
                if medico is None:
                    omitidas += 1
                    continue
                medico_id = int(medico["id"])
            else:
                medico_id = int(medico_id)

            dt_local = _fecha_hora_de_fila_aplicar(fila)
            if dt_local is None:
                omitidas += 1
                continue

            fecha_fila = dt_local.date()
            marcada_en_utc = _local_a_utc_naive(dt_local)

            # Revalidar estado del periodo antes de escribir (puede haber pasado a `aprobado`
            # o `cerrando` entre validar y aplicar) [CL-08].
            periodo = parametros_servicio.periodo_de_fecha(db, fecha_fila)
            if periodo is None or periodo.estado not in ("abierto", "en_revision"):
                omitidas += 1
                continue

            # Recalcular franja si se corrigió fecha, hora o fecha_hora.
            if (
                "fecha_hora" in fila.correcciones
                or "fecha" in fila.correcciones
                or "hora" in fila.correcciones
            ):
                franjas_dia = parametros_servicio.obtener_franjas_del_dia(db, fecha_fila)
                franja_id = dominio.franja_de_marcacion(dt_local, franjas_dia)
            else:
                franja_id = (
                    int(fila.vinculos["franja_id"])
                    if fila.vinculos.get("franja_id") is not None
                    else None
                )

            if repositorio.existe_marcacion(db, medico_id, marcada_en_utc):
                omitidas += 1
                continue

            marcacion = Marcacion(
                medico_id=medico_id,
                marcada_en=marcada_en_utc,
                fecha=fecha_fila,
                franja_id=franja_id,
                fila_carga_id=fila.id,
            )
            try:
                with db.begin_nested():
                    db.add(marcacion)
                    db.flush()
            except IntegrityError:
                omitidas += 1
                continue

            creadas += 1
            if franja_id is None:
                fuera_de_franja += 1
                continue

            # Enlace retroactivo con comida de médico pendiente [CL-02, CL-03].
            comida = repositorio.obtener_comida_sin_marcacion(db, medico_id, fecha_fila, franja_id)
            if comida is not None:
                liquidable_antes = bool(comida.liquidable)
                comida.marcacion_id = marcacion.id
                db.flush()
                db.refresh(comida)
                enlazadas += 1
                if bool(comida.liquidable) != liquidable_antes:
                    eventos.publicar(
                        db,
                        eventos.Evento.COMIDA_MODIFICADA,
                        {
                            "comida_medico_id": comida.id,
                            "medico_id": comida.medico_id,
                            "fecha": comida.fecha.isoformat(),
                            "franja_id": comida.franja_id,
                            "liquidable": bool(comida.liquidable),
                        },
                    )

        return ResultadoAplicacion(
            filas_aplicadas=creadas,
            filas_omitidas=omitidas,
            detalle={
                "marcaciones_creadas": creadas,
                "comidas_enlazadas": enlazadas,
                "fuera_de_franja": fuera_de_franja,
            },
        )

    def resumen(self, db: Session, carga_id: int) -> Mapping[str, Any]:
        filas = cargas_servicio.listar_filas_validas(db, carga_id, limite=10_000)
        fuera_de_franja = sum(1 for f in filas if f.vinculos.get("franja_id") is None)
        return {
            "marcaciones_validas": len(filas),
            "fuera_de_franja": fuera_de_franja,
        }


cargas_servicio.registrar_lector(LectorBiometrico())

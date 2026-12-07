"""Lector de los dos archivos Excel de Docencia («Listado del mes» y «Novedad del mes»)
registrado en `cargas` (B2) con `tipo = "convenios"` [MD 10.1], [API 5], [API 10],
[LT 5.4], [SUP S-02, S-03, S-05].

Al importarse (lo hacen `main.py` y `trabajador.py`), registra `LectorConvenios()` en
`cargas.servicio.registrar_lector`.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Mapping, Sequence
from datetime import date
from types import SimpleNamespace
from typing import Any, BinaryIO

import openpyxl
from sqlalchemy.orm import Session

from sgda.core import bitacora, eventos
from sgda.core.tiempo import ahora_utc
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
from sgda.modulos.convenios import dominio, repositorio
from sgda.modulos.convenios.modelos import (
    CambioConvenio,
    Convenio,
    Medico,
    ServicioMedico,
)
from sgda.modulos.parametros import servicio as parametros_servicio

# --- Supuestos configurables [SUP S-03, S-05] -----------------------------------

# S-03: las columnas de fechas especiales se identifican solo por el número del día en fila 3.
LECTOR_FECHAS_SOLO_POR_NUMERO_DIA: bool = True

# S-05: en modo "novedades", una columna ausente conserva su valor anterior;
# una celda vacía en una columna presente deja el valor en 0 o vacío.
CELDA_VACIA_EN_COLUMNA_PRESENTE_LIMPIA_VALOR: bool = True

# --- Constantes de encabezados normalizados [MD 10.1] ---------------------------

_CUPOS_COLUMNAS = ("desayuno", "almuerzo", "cena", "refrigerio")
_LETRAS_DIA = frozenset(
    {"l", "m", "x", "j", "v", "s", "d", "f", "lu", "ma", "mi", "ju", "vi", "sa", "do"}
)
_RE_SOLO_DIGITOS = re.compile(r"^\d{1,2}$")

_ALIAS_COLUMNAS: dict[str, str] = {
    "documento de identidad": "documento",
    "documento": "documento",
    "no. documento": "documento",
    "numero de documento": "documento",
    "cedula": "documento",
    "nombres y apellidos": "nombre_completo",
    "nombre y apellidos": "nombre_completo",
    "nombre completo": "nombre_completo",
    "nombres": "nombre_completo",
    "servicio": "servicio",
    "especialidad": "servicio",
    "tipo de menu": "tipo_menu",
    "menu": "tipo_menu",
    "desayuno": "desayuno",
    "almuerzo": "almuerzo",
    "cena": "cena",
    "refrigerio": "refrigerio",
    "observaciones": "observaciones",
    "observacion": "observaciones",
}

_IGNORAR_ENCABEZADOS = frozenset({"no.", "no", "n", "n.", "#", "item"})

_VALORES_MENU: dict[str, str] = {
    "normal": "normal",
    "alimentacion normal": "normal",
    "menu normal": "normal",
    "vegetariano": "vegetariano",
    "vegetariana": "vegetariano",
    "alimentacion vegetariana": "vegetariano",
    "alimentacion vegetariano": "vegetariano",
    "menu vegetariano": "vegetariano",
}

_VALORES_SI = frozenset({"si", "s", "x", "1"})


def _texto_celda(valor: Any) -> str:
    """Convierte cualquier celda a texto limpio. Números enteros de Excel (p. ej.
    documento o día) se preservan sin `.0` ni notación científica [MD 10.1]."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "SI" if valor else ""
    if isinstance(valor, int):
        return str(valor)
    if isinstance(valor, float):
        if valor.is_integer():
            return str(int(valor))
        return f"{valor:f}".rstrip("0").rstrip(".")
    return str(valor).strip()


def _expandir_encabezados(ws) -> list[list[str]]:
    """Lee filas 1..3 propagando celdas combinadas [MD 10.1]."""
    max_col = ws.max_column or 0
    matriz = [["" for _ in range(max_col)] for _ in range(3)]
    for r in range(1, 4):
        for c in range(1, max_col + 1):
            matriz[r - 1][c - 1] = _texto_celda(ws.cell(r, c).value)

    for rango in ws.merged_cells.ranges:
        if rango.min_row > 3:
            continue
        valor_origen = _texto_celda(ws.cell(rango.min_row, rango.min_col).value)
        if not valor_origen:
            continue
        for r in range(rango.min_row, min(rango.max_row, 3) + 1):
            for c in range(rango.min_col, min(rango.max_col, max_col) + 1):
                if not matriz[r - 1][c - 1]:
                    matriz[r - 1][c - 1] = valor_origen
    return matriz


def _mapear_columnas(encabezados: list[list[str]]) -> tuple[dict[str, int], dict[int, int]]:
    """Ubica columnas estándar y columnas de fechas especiales por número de día en
    fila 3 [MD 10.1], [SUP S-03]."""
    if not encabezados or not encabezados[0]:
        raise ArchivoIlegible("El archivo no tiene encabezados en las filas 1 a 3.")

    num_cols = len(encabezados[0])
    mapa: dict[str, int] = {}
    columnas_fecha: dict[int, int] = {}  # col_idx -> dia (int)

    for col in range(num_cols):
        f1 = dominio.normalizar_texto_sin_tildes(encabezados[0][col])
        f2 = dominio.normalizar_texto_sin_tildes(encabezados[1][col])
        f3 = dominio.normalizar_texto_sin_tildes(encabezados[2][col])

        # Ignorar columna de numeración ("No.")
        if f1 in _IGNORAR_ENCABEZADOS or f2 in _IGNORAR_ENCABEZADOS or f3 in _IGNORAR_ENCABEZADOS:
            continue

        # Detección de columna de fecha especial por número de día en fila 3 (S-03)
        if LECTOR_FECHAS_SOLO_POR_NUMERO_DIA and _RE_SOLO_DIGITOS.match(f3):
            es_bloque_fechas = (
                "fecha" in f1
                or "sabado" in f1
                or "domingo" in f1
                or "festivo" in f1
                or "turno" in f1
                or f2 in _LETRAS_DIA
            )
            if es_bloque_fechas:
                dia = int(f3)
                columnas_fecha[col] = dia
                continue

        # Priorizar encabezado más específico (fila 3 -> fila 2 -> fila 1)
        for texto in (f3, f2, f1):
            if texto in _ALIAS_COLUMNAS and _ALIAS_COLUMNAS[texto] not in mapa:
                mapa[_ALIAS_COLUMNAS[texto]] = col
                break

    if "documento" not in mapa or "nombre_completo" not in mapa:
        raise ArchivoIlegible(
            "Faltan columnas obligatorias: 'Documento de Identidad' y 'Nombres y Apellidos'."
        )
    return mapa, columnas_fecha


def _parsear_tipo_menu(valor: str) -> str | None:
    limpio = dominio.normalizar_texto_sin_tildes(valor)
    if not limpio:
        return None
    return _VALORES_MENU.get(limpio)


def _parsear_entero_cupo(valor: Any) -> tuple[int | None, str | None]:
    texto = _texto_celda(valor)
    if not texto:
        return (0, None) if CELDA_VACIA_EN_COLUMNA_PRESENTE_LIMPIA_VALOR else (None, None)
    try:
        num = int(texto)
    except ValueError:
        return None, f"La cantidad '{texto}' debe ser un número entero."
    if num < 0 or num > 31:
        return None, f"La cantidad '{texto}' debe estar entre 0 y 31."
    return num, None


def _mes_desde_contexto(carga: ContextoCarga) -> date:
    crudo = carga.campos.get("mes")
    if isinstance(crudo, date):
        return date(crudo.year, crudo.month, 1)
    if isinstance(crudo, str):
        return dominio.normalizar_mes(crudo)
    raise ValueError("La carga de convenios requiere el campo `mes`.")


def _franjas_medicos_por_clave(db: Session, mes: date) -> dict[str, int]:
    """Mapa `clave_normalizada` ('desayuno', 'almuerzo', 'cena'/'comida', 'refrigerio')
    -> `franja_id`."""
    ultimo = date(mes.year, mes.month, calendar.monthrange(mes.year, mes.month)[1])
    franjas = parametros_servicio.obtener_franjas_activas_en_rango(
        db, date(mes.year, mes.month, 1), ultimo, aplica_a="medicos"
    )
    mapa = {dominio.normalizar_texto_sin_tildes(str(f["nombre"])): int(f["id"]) for f in franjas}
    # Alias obligatorio: en P2 la franja médica se llama "Comida" y en Excel "Cena".
    if "comida" in mapa and "cena" not in mapa:
        mapa["cena"] = mapa["comida"]
    elif "cena" in mapa and "comida" not in mapa:
        mapa["comida"] = mapa["cena"]
    return mapa


def _reconstruir_medicos_de_carga(db: Session, carga_id: int) -> set[int]:
    """Reconstruye desde BD todos los `medico_id` presentes en las filas aplicables o ya
    incluidas de `carga_id`, para que `modo == 'reemplazar'` sea reanudable y multi-worker."""
    medicos_ids: set[int] = set()
    docs_pendientes: set[str] = set()
    ultimo_id = 0
    while True:
        tanda = cargas_servicio.listar_filas_validas(
            db, carga_id, despues_de_id=ultimo_id, limite=500, incluir_incluidas=True
        )
        if not tanda:
            break
        for fila in tanda:
            mid = fila.vinculos.get("medico_id")
            if isinstance(mid, int):
                medicos_ids.add(mid)
            else:
                datos = _datos_con_correcciones(fila)
                doc = str(datos.get("documento") or "").strip()
                if doc:
                    docs_pendientes.add(doc)
        ultimo_id = tanda[-1].id
    if docs_pendientes:
        encontrados = repositorio.medicos_por_documentos(db, list(docs_pendientes))
        medicos_ids.update(m.id for m in encontrados.values())
    return medicos_ids


def _datos_con_correcciones(fila: FilaParaAplicar) -> dict[str, Any]:
    """Aplica correcciones manuales de B2 sobre `datos_originales`."""
    datos = dict(fila.datos)
    if not fila.correcciones:
        return datos
    cupos = dict(datos.get("cupos") or {})
    for campo, valor in fila.correcciones.items():
        if campo in _CUPOS_COLUMNAS:
            cupos[campo] = valor
        else:
            datos[campo] = valor
    datos["cupos"] = cupos
    return datos


class LectorConvenios:
    """Lector oficial del módulo `convenios` (P6) para `cargas` (B2)."""

    tipo: str = "convenios"
    subtipos: tuple[str, ...] = ()
    campos_requeridos: tuple[str, ...] = ("mes", "modo")

    def _contexto_validacion(self, db: Session, carga_id: int, mes: date) -> dict[str, Any]:
        """Caché por sesión en `db.info` (aislada por sesión y thread-safe) con festivos,
        franjas y `docs_vistos: dict[str, int]` (`documento -> primer numero_fila`)."""
        clave = ("convenios_val", carga_id, mes)
        ctx = db.info.get(clave)
        if ctx is None:
            ctx = {
                "festivos": repositorio.fechas_festivos_activos_anio(db, mes.year),
                "franjas": _franjas_medicos_por_clave(db, mes),
                "docs_vistos": {},
            }
            db.info[clave] = ctx
        return ctx

    def permiso_cargar(self, subtipo: str | None) -> str:
        return "convenios.cargar"

    def validar_campos(self, db: Session, campos: Mapping[str, Any]) -> Mapping[str, str]:
        errores: dict[str, str] = {}
        mes = campos.get("mes")
        if not isinstance(mes, date):
            errores["mes"] = "Debe indicar el mes en formato AAAA-MM."
        modo = campos.get("modo")
        if modo not in ("novedades", "reemplazar"):
            errores["modo"] = "El modo debe ser 'novedades' o 'reemplazar'."
        return errores

    def leer(self, flujo: BinaryIO, tipo_archivo: str) -> Lectura:
        if tipo_archivo != "xlsx":
            raise ArchivoIlegible(
                "Los convenios de Docencia deben cargarse en un archivo Excel (.xlsx)."
            )
        try:
            wb = openpyxl.load_workbook(flujo, data_only=True)
        except Exception as exc:
            raise ArchivoIlegible("No se pudo abrir el archivo Excel (.xlsx).") from exc

        try:
            ws = wb.active
            if ws is None:
                raise ArchivoIlegible("El archivo Excel no contiene hojas.")
            encabezados = _expandir_encabezados(ws)
            mapa, columnas_fecha = _mapear_columnas(encabezados)
            columnas_presentes = sorted(set(mapa) - {"documento", "nombre_completo"})
            if columnas_fecha:
                columnas_presentes.append("fechas_especiales")

            filas: list[FilaLeida] = []
            max_row = ws.max_row or 0
            for r in range(4, max_row + 1):
                valores_fila = [
                    _texto_celda(ws.cell(r, c + 1).value) for c in range(len(encabezados[0]))
                ]
                if not any(valores_fila):
                    continue

                datos: dict[str, Any] = {
                    "documento": valores_fila[mapa["documento"]],
                    "nombre_completo": valores_fila[mapa["nombre_completo"]],
                    "columnas_presentes": columnas_presentes,
                }
                if "servicio" in mapa:
                    datos["servicio"] = valores_fila[mapa["servicio"]]
                if "tipo_menu" in mapa:
                    datos["tipo_menu"] = valores_fila[mapa["tipo_menu"]]
                if "observaciones" in mapa:
                    datos["observaciones"] = valores_fila[mapa["observaciones"]]

                cupos_raw: dict[str, str] = {}
                for col_cupo in _CUPOS_COLUMNAS:
                    if col_cupo in mapa:
                        cupos_raw[col_cupo] = valores_fila[mapa[col_cupo]]
                datos["cupos"] = cupos_raw

                if columnas_fecha:
                    fechas_raw: dict[str, str] = {}
                    for col_idx, dia in columnas_fecha.items():
                        val = valores_fila[col_idx]
                        if val:
                            fechas_raw[str(dia)] = val
                    datos["fechas_dias"] = fechas_raw

                filas.append(FilaLeida(numero_fila=r, datos=datos))
            return Lectura(filas=filas)
        finally:
            wb.close()

    def validar(self, db: Session, carga: ContextoCarga, fila: FilaLeida) -> ResultadoFila:
        mes = _mes_desde_contexto(carga)
        modo = str(carga.campos.get("modo", "novedades"))
        datos = fila.datos
        presentes = set(datos.get("columnas_presentes") or [])
        obs: list[ObservacionDetectada] = []
        ctx_val = self._contexto_validacion(db, carga.carga_id, mes)

        # Documento (siempre texto) y detección de duplicado dentro del mismo archivo
        doc_raw = str(datos.get("documento") or "").strip()
        if not doc_raw:
            obs.append(
                ObservacionDetectada(
                    tipo="error",
                    campo="documento",
                    que_corregir="El documento del médico está vacío.",
                    valor_archivo=doc_raw,
                )
            )
        elif len(doc_raw) > 20:
            obs.append(
                ObservacionDetectada(
                    tipo="error",
                    campo="documento",
                    que_corregir="El documento supera los 20 caracteres permitidos.",
                    valor_archivo=doc_raw,
                )
            )
        elif (
            doc_raw in ctx_val["docs_vistos"]
            and ctx_val["docs_vistos"][doc_raw] != fila.numero_fila
        ):
            obs.append(
                ObservacionDetectada(
                    tipo="ya_registrado",
                    campo="documento",
                    que_corregir="Documento duplicado dentro del mismo archivo Excel.",
                    valor_archivo=doc_raw,
                )
            )
        else:
            ctx_val["docs_vistos"].setdefault(doc_raw, fila.numero_fila)

        # Nombre
        nombre_raw = str(datos.get("nombre_completo") or "").strip()
        if not nombre_raw:
            obs.append(
                ObservacionDetectada(
                    tipo="error",
                    campo="nombre_completo",
                    que_corregir="El nombre del médico está vacío.",
                    valor_archivo=nombre_raw,
                )
            )

        # Tipo de menú
        tipo_menu_resuelto: str | None = None
        if "tipo_menu" in presentes:
            tm_raw = str(datos.get("tipo_menu") or "").strip()
            if tm_raw:
                tipo_menu_resuelto = _parsear_tipo_menu(tm_raw)
                if tipo_menu_resuelto is None:
                    obs.append(
                        ObservacionDetectada(
                            tipo="error",
                            campo="tipo_menu",
                            que_corregir=(
                                "Tipo de menú desconocido (use 'Alimentación Normal' o "
                                "'Alimentación Vegetariana')."
                            ),
                            valor_archivo=tm_raw,
                            sugerencia="Normal",
                        )
                    )

        # Cupos por franja
        cupos_raw = datos.get("cupos") or {}
        cupos_validados: dict[str, int] = {}
        for col_cupo in _CUPOS_COLUMNAS:
            if col_cupo in presentes:
                cant, err = _parsear_entero_cupo(cupos_raw.get(col_cupo))
                if err is not None:
                    obs.append(
                        ObservacionDetectada(
                            tipo="error",
                            campo=col_cupo,
                            que_corregir=err,
                            valor_archivo=str(cupos_raw.get(col_cupo) or ""),
                        )
                    )
                elif cant is not None:
                    cupos_validados[col_cupo] = cant

        # Fechas especiales (S-02, S-03)
        festivos_activos = ctx_val["festivos"]
        dias_del_mes = calendar.monthrange(mes.year, mes.month)[1]
        fechas_especiales_validas: set[date] = set()
        if "fechas_especiales" in presentes:
            fechas_raw = datos.get("fechas_dias") or {}
            for dia_str, val_celda in fechas_raw.items():
                norm_val = dominio.normalizar_texto_sin_tildes(str(val_celda))
                if norm_val not in _VALORES_SI:
                    continue
                dia = int(dia_str)
                if dia < 1 or dia > dias_del_mes:
                    obs.append(
                        ObservacionDetectada(
                            tipo="error",
                            campo="fechas_especiales",
                            que_corregir=(
                                f"El día {dia} no existe en {dominio.formatear_mes(mes)}."
                            ),
                            valor_archivo=dia_str,
                        )
                    )
                    continue
                fecha_dia = date(mes.year, mes.month, dia)
                if dominio.es_dia_habil(fecha_dia, festivos_activos):
                    obs.append(
                        ObservacionDetectada(
                            tipo="error",
                            campo="fechas_especiales",
                            que_corregir=(
                                f"La fecha {fecha_dia.isoformat()} es día hábil; las fechas "
                                "especiales solo aplican a sábados, domingos o festivos."
                            ),
                            valor_archivo=fecha_dia.isoformat(),
                        )
                    )
                    continue
                fechas_especiales_validas.add(fecha_dia)

        vinculos: dict[str, Any] = {
            "fecha": mes,
            # Marca el modo en la fila para que `resumen(db, carga_id)` conozca si debe
            # calcular `a_terminar` sin acoplarse a las tablas internas de `cargas`.
            "cantidad": 1 if modo == "reemplazar" else 0,
        }
        medico = repositorio.obtener_medico_por_documento(db, doc_raw) if doc_raw else None
        if medico is not None:
            vinculos["medico_id"] = medico.id

        if obs:
            return ResultadoFila(observaciones=obs, vinculos=vinculos)

        # Clasificar en nuevo / modificado / sin_cambios
        if medico is None:
            return ResultadoFila(vinculos=vinculos, resultado="nuevo")

        existente = repositorio.obtener_convenio_medico_mes(db, medico.id, mes)
        if existente is None:
            return ResultadoFila(vinculos=vinculos, resultado="nuevo")

        if self._hay_diferencias(
            db,
            existente,
            ctx_val["franjas"],
            presentes,
            datos,
            tipo_menu_resuelto,
            cupos_validados,
            fechas_especiales_validas,
        ):
            return ResultadoFila(vinculos=vinculos, resultado="modificado")
        return ResultadoFila(vinculos=vinculos, resultado="sin_cambios")

    def _hay_diferencias(
        self,
        db: Session,
        existente: Convenio,
        franjas_por_clave: dict[str, int],
        presentes: set[str],
        datos: Mapping[str, Any],
        tipo_menu_resuelto: str | None,
        cupos_validados: dict[str, int],
        fechas_especiales_validas: set[date],
    ) -> bool:
        if existente.estado != "vigente":
            return True

        if "servicio" in presentes:
            srv_raw = str(datos.get("servicio") or "").strip()
            if srv_raw:
                srv_actual = (
                    repositorio.obtener_servicio_medico(db, existente.servicio_medico_id)
                    if existente.servicio_medico_id is not None
                    else None
                )
                if srv_actual is None or dominio.clave_servicio_medico(
                    srv_actual.nombre
                ) != dominio.clave_servicio_medico(srv_raw):
                    return True
            elif CELDA_VACIA_EN_COLUMNA_PRESENTE_LIMPIA_VALOR:
                if existente.servicio_medico_id is not None:
                    return True

        if "tipo_menu" in presentes:
            tm_objetivo = tipo_menu_resuelto or (
                "normal" if CELDA_VACIA_EN_COLUMNA_PRESENTE_LIMPIA_VALOR else existente.tipo_menu
            )
            if tm_objetivo != existente.tipo_menu:
                return True

        if "observaciones" in presentes:
            obs_raw = str(datos.get("observaciones") or "").strip() or None
            if obs_raw is not None or CELDA_VACIA_EN_COLUMNA_PRESENTE_LIMPIA_VALOR:
                if obs_raw != existente.observaciones:
                    return True

        if any(c in presentes for c in _CUPOS_COLUMNAS):
            cupos_actuales = {
                c.franja_id: int(c.cantidad)
                for c in repositorio.cupos_por_convenios(db, [existente.id]).get(existente.id, [])
            }
            for col_cupo, cant in cupos_validados.items():
                fid = franjas_por_clave.get(col_cupo)
                if fid is not None and cupos_actuales.get(fid, 0) != cant:
                    return True

        if "fechas_especiales" in presentes:
            clave_alm = dominio.normalizar_texto_sin_tildes(
                dominio.FRANJA_FECHA_ESPECIAL_POR_DEFECTO
            )
            franja_alm = franjas_por_clave.get(clave_alm)
            fechas_actuales = {
                fe.fecha
                for fe in repositorio.fechas_especiales_por_convenios(db, [existente.id]).get(
                    existente.id, []
                )
                if franja_alm is None or fe.franja_id == franja_alm
            }
            if fechas_especiales_validas != fechas_actuales:
                return True

        return False

    def resumen(self, db: Session, carga_id: int) -> Mapping[str, Any]:
        filas = cargas_servicio.listar_filas_validas(db, carga_id, limite=10_000)
        conteos = {"nuevos": 0, "modificados": 0, "sin_cambios": 0, "a_terminar": 0}
        mes: date | None = None
        es_reemplazar = False
        medicos_en_carga: set[int] = set()

        for fila in filas:
            if fila.resultado == "nuevo":
                conteos["nuevos"] += 1
            elif fila.resultado == "modificado":
                conteos["modificados"] += 1
            elif fila.resultado == "sin_cambios":
                conteos["sin_cambios"] += 1
            if mes is None and isinstance(fila.vinculos.get("fecha"), date):
                mes = fila.vinculos["fecha"]
            if fila.vinculos.get("cantidad") == 1:
                es_reemplazar = True
            mid = fila.vinculos.get("medico_id")
            if isinstance(mid, int):
                medicos_en_carga.add(mid)

        if es_reemplazar and mes is not None:
            ausentes = repositorio.listar_convenios_vigentes_mes(
                db, mes, excluir_medicos=medicos_en_carga
            )
            conteos["a_terminar"] = len(ausentes)

        return conteos

    def aplicar(
        self, db: Session, carga: ContextoCarga, filas: Sequence[FilaParaAplicar]
    ) -> ResultadoAplicacion:
        mes = _mes_desde_contexto(carga)
        modo = str(carga.campos.get("modo", "novedades"))
        ultimo_dia = date(mes.year, mes.month, calendar.monthrange(mes.year, mes.month)[1])
        for fecha_ref in (mes, date(mes.year, mes.month, 15), ultimo_dia):
            parametros_servicio.validar_fecha_no_en_periodo_aprobado(db, fecha_ref)

        franjas_por_clave = _franjas_medicos_por_clave(db, mes)
        clave_alm = dominio.normalizar_texto_sin_tildes(dominio.FRANJA_FECHA_ESPECIAL_POR_DEFECTO)
        franja_alm_id = franjas_por_clave.get(clave_alm)
        festivos_activos = repositorio.fechas_festivos_activos_anio(db, mes.year)
        dias_del_mes = calendar.monthrange(mes.year, mes.month)[1]
        ahora = ahora_utc().replace(tzinfo=None)

        creados = 0
        modificados = 0
        sin_cambios = 0
        terminados = 0

        for fila in filas:
            datos = _datos_con_correcciones(fila)
            presentes = set(datos.get("columnas_presentes") or [])
            documento = dominio.normalizar_documento(str(datos.get("documento") or ""))
            nombre_completo = dominio.normalizar_nombre_completo(
                str(datos.get("nombre_completo") or "")
            )

            medico = repositorio.obtener_medico_por_documento(db, documento)
            if medico is None:
                medico = Medico(documento=documento, nombre_completo=nombre_completo)
                db.add(medico)
                db.flush()
            elif medico.nombre_completo != nombre_completo:
                medico.nombre_completo = nombre_completo

            # Resolver servicio médico solo si la columna vino en el archivo (S-05)
            servicio_id_nuevo: int | None = None
            tiene_col_servicio = "servicio" in presentes
            if tiene_col_servicio:
                srv_raw = str(datos.get("servicio") or "").strip()
                if srv_raw:
                    nombre_srv = dominio.normalizar_nombre_servicio(srv_raw)
                    srv_obj = repositorio.obtener_servicio_medico_por_nombre(db, nombre_srv)
                    if srv_obj is None:
                        srv_obj = ServicioMedico(nombre=nombre_srv)
                        db.add(srv_obj)
                        db.flush()
                    servicio_id_nuevo = srv_obj.id

            # Tipo de menú
            tiene_col_menu = "tipo_menu" in presentes
            tipo_menu_nuevo: str | None = None
            if tiene_col_menu:
                tm_raw = str(datos.get("tipo_menu") or "").strip()
                tipo_menu_nuevo = _parsear_tipo_menu(tm_raw) if tm_raw else "normal"

            # Observaciones
            tiene_col_obs = "observaciones" in presentes
            obs_nueva = (
                (str(datos.get("observaciones") or "").strip() or None) if tiene_col_obs else None
            )

            # Cupos presentes (respeta CELDA_VACIA_EN_COLUMNA_PRESENTE_LIMPIA_VALOR)
            cupos_raw = datos.get("cupos") or {}
            cupos_presentes: dict[int, int] = {}
            for col_cupo in _CUPOS_COLUMNAS:
                if col_cupo in presentes and col_cupo in franjas_por_clave:
                    cant, _ = _parsear_entero_cupo(cupos_raw.get(col_cupo))
                    if cant is not None:
                        cupos_presentes[franjas_por_clave[col_cupo]] = cant

            # Fechas especiales presentes (S-02, S-03)
            tiene_col_fechas = "fechas_especiales" in presentes
            fechas_nuevas: set[tuple[date, int]] = set()
            if tiene_col_fechas and franja_alm_id is not None:
                fechas_raw = datos.get("fechas_dias") or {}
                for dia_str, val_celda in fechas_raw.items():
                    if dominio.normalizar_texto_sin_tildes(str(val_celda)) not in _VALORES_SI:
                        continue
                    dia = int(dia_str)
                    if 1 <= dia <= dias_del_mes:
                        f_dia = date(mes.year, mes.month, dia)
                        if not dominio.es_dia_habil(f_dia, festivos_activos):
                            fechas_nuevas.add((f_dia, franja_alm_id))

            existente = repositorio.bloquear_convenio_medico_mes(db, medico.id, mes)
            if existente is None:
                convenio = Convenio(
                    medico_id=medico.id,
                    mes=mes,
                    servicio_medico_id=servicio_id_nuevo if tiene_col_servicio else None,
                    tipo_menu=tipo_menu_nuevo or "normal",
                    observaciones=obs_nueva if tiene_col_obs else None,
                    estado="vigente",
                )
                db.add(convenio)
                db.flush()
                if cupos_presentes:
                    repositorio.sincronizar_cupos(db, convenio.id, cupos_presentes)
                if fechas_nuevas:
                    repositorio.reemplazar_fechas_especiales(db, convenio.id, fechas_nuevas)
                db.add(
                    CambioConvenio(
                        convenio_id=convenio.id,
                        en=ahora,
                        cambio="creado",
                        antes=None,
                        despues={
                            "mes": dominio.formatear_mes(mes),
                            "estado": "vigente",
                            "tipo_menu": convenio.tipo_menu,
                            "servicio_medico_id": convenio.servicio_medico_id,
                            "cupos": {str(k): v for k, v in cupos_presentes.items() if v > 0},
                            "fechas_especiales": [
                                {"fecha": f.isoformat(), "franja_id": fid}
                                for f, fid in sorted(fechas_nuevas)
                            ],
                        },
                        origen="excel",
                        fila_carga_id=fila.id,
                        usuario_id=carga.cargada_por,
                        motivo=None,
                    )
                )
                eventos.publicar(
                    db,
                    eventos.Evento.CONVENIO_ACTUALIZADO,
                    {
                        "convenio_id": convenio.id,
                        "medico_id": medico.id,
                        "mes": dominio.formatear_mes(mes),
                        "fecha": mes.isoformat(),
                    },
                )
                creados += 1
            else:
                cambios: list[tuple[str, dict | None, dict | None]] = []
                toco_conv = False

                if existente.estado != "vigente":
                    cambios.append(("creado", {"estado": existente.estado}, {"estado": "vigente"}))
                    existente.estado = "vigente"
                    toco_conv = True

                if tiene_col_servicio:
                    if (
                        servicio_id_nuevo is not None
                        or CELDA_VACIA_EN_COLUMNA_PRESENTE_LIMPIA_VALOR
                    ):
                        if servicio_id_nuevo != existente.servicio_medico_id:
                            cambios.append(
                                (
                                    "servicio",
                                    {"servicio_medico_id": existente.servicio_medico_id},
                                    {"servicio_medico_id": servicio_id_nuevo},
                                )
                            )
                            existente.servicio_medico_id = servicio_id_nuevo
                            toco_conv = True

                if tiene_col_menu and tipo_menu_nuevo is not None:
                    if tipo_menu_nuevo != existente.tipo_menu:
                        cambios.append(
                            (
                                "tipo_menu",
                                {"tipo_menu": existente.tipo_menu},
                                {"tipo_menu": tipo_menu_nuevo},
                            )
                        )
                        existente.tipo_menu = tipo_menu_nuevo
                        toco_conv = True

                if tiene_col_obs:
                    if obs_nueva is not None or CELDA_VACIA_EN_COLUMNA_PRESENTE_LIMPIA_VALOR:
                        if obs_nueva != existente.observaciones:
                            cambios.append(
                                (
                                    "observaciones",
                                    {"observaciones": existente.observaciones},
                                    {"observaciones": obs_nueva},
                                )
                            )
                            existente.observaciones = obs_nueva
                            toco_conv = True

                if cupos_presentes:
                    actuales = {
                        c.franja_id: int(c.cantidad)
                        for c in repositorio.cupos_por_convenios(db, [existente.id]).get(
                            existente.id, []
                        )
                    }
                    # S-05: conservar franjas cuya columna no vino en el archivo;
                    # actualizar las que sí vinieron (incluyendo vacía -> 0).
                    fusionados = dict(actuales)
                    fusionados.update(cupos_presentes)
                    antes_snap = {str(k): v for k, v in actuales.items() if v > 0}
                    despues_snap = {str(k): v for k, v in fusionados.items() if v > 0}
                    if despues_snap != antes_snap:
                        repositorio.sincronizar_cupos(db, existente.id, fusionados)
                        cambios.append(("cupos", antes_snap, despues_snap))

                if tiene_col_fechas and franja_alm_id is not None:
                    actuales_fe = {
                        (fe.fecha, fe.franja_id)
                        for fe in repositorio.fechas_especiales_por_convenios(
                            db, [existente.id]
                        ).get(existente.id, [])
                    }
                    # Conserva otras franjas si existieran; reemplaza las de `franja_alm_id`.
                    objetivo_fe = {
                        par for par in actuales_fe if par[1] != franja_alm_id
                    } | fechas_nuevas
                    if objetivo_fe != actuales_fe:
                        repositorio.reemplazar_fechas_especiales(db, existente.id, objetivo_fe)
                        cambios.append(
                            (
                                "fechas_especiales",
                                {
                                    "fechas_especiales": [
                                        {"fecha": f.isoformat(), "franja_id": fid}
                                        for f, fid in sorted(actuales_fe)
                                    ]
                                },
                                {
                                    "fechas_especiales": [
                                        {"fecha": f.isoformat(), "franja_id": fid}
                                        for f, fid in sorted(objetivo_fe)
                                    ]
                                },
                            )
                        )

                if cambios:
                    if not toco_conv:
                        existente.version += 1
                    for tipo_cambio, antes, despues in cambios:
                        db.add(
                            CambioConvenio(
                                convenio_id=existente.id,
                                en=ahora,
                                cambio=tipo_cambio,
                                antes=antes,
                                despues=despues,
                                origen="excel",
                                fila_carga_id=fila.id,
                                usuario_id=carga.cargada_por,
                                motivo=None,
                            )
                        )
                    eventos.publicar(
                        db,
                        eventos.Evento.CONVENIO_ACTUALIZADO,
                        {
                            "convenio_id": existente.id,
                            "medico_id": medico.id,
                            "mes": dominio.formatear_mes(mes),
                            "fecha": mes.isoformat(),
                        },
                    )
                    modificados += 1
                else:
                    sin_cambios += 1

        # Si es el último lote de una carga en modo `reemplazar`, reconstruir desde BD todos
        # los médicos de la carga (sin estado en RAM) y terminar convenios vigentes ausentes.
        quedan_mas = bool(
            filas
            and cargas_servicio.listar_filas_validas(
                db, carga.carga_id, despues_de_id=filas[-1].id, limite=1
            )
        )
        if not quedan_mas and modo == "reemplazar":
            vistos_totales = _reconstruir_medicos_de_carga(db, carga.carga_id)
            ausentes = repositorio.listar_convenios_vigentes_mes(
                db, mes, excluir_medicos=vistos_totales, bloquear=True
            )
            for conv in ausentes:
                conv.estado = "terminado"
                db.add(
                    CambioConvenio(
                        convenio_id=conv.id,
                        en=ahora,
                        cambio="terminado",
                        antes={"estado": "vigente"},
                        despues={"estado": "terminado"},
                        origen="excel",
                        fila_carga_id=None,
                        usuario_id=carga.cargada_por,
                        motivo="No incluido en archivo de convenios (modo reemplazar)",
                    )
                )
                eventos.publicar(
                    db,
                    eventos.Evento.CONVENIO_ACTUALIZADO,
                    {
                        "convenio_id": conv.id,
                        "medico_id": conv.medico_id,
                        "mes": dominio.formatear_mes(mes),
                        "fecha": mes.isoformat(),
                    },
                )
                terminados += 1

        if creados or modificados or terminados:
            actor = SimpleNamespace(id=carga.cargada_por, rol="docencia", ip="")
            bitacora.registrar(
                db,
                actor,
                "aplicar_carga",
                tabla="convenio",
                registro_id=carga.carga_id,
                antes=None,
                despues={
                    "mes": dominio.formatear_mes(mes),
                    "modo": modo,
                    "creados": creados,
                    "modificados": modificados,
                    "sin_cambios": sin_cambios,
                    "terminados": terminados,
                },
            )

        db.flush()
        return ResultadoAplicacion(
            filas_aplicadas=len(filas),
            detalle={
                "convenios_creados": creados,
                "convenios_modificados": modificados,
                "convenios_sin_cambios": sin_cambios,
                "convenios_terminados": terminados,
            },
        )


def registrar() -> None:
    """Registra `LectorConvenios` en `cargas` (idempotente si ya está registrado)."""
    try:
        cargas_servicio.registrar_lector(LectorConvenios())
    except ValueError:
        pass


registrar()

"""Lector sintético de pruebas: lee un CSV `cama;dieta` y marca lo que la prueba pida.

- `dieta == "RARA"`  → `dieta_no_reconocida` (bloquea).
- `dieta == "SUGERIDA"` → `dieta_no_reconocida` con sugerencia `NORMAL` (bloquea).
- `dieta == "NADA"`  → `aviso_nada_via_oral` (no bloquea).
- `dieta == "NUEVO"` → fila de novedad.
- `cama` vacía       → `error` (bloquea).
Los datos son inventados."""

from __future__ import annotations

import csv
import io
from collections.abc import Callable
from datetime import datetime

from sgda.modulos.cargas import servicio as cargas


class LectorFalso:
    def __init__(self, tipo: str, permiso: str, subtipos: tuple[str, ...] = ()) -> None:
        self.tipo = tipo
        self.subtipos = subtipos
        self.campos_requeridos: tuple[str, ...] = ("mes", "modo") if tipo == "convenios" else ()
        self._permiso = permiso
        self.permisos_por_subtipo: dict[str, str] = {}
        self.fallar_en: int | None = None  # número de fila donde `validar` lanza una vez
        self.errores_de_campos: dict[str, str] = {}
        self.al_leer: Callable[[], None] | None = None
        self.generado_en: datetime | None = None
        self.filas_validadas: list[int] = []
        self.contextos: list = []  # lo que recibió `aplicar`
        self.lotes: list[list] = []

    def permiso_cargar(self, subtipo):
        return self.permisos_por_subtipo.get(subtipo, self._permiso)

    def validar_campos(self, db, campos):
        return self.errores_de_campos

    def leer(self, flujo, tipo_archivo):
        if self.al_leer:
            self.al_leer()
        texto = flujo.read().decode("utf-8-sig")
        lector = csv.DictReader(io.StringIO(texto), delimiter=";")
        if not lector.fieldnames or "cama" not in lector.fieldnames:
            raise cargas.ArchivoIlegible("No se pudo leer el archivo: falta la columna «cama».")
        filas = (
            cargas.FilaLeida(numero_fila=i, datos=dict(registro))
            for i, registro in enumerate(lector, start=2)
        )
        return cargas.Lectura(filas=filas, generado_en=self.generado_en)

    def validar(self, db, carga, fila):
        if self.fallar_en == fila.numero_fila:
            self.fallar_en = None
            raise RuntimeError("fallo simulado del lector")
        self.filas_validadas.append(fila.numero_fila)
        dieta = fila.datos.get("dieta", "")
        obs = []
        if not fila.datos.get("cama"):
            obs.append(cargas.ObservacionDetectada("error", "cama", "Falta la cama."))
        if dieta == "RARA":
            obs.append(
                cargas.ObservacionDetectada(
                    "dieta_no_reconocida", "dieta", "Dieta no reconocida.", valor_archivo=dieta
                )
            )
        if dieta == "SUGERIDA":
            obs.append(
                cargas.ObservacionDetectada(
                    "dieta_no_reconocida",
                    "dieta",
                    "Dieta no reconocida.",
                    valor_archivo=dieta,
                    sugerencia="NORMAL",
                )
            )
        if dieta == "NADA":
            obs.append(
                cargas.ObservacionDetectada("aviso_nada_via_oral", "dieta", "Nada vía oral.")
            )
        return cargas.ResultadoFila(observaciones=obs, es_novedad=dieta == "NUEVO")

    def aplicar(self, db, carga, filas):
        self.contextos.append(carga)
        self.lotes.append(list(filas))
        return cargas.ResultadoAplicacion(
            filas_aplicadas=len(filas), detalle={"convenios_creados": len(filas)}
        )

    def resumen(self, db, carga_id):
        return {"propio_del_tipo": self.tipo}


def csv_de(filas: list[tuple[str, str]], cabecera: str = "cama;dieta") -> bytes:
    cuerpo = "\r\n".join(f"{cama};{dieta}" for cama, dieta in filas)
    return f"{cabecera}\r\n{cuerpo}\r\n".encode()

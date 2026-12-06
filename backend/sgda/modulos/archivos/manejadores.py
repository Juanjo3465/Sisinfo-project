"""Ganchos de `archivos` que se registran al arrancar [guía B1 T16], [LT 8.4].

La web y el trabajador importan este archivo solos (`main._cargar_modulos`,
`trabajador.registrar_manejadores`). `core` no puede importar `boto3`, así que el chequeo
de almacenamiento de `GET /salud` y la depuración de exportaciones vencidas (TP-04) entran
por estos ganchos.
"""

from __future__ import annotations

from sgda.core import salud, tareas
from sgda.modulos.archivos import almacenamiento, depuracion, s3

almacenamiento.registrar_almacen(s3.ALMACEN)
salud.registrar_chequeo_almacenamiento(s3.comprobar_bucket)
tareas.registrar_gancho_exportaciones(depuracion.depurar_exportaciones)

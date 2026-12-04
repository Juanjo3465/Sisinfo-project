"""Ganchos de `archivos` que se registran al arrancar [guía B1 T16], [LT 8.4].

La web y el trabajador importan este archivo solos (`main._cargar_modulos`,
`trabajador.registrar_manejadores`). `core` no puede importar `boto3`, así que el chequeo
de almacenamiento de `GET /salud` entra por este gancho.

El gancho de depuración de exportaciones vencidas (`registrar_gancho_exportaciones`,
TP-04) se registra en la tarea T2.
"""

from __future__ import annotations

from sgda.core import salud
from sgda.modulos.archivos import s3

salud.registrar_chequeo_almacenamiento(s3.comprobar_bucket)

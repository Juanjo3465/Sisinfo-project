"""Registro de `auditoria` en los hooks de `core` (regla 4 de acoplamiento).

`main.py` y `trabajador.py` importan este archivo para que quede registrado. Así
`core` y `acceso` (mismo nivel que `auditoria`) escriben eventos de seguridad sin
importar `auditoria`.
"""

from __future__ import annotations

from sgda.core import bitacora, seguridad
from sgda.modulos.auditoria import servicio


def _registrar_evento_seguridad(usuario, accion: str, ip: str = "") -> None:
    servicio.registrar_evento_seguridad(usuario, accion, ip=ip or None)


seguridad.registrar_al_evento_seguridad(_registrar_evento_seguridad)
# Registro en la misma transacción (p. ej. PATCH /configuracion), vía el gancho de
# core: `core` no puede importar `auditoria` (nivel superior).
bitacora.registrar_al_bitacora(servicio.registrar)

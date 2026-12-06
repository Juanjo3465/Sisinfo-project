"""`POST /cargas/{id}/aplicar` [API 5], [guía B2 T7].

Bloquea la carga con `FOR UPDATE`, vuelve a comprobar su estado y la deja `aplicando`
junto con el trabajo `aplicar_carga` en la misma transacción [LT 7.4]. Dos peticiones a
la vez: la primera gana (202) y la segunda, al obtener el bloqueo, ve `aplicando` y recibe
409 `tarea_en_curso`.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from sgda.core import bitacora, trabajos
from sgda.core.db import caso_de_uso
from sgda.core.errores import Codigos, Conflicto
from sgda.core.modelos import Trabajo
from sgda.core.seguridad import UsuarioActual
from sgda.modulos.cargas import dominio, revision, servicio

ACCION_APLICAR = "aplicar"


@caso_de_uso
def aplicar_carga(db: Session, usuario: UsuarioActual, carga_id: int) -> Trabajo:
    carga, _ = revision.cargar_para_operar(db, usuario, carga_id)
    if carga.tipo not in dominio.TIPOS_CON_APLICAR:
        raise Conflicto(
            "Este tipo de carga no se aplica: se publica con su versión.",
            Codigos.CAMBIO_CONCURRENTE,
        )
    if carga.estado == dominio.APLICANDO:
        raise Conflicto("Esta carga ya se está aplicando.", Codigos.TAREA_EN_CURSO)
    if carga.estado == dominio.POR_CORREGIR:
        raise Conflicto(
            "La carga tiene observaciones abiertas. Resuélvelas antes de aplicarla.",
            Codigos.OBSERVACIONES_ABIERTAS,
        )
    if carga.estado != dominio.LISTA:
        raise Conflicto(
            f"La carga no puede aplicarse porque está en estado «{carga.estado}».",
            Codigos.CAMBIO_CONCURRENTE,
        )
    if servicio.estado_periodo_de_carga(db, carga) == "aprobado":
        raise Conflicto(
            "El periodo de esta carga ya está aprobado y no admite cambios.",
            Codigos.PERIODO_APROBADO,
        )
    dominio.exigir_transicion(carga.tipo, carga.estado, dominio.APLICANDO)
    carga.estado = dominio.APLICANDO
    db.flush()
    bitacora.registrar(
        db,
        usuario,
        ACCION_APLICAR,
        tabla="carga",
        registro_id=carga.id,
        antes={"estado": dominio.LISTA},
        despues={"estado": dominio.APLICANDO, "tipo": carga.tipo},
    )
    return trabajos.encolar(
        db, servicio.TRABAJO_APLICAR, {"carga_id": carga.id}, creado_por=usuario.id
    )

"""Proveedores de Inicio de peticiones extra [API 4], [LT 5.4], [guía P4 T5].

- `enfermeria`: resumen de las peticiones de hoy (registradas, pendientes, enviadas).
- `contratista`: avisos de peticiones nuevas sin ver, modificadas o canceladas desde
  `desde`. Solo producto, franja y enlace al detalle: nunca paciente, historia clínica,
  cama ni justificación [LT 11.5].

`sgda.main` importa este submódulo al arrancar; `registrar()` es idempotente.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from sgda.core.tiempo import ahora_utc, fecha_local
from sgda.modulos.inicio import servicio as inicio
from sgda.modulos.parametros import servicio as parametros

from . import dominio, puertos, repositorio
from . import servicio as peticiones
from .modelos import PeticionExtra

_ENVIADAS = ("enviada", "no_entregada")


def resumen_enfermeria(db: Session, _usuario) -> list[dict]:
    hoy = fecha_local(ahora_utc())
    por_estado = repositorio.contar_por_estado(db, hoy)
    pendientes = por_estado.get(dominio.ESTADO_REGISTRADA, 0)
    enviadas = sum(por_estado.get(e, 0) for e in _ENVIADAS)
    registradas = sum(n for e, n in por_estado.items() if e != dominio.ESTADO_CANCELADA)
    return [
        {
            "id": "peticiones_hoy",
            "titulo": "Peticiones extra de hoy",
            "valor": str(registradas),
            "detalle": f"{pendientes} por enviar · {enviadas} enviadas",
            "tono": "atencion" if pendientes else "neutro",
            "accion": {"texto": "Ver peticiones", "ruta": "/enfermeria/peticiones"},
        }
    ]


def _sin_zona(instante: datetime) -> datetime:
    return instante.astimezone(UTC).replace(tzinfo=None) if instante.tzinfo else instante


def _elemento(peticion: PeticionExtra, tipo: str, texto: str, en: datetime, franja: str) -> dict:
    return {
        "tipo": tipo,
        "id": f"{tipo}-{peticion.id}",
        "texto": f"{texto} · {franja}" if franja else texto,
        "en": en.replace(tzinfo=UTC),
        "ruta": f"/contratista/peticiones/{peticion.id}",
    }


def _avisos(peticion: PeticionExtra, desde: datetime, productos: dict, franjas: dict) -> list[dict]:
    """Un aviso por cada hito ocurrido desde `desde` (M-3): una petición nueva que luego se
    modifica genera **dos** avisos (nueva y modificada), no solo el último. Cada hito lleva
    su propio instante, así el feed los ordena y pagina por separado."""
    que = f"{productos.get(peticion.menu_dieta_id, 'Producto')} ×{peticion.cantidad}"
    franja = franjas.get(peticion.franja_id, "")
    avisos: list[dict] = []
    registrada = peticion.registrada_en
    if (
        peticion.estado == dominio.ESTADO_REGISTRADA
        and peticion.vista_por_cocina_en is None
        and registrada is not None
        and registrada >= desde
    ):
        avisos.append(
            _elemento(
                peticion, "peticion_nueva", f"Nueva petición extra: {que}", registrada, franja
            )
        )
    if (
        peticion.estado == dominio.ESTADO_REGISTRADA
        and peticion.modificada_en is not None
        and peticion.modificada_en >= desde
    ):
        avisos.append(
            _elemento(
                peticion, "peticion_modificada", f"Petición modificada: {que}",
                peticion.modificada_en, franja,
            )
        )  # fmt: skip
    if peticion.cancelada_en is not None and peticion.cancelada_en >= desde:
        avisos.append(
            _elemento(
                peticion, "peticion_cancelada", f"Petición cancelada: {que}",
                peticion.cancelada_en, franja,
            )
        )  # fmt: skip
    return avisos


def avisos_contratista(
    db: Session,
    _usuario,
    desde: datetime,
    antes: datetime | None = None,
    limite: int = 200,
) -> list[dict]:
    """Avisos del contratista en `(antes, desde]`, de la actividad más reciente hacia atrás.
    `antes`/`limite` son el cursor del feed de Inicio (F-1): Inicio ordena y corta el total,
    aquí basta con traer las peticiones más recientes de la ventana."""
    desde_utc = _sin_zona(desde)
    antes_utc = _sin_zona(antes) if antes is not None else None
    peticiones = repositorio.novedades_para_cocina(
        db, desde_utc, fecha_local(desde), antes=antes_utc, limite=limite
    )
    productos = {
        i: r["nombre"]
        for i, r in parametros.obtener_items_por_ids(
            db, {p.menu_dieta_id for p in peticiones}
        ).items()
    }
    franjas = {
        i: r["nombre"]
        for i, r in parametros.obtener_franjas_por_ids(
            db, {p.franja_id for p in peticiones}
        ).items()
    }
    return [aviso for p in peticiones for aviso in _avisos(p, desde_utc, productos, franjas)]


def enriquecer_dietas(db: Session, dieta_ids: list[int]) -> dict[int, list[dict]]:
    """Enriquecedor de dietas de P3: recibe `dieta_ids`, resuelve su clave de franja con P3
    (`claves_de_dietas`) y devuelve `{dieta_id: [peticiones de la franja]}` (D2)."""
    claves = puertos.programacion().claves_de_dietas(db, dieta_ids)
    return peticiones.peticiones_por_dieta(db, claves)


def registrar() -> None:
    inicio.registrar_resumen("enfermeria", resumen_enfermeria)
    inicio.registrar_avisos("contratista", avisos_contratista)
    programacion = puertos.programacion()
    # Historial de consumos del paciente en P3.
    programacion.registrar_proveedor_consumos_peticiones(peticiones.consumos_de_paciente)
    # Enriquecedor de las dietas de P3 con sus peticiones de la franja: P3 entrega los
    # `dieta_ids` y `enriquecer_dietas` resuelve la clave de franja con `claves_de_dietas`.
    programacion.registrar_enriquecedor_peticiones(enriquecer_dietas)


registrar()

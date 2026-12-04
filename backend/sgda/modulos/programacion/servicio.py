from __future__ import annotations

from collections import defaultdict
from datetime import UTC
from types import SimpleNamespace

from sqlalchemy.orm import Session

from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado
from sgda.core.paginacion import paginar
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import ahora_utc
from sgda.modulos.auditoria import servicio as auditoria
from sgda.modulos.auditoria.servicio import Acciones
from sgda.modulos.programacion import dominio, repositorio
from sgda.modulos.programacion.esquemas import (
    AreaSalida,
    EquivalenciaEditar,
    EquivalenciaNueva,
    EquivalenciaSalida,
    FiltrosEquivalencias,
    PrioridadSeccion,
    RespuestaServicios,
    SeccionSalida,
    ServicioSalida,
)
from sgda.modulos.programacion.modelos import CriterioPrioridad, EquivalenciaTexto, Seccion

PERMISO_CONSULTAR_EQUIVALENCIAS = "programacion.cargar"
PERMISO_EDITAR_EQUIVALENCIAS = "equivalencias.editar"

_TABLA_EQUIVALENCIA = "equivalencia_texto"


def listar_servicios(db: Session) -> RespuestaServicios:
    criterios = repositorio.criterios_por_id(db)

    secciones_por_servicio: dict[int, list[SeccionSalida]] = defaultdict(list)
    for seccion in repositorio.listar_secciones(db):
        secciones_por_servicio[seccion.servicio_id].append(_seccion(seccion, criterios))

    servicios_por_area: dict[int, list[ServicioSalida]] = defaultdict(list)
    for servicio in repositorio.listar_servicios(db):
        servicios_por_area[servicio.area_id].append(
            ServicioSalida(
                id=servicio.id,
                piso=servicio.piso,
                nombre=servicio.nombre,
                secciones=secciones_por_servicio[servicio.id],
            )
        )

    return RespuestaServicios(
        areas=[
            AreaSalida(
                id=area.id,
                codigo=area.codigo,
                nombre=area.nombre,
                servicios=servicios_por_area[area.id],
            )
            for area in repositorio.listar_areas(db)
        ]
    )


def _seccion(seccion: Seccion, criterios: dict[int, CriterioPrioridad]) -> SeccionSalida:
    criterio = criterios.get(seccion.criterio_prioridad_id or 0)
    return SeccionSalida(
        id=seccion.id,
        codigo=seccion.codigo,
        nombre=seccion.nombre,
        prioridad=_prioridad(criterio) if criterio else None,
        asignada_a_mano=seccion.asignada_a_mano,
    )


def _prioridad(criterio: CriterioPrioridad) -> PrioridadSeccion:
    return PrioridadSeccion(
        id=criterio.id,
        codigo=criterio.codigo,
        nombre=criterio.nombre,
        orden=criterio.orden,
        activo=criterio.activo,
    )


def listar_equivalencias(
    db: Session, usuario: UsuarioActual, filtros: FiltrosEquivalencias
) -> dict:
    exigir_permiso(usuario, PERMISO_CONSULTAR_EQUIVALENCIAS)
    prefijo = dominio.normalizar_texto(filtros.q) if filtros.q else None
    consulta = repositorio.consulta_equivalencias(filtros.tipo, filtros.activa, prefijo)
    pagina = paginar(db, consulta, filtros)
    return {
        "elementos": [_equivalencia(e) for e in pagina.elementos],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def crear_equivalencia(db: Session, usuario: UsuarioActual, entrada: EquivalenciaNueva) -> dict:
    exigir_permiso(usuario, PERMISO_EDITAR_EQUIVALENCIAS)
    dominio.validar_destino_equivalencia(entrada.tipo, entrada.menu_dieta_id, entrada.franja_id)
    normalizado = _normalizar_o_400(entrada.texto)

    existente = repositorio.buscar_equivalencia(db, entrada.tipo, normalizado)
    if existente is not None:
        raise Conflicto(_mensaje_ya_existe(existente), Codigos.YA_EXISTE)

    equivalencia = repositorio.guardar_equivalencia(
        db,
        EquivalenciaTexto(
            tipo=entrada.tipo,
            texto_normalizado=normalizado,
            texto_ejemplo=entrada.texto,
            menu_dieta_id=entrada.menu_dieta_id,
            franja_id=entrada.franja_id,
            activa=True,
            creada_por=usuario.id,
            creada_en=ahora_utc().replace(tzinfo=None),
        ),
    )
    salida = _equivalencia(equivalencia)
    auditoria.registrar(
        db,
        usuario,
        Acciones.CREAR,
        tabla=_TABLA_EQUIVALENCIA,
        registro_id=equivalencia.id,
        despues=_campos_auditables(equivalencia),
    )
    return salida


def editar_equivalencia(
    db: Session, usuario: UsuarioActual, equivalencia_id: int, entrada: EquivalenciaEditar
) -> dict:
    exigir_permiso(usuario, PERMISO_EDITAR_EQUIVALENCIAS)
    equivalencia = repositorio.bloquear_equivalencia(db, equivalencia_id)
    if equivalencia is None:
        raise NoEncontrado("La equivalencia no existe.")
    if equivalencia.version != entrada.version:
        raise Conflicto(
            "Otra persona cambió esta equivalencia; recarga para ver sus cambios.",
            Codigos.CAMBIO_CONCURRENTE,
        )

    nuevo_menu = (
        entrada.menu_dieta_id if entrada.menu_dieta_id is not None else equivalencia.menu_dieta_id
    )
    nueva_franja = entrada.franja_id if entrada.franja_id is not None else equivalencia.franja_id
    dominio.validar_destino_equivalencia(equivalencia.tipo, nuevo_menu, nueva_franja)

    antes = _campos_auditables(equivalencia)
    equivalencia.menu_dieta_id = nuevo_menu
    equivalencia.franja_id = nueva_franja
    if entrada.activa is not None:
        equivalencia.activa = entrada.activa
    despues = _campos_auditables(equivalencia)
    if antes == despues:
        return _equivalencia(equivalencia)

    repositorio.guardar_equivalencia(db, equivalencia)
    cambio_antes, cambio_despues = auditoria.diferencias(antes, despues)
    auditoria.registrar(
        db,
        usuario,
        Acciones.MODIFICAR,
        tabla=_TABLA_EQUIVALENCIA,
        registro_id=equivalencia.id,
        antes=cambio_antes,
        despues={**cambio_despues, "motivo": entrada.motivo},
    )
    return _equivalencia(equivalencia)


def guardar_equivalencia_desde_carga(
    db: Session, texto: str, menu_dieta_id: int, usuario_id: int
) -> int:
    normalizado = _normalizar_o_400(texto)
    existente = repositorio.buscar_equivalencia(db, "dieta", normalizado)
    if existente is not None:
        return existente.id
    equivalencia = repositorio.guardar_equivalencia(
        db,
        EquivalenciaTexto(
            tipo="dieta",
            texto_normalizado=normalizado,
            texto_ejemplo=texto.strip(),
            menu_dieta_id=menu_dieta_id,
            franja_id=None,
            activa=True,
            creada_por=usuario_id,
            creada_en=ahora_utc().replace(tzinfo=None),
        ),
    )
    auditoria.registrar(
        db,
        SimpleNamespace(id=usuario_id),
        Acciones.CREAR,
        tabla=_TABLA_EQUIVALENCIA,
        registro_id=equivalencia.id,
        despues={**_campos_auditables(equivalencia), "origen": "correccion_de_carga"},
    )
    return equivalencia.id


def _normalizar_o_400(texto: str) -> str:
    normalizado = dominio.normalizar_texto(texto)
    if not normalizado:
        raise DatosInvalidos({"texto": "Escribe el texto tal como aparece en la lista."})
    return normalizado


def _mensaje_ya_existe(existente: EquivalenciaTexto) -> str:
    if existente.activa:
        return f"«{existente.texto_ejemplo}» ya está en el diccionario."
    return f"«{existente.texto_ejemplo}» ya está en el diccionario, pero desactivada: actívala."


def _campos_auditables(equivalencia: EquivalenciaTexto) -> dict:
    return {
        "tipo": equivalencia.tipo,
        "texto": equivalencia.texto_ejemplo,
        "menu_dieta_id": equivalencia.menu_dieta_id,
        "franja_id": equivalencia.franja_id,
        "activa": equivalencia.activa,
    }


def _equivalencia(equivalencia: EquivalenciaTexto) -> dict:
    return EquivalenciaSalida(
        id=equivalencia.id,
        tipo=equivalencia.tipo,
        texto=equivalencia.texto_ejemplo,
        texto_normalizado=equivalencia.texto_normalizado,
        menu_dieta_id=equivalencia.menu_dieta_id,
        franja_id=equivalencia.franja_id,
        activa=equivalencia.activa,
        creada_por=equivalencia.creada_por,
        creada_en=equivalencia.creada_en.replace(tzinfo=UTC),
        version=equivalencia.version,
    ).model_dump(mode="json")

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

from sqlalchemy.orm import Session

from sgda.core import eventos
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado
from sgda.core.paginacion import paginar
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import ZONA_LOCAL, ahora_utc
from sgda.modulos.auditoria import servicio as auditoria
from sgda.modulos.auditoria.servicio import Acciones
from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.programacion import dominio, repositorio
from sgda.modulos.programacion.esquemas import (
    AreaSalida,
    CriterioEditar,
    CriterioNuevo,
    CriterioSalida,
    EquivalenciaEditar,
    EquivalenciaNueva,
    EquivalenciaSalida,
    FiltrosEquivalencias,
    OrdenCriterios,
    PrioridadSeccion,
    RespuestaCriterios,
    RespuestaServicios,
    SeccionDelCriterio,
    SeccionEditar,
    SeccionSalida,
    ServicioSalida,
)
from sgda.modulos.programacion.modelos import (
    Area,
    AreaServicio,
    Cama,
    CambioPrioridad,
    CriterioPrioridad,
    DietaProgramada,
    EquivalenciaTexto,
    Especialidad,
    ObservacionDieta,
    Paciente,
    RegistroCenso,
    Seccion,
    Servicio,
    VersionProgramacion,
)

PERMISO_CONSULTAR_EQUIVALENCIAS = "programacion.cargar"
PERMISO_EDITAR_EQUIVALENCIAS = "equivalencias.editar"
PERMISO_CONFIGURAR_PRIORIDAD = "prioridad.configurar"
PERMISO_CARGAR = "programacion.cargar"

_TABLA_EQUIVALENCIA = "equivalencia_texto"
_TABLA_CRITERIO = "criterio_prioridad"
_TABLA_SECCION = "seccion"


def obtener_especialidades_por_ids(db: Session, especialidad_ids) -> dict[int, dict]:
    """Resuelve especialidades en lote por id (público para P10: nombres en liquidación)."""
    ids_unicos = list({int(i) for i in especialidad_ids})
    if not ids_unicos:
        return {}
    return {
        e.id: {"id": e.id, "nombre": e.nombre}
        for e in repositorio.especialidades_por_ids(db, ids_unicos)
    }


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
        version=seccion.version,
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


def _validar_destino_en_catalogo(
    db: Session, tipo: str, menu_dieta_id: int | None, franja_id: int | None
) -> None:
    if tipo in ("dieta", "adicional") and menu_dieta_id is not None:
        try:
            item = parametros.obtener_item(db, menu_dieta_id, vigente_en=parametros.fecha_hoy())
        except NoEncontrado as error:
            raise DatosInvalidos(
                {"menu_dieta_id": "El ítem elegido no existe o no está vigente."}
            ) from error
        if item.categoria != tipo:
            raise DatosInvalidos(
                {"menu_dieta_id": f"El ítem elegido debe ser de categoría «{tipo}»."}
            )
    if tipo == "franja" and franja_id is not None:
        try:
            franja = parametros.obtener_franja(db, franja_id)
        except NoEncontrado as error:
            raise DatosInvalidos({"franja_id": "La franja elegida no existe."}) from error
        if not franja.activa or franja.aplica_a not in ("pacientes", "ambos"):
            raise DatosInvalidos(
                {"franja_id": "La franja elegida debe estar activa y aplicar a pacientes."}
            )


def crear_equivalencia(db: Session, usuario: UsuarioActual, entrada: EquivalenciaNueva) -> dict:
    exigir_permiso(usuario, PERMISO_EDITAR_EQUIVALENCIAS)
    dominio.validar_destino_equivalencia(entrada.tipo, entrada.menu_dieta_id, entrada.franja_id)
    _validar_destino_en_catalogo(db, entrada.tipo, entrada.menu_dieta_id, entrada.franja_id)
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
    cambia_destino = (
        nuevo_menu != equivalencia.menu_dieta_id or nueva_franja != equivalencia.franja_id
    )
    if not (entrada.activa is False and not cambia_destino):
        _validar_destino_en_catalogo(db, equivalencia.tipo, nuevo_menu, nueva_franja)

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
    _validar_destino_en_catalogo(db, "dieta", menu_dieta_id, None)
    normalizado = _normalizar_o_400(texto)
    existente = repositorio.buscar_equivalencia(db, "dieta", normalizado)
    if existente is not None:
        if not existente.activa or existente.menu_dieta_id != menu_dieta_id:
            bloqueada = repositorio.bloquear_equivalencia(db, existente.id)
            if bloqueada is not None and (
                not bloqueada.activa or bloqueada.menu_dieta_id != menu_dieta_id
            ):
                antes = _campos_auditables(bloqueada)
                bloqueada.activa = True
                bloqueada.menu_dieta_id = menu_dieta_id
                despues = _campos_auditables(bloqueada)
                repositorio.guardar_equivalencia(db, bloqueada)
                cambio_antes, cambio_despues = auditoria.diferencias(antes, despues)
                auditoria.registrar(
                    db,
                    SimpleNamespace(id=usuario_id),
                    Acciones.MODIFICAR,
                    tabla=_TABLA_EQUIVALENCIA,
                    registro_id=bloqueada.id,
                    antes=cambio_antes,
                    despues={**cambio_despues, "origen": "correccion_de_carga"},
                )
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


def listar_criterios(db: Session) -> RespuestaCriterios:
    secciones: dict[int, list[SeccionDelCriterio]] = defaultdict(list)
    for seccion in repositorio.secciones_con_criterio(db):
        secciones[seccion.criterio_prioridad_id].append(
            SeccionDelCriterio(
                id=seccion.id,
                codigo=seccion.codigo,
                nombre=seccion.nombre,
                asignada_a_mano=seccion.asignada_a_mano,
                version=seccion.version,
            )
        )
    return RespuestaCriterios(
        criterios=[_criterio(c, secciones[c.id]) for c in repositorio.listar_criterios(db)]
    )


def crear_criterio(db: Session, usuario: UsuarioActual, entrada: CriterioNuevo) -> dict:
    exigir_permiso(usuario, PERMISO_CONFIGURAR_PRIORIDAD)
    repositorio.bloquear_criterios(db)
    criterio = CriterioPrioridad(
        codigo=dominio.codigo_para_criterio(entrada.nombre, repositorio.codigos_de_criterios(db)),
        nombre=entrada.nombre,
        tipo="seccion",
        edad_menor_que=None,
        edad_desde=None,
        patron_nombre=entrada.patron_nombre,
        orden=repositorio.mayor_orden(db) + 1,
        activo=True,
    )
    repositorio.guardar(db, criterio)
    despues = _campos_criterio(criterio)
    _registrar_cambio(db, usuario, "crear_criterio", None, despues, entrada.motivo)
    auditoria.registrar(
        db,
        usuario,
        Acciones.CREAR,
        tabla=_TABLA_CRITERIO,
        registro_id=criterio.id,
        despues={**despues, "motivo": entrada.motivo},
    )
    return _criterio(criterio, []).model_dump(mode="json")


def editar_criterio(
    db: Session, usuario: UsuarioActual, criterio_id: int, entrada: CriterioEditar
) -> dict:
    exigir_permiso(usuario, PERMISO_CONFIGURAR_PRIORIDAD)
    criterio = repositorio.bloquear_criterio(db, criterio_id)
    if criterio is None:
        raise NoEncontrado("El criterio de prioridad no existe.")
    if criterio.version != entrada.version:
        raise Conflicto(
            "Otra persona cambió este criterio; recarga para ver sus cambios.",
            Codigos.CAMBIO_CONCURRENTE,
        )
    if "patron_nombre" in entrada.model_fields_set and criterio.tipo == "edad":
        raise DatosInvalidos({"patron_nombre": "Un criterio de edad no tiene patrón de nombre."})

    antes = _campos_criterio(criterio)
    if entrada.nombre is not None:
        criterio.nombre = entrada.nombre
    if "patron_nombre" in entrada.model_fields_set:
        criterio.patron_nombre = entrada.patron_nombre
    if entrada.activo is not None:
        criterio.activo = entrada.activo
    despues = _campos_criterio(criterio)
    if antes == despues:
        return _criterio(criterio, _secciones_de(db, criterio.id)).model_dump(mode="json")

    repositorio.guardar(db, criterio)
    cambio_antes, cambio_despues = auditoria.diferencias(antes, despues)
    _registrar_cambio(
        db,
        usuario,
        "editar_criterio",
        {"id": criterio.id, **cambio_antes},
        {"id": criterio.id, **cambio_despues},
        entrada.motivo,
    )
    auditoria.registrar(
        db,
        usuario,
        Acciones.MODIFICAR,
        tabla=_TABLA_CRITERIO,
        registro_id=criterio.id,
        antes=cambio_antes,
        despues={**cambio_despues, "motivo": entrada.motivo},
    )
    return _criterio(criterio, _secciones_de(db, criterio.id)).model_dump(mode="json")


def ordenar_criterios(db: Session, usuario: UsuarioActual, entrada: OrdenCriterios) -> dict:
    exigir_permiso(usuario, PERMISO_CONFIGURAR_PRIORIDAD)
    dominio.validar_nuevo_orden(entrada.ids)
    criterios = repositorio.bloquear_criterios(db)
    if set(entrada.ids) != {c.id for c in criterios}:
        raise Conflicto(
            "La lista de criterios cambió mientras ordenabas; recarga e inténtalo de nuevo.",
            Codigos.CAMBIO_CONCURRENTE,
        )
    orden_anterior = [c.id for c in sorted(criterios, key=lambda c: c.orden)]
    if orden_anterior != entrada.ids:
        mayor = max(c.orden for c in criterios)
        repositorio.reordenar_criterios(db, entrada.ids, mayor)
        _registrar_cambio(db, usuario, "ordenar", orden_anterior, entrada.ids, entrada.motivo)
        auditoria.registrar(
            db,
            usuario,
            Acciones.MODIFICAR,
            tabla=_TABLA_CRITERIO,
            antes={"orden": orden_anterior},
            despues={"orden": entrada.ids, "motivo": entrada.motivo},
        )
    return listar_criterios(db).model_dump(mode="json")


def editar_seccion(
    db: Session, usuario: UsuarioActual, seccion_id: int, entrada: SeccionEditar
) -> dict:
    exigir_permiso(usuario, PERMISO_CONFIGURAR_PRIORIDAD)
    seccion = repositorio.bloquear_seccion(db, seccion_id)
    if seccion is None:
        raise NoEncontrado("La sección no existe.")
    if seccion.version != entrada.version:
        raise Conflicto(
            "Otra persona cambió esta sección; recarga para ver sus cambios.",
            Codigos.CAMBIO_CONCURRENTE,
        )
    criterio = None
    if entrada.criterio_prioridad_id is not None:
        criterio = repositorio.obtener_criterio(db, entrada.criterio_prioridad_id)
        if criterio is None:
            raise DatosInvalidos({"criterio_prioridad_id": "El criterio no existe."})
        if criterio.tipo != "seccion":
            raise DatosInvalidos(
                {"criterio_prioridad_id": "Solo se asignan secciones a criterios de secciones."}
            )

    antes = _campos_seccion(seccion)
    seccion.criterio_prioridad_id = entrada.criterio_prioridad_id
    seccion.asignada_a_mano = True
    despues = _campos_seccion(seccion)
    if antes != despues:
        repositorio.guardar(db, seccion)
        cambio_antes, cambio_despues = auditoria.diferencias(antes, despues)
        _registrar_cambio(
            db,
            usuario,
            "asignar_seccion",
            {"seccion": seccion.codigo, **cambio_antes},
            {"seccion": seccion.codigo, **cambio_despues},
            entrada.motivo,
        )
        auditoria.registrar(
            db,
            usuario,
            Acciones.MODIFICAR,
            tabla=_TABLA_SECCION,
            registro_id=seccion.id,
            antes=cambio_antes,
            despues={**cambio_despues, "motivo": entrada.motivo},
        )
    criterios = {criterio.id: criterio} if criterio else {}
    return _seccion(seccion, criterios).model_dump(mode="json")


def criterio_para_seccion_nueva(db: Session, nombre: str) -> int | None:
    return dominio.criterio_para_seccion_nueva(nombre, repositorio.listar_criterios(db))


def prioridad_para(db: Session, edad: int | None, seccion_id: int | None) -> tuple[int, int] | None:
    seccion = repositorio.obtener_seccion(db, seccion_id) if seccion_id else None
    return dominio.criterio_aplicable(
        edad,
        seccion.criterio_prioridad_id if seccion else None,
        repositorio.listar_criterios(db),
    )


def _secciones_de(db: Session, criterio_id: int) -> list[SeccionDelCriterio]:
    return [
        SeccionDelCriterio(
            id=s.id,
            codigo=s.codigo,
            nombre=s.nombre,
            asignada_a_mano=s.asignada_a_mano,
            version=s.version,
        )
        for s in repositorio.secciones_con_criterio(db)
        if s.criterio_prioridad_id == criterio_id
    ]


def _criterio(criterio: CriterioPrioridad, secciones: list[SeccionDelCriterio]) -> CriterioSalida:
    return CriterioSalida(
        id=criterio.id,
        codigo=criterio.codigo,
        nombre=criterio.nombre,
        tipo=criterio.tipo,
        edad_menor_que=criterio.edad_menor_que,
        edad_desde=criterio.edad_desde,
        patron_nombre=criterio.patron_nombre,
        orden=criterio.orden,
        activo=criterio.activo,
        version=criterio.version,
        secciones=secciones,
    )


def _campos_criterio(criterio: CriterioPrioridad) -> dict:
    return {
        "codigo": criterio.codigo,
        "nombre": criterio.nombre,
        "tipo": criterio.tipo,
        "patron_nombre": criterio.patron_nombre,
        "orden": criterio.orden,
        "activo": criterio.activo,
    }


def _campos_seccion(seccion: Seccion) -> dict:
    return {
        "criterio_prioridad_id": seccion.criterio_prioridad_id,
        "asignada_a_mano": seccion.asignada_a_mano,
    }


def _registrar_cambio(
    db: Session, usuario: UsuarioActual, accion: str, antes: object, despues: object, motivo: str
) -> None:
    repositorio.agregar_cambio(
        db,
        CambioPrioridad(
            en=ahora_utc().replace(tzinfo=None),
            usuario_id=usuario.id,
            detalle={"accion": accion, "antes": antes, "despues": despues},
            motivo=motivo,
        ),
    )


NOMBRES_AREA = {"hospitalizacion": "Hospitalización", "urgencias": "Urgencias"}


def _a_utc(local: datetime) -> datetime:
    return local.replace(tzinfo=ZONA_LOCAL).astimezone(UTC).replace(tzinfo=None)


def _area(db: Session, codigo: str) -> Area:
    return repositorio.obtener_o_crear(
        db,
        repositorio.consulta_area(codigo),
        Area(codigo=codigo, nombre=NOMBRES_AREA.get(codigo, codigo.capitalize())),
    )


def _seccion_del_censo(db: Session, area: Area, codigo: str, nombre: str) -> Seccion:
    existente = db.scalar(repositorio.consulta_seccion(codigo))
    if existente is not None:
        return existente
    piso = dominio.piso_desde_codigo(codigo) or 0
    servicio_piso = repositorio.obtener_o_crear(
        db,
        repositorio.consulta_servicio(area.id, piso),
        Servicio(area_id=area.id, piso=piso, nombre=f"Piso {piso}" if piso else "Sin piso"),
    )
    return repositorio.obtener_o_crear(
        db,
        repositorio.consulta_seccion(codigo),
        Seccion(
            servicio_id=servicio_piso.id,
            codigo=codigo,
            nombre=nombre[:80],
            criterio_prioridad_id=criterio_para_seccion_nueva(db, nombre),
            asignada_a_mano=False,
        ),
    )


def _especialidad(db: Session, nombre: str) -> int | None:
    if not nombre:
        return None
    nombre = nombre[:120]
    return repositorio.obtener_o_crear(
        db,
        repositorio.consulta_especialidad(nombre.lower()),
        Especialidad(nombre=nombre),
    ).id


def _paciente(db: Session, historia: str, nombre: str, edad: int | None) -> Paciente:
    paciente = repositorio.obtener_o_crear(
        db,
        repositorio.consulta_paciente(historia),
        Paciente(historia_clinica=historia, nombre=nombre, edad=edad),
    )
    paciente.nombre = nombre
    paciente.edad = edad
    return paciente


def registrar_fila_censo(db: Session, area_codigo: str, datos: dict, fila_carga_id: int) -> dict:
    generado_local = datetime.fromisoformat(datos["generado_en"])
    generado_en = _a_utc(generado_local)
    area = _area(db, area_codigo)
    seccion = _seccion_del_censo(db, area, datos["seccion_codigo"], datos["seccion_nombre"])
    cama = repositorio.obtener_o_crear(
        db,
        repositorio.consulta_cama(seccion.id, datos["cama"]),
        Cama(seccion_id=seccion.id, codigo=datos["cama"]),
    )
    edad = dominio.edad_desde_texto(datos.get("edad") or "")
    paciente = _paciente(db, datos["historia_clinica"], datos["nombre"], edad)
    fecha_ingreso = (
        _a_utc(datetime.fromisoformat(datos["fecha_ingreso"]))
        if datos.get("fecha_ingreso")
        else None
    )

    anterior_en = repositorio.censo_anterior(db, area.id, generado_en)
    anterior = (
        repositorio.registro_de_paciente(db, area.id, anterior_en, paciente.id)
        if anterior_en
        else None
    )
    evento = dominio.evento_censo(
        {"numero_ingreso": anterior.numero_ingreso, "cama_id": anterior.cama_id}
        if anterior
        else None,
        anterior_en is not None,
        {"numero_ingreso": datos["numero_ingreso"], "cama_id": cama.id},
    )
    hora_evento = {
        "ingreso": fecha_ingreso or generado_en,
        "traslado": generado_en,
    }.get(evento)

    repositorio.agregar(
        db,
        RegistroCenso(
            fila_carga_id=fila_carga_id,
            fecha=generado_local.date(),
            paciente_id=paciente.id,
            seccion_id=seccion.id,
            cama_id=cama.id,
            edad=edad,
            numero_ingreso=datos["numero_ingreso"],
            fecha_ingreso=fecha_ingreso,
            especialidad_id=_especialidad(db, datos.get("especialidad") or ""),
            generado_en=generado_en,
            evento=evento,
            hora_evento=hora_evento,
        ),
    )
    return {
        "seccion_id": seccion.id,
        "paciente_id": paciente.id,
        "cama_id": cama.id,
        "fecha": generado_local.date(),
        "evento": evento,
    }


def altas_del_censo(db: Session, area_codigo: str, generado_local: datetime) -> list[dict]:
    area = db.scalar(repositorio.consulta_area(area_codigo))
    if area is None:
        return []
    generado_en = _a_utc(generado_local)
    anterior_en = repositorio.censo_anterior(db, area.id, generado_en)
    if anterior_en is None:
        return []
    presentes = {r.paciente_id for r in repositorio.registros_del_censo(db, area.id, generado_en)}
    altas = []
    for registro in repositorio.registros_del_censo(db, area.id, anterior_en):
        if registro.paciente_id in presentes:
            continue
        paciente = db.get(Paciente, registro.paciente_id)
        seccion = db.get(Seccion, registro.seccion_id)
        cama = db.get(Cama, registro.cama_id) if registro.cama_id else None
        altas.append(
            {
                "paciente_id": paciente.id,
                "historia_clinica": paciente.historia_clinica,
                "nombre": paciente.nombre,
                "seccion": seccion.codigo,
                "cama": cama.codigo if cama else None,
            }
        )
    return altas


def vinculos_de_fila_censo(db: Session, datos: dict) -> dict:
    vinculos: dict = {"fecha": datetime.fromisoformat(datos["generado_en"]).date()}
    seccion = db.scalar(repositorio.consulta_seccion(datos["seccion_codigo"]))
    if seccion is not None:
        vinculos["seccion_id"] = seccion.id
        cama = db.scalar(repositorio.consulta_cama(seccion.id, datos["cama"]))
        if cama is not None:
            vinculos["cama_id"] = cama.id
    paciente = db.scalar(repositorio.consulta_paciente(datos["historia_clinica"]))
    if paciente is not None:
        vinculos["paciente_id"] = paciente.id
    return vinculos


def registrar_censo_de_carga(db: Session, carga_id: int, area_codigo: str) -> int:
    registradas = 0
    ultimo = 0
    while True:
        filas = cargas.listar_filas_validas(db, carga_id, despues_de_id=ultimo)
        if not filas:
            return registradas
        ya = repositorio.filas_con_registro_censo(db, [f.id for f in filas])
        for fila in filas:
            if fila.id not in ya:
                registrar_fila_censo(db, area_codigo, {**fila.datos, **fila.correcciones}, fila.id)
                registradas += 1
        ultimo = filas[-1].id


LIMITE_COINCIDENCIAS = 500
_ganchos: dict[str, Callable[..., Any]] = {}


def ubicacion_actual(db: Session, paciente_id: int) -> dominio.Ubicacion:
    encontrado = repositorio.ultimo_registro_de_paciente(db, paciente_id)
    if encontrado is not None:
        registro, seccion, servicio_piso, area, cama = encontrado
        if repositorio.ultimos_censos(db).get(area.id) == registro.generado_en:
            return dominio.Ubicacion(
                paciente_id=paciente_id,
                area_id=area.id,
                area_codigo=area.codigo,
                servicio_id=servicio_piso.id,
                piso=servicio_piso.piso,
                seccion_id=seccion.id,
                seccion_codigo=seccion.codigo,
                seccion_nombre=seccion.nombre,
                cama_id=cama.id if cama else None,
                cama_codigo=cama.codigo if cama else None,
                edad=registro.edad,
                generado_en=registro.generado_en,
            )
    raise NoEncontrado("El paciente no está en el último censo.")


def prioridad_de(db: Session, paciente_id: int) -> tuple[int, int] | None:
    ubicacion = ubicacion_actual(db, paciente_id)
    return prioridad_para(db, ubicacion.edad, ubicacion.seccion_id)


def pacientes_que_coinciden(
    db: Session,
    q: str,
    *,
    servicio_id: int | None = None,
    seccion_id: int | None = None,
    limite: int = LIMITE_COINCIDENCIAS,
) -> list[int]:
    texto = " ".join(q.split())
    if not texto:
        return []
    return repositorio.pacientes_en_ultimo_censo(
        db, repositorio.ultimos_censos(db), texto, servicio_id, seccion_id, limite
    )


def resumen_pacientes(db: Session, paciente_ids: Iterable[int]) -> dict[int, dict[str, Any]]:
    """`{paciente_id: {"nombre", "historia_clinica"}}` en una consulta (sin N+1). Para que
    P4/P5 muestren nombre e historia en listas y detalle sin leer `paciente` fila a fila."""
    pacientes = repositorio.por_ids(db, Paciente, {p for p in paciente_ids if p is not None})
    return {
        p.id: {"nombre": p.nombre, "historia_clinica": p.historia_clinica}
        for p in pacientes.values()
    }


def codigos_de_camas(db: Session, cama_ids: Iterable[int]) -> dict[int, str]:
    """`{cama_id: codigo}` en una consulta (sin N+1), para el código de cama en lote."""
    camas = repositorio.por_ids(db, Cama, {c for c in cama_ids if c is not None})
    return {c.id: c.codigo for c in camas.values()}


def claves_de_dietas(db: Session, dieta_ids: Iterable[int]) -> dict[int, tuple[int, date, int]]:
    """`{dieta_id: (paciente_id, fecha, franja_id)}` en una consulta: la clave de franja (D2)
    que el enriquecedor de peticiones de P4 necesita a partir de los `dieta_ids`."""
    dietas = repositorio.por_ids(db, DietaProgramada, {d for d in dieta_ids if d is not None})
    return {d.id: (d.paciente_id, d.fecha, d.franja_id) for d in dietas.values()}


def _registrar_gancho(nombre: str, funcion: Callable[..., Any]) -> None:
    actual = _ganchos.get(nombre)
    if actual is not None and actual is not funcion:
        raise ValueError(f"Ya hay una función registrada para {nombre!r}.")
    _ganchos[nombre] = funcion


def registrar_enriquecedor_peticiones(funcion: Callable[..., Any]) -> None:
    _registrar_gancho("enriquecedor_peticiones", funcion)


def registrar_enriquecedor_envios(funcion: Callable[..., Any]) -> None:
    _registrar_gancho("enriquecedor_envios", funcion)


def registrar_proveedor_consumos_peticiones(funcion: Callable[..., Any]) -> None:
    _registrar_gancho("proveedor_consumos_peticiones", funcion)


def gancho(nombre: str) -> Callable[..., Any] | None:
    return _ganchos.get(nombre)


@dataclass(frozen=True)
class CamaDelCenso:
    cama: str
    seccion_codigo: str
    seccion_id: int
    cama_id: int | None
    paciente_id: int
    nombre: str


@dataclass(frozen=True)
class CensoDeReferencia:
    generado_en: datetime
    camas: dict[str, list[CamaDelCenso]]

    def buscar(self, cama: str, seccion_codigo: str) -> CamaDelCenso | None:
        candidatas = self.camas.get(cama, [])
        for candidata in candidatas:
            if candidata.seccion_codigo == seccion_codigo:
                return candidata
        return candidatas[0] if candidatas else None


_USUARIO_SISTEMA_CARGAS = UsuarioActual(
    id=0,
    usuario="sistema",
    nombre="Sistema",
    rol="nutricion",
    rol_base=None,
    es_lider=False,
    permisos=frozenset({cargas.PERMISO_CONSULTAR, cargas.PERMISO_CONSULTAR_TODAS}),
    sesion_id=0,
)


def diccionario_activo(db: Session, fecha: date | None = None) -> list[dominio.Termino]:
    terminos: list[dominio.Termino] = []
    for item in parametros.items_vigentes_para_programacion(db, fecha):
        terminos.append(
            dominio.Termino(texto=item.nombre, tipo=item.categoria, menu_dieta_id=item.id)
        )
        if item.codigo and dominio.normalizar_texto(item.codigo) != dominio.normalizar_texto(
            item.nombre
        ):
            terminos.append(
                dominio.Termino(texto=item.codigo, tipo=item.categoria, menu_dieta_id=item.id)
            )
    for equivalencia in repositorio.equivalencias_activas(db):
        terminos.append(
            dominio.Termino(
                texto=equivalencia.texto_ejemplo,
                tipo=equivalencia.tipo,
                menu_dieta_id=equivalencia.menu_dieta_id,
                franja_id=equivalencia.franja_id,
            )
        )
    return terminos


def datos_de_cobro(
    db: Session, dietas: list[int], franja_id: int, fecha: date
) -> tuple[dict[int, Decimal | None], set[int]]:
    costos: dict[int, Decimal | None] = {}
    sin_servicio: set[int] = set()
    for dieta in dietas:
        try:
            item = parametros.obtener_item(db, dieta, vigente_en=fecha)
        except NoEncontrado:
            costos[dieta] = None
            continue
        if item.sin_servicio:
            sin_servicio.add(dieta)
        costo = parametros.obtener_costo_vigente(db, dieta, franja_id, fecha)
        costos[dieta] = Decimal(str(costo.valor)) if costo is not None else None
    return costos, sin_servicio


def franja_de_pacientes(db: Session, franja_id: int, fecha: date) -> dict | None:
    for franja in parametros.obtener_franjas_del_dia(db, fecha):
        if (
            franja["id"] == franja_id
            and franja["tipo"] == "normal"
            and franja.get("aplica_a") in ("pacientes", "ambos")
        ):
            return franja
    return None


def corte_de_franja(db: Session, franja_id: int, fecha: date) -> datetime | None:
    franja = franja_de_pacientes(db, franja_id, fecha)
    if franja is None or "corte" not in franja:
        return None
    corte = time.fromisoformat(franja["corte"])
    dia = fecha - timedelta(days=1) if corte > time.fromisoformat(franja["desde"]) else fecha
    return _a_utc(datetime.combine(dia, corte))


def sincronizar_censos_area(
    db: Session, area_codigo: str, usuario: UsuarioActual | None = None
) -> int:
    tipo_censo = _TIPOS_CENSO.get(area_codigo)
    if tipo_censo is None:
        return 0
    actor = usuario or _USUARIO_SISTEMA_CARGAS
    registradas = 0
    for estado in ("lista", "publicada"):
        for carga in _cargas_en_estado(db, actor, tipo_censo, estado):
            registradas += registrar_censo_de_carga(db, carga.id, area_codigo)
    return registradas


def censo_de_referencia(
    db: Session, area_codigo: str, hasta: datetime | None
) -> CensoDeReferencia | None:
    sincronizar_censos_area(db, area_codigo)
    area = db.scalar(repositorio.consulta_area(area_codigo))
    if area is None:
        return None
    generado_en = repositorio.censo_hasta(db, area.id, hasta)
    if generado_en is None:
        return None
    camas: dict[str, list[CamaDelCenso]] = defaultdict(list)
    for cama, seccion, seccion_id, cama_id, paciente_id, nombre in repositorio.camas_del_censo(
        db, area.id, generado_en
    ):
        if cama:
            camas[cama].append(
                CamaDelCenso(cama, seccion, seccion_id, cama_id, paciente_id, nombre)
            )
    return CensoDeReferencia(generado_en=generado_en, camas=dict(camas))


def dieta_de_correccion(db: Session, correccion: str) -> int | None:
    texto = correccion.strip()
    if texto.isdigit():
        try:
            return parametros.obtener_item(db, int(texto)).id
        except NoEncontrado:
            return None
    termino = dominio.diccionario_de(diccionario_activo(db)).get(dominio.normalizar_texto(texto))
    if termino is None or termino.tipo != "dieta":
        return None
    return termino.menu_dieta_id


PERMISO_PUBLICAR = "programacion.publicar"
PERMISO_VISTA_COCINA = "envios.confirmar"
_TIPOS_LISTA = {"hospitalizacion": "dinamica_hospitalizacion", "urgencias": "dinamica_urgencias"}
_TIPOS_CENSO = {"hospitalizacion": "censo_hospitalizacion", "urgencias": "censo_urgencias"}
_CARGAS_FUERA = ("rechazada", "descartada")
_CAMPOS_COPIADOS = (
    "fecha",
    "franja_id",
    "paciente_id",
    "registro",
    "dietas_reconocidas",
    "servicio_id",
    "seccion_id",
    "cama_id",
    "menu_dieta_id",
    "dieta_texto",
    "sin_dieta",
    "observaciones",
    "restricciones",
    "ordenada_en",
    "area_servicio_id",
    "numero_ingreso",
    "especialidad_id",
    "prioridad_orden",
    "criterio_prioridad_id",
    "dieta_anterior_id",
    "estado",
    "reemplazada_por_peticion_id",
    "cancelada_por",
    "cancelada_en",
    "motivo_cancelacion",
    "envio_id",
    "marcada_por",
    "marcada_en",
    "justificacion",
    "fila_carga_id",
)


@dataclass
class DietaNueva:
    datos: dict
    adicionales: list[dominio.AdicionalDetectado]


def _utc_sin_zona(instante: datetime) -> datetime:
    return instante.astimezone(UTC).replace(tzinfo=None) if instante.tzinfo else instante


def _iso(instante: datetime | None) -> str | None:
    return instante.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z") if instante else None


def _cargas_en_estado(
    db: Session, usuario: UsuarioActual, tipo: str, estado: str, **filtros: Any
) -> list:
    pagina = cargas.listar_cargas(
        db,
        usuario,
        cargas.esquemas.FiltrosCargas(tipo=tipo, estado=estado, tamano=100, **filtros),
    )
    return list(pagina.elementos)


def sincronizar_censos(db: Session, usuario: UsuarioActual) -> int:
    registradas = 0
    for area, tipo in _TIPOS_CENSO.items():
        for estado in ("lista", "publicada"):
            for carga in _cargas_en_estado(db, usuario, tipo, estado):
                registradas += registrar_censo_de_carga(db, carga.id, area)
    return registradas


def _cargas_de_lista(db: Session, usuario: UsuarioActual, fecha: date, franja_id: int) -> list:
    encontradas = []
    for tipo in _TIPOS_LISTA.values():
        encontradas += _cargas_en_estado(
            db, usuario, tipo, "lista", fecha_servicio=fecha, franja_id=franja_id
        )
    return sorted(encontradas, key=lambda c: c.id)


def _prefijos_de_franja(terminos: list[dominio.Termino]) -> dict[str, int]:
    return {t.texto: t.franja_id for t in terminos if t.tipo == "franja" and t.franja_id}


def _armar_dietas(
    db: Session, fecha: date, franja_id: int, carga_ids: list[int]
) -> tuple[list[DietaNueva], set[int]]:
    terminos = diccionario_activo(db, fecha)
    diccionario = dominio.diccionario_de(terminos)
    prefijos = _prefijos_de_franja(terminos)
    criterios = repositorio.listar_criterios(db)
    nuevas: list[DietaNueva] = []
    secciones: set[int] = set()
    for carga_id in carga_ids:
        ultimo = 0
        while True:
            filas = cargas.listar_filas_validas(db, carga_id, despues_de_id=ultimo)
            if not filas:
                break
            ultimo = filas[-1].id
            for fila in filas:
                vinculos = fila.vinculos
                if not vinculos.get("paciente_id") or not vinculos.get("seccion_id"):
                    continue
                secciones.add(vinculos["seccion_id"])
                nueva = _dieta_de_fila(db, fecha, franja_id, fila, diccionario, prefijos, criterios)
                if nueva is not None:
                    nuevas.append(nueva)
    return nuevas, secciones


def _dieta_de_fila(
    db: Session,
    fecha: date,
    franja_id: int,
    fila: Any,
    diccionario: dict[str, dominio.Termino],
    prefijos: dict[str, int],
    criterios: list[CriterioPrioridad],
) -> DietaNueva | None:
    datos = {**fila.datos, **fila.correcciones}
    vinculos = fila.vinculos
    partes = dominio.partir_observaciones(datos.get("observaciones_texto") or "", prefijos)
    textos = dominio.observaciones_de_la_franja(partes, franja_id)
    adicionales = dominio.detectar_adicionales(textos, diccionario)
    menu = vinculos.get("menu_dieta_id")
    if menu is None and not adicionales:
        return None
    seccion = repositorio.obtener_seccion(db, vinculos["seccion_id"])
    censo = repositorio.ultimo_registro_de_paciente(db, vinculos["paciente_id"])
    registro_censo = censo[0] if censo else None
    edad = registro_censo.edad if registro_censo else None
    prioridad = dominio.criterio_aplicable(edad, seccion.criterio_prioridad_id, criterios)
    reconocida = dominio.reconocer_dietas(datos.get("dieta_texto") or "", diccionario)
    ordenada = datos.get("ordenada_en")
    area_servicio = (datos.get("area_servicio") or "").strip()
    return DietaNueva(
        datos={
            "fecha": fecha,
            "franja_id": franja_id,
            "paciente_id": vinculos["paciente_id"],
            "registro": int(datos.get("registro") or 1),
            "dietas_reconocidas": {
                "dietas": reconocida.dietas,
                "derivaciones": reconocida.derivaciones,
            },
            "servicio_id": seccion.servicio_id,
            "seccion_id": seccion.id,
            "cama_id": vinculos.get("cama_id"),
            "menu_dieta_id": menu,
            "dieta_texto": (datos.get("dieta_texto") or "")[:255] or None,
            "sin_dieta": menu is None,
            "observaciones": "; ".join(textos) or None,
            "restricciones": datos.get("restricciones") or None,
            "ordenada_en": _a_utc(datetime.fromisoformat(ordenada)) if ordenada else None,
            "area_servicio_id": repositorio.area_servicio(db, area_servicio[:120]).id
            if area_servicio
            else None,
            "numero_ingreso": registro_censo.numero_ingreso if registro_censo else None,
            "especialidad_id": registro_censo.especialidad_id if registro_censo else None,
            "prioridad_orden": prioridad[0] if prioridad else None,
            "criterio_prioridad_id": prioridad[1] if prioridad else None,
            "estado": "programada",
            "fila_carga_id": fila.id,
        },
        adicionales=adicionales,
    )


def _cambios(
    nuevas: list[DietaNueva], anteriores: list[DietaProgramada], secciones: set[int]
) -> dict[str, list[dict]]:
    previas = {(d.paciente_id, d.registro): d for d in anteriores if d.seccion_id in secciones}
    vistos = set()
    resultado: dict[str, list[dict]] = {"ingresos": [], "altas": [], "cambios_dieta": []}
    for nueva in nuevas:
        clave = (nueva.datos["paciente_id"], nueva.datos["registro"])
        vistos.add(clave)
        anterior = previas.get(clave)
        if anterior is None:
            nueva.datos["cambio"] = "ingreso"
            resultado["ingresos"].append(
                {"paciente_id": clave[0], "seccion_id": nueva.datos["seccion_id"]}
            )
        elif anterior.menu_dieta_id != nueva.datos["menu_dieta_id"]:
            nueva.datos["cambio"] = "cambio"
            nueva.datos["dieta_anterior_id"] = anterior.menu_dieta_id
            resultado["cambios_dieta"].append(
                {
                    "paciente_id": clave[0],
                    "seccion_id": nueva.datos["seccion_id"],
                    "antes": anterior.menu_dieta_id,
                    "despues": nueva.datos["menu_dieta_id"],
                }
            )
        else:
            nueva.datos["cambio"] = "sin_cambios"
    for clave, anterior in previas.items():
        if clave not in vistos:
            resultado["altas"].append({"paciente_id": clave[0], "seccion_id": anterior.seccion_id})
    return resultado


def ver_borrador(db: Session, usuario: UsuarioActual, fecha: date, franja_id: int) -> dict:
    exigir_permiso(usuario, PERMISO_CARGAR)
    if franja_de_pacientes(db, franja_id, fecha) is None:
        raise DatosInvalidos({"franja_id": "Elige una franja de pacientes de ese día."})
    sincronizar_censos(db, usuario)
    lista = _cargas_de_lista(db, usuario, fecha, franja_id)
    activa = repositorio.version_activa(db, fecha, franja_id)
    borrador = repositorio.borrador(db, fecha, franja_id)
    if borrador is None:
        borrador = VersionProgramacion(
            fecha=fecha,
            franja_id=franja_id,
            numero=repositorio.siguiente_numero(db, fecha, franja_id),
            estado="borrador",
            tardia=False,
            version_anterior_id=activa.id if activa else None,
        )
        repositorio.guardar(db, borrador)
    else:
        borrador.version_anterior_id = activa.id if activa else None
    carga_ids = [c.id for c in lista]
    repositorio.reemplazar_cargas_de_version(db, borrador.id, carga_ids)
    nuevas, secciones = _armar_dietas(db, fecha, franja_id, carga_ids)
    anteriores = repositorio.dietas_de_version(db, activa.id) if activa else []
    cambios = _cambios(nuevas, anteriores, secciones)
    por_id = repositorio.secciones_por_id(db, secciones)
    corte = corte_de_franja(db, franja_id, fecha)
    return {
        "id": borrador.id,
        "fecha": fecha.isoformat(),
        "franja_id": franja_id,
        "numero": borrador.numero,
        "version": borrador.version,
        "version_vigente_id": activa.id if activa else None,
        "corte": _iso(corte),
        "cargas": [{"id": c.id, "tipo": c.tipo, "filas_validas": c.filas_validas} for c in lista],
        "secciones": sorted(
            ({"id": s.id, "codigo": s.codigo, "nombre": s.nombre} for s in por_id.values()),
            key=lambda s: s["codigo"],
        ),
        "dietas": len(nuevas),
        "cambios": cambios,
    }


def publicar_version(
    db: Session, usuario: UsuarioActual, version_id: int, ahora: datetime | None = None
) -> dict:
    exigir_permiso(usuario, PERMISO_PUBLICAR)
    momento = _utc_sin_zona(ahora or ahora_utc())
    version_previa = db.get(VersionProgramacion, version_id)
    if version_previa is None:
        raise NoEncontrado("La versión no existe.")
    parametros.validar_fecha_no_en_periodo_aprobado(db, version_previa.fecha)
    estado_periodo = parametros.estado_periodo_de_fecha(db, version_previa.fecha)
    if estado_periodo == "cerrando":
        raise Conflicto("El periodo de esa fecha se está cerrando.", Codigos.TAREA_EN_CURSO)
    tardia = estado_periodo == "en_revision"

    activa_previa = repositorio.version_activa(db, version_previa.fecha, version_previa.franja_id)
    ids_a_bloquear = sorted(
        {i for i in (version_id, activa_previa.id if activa_previa else None) if i is not None}
    )
    bloqueadas = {i: repositorio.bloquear_version(db, i) for i in ids_a_bloquear}
    version = bloqueadas[version_id]
    if version is None:
        raise NoEncontrado("La versión no existe.")
    if version.estado != "borrador":
        raise Conflicto("Esta versión ya no es un borrador.", Codigos.VERSION_NO_VIGENTE)
    if not tardia:
        corte = corte_de_franja(db, version.franja_id, version.fecha)
        if corte is not None and momento >= corte:
            raise Conflicto(
                "Ya pasó la hora de corte de esta franja; la versión vigente es la definitiva.",
                Codigos.CORTE_PASADO,
            )
    activa = repositorio.version_activa(db, version.fecha, version.franja_id)
    if (activa.id if activa else None) != version.version_anterior_id:
        raise Conflicto(
            "Otra persona publicó una versión de esta franja; recarga el borrador.",
            Codigos.VERSION_NO_VIGENTE,
        )
    carga_ids = repositorio.cargas_de_version(db, version.id)
    if not carga_ids:
        raise DatosInvalidos({"cargas": "El borrador no tiene listas cargadas."})
    for carga_id in carga_ids:
        carga = cargas.obtener_carga(db, usuario, carga_id)
        if carga.estado != "lista":
            raise Conflicto(
                "Una de las listas tiene inconsistencias sin corregir; revísala antes de publicar.",
                Codigos.OBSERVACIONES_ABIERTAS,
            )
    nuevas, secciones = _armar_dietas(db, version.fecha, version.franja_id, carga_ids)
    anteriores = repositorio.dietas_de_version(db, activa.id) if activa else []
    if tardia and any(d.envio_id for d in anteriores if d.seccion_id in secciones):
        raise Conflicto(
            "Una de las secciones ya tiene envíos confirmados; no se puede reemplazar.",
            Codigos.OPERACION_NO_PERMITIDA,
        )
    _cambios(nuevas, anteriores, secciones)
    _copiar_secciones_sin_cambios(db, version.id, anteriores, secciones)
    for nueva in nuevas:
        dieta = DietaProgramada(version_id=version.id, **nueva.datos)
        db.add(dieta)
        db.flush()
        for adicional in nueva.adicionales:
            db.add(
                ObservacionDieta(
                    dieta_programada_id=dieta.id,
                    menu_dieta_id=adicional.menu_dieta_id,
                    cantidad=adicional.cantidad,
                    texto_origen=adicional.texto[:255],
                    estado="programada",
                )
            )
    if activa is not None:
        activa.estado = "reemplazada"
    version.estado = "definitiva" if tardia else "vigente"
    version.tardia = tardia
    version.publicada_por = usuario.id
    version.publicada_en = momento
    if tardia:
        version.definitiva_en = momento
    db.flush()
    cargas.marcar_publicadas(db, usuario, carga_ids)
    auditoria.registrar(
        db,
        usuario,
        "publicar",
        tabla="version_programacion",
        registro_id=version.id,
        despues={"estado": version.estado, "cargas": carga_ids, "dietas": len(nuevas)},
    )
    eventos.publicar(
        db,
        eventos.Evento.VERSION_PUBLICADA,
        {
            "version_id": version.id,
            "fecha": version.fecha.isoformat(),
            "franja_id": version.franja_id,
            "tardia": tardia,
        },
    )
    if tardia:
        periodo = parametros.periodo_de_fecha(db, version.fecha)
        eventos.publicar(
            db,
            eventos.Evento.DATOS_TARDIOS_INCLUIDOS,
            {
                "version_id": version.id,
                "fecha": version.fecha.isoformat(),
                "franja_id": version.franja_id,
                **({"periodo_id": periodo.id} if periodo is not None else {}),
            },
        )
    return _version(db, version)


def _copiar_secciones_sin_cambios(
    db: Session, version_id: int, anteriores: list[DietaProgramada], secciones: set[int]
) -> None:
    copiadas = [d for d in anteriores if d.seccion_id not in secciones]
    observaciones: dict[int, list[ObservacionDieta]] = defaultdict(list)
    for obs in repositorio.observaciones_de_dietas(db, [d.id for d in copiadas]):
        observaciones[obs.dieta_programada_id].append(obs)
    for anterior in copiadas:
        copia = DietaProgramada(
            version_id=version_id,
            cambio="sin_cambios",
            **{campo: getattr(anterior, campo) for campo in _CAMPOS_COPIADOS},
        )
        db.add(copia)
        db.flush()
        for obs in observaciones[anterior.id]:
            db.add(
                ObservacionDieta(
                    dieta_programada_id=copia.id,
                    menu_dieta_id=obs.menu_dieta_id,
                    cantidad=obs.cantidad,
                    texto_origen=obs.texto_origen,
                    estado=obs.estado,
                    cancelada_por_peticion_id=obs.cancelada_por_peticion_id,
                    envio_id=obs.envio_id,
                    marcada_por=obs.marcada_por,
                    marcada_en=obs.marcada_en,
                    justificacion=obs.justificacion,
                )
            )


def retirar_version(
    db: Session,
    usuario: UsuarioActual,
    version_id: int,
    motivo: str,
    ahora: datetime | None = None,
) -> dict:
    exigir_permiso(usuario, PERMISO_PUBLICAR)
    momento = _utc_sin_zona(ahora or ahora_utc())
    version_previa = db.get(VersionProgramacion, version_id)
    if version_previa is None:
        raise NoEncontrado("La versión no existe.")
    parametros.exigir_periodo_abierto(db, version_previa.fecha)
    ids_a_bloquear = sorted(
        {i for i in (version_id, version_previa.version_anterior_id) if i is not None}
    )
    bloqueadas = {i: repositorio.bloquear_version(db, i) for i in ids_a_bloquear}
    version = bloqueadas[version_id]
    if version is None:
        raise NoEncontrado("La versión no existe.")
    if version.estado != "vigente":
        raise Conflicto("Solo se retira la versión vigente.", Codigos.VERSION_NO_VIGENTE)
    corte = corte_de_franja(db, version.franja_id, version.fecha)
    if corte is not None and momento >= corte:
        raise Conflicto(
            "Ya pasó la hora de corte; la versión ya no se puede retirar.", Codigos.CORTE_PASADO
        )
    version.estado = "retirada"
    version.retirada_por = usuario.id
    version.retirada_en = momento
    version.motivo_retiro = motivo
    if version.version_anterior_id:
        anterior = bloqueadas.get(version.version_anterior_id)
        if anterior is not None and anterior.estado == "reemplazada":
            anterior.estado = "vigente"
    db.flush()
    auditoria.registrar(
        db,
        usuario,
        "retirar",
        tabla="version_programacion",
        registro_id=version.id,
        antes={"estado": "vigente"},
        despues={"estado": "retirada", "motivo": motivo},
    )
    eventos.publicar(
        db,
        eventos.Evento.VERSION_RETIRADA,
        {
            "version_id": version.id,
            "fecha": version.fecha.isoformat(),
            "franja_id": version.franja_id,
        },
    )
    return _version(db, version)


def marcar_versiones_definitivas(db: Session, ahora: datetime) -> int:
    momento = _utc_sin_zona(ahora)
    marcadas = 0
    for version in repositorio.vigentes_hasta(db, momento.date() + timedelta(days=1)):
        corte = corte_de_franja(db, version.franja_id, version.fecha)
        if corte is None or momento < corte:
            continue
        version.estado = "definitiva"
        version.definitiva_en = momento
        marcadas += 1
        eventos.publicar(
            db,
            eventos.Evento.VERSION_DEFINITIVA,
            {
                "version_id": version.id,
                "fecha": version.fecha.isoformat(),
                "franja_id": version.franja_id,
            },
        )
    db.flush()
    return marcadas


def corte_ya_paso(db: Session, fecha: date, franja_id: int, ahora: datetime) -> bool:
    corte = corte_de_franja(db, franja_id, fecha)
    return corte is not None and _utc_sin_zona(ahora) >= corte


def _cargas_del_dia(db: Session, usuario: UsuarioActual, fecha: date, franja_id: int) -> list:
    encontradas = []
    for tipo in _TIPOS_LISTA.values():
        pagina = cargas.listar_cargas(
            db,
            usuario,
            cargas.esquemas.FiltrosCargas(
                tipo=tipo, fecha_servicio=fecha, franja_id=franja_id, tamano=100
            ),
        )
        encontradas += [c for c in pagina.elementos if c.estado not in _CARGAS_FUERA]
    return sorted(encontradas, key=lambda c: c.id)


def _estado_de_franja(version, listas: list, corte_paso: bool) -> str:
    if version is not None and version.estado == "definitiva":
        return "definitiva"
    if any(c.estado in ("validando", "por_corregir") for c in listas):
        return "por_corregir"
    if any(c.estado == "lista" for c in listas):
        return "lista_para_publicar"
    if version is not None:
        return "publicada"
    return "corte_pasado" if corte_paso else "sin_listas"


def programacion_hoy(
    db: Session,
    usuario: UsuarioActual,
    fecha: date | None = None,
    ahora: datetime | None = None,
) -> dict:
    exigir_permiso(usuario, PERMISO_CARGAR)
    dia = fecha or parametros.fecha_hoy()
    momento = _utc_sin_zona(ahora or ahora_utc())
    sincronizar_censos(db, usuario)
    franjas = []
    for franja in parametros.obtener_franjas_del_dia(db, dia):
        if franja["tipo"] != "normal" or franja.get("aplica_a") not in ("pacientes", "ambos"):
            continue
        corte = corte_de_franja(db, franja["id"], dia)
        corte_paso = corte is not None and momento >= corte
        listas = _cargas_del_dia(db, usuario, dia, franja["id"])
        version = repositorio.version_activa(db, dia, franja["id"])
        borrador = repositorio.borrador(db, dia, franja["id"])
        censos = []
        for area in _TIPOS_CENSO:
            censo = censo_de_referencia(db, area, corte or _a_utc(datetime.combine(dia, time.max)))
            censos.append({"area": area, "generado_en": _iso(censo.generado_en) if censo else None})
        franjas.append(
            {
                "id": franja["id"],
                "nombre": franja["nombre"],
                "desde": franja.get("desde"),
                "corte": _iso(corte),
                "corte_paso": corte_paso,
                "estado": _estado_de_franja(version, listas, corte_paso),
                "cargas": [
                    {
                        "id": c.id,
                        "tipo": c.tipo,
                        "estado": c.estado,
                        "filas_validas": c.filas_validas,
                        "filas_con_error": c.filas_con_error,
                    }
                    for c in listas
                ],
                "inconsistencias": sum(
                    c.filas_con_error for c in listas if c.estado in ("validando", "por_corregir")
                ),
                "censos": censos,
                "borrador": {"id": borrador.id, "numero": borrador.numero} if borrador else None,
                "version": {
                    "id": version.id,
                    "numero": version.numero,
                    "estado": version.estado,
                    "tardia": version.tardia,
                    "publicada_en": _iso(version.publicada_en),
                }
                if version
                else None,
            }
        )
    return {"fecha": dia.isoformat(), "franjas": franjas}


def marcar_vista(db: Session, usuario: UsuarioActual, version_id: int) -> dict:
    exigir_permiso(usuario, PERMISO_VISTA_COCINA)
    version = repositorio.bloquear_version(db, version_id)
    if version is None or version.estado not in ("vigente", "definitiva"):
        raise NoEncontrado("La versión no existe.")
    if version.vista_por_cocina_en is None:
        version.vista_por_cocina_en = _utc_sin_zona(ahora_utc())
        db.flush()
    return {"id": version.id, "vista_por_cocina_en": _iso(version.vista_por_cocina_en)}


def _version(db: Session, version: VersionProgramacion) -> dict:
    dietas = repositorio.dietas_de_version(db, version.id)
    por_seccion: dict[int, int] = defaultdict(int)
    for dieta in dietas:
        por_seccion[dieta.seccion_id] += 1
    secciones = repositorio.secciones_por_id(db, set(por_seccion))
    return {
        "id": version.id,
        "fecha": version.fecha.isoformat(),
        "franja_id": version.franja_id,
        "numero": version.numero,
        "estado": version.estado,
        "tardia": version.tardia,
        "version_anterior_id": version.version_anterior_id,
        "publicada_por": version.publicada_por,
        "publicada_en": _iso(version.publicada_en),
        "definitiva_en": _iso(version.definitiva_en),
        "retirada_por": version.retirada_por,
        "retirada_en": _iso(version.retirada_en),
        "motivo_retiro": version.motivo_retiro,
        "vista_por_cocina_en": _iso(version.vista_por_cocina_en),
        "cargas": repositorio.cargas_de_version(db, version.id),
        "secciones": sorted(
            (
                {
                    "id": s.id,
                    "codigo": s.codigo,
                    "nombre": s.nombre,
                    "dietas": por_seccion[s.id],
                }
                for s in secciones.values()
            ),
            key=lambda s: s["codigo"],
        ),
        "dietas": len(dietas),
        "cambios": {c: sum(1 for d in dietas if d.cambio == c) for c in ("ingreso", "cambio")},
        "version": version.version,
    }


def obtener_version(db: Session, usuario: UsuarioActual, version_id: int) -> dict:
    exigir_permiso(usuario, PERMISO_CARGAR)
    version = db.get(VersionProgramacion, version_id)
    if version is None:
        raise NoEncontrado("La versión no existe.")
    return _version(db, version)


def listar_versiones(db: Session, usuario: UsuarioActual, filtros: Any) -> dict:
    exigir_permiso(usuario, PERMISO_CARGAR)
    consulta = repositorio.consulta_versiones(
        filtros.desde, filtros.hasta, filtros.franja_id, filtros.estado, filtros.tardia
    )
    pagina = paginar(db, consulta, filtros)
    return {
        "elementos": [
            {
                "id": v.id,
                "fecha": v.fecha.isoformat(),
                "franja_id": v.franja_id,
                "numero": v.numero,
                "estado": v.estado,
                "tardia": v.tardia,
                "publicada_por": v.publicada_por,
                "publicada_en": _iso(v.publicada_en),
            }
            for v in pagina.elementos
        ],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


PERMISO_CONSULTAR_DIETAS = "dietas.consultar"
PERMISO_CANCELAR_DIETA = "dietas.cancelar"
PERMISO_BUSCAR_PACIENTES = "peticiones.registrar"
_PERMISOS_DATOS_DE_SALUD = ("programacion.cargar", "peticiones.registrar", "envios.confirmar")
LIMITE_PACIENTES = 50


def ve_datos_de_salud(usuario: UsuarioActual) -> bool:
    return any(p in usuario.permisos for p in _PERMISOS_DATOS_DE_SALUD)


class _Nombres:
    def __init__(self, db: Session, dietas: list[DietaProgramada]) -> None:
        self.db = db
        self.pacientes = repositorio.por_ids(db, Paciente, {d.paciente_id for d in dietas})
        self.secciones = repositorio.por_ids(db, Seccion, {d.seccion_id for d in dietas})
        self.servicios = repositorio.por_ids(db, Servicio, {d.servicio_id for d in dietas})
        self.camas = repositorio.por_ids(db, Cama, {d.cama_id for d in dietas if d.cama_id})
        self.areas = repositorio.por_ids(
            db, AreaServicio, {d.area_servicio_id for d in dietas if d.area_servicio_id}
        )
        self.criterios = repositorio.criterios_por_id(db)
        self.adicionales: dict[int, list[ObservacionDieta]] = defaultdict(list)
        for obs in repositorio.observaciones_de_dietas(db, [d.id for d in dietas]):
            self.adicionales[obs.dieta_programada_id].append(obs)
        enriquecer = gancho("enriquecedor_peticiones")
        self.peticiones = enriquecer(db, [d.id for d in dietas]) if enriquecer else {}
        enriquecer_envios = gancho("enriquecedor_envios")
        self.envios = enriquecer_envios(db, [d.id for d in dietas]) if enriquecer_envios else {}
        self._items: dict[int, dict | None] = {}

    def item(self, menu_dieta_id: int | None) -> dict | None:
        if menu_dieta_id is None:
            return None
        if menu_dieta_id not in self._items:
            try:
                item = parametros.obtener_item(self.db, menu_dieta_id)
                self._items[menu_dieta_id] = {
                    "id": item.id,
                    "nombre": item.nombre,
                    "sin_servicio": item.sin_servicio,
                }
            except NoEncontrado:
                self._items[menu_dieta_id] = {"id": menu_dieta_id, "nombre": None}
        return self._items[menu_dieta_id]


def _dieta_salida(dieta: DietaProgramada, nombres: _Nombres, salud: bool) -> dict:
    paciente = nombres.pacientes[dieta.paciente_id]
    seccion = nombres.secciones[dieta.seccion_id]
    cama = nombres.camas.get(dieta.cama_id)
    criterio = nombres.criterios.get(dieta.criterio_prioridad_id or 0)
    salida = {
        "id": dieta.id,
        "version_id": dieta.version_id,
        "fecha": dieta.fecha.isoformat(),
        "franja_id": dieta.franja_id,
        "registro": dieta.registro,
        "paciente": {
            "id": paciente.id,
            "nombre": paciente.nombre,
            "historia_clinica": paciente.historia_clinica,
        },
        "servicio": {"id": dieta.servicio_id, "piso": nombres.servicios[dieta.servicio_id].piso},
        "seccion": {"id": seccion.id, "codigo": seccion.codigo, "nombre": seccion.nombre},
        "cama": cama.codigo if cama else None,
        "dieta": nombres.item(dieta.menu_dieta_id),
        "sin_dieta": dieta.sin_dieta,
        "prioridad": {"orden": dieta.prioridad_orden, "criterio": criterio.nombre}
        if criterio
        else None,
        "cambio": dieta.cambio,
        "dieta_anterior": nombres.item(dieta.dieta_anterior_id),
        "estado": dieta.estado,
        "envio_id": dieta.envio_id,
        "envio": nombres.envios.get(
            dieta.id, {"id": dieta.envio_id} if dieta.envio_id is not None else None
        ),
        "adicionales": [
            {
                "id": obs.id,
                "producto": nombres.item(obs.menu_dieta_id),
                "cantidad": obs.cantidad,
                "estado": obs.estado,
            }
            for obs in nombres.adicionales[dieta.id]
        ],
        "peticiones": nombres.peticiones.get(dieta.id, []),
        "cancelacion": {
            "por": dieta.cancelada_por,
            "en": _iso(dieta.cancelada_en),
            "motivo": dieta.motivo_cancelacion,
        }
        if dieta.estado == "cancelada"
        else None,
    }
    if salud:
        area = nombres.areas.get(dieta.area_servicio_id)
        salida |= {
            "dieta_texto": dieta.dieta_texto,
            "observaciones": dieta.observaciones,
            "restricciones": dieta.restricciones,
            "numero_ingreso": dieta.numero_ingreso,
            "dietas_reconocidas": dieta.dietas_reconocidas,
            "area_servicio": area.nombre if area else None,
            "ordenada_en": _iso(dieta.ordenada_en),
        }
    return salida


def _orden_de_lista(dieta: DietaProgramada, nombres: _Nombres) -> tuple:
    cama = nombres.camas.get(dieta.cama_id)
    return (
        dieta.prioridad_orden is None,
        dieta.prioridad_orden or 0,
        cama.codigo if cama else "",
        dieta.registro,
    )


def programacion_del_dia(db: Session, usuario: UsuarioActual, filtros: Any) -> dict:
    exigir_permiso(usuario, PERMISO_CONSULTAR_DIETAS)
    version = repositorio.version_activa(db, filtros.fecha, filtros.franja_id)
    corte = _iso(corte_de_franja(db, filtros.franja_id, filtros.fecha))
    if version is None:
        return {
            "version": None,
            "definitiva": False,
            "corte": corte,
            "servicios": [],
        }
    dietas = repositorio.dietas_para_lista(db, version.id, filtros.servicio_id, filtros.seccion_id)
    nombres = _Nombres(db, dietas)
    if filtros.prioritaria is not None:
        dietas = [d for d in dietas if (d.prioridad_orden is not None) == filtros.prioritaria]
    if filtros.con_cambios:
        dietas = [d for d in dietas if d.cambio in ("ingreso", "cambio")]
    if filtros.con_extras:
        dietas = [d for d in dietas if nombres.adicionales[d.id] or nombres.peticiones.get(d.id)]
    salud = ve_datos_de_salud(usuario)
    por_seccion: dict[int, list[DietaProgramada]] = defaultdict(list)
    for dieta in dietas:
        por_seccion[dieta.seccion_id].append(dieta)
    servicios: dict[int, dict] = {}
    for seccion_id in sorted(por_seccion, key=lambda s: nombres.secciones[s].codigo):
        seccion = nombres.secciones[seccion_id]
        servicio_piso = nombres.servicios[seccion.servicio_id]
        grupo = servicios.setdefault(
            servicio_piso.id,
            {
                "id": servicio_piso.id,
                "piso": servicio_piso.piso,
                "nombre": servicio_piso.nombre,
                "secciones": [],
            },
        )
        ordenadas = sorted(por_seccion[seccion_id], key=lambda d: _orden_de_lista(d, nombres))
        grupo["secciones"].append(
            {
                "id": seccion.id,
                "codigo": seccion.codigo,
                "nombre": seccion.nombre,
                "dietas": [_dieta_salida(d, nombres, salud) for d in ordenadas],
            }
        )
    return {
        "version": {
            "id": version.id,
            "numero": version.numero,
            "estado": version.estado,
            "publicada_en": _iso(version.publicada_en),
            "vista_por_cocina_en": _iso(version.vista_por_cocina_en),
        },
        "definitiva": version.estado == "definitiva",
        "corte": corte,
        "servicios": sorted(servicios.values(), key=lambda s: s["piso"]),
    }


def listar_dietas(db: Session, usuario: UsuarioActual, filtros: Any) -> dict:
    exigir_permiso(usuario, PERMISO_CONSULTAR_DIETAS)
    texto = " ".join((filtros.q or "").split()) or None
    consulta = repositorio.consulta_dietas(
        filtros.desde,
        filtros.hasta,
        filtros.franja_id,
        filtros.servicio_id,
        filtros.seccion_id,
        filtros.estado,
        filtros.prioritaria,
        filtros.criterio_prioridad_id,
        texto,
    )
    pagina = paginar(db, consulta, filtros)
    dietas = list(pagina.elementos)
    nombres = _Nombres(db, dietas)
    salud = ve_datos_de_salud(usuario)
    return {
        "elementos": [_dieta_salida(d, nombres, salud) for d in dietas],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def obtener_dieta(db: Session, usuario: UsuarioActual, dieta_id: int) -> dict:
    exigir_permiso(usuario, PERMISO_CONSULTAR_DIETAS)
    dieta = db.get(DietaProgramada, dieta_id)
    if dieta is None:
        raise NoEncontrado("La dieta no existe.")
    version = db.get(VersionProgramacion, dieta.version_id)
    salida = _dieta_salida(dieta, _Nombres(db, [dieta]), ve_datos_de_salud(usuario))
    salida["version"] = {"id": version.id, "numero": version.numero, "estado": version.estado}
    return salida


def trazabilidad_dieta(db: Session, dieta_id: int) -> dict | None:
    dieta = db.get(DietaProgramada, dieta_id)
    if dieta is None:
        return None
    version = db.get(VersionProgramacion, dieta.version_id)
    return {
        "fila_carga_id": dieta.fila_carga_id,
        "carga_ids": repositorio.cargas_de_version(db, dieta.version_id),
        "version": {
            "id": version.id,
            "numero": version.numero,
            "estado": version.estado,
            "tardia": version.tardia,
            "publicada_por": version.publicada_por,
            "publicada_en": _iso(version.publicada_en),
        },
        "marca": {
            "estado": dieta.estado,
            "por": dieta.marcada_por,
            "en": _iso(dieta.marcada_en),
            "justificacion": dieta.justificacion,
        }
        if dieta.marcada_en is not None
        else None,
    }


def cancelar_dieta(
    db: Session,
    usuario: UsuarioActual,
    dieta_id: int,
    motivo: str,
    ahora: datetime | None = None,
) -> dict:
    exigir_permiso(usuario, PERMISO_CANCELAR_DIETA)
    momento = _utc_sin_zona(ahora or ahora_utc())
    dieta_previa = db.get(DietaProgramada, dieta_id)
    if dieta_previa is None:
        raise NoEncontrado("La dieta no existe.")
    parametros.exigir_periodo_abierto(db, dieta_previa.fecha)
    version = repositorio.bloquear_version(db, dieta_previa.version_id)
    dieta = repositorio.bloquear_dieta(db, dieta_id)
    if dieta is None:
        raise NoEncontrado("La dieta no existe.")
    if (
        version is None
        or version.estado != "vigente"
        or corte_ya_paso(db, dieta.fecha, dieta.franja_id, momento)
    ):
        raise Conflicto(
            "Ya pasó el corte de esta franja; la dieta ya no se puede cancelar.",
            Codigos.EDICION_VENCIDA,
        )
    if dieta.estado != "programada":
        codigo = (
            Codigos.OPERACION_NO_PERMITIDA
            if dieta.estado
            in (
                "cancelada",
                "reemplazada",
            )
            else Codigos.YA_ENVIADO
        )
        raise Conflicto(f"La dieta ya está {dieta.estado.replace('_', ' ')}.", codigo)
    dieta.estado = "cancelada"
    dieta.cancelada_por = usuario.id
    dieta.cancelada_en = momento
    dieta.motivo_cancelacion = motivo
    canceladas = 0
    for obs in repositorio.observaciones_de_dietas(db, [dieta.id]):
        if obs.estado == "programada":
            obs.estado = "cancelada"
            canceladas += 1
    db.flush()
    auditoria.registrar(
        db,
        usuario,
        "cancelar",
        tabla="dieta_programada",
        registro_id=dieta.id,
        antes={"estado": "programada"},
        despues={"estado": "cancelada", "motivo": motivo, "adicionales_cancelados": canceladas},
    )
    eventos.publicar(
        db,
        eventos.Evento.DIETA_CANCELADA,
        {
            "dieta_id": dieta.id,
            "version_id": dieta.version_id,
            "fecha": dieta.fecha.isoformat(),
            "franja_id": dieta.franja_id,
        },
    )
    return obtener_dieta(db, usuario, dieta.id)


def _paciente_desde_ubicacion(
    paciente: Paciente,
    registro: RegistroCenso,
    seccion: Seccion,
    servicio_piso: Servicio,
    area: Area,
    cama: Cama | None,
    criterios: list[CriterioPrioridad],
    criterios_id: dict[int, CriterioPrioridad],
) -> dict:
    prioridad = dominio.criterio_aplicable(registro.edad, seccion.criterio_prioridad_id, criterios)
    return {
        "id": paciente.id,
        "nombre": paciente.nombre,
        "historia_clinica": paciente.historia_clinica,
        "activo_en_censo": True,
        "edad": registro.edad,
        "prioridad": {"orden": prioridad[0], "criterio": criterios_id[prioridad[1]].nombre}
        if prioridad
        else None,
        "area": area.codigo,
        "servicio": {"id": servicio_piso.id, "piso": servicio_piso.piso},
        "seccion": {
            "id": seccion.id,
            "codigo": seccion.codigo,
            "nombre": seccion.nombre,
        },
        "cama": cama.codigo if cama else None,
        "censo_generado_en": _iso(registro.generado_en),
    }


def _paciente_salida(db: Session, paciente: Paciente) -> dict:
    ubicacion = ubicacion_actual(db, paciente.id)
    prioridad = prioridad_para(db, ubicacion.edad, ubicacion.seccion_id)
    criterios = repositorio.criterios_por_id(db)
    return {
        "id": paciente.id,
        "nombre": paciente.nombre,
        "historia_clinica": paciente.historia_clinica,
        "activo_en_censo": True,
        "edad": ubicacion.edad,
        "prioridad": {"orden": prioridad[0], "criterio": criterios[prioridad[1]].nombre}
        if prioridad
        else None,
        "area": ubicacion.area_codigo,
        "servicio": {"id": ubicacion.servicio_id, "piso": ubicacion.piso},
        "seccion": {
            "id": ubicacion.seccion_id,
            "codigo": ubicacion.seccion_codigo,
            "nombre": ubicacion.seccion_nombre,
        },
        "cama": ubicacion.cama_codigo,
        "censo_generado_en": _iso(ubicacion.generado_en),
    }


def buscar_pacientes(db: Session, usuario: UsuarioActual, filtros: Any) -> dict:
    exigir_permiso(usuario, PERMISO_BUSCAR_PACIENTES)
    ids = pacientes_que_coinciden(
        db,
        filtros.q or "",
        servicio_id=filtros.servicio_id,
        seccion_id=filtros.seccion_id,
        limite=LIMITE_PACIENTES,
    )
    if not ids:
        return {"elementos": []}
    pacientes = repositorio.por_ids(db, Paciente, set(ids))
    ultimos = repositorio.ultimos_censos(db)
    ubicaciones = repositorio.ultimos_registros_de_pacientes(db, ids, ultimos)
    criterios = repositorio.listar_criterios(db)
    criterios_id = {c.id: c for c in criterios}
    elementos = []
    for pid in ids:
        reg = ubicaciones.get(pid)
        if reg is not None:
            elementos.append(
                _paciente_desde_ubicacion(pacientes[pid], *reg, criterios, criterios_id)
            )
    return {"elementos": elementos}


def ficha_paciente(
    db: Session, usuario: UsuarioActual, paciente_id: int, hoy: date | None = None
) -> dict:
    exigir_permiso(usuario, PERMISO_BUSCAR_PACIENTES)
    paciente = db.get(Paciente, paciente_id)
    if paciente is None:
        raise NoEncontrado("El paciente no existe.")
    try:
        ficha = _paciente_salida(db, paciente)
    except NoEncontrado:
        ficha = {
            "id": paciente.id,
            "nombre": paciente.nombre,
            "historia_clinica": paciente.historia_clinica,
            "activo_en_censo": False,
            "edad": None,
            "prioridad": None,
            "area": None,
            "servicio": None,
            "seccion": None,
            "cama": None,
            "censo_generado_en": None,
        }
    dia = hoy or parametros.fecha_hoy()
    dietas = list(
        db.scalars(
            repositorio.consulta_dietas(
                dia, dia, None, None, None, None, None, None, None, paciente_id=paciente.id
            )
        )
    )
    nombres = _Nombres(db, dietas)
    ficha["fecha"] = dia.isoformat()
    ficha["dietas_de_hoy"] = [
        _dieta_salida(d, nombres, True)
        for d in sorted(dietas, key=lambda d: (d.franja_id, d.registro))
    ]
    return ficha


def consumos_paciente(db: Session, usuario: UsuarioActual, paciente_id: int, filtros: Any) -> dict:
    exigir_permiso(usuario, PERMISO_BUSCAR_PACIENTES)
    if db.get(Paciente, paciente_id) is None:
        raise NoEncontrado("El paciente no existe.")
    consulta = repositorio.consulta_dietas(
        filtros.desde,
        filtros.hasta,
        filtros.franja_id,
        None,
        None,
        None,
        None,
        None,
        None,
        paciente_id=paciente_id,
    )
    pagina = paginar(db, consulta, filtros)
    dietas = list(pagina.elementos)
    nombres = _Nombres(db, dietas)
    proveedor = gancho("proveedor_consumos_peticiones")
    return {
        "elementos": [_dieta_salida(d, nombres, True) for d in dietas],
        "peticiones": proveedor(db, paciente_id, filtros.desde, filtros.hasta, filtros.franja_id)
        if proveedor
        else [],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


ESTADOS_MARCA = ("no_elaborada", "no_entregada")


def obtener_version_definitiva(db: Session, fecha: date, franja_id: int) -> dict | None:
    version = repositorio.version_activa(db, fecha, franja_id)
    if version is None:
        return None
    return {
        "id": version.id,
        "numero": version.numero,
        "estado": version.estado,
        "definitiva": version.estado == "definitiva",
        "tardia": version.tardia,
    }


def _resumen_dieta(dieta: DietaProgramada, adicionales: list[ObservacionDieta]) -> dict:
    return {
        "id": dieta.id,
        "registro": dieta.registro,
        "menu_dieta_id": dieta.menu_dieta_id,
        "estado": dieta.estado,
        "envio_id": dieta.envio_id,
        "observaciones": [
            {
                "id": o.id,
                "menu_dieta_id": o.menu_dieta_id,
                "cantidad": o.cantidad,
                "estado": o.estado,
            }
            for o in adicionales
        ],
    }


def obtener_dieta_para_peticion(
    db: Session, paciente_id: int, fecha: date, franja_id: int
) -> list[dict]:
    version = repositorio.version_activa(db, fecha, franja_id)
    if version is None:
        return []
    repositorio.bloquear_version(db, version.id)
    dietas = repositorio.dietas_de_paciente_en_version(db, version.id, paciente_id, bloquear=True)
    adicionales: dict[int, list[ObservacionDieta]] = defaultdict(list)
    for obs in repositorio.observaciones_de_dietas(db, [d.id for d in dietas]):
        adicionales[obs.dieta_programada_id].append(obs)
    return [_resumen_dieta(d, adicionales[d.id]) for d in dietas]


def reemplazar_dieta_por_peticion(
    db: Session, paciente_id: int, fecha: date, franja_id: int, peticion_id: int
) -> dict:
    version = repositorio.version_activa(db, fecha, franja_id)
    efectos: dict[str, Any] = {
        "dietas_reemplazadas": [],
        "observaciones_canceladas": [],
        "dieta_ya_enviada": False,
    }
    if version is None:
        return efectos
    repositorio.bloquear_version(db, version.id)
    dietas = repositorio.dietas_de_paciente_en_version(db, version.id, paciente_id, bloquear=True)
    activas = [d for d in dietas if d.estado not in ("cancelada", "reemplazada")]
    for dieta in activas:
        efectos["dieta_ya_enviada"] = efectos["dieta_ya_enviada"] or dieta.estado != "programada"
        dieta.estado = "reemplazada"
        dieta.reemplazada_por_peticion_id = peticion_id
        efectos["dietas_reemplazadas"].append(
            {"id": dieta.id, "menu_dieta_id": dieta.menu_dieta_id, "registro": dieta.registro}
        )
    for obs in repositorio.observaciones_de_dietas(db, [d.id for d in activas]):
        if obs.estado == "programada":
            obs.estado = "cancelada"
            obs.cancelada_por_peticion_id = peticion_id
            efectos["observaciones_canceladas"].append(obs.id)
    db.flush()
    return efectos


def marcar_enviadas(
    db: Session, envio_id: int, dieta_ids: list[int], observacion_ids: list[int]
) -> dict:
    dietas = repositorio.bloquear_dietas(db, sorted(set(dieta_ids)))
    observaciones = repositorio.bloquear_observaciones(db, sorted(set(observacion_ids)))
    if len(dietas) != len(set(dieta_ids)) or len(observaciones) != len(set(observacion_ids)):
        raise NoEncontrado("Alguna dieta u observación no existe.")
    for elemento in (*dietas, *observaciones):
        if elemento.estado != "programada":
            raise Conflicto(
                "Alguna dieta u observación ya no está pendiente de envío.", Codigos.YA_ENVIADO
            )
    for elemento in (*dietas, *observaciones):
        elemento.estado = "enviada"
        elemento.envio_id = envio_id
    db.flush()
    return {"dietas": len(dietas), "observaciones": len(observaciones)}


def marcar_entrega(
    db: Session,
    estado: str,
    dieta_ids: list[int],
    observacion_ids: list[int],
    usuario_id: int,
    justificacion: str,
    ahora: datetime | None = None,
) -> dict:
    if estado not in ESTADOS_MARCA:
        raise DatosInvalidos({"estado": "Debe ser no_elaborada o no_entregada."})
    momento = _utc_sin_zona(ahora or ahora_utc())
    dietas = repositorio.bloquear_dietas(db, sorted(set(dieta_ids)))
    observaciones = repositorio.bloquear_observaciones(db, sorted(set(observacion_ids)))
    if len(dietas) != len(set(dieta_ids)) or len(observaciones) != len(set(observacion_ids)):
        raise NoEncontrado("Alguna dieta u observación no existe.")
    requerido = "programada" if estado == "no_elaborada" else "enviada"
    for elemento in (*dietas, *observaciones):
        if elemento.estado != requerido:
            raise Conflicto(
                f"Solo se marca {estado.replace('_', ' ')} lo que está {requerido}.",
                Codigos.OPERACION_NO_PERMITIDA,
            )
    for elemento in (*dietas, *observaciones):
        elemento.estado = estado
        elemento.marcada_por = usuario_id
        elemento.marcada_en = momento
        elemento.justificacion = justificacion
    db.flush()
    return {"dietas": len(dietas), "observaciones": len(observaciones)}


def _ubicacion_para_contingencia(
    db: Session,
    paciente_id: int,
    seccion_id: int | None,
    cama_id: int | None,
) -> tuple[int, int, int | None, int | None]:
    try:
        ubicacion = ubicacion_actual(db, paciente_id)
        return (ubicacion.servicio_id, ubicacion.seccion_id, ubicacion.cama_id, ubicacion.edad)
    except NoEncontrado as error:
        paciente = db.get(Paciente, paciente_id)
        if paciente is None:
            raise NoEncontrado("El paciente no existe.") from error
        if seccion_id is not None:
            seccion = db.get(Seccion, seccion_id)
            if seccion is None:
                raise NoEncontrado("La sección no existe.") from error
            return (seccion.servicio_id, seccion.id, cama_id, paciente.edad)
        historico = repositorio.ultimo_registro_de_paciente(db, paciente_id)
        if historico is None:
            raise NoEncontrado("El paciente no tiene ubicación registrada.") from error
        registro, seccion, servicio_piso, _area, cama = historico
        return (
            servicio_piso.id,
            seccion.id,
            cama.id if cama else None,
            registro.edad if registro.edad is not None else paciente.edad,
        )


def paciente_por_historia(db: Session, historia: str) -> int | None:
    texto = " ".join(str(historia).split())
    return repositorio.paciente_por_historia(db, texto) if texto else None


def seccion_por_codigo(db: Session, codigo: str) -> int | None:
    texto = " ".join(str(codigo).split()).upper()
    return repositorio.seccion_por_codigo(db, texto) if texto else None


def cama_de_seccion(db: Session, seccion_id: int, codigo: str) -> int | None:
    texto = " ".join(str(codigo).split()).upper()
    return repositorio.cama_de_seccion(db, seccion_id, texto) if texto else None


def seccion_para_contingencia(db: Session, paciente_id: int, seccion_id: int | None) -> int | None:
    try:
        return _ubicacion_para_contingencia(db, paciente_id, seccion_id, None)[1]
    except NoEncontrado:
        return None


def crear_dieta_contingencia(
    db: Session,
    *,
    fecha: date,
    franja_id: int,
    paciente_id: int,
    menu_dieta_id: int | None,
    usuario_id: int,
    observaciones: str | None = None,
    seccion_id: int | None = None,
    cama_id: int | None = None,
    fila_carga_id: int | None = None,
    ahora: datetime | None = None,
) -> int:
    momento = _utc_sin_zona(ahora or ahora_utc())
    parametros.validar_fecha_no_en_periodo_aprobado(db, fecha)
    if parametros.estado_periodo_de_fecha(db, fecha) == "cerrando":
        raise Conflicto("El periodo de esa fecha se está cerrando.", Codigos.TAREA_EN_CURSO)
    servicio_id, seccion_resuelta_id, cama_resuelta_id, edad = _ubicacion_para_contingencia(
        db, paciente_id, seccion_id, cama_id
    )
    version = repositorio.version_activa(db, fecha, franja_id)
    if version is None:
        version = VersionProgramacion(
            fecha=fecha,
            franja_id=franja_id,
            numero=repositorio.siguiente_numero(db, fecha, franja_id),
            estado="definitiva",
            tardia=True,
            publicada_por=usuario_id,
            publicada_en=momento,
            definitiva_en=momento,
        )
        repositorio.guardar(db, version)
    else:
        repositorio.bloquear_version(db, version.id)
    existentes = repositorio.dietas_de_paciente_en_version(db, version.id, paciente_id)
    prioridad = prioridad_para(db, edad, seccion_resuelta_id)
    dieta = DietaProgramada(
        version_id=version.id,
        fecha=fecha,
        franja_id=franja_id,
        paciente_id=paciente_id,
        registro=max((d.registro for d in existentes), default=0) + 1,
        servicio_id=servicio_id,
        seccion_id=seccion_resuelta_id,
        cama_id=cama_resuelta_id,
        menu_dieta_id=menu_dieta_id,
        sin_dieta=menu_dieta_id is None,
        observaciones=observaciones,
        prioridad_orden=prioridad[0] if prioridad else None,
        criterio_prioridad_id=prioridad[1] if prioridad else None,
        cambio="ingreso",
        estado="programada",
        fila_carga_id=fila_carga_id,
    )
    db.add(dieta)
    db.flush()
    return dieta.id


def resumen_nutricion(
    db: Session, usuario: Any, hoy: date | None = None, ahora: datetime | None = None
) -> list[dict]:
    dia = hoy or parametros.fecha_hoy()
    momento = _utc_sin_zona(ahora or ahora_utc())
    franjas = [
        f
        for f in parametros.obtener_franjas_del_dia(db, dia)
        if f["tipo"] == "normal" and f.get("aplica_a") in ("pacientes", "ambos") and "corte" in f
    ]
    publicadas = [f for f in franjas if repositorio.version_activa(db, dia, f["id"])]
    pendientes = [f for f in franjas if f not in publicadas]
    proximos_cortes = [
        f
        for f in pendientes
        if (corte := corte_de_franja(db, f["id"], dia)) is None or corte > momento
    ]
    proximo = proximos_cortes[0] if proximos_cortes else None
    pacientes = repositorio.contar_pacientes_en_censo(db, repositorio.ultimos_censos(db))
    return [
        {
            "id": "franjas_publicadas",
            "titulo": "Franjas publicadas hoy",
            "valor": f"{len(publicadas)} de {len(franjas)}",
            "detalle": "Falta: " + ", ".join(f["nombre"] for f in pendientes)
            if pendientes
            else "Todas las franjas tienen versión publicada",
            "tono": "atencion" if pendientes else "exito",
            "accion": {"texto": "Programación de hoy", "ruta": "/nutricion/programacion"},
        },
        {
            "id": "proximo_corte",
            "titulo": "Próximo corte",
            "valor": proximo["corte"] if proximo else "—",
            "detalle": proximo["nombre"] if proximo else "Sin cortes pendientes",
            "tono": "neutro",
        },
        {
            "id": "pacientes_censo",
            "titulo": "Pacientes en el censo",
            "valor": str(pacientes),
            "detalle": "Según el último censo de cada área",
            "tono": "neutro",
        },
    ]


# --- Lectura para envíos (P5, T2a): sin bloquear; P5 bloquea en su orden fijo -----------


def _dieta_para_envio(
    dieta: DietaProgramada,
    sin_servicio: set[int],
    secciones: dict,
    servicios: dict[int, str],
) -> dict:
    seccion = secciones.get(dieta.seccion_id)
    return {
        "id": dieta.id,
        "version_id": dieta.version_id,
        "fecha": dieta.fecha,
        "franja_id": dieta.franja_id,
        "paciente_id": dieta.paciente_id,
        "registro": dieta.registro,
        "servicio": {"id": dieta.servicio_id, "nombre": servicios.get(dieta.servicio_id)},
        "seccion": {
            "id": dieta.seccion_id,
            "codigo": seccion.codigo if seccion else None,
            "nombre": seccion.nombre if seccion else None,
        },
        "estado": dieta.estado,
        "envio_id": dieta.envio_id,
        "marcada_por": dieta.marcada_por,
        "marcada_en": dieta.marcada_en,
        # «Nada vía oral» (S-33): nunca entra en un envío ni se marca.
        "sin_servicio": dieta.menu_dieta_id in sin_servicio,
    }


def _observacion_para_envio(observacion: ObservacionDieta) -> dict:
    return {
        "id": observacion.id,
        "dieta_id": observacion.dieta_programada_id,
        "estado": observacion.estado,
        "envio_id": observacion.envio_id,
        "marcada_por": observacion.marcada_por,
        "marcada_en": observacion.marcada_en,
    }


def _elementos_para_envio(
    db: Session, dietas: list[DietaProgramada], observaciones: list[ObservacionDieta]
) -> dict:
    menus = {d.menu_dieta_id for d in dietas if d.menu_dieta_id is not None}
    sin_servicio = {
        menu_id
        for menu_id, item in parametros.obtener_items_por_ids(db, menus).items()
        if item["sin_servicio"]
    }
    secciones = repositorio.secciones_por_id(db, {d.seccion_id for d in dietas})
    servicios = {s.id: s.nombre for s in repositorio.listar_servicios(db)}
    return {
        "dietas": [_dieta_para_envio(d, sin_servicio, secciones, servicios) for d in dietas],
        "observaciones": [_observacion_para_envio(o) for o in observaciones],
    }


def elementos_de_seccion_para_envio(
    db: Session, fecha: date, franja_id: int, seccion_id: int
) -> dict:
    """Dietas de una sección en una franja y sus observaciones, sin bloquear (P5, T2a)."""
    dietas = repositorio.dietas_de_seccion(db, fecha, franja_id, seccion_id)
    observaciones = repositorio.observaciones_de_dietas(db, [d.id for d in dietas])
    return _elementos_para_envio(db, dietas, observaciones)


def elementos_por_ids_para_envio(
    db: Session, dieta_ids: list[int], observacion_ids: list[int]
) -> dict:
    """Dietas y observaciones pedidas por id, sin bloquear (P5, envío individual).

    Una observación trae también su dieta, para que P5 vea su fecha, franja y sección."""
    observaciones = repositorio.observaciones_por_ids(db, observacion_ids)
    dietas = repositorio.dietas_por_ids(db, dieta_ids)
    faltan = {o.dieta_programada_id for o in observaciones} - {d.id for d in dietas}
    dietas = [*dietas, *repositorio.dietas_por_ids(db, list(faltan))]
    return _elementos_para_envio(db, dietas, observaciones)


def bloquear_version_para_envio(db: Session, version_id: int) -> None:
    """Bloquea la versión antes de leer sus elementos (nivel `version` de ORDEN_BLOQUEO)."""
    repositorio.bloquear_version(db, version_id)


def nombre_de_servicio(db: Session, servicio_id: int) -> str | None:
    """Nombre de un servicio (piso) para respuestas de otros módulos (P5)."""
    return next((s.nombre for s in repositorio.listar_servicios(db) if s.id == servicio_id), None)


def resumen_de_seccion(db: Session, seccion_id: int) -> dict | None:
    """`{id, codigo, nombre}` de una sección para respuestas de otros módulos (P5)."""
    seccion = repositorio.secciones_por_id(db, {seccion_id}).get(seccion_id)
    if seccion is None:
        return None
    return {"id": seccion.id, "codigo": seccion.codigo, "nombre": seccion.nombre}


def elementos_de_envio(db: Session, envio_id: int) -> dict:
    """Ids de las dietas y observaciones de un envío, para su detalle (P5, T3a)."""
    return {
        "dietas": [d.id for d in repositorio.dietas_de_envio(db, envio_id)],
        "observaciones": [o.id for o in repositorio.observaciones_de_envio(db, envio_id)],
    }


def secciones_que_coinciden(db: Session, texto: str) -> list[int]:
    return repositorio.secciones_que_coinciden(db, texto)


def hay_dieta_enviada(db: Session, fecha: date, franja_id: int, paciente_id: int) -> bool:
    """¿Ya se envió una dieta de ese paciente en la franja? (contingencia PC-02, P5)."""
    return repositorio.hay_dieta_enviada(db, fecha, franja_id, paciente_id)


def servicio_de_seccion(db: Session, seccion_id: int) -> int | None:
    seccion = repositorio.secciones_por_id(db, {seccion_id}).get(seccion_id)
    return seccion.servicio_id if seccion else None


def secciones_con_dietas_de_franja(db: Session, fecha: date, franja_id: int) -> list[int]:
    """Secciones con dietas programadas en una franja (la tarea de límites de P5 las revisa)."""
    return repositorio.secciones_con_dietas_de_franja(db, fecha, franja_id)


def obtener_elementos_para_liquidacion(
    db: Session,
    *,
    envio_id: int | None = None,
    dieta_ids: list[int] | tuple[int, ...] = (),
    observacion_ids: list[int] | tuple[int, ...] = (),
) -> dict:
    """Estado actual de dietas y observaciones, para P10 (`liquidacion`). Solo lectura.

    Trae lo de un envío (`envio_id`) y/o lo de los ids dados. Cada observación incluye los datos
    de ubicación de su dieta (servicio, sección, especialidad, prioridad, fecha, franja).
    `sin_dieta` es «Nada vía oral» (S-33): P10 no cobra esa dieta, solo sus observaciones."""
    dietas = repositorio.dietas_para_liquidacion(db, envio_id, sorted({int(i) for i in dieta_ids}))
    observaciones = repositorio.observaciones_para_liquidacion(
        db, envio_id, sorted({int(i) for i in observacion_ids})
    )
    padres = {
        d.id: d
        for d in repositorio.dietas_por_ids(
            db, sorted({o.dieta_programada_id for o in observaciones})
        )
    }
    return {
        "dietas": [
            {
                "id": d.id,
                "estado": d.estado,
                "fecha": d.fecha.isoformat(),
                "franja_id": d.franja_id,
                "servicio_id": d.servicio_id,
                "seccion_id": d.seccion_id,
                "especialidad_id": d.especialidad_id,
                "menu_dieta_id": d.menu_dieta_id,
                "sin_dieta": d.sin_dieta,
                "prioridad_orden": d.prioridad_orden,
                "envio_id": d.envio_id,
            }
            for d in dietas
        ],
        "observaciones": [
            {
                "id": o.id,
                "estado": o.estado,
                "dieta_programada_id": o.dieta_programada_id,
                "menu_dieta_id": o.menu_dieta_id,
                "cantidad": o.cantidad,
                "envio_id": o.envio_id,
                "fecha": padres[o.dieta_programada_id].fecha.isoformat(),
                "franja_id": padres[o.dieta_programada_id].franja_id,
                "servicio_id": padres[o.dieta_programada_id].servicio_id,
                "seccion_id": padres[o.dieta_programada_id].seccion_id,
                "especialidad_id": padres[o.dieta_programada_id].especialidad_id,
                "prioridad_orden": padres[o.dieta_programada_id].prioridad_orden,
            }
            for o in observaciones
            if o.dieta_programada_id in padres
        ],
    }


def obtener_areas_de_servicios(db: Session) -> dict[int, dict]:
    """`servicio_id -> {area_id, area_codigo}` (hospitalizacion|urgencias). Para P10."""
    return {
        servicio.id: {"area_id": area.id, "area_codigo": area.codigo}
        for area in listar_servicios(db).areas
        for servicio in area.servicios
    }


def datos_para_novedad(
    db: Session, *, dieta_ids: Iterable[int] = (), observacion_ids: Iterable[int] = ()
) -> dict[str, dict[int, dict[str, Any]]]:
    """Contrato con P9 (novedades `no_elaborada` y `no_entregada`, ajustes): ubicación,
    menú y cantidad de dietas y observaciones, sin datos de salud. Una observación toma
    paciente, fecha, franja y sección de su dieta. Solo lectura."""
    observaciones = repositorio.por_ids(db, ObservacionDieta, set(observacion_ids))
    ids = set(dieta_ids) | {o.dieta_programada_id for o in observaciones.values()}
    dietas = repositorio.por_ids(db, DietaProgramada, ids)

    def base(d: DietaProgramada) -> dict[str, Any]:
        return {
            "paciente_id": d.paciente_id,
            "fecha": d.fecha,
            "franja_id": d.franja_id,
            "servicio_id": d.servicio_id,
            "seccion_id": d.seccion_id,
        }

    return {
        "dietas": {
            d.id: {**base(d), "menu_dieta_id": d.menu_dieta_id, "cantidad": 1, "estado": d.estado}
            for d in dietas.values()
            if d.id in set(dieta_ids)
        },
        "observaciones": {
            o.id: {
                **base(dietas[o.dieta_programada_id]),
                "menu_dieta_id": o.menu_dieta_id,
                "cantidad": o.cantidad,
                "estado": o.estado,
                "dieta_id": o.dieta_programada_id,
            }
            for o in observaciones.values()
            if o.dieta_programada_id in dietas
        },
    }


# --- Ajustes de P9 (cierre) sobre dietas y observaciones [API 12], [MD 12] ---------------

_TABLA_AJUSTE = {"dieta": "dieta_programada", "observacion": "observacion_dieta"}
ESTADO_CANCELADA = "cancelada"


def _cobro_dieta(d: DietaProgramada) -> dict:
    return {
        "menu_dieta_id": d.menu_dieta_id,
        "franja_id": d.franja_id,
        "fecha": d.fecha,
        "cantidad": 1,
    }


def _cobro_observacion(o: ObservacionDieta, dieta: DietaProgramada) -> dict:
    return {
        "menu_dieta_id": o.menu_dieta_id,
        "franja_id": None,
        "fecha": dieta.fecha,
        "cantidad": o.cantidad,
    }


def _exigir_datos(datos: dict | None, campos: tuple[str, ...]) -> dict:
    datos = datos or {}
    faltan = [c for c in campos if datos.get(c) is None]
    if faltan:
        raise DatosInvalidos({"registros": f"Faltan datos del registro: {', '.join(faltan)}."})
    return datos


def aplicar_ajuste_programacion(
    db: Session,
    *,
    clase: str,
    accion: str,
    usuario_id: int,
    registro_id: int | None = None,
    datos: dict | None = None,
) -> dict:
    """Contrato con P9 (`POST /ajustes`): aplica un ajuste del líder de hotelería sobre una
    dieta u observación en la transacción del llamador. Sin `DELETE` [LT 9.1]: «anular»
    deja el registro `cancelada` y fuera de la liquidación. Devuelve la tabla, el id,
    `antes`/`despues` y lo que se cobraba antes y después (para el valor del ajuste)."""
    from sgda.core.concurrencia import bloquear

    autor = SimpleNamespace(id=usuario_id)
    if clase not in _TABLA_AJUSTE:
        raise DatosInvalidos({"clase": "Clase de registro desconocida para programación."})
    if accion == "anadir":
        if clase == "dieta":
            d = _exigir_datos(datos, ("paciente_id", "fecha", "franja_id", "menu_dieta_id"))
            fecha = date.fromisoformat(str(d["fecha"]))
            nuevo_id = crear_dieta_contingencia(
                db,
                fecha=fecha,
                franja_id=int(d["franja_id"]),
                paciente_id=int(d["paciente_id"]),
                menu_dieta_id=int(d["menu_dieta_id"]),
                usuario_id=usuario_id,
                seccion_id=d.get("seccion_id"),
                cama_id=d.get("cama_id"),
            )
            dieta = db.get(DietaProgramada, nuevo_id)
            return {
                "tabla": "dieta_programada",
                "registro_id": nuevo_id,
                "antes": None,
                "despues": {"menu_dieta_id": dieta.menu_dieta_id, "estado": dieta.estado},
                "cobro_antes": None,
                "cobro_despues": _cobro_dieta(dieta),
            }
        d = _exigir_datos(datos, ("dieta_id", "menu_dieta_id", "cantidad"))
        dieta = bloquear(db, DietaProgramada, int(d["dieta_id"]))
        parametros.validar_fecha_no_en_periodo_aprobado(db, dieta.fecha)
        observacion = ObservacionDieta(
            dieta_programada_id=dieta.id,
            menu_dieta_id=int(d["menu_dieta_id"]),
            cantidad=int(d["cantidad"]),
            texto_origen="Añadida por ajuste",
            estado="programada",
        )
        db.add(observacion)
        db.flush()
        auditoria.registrar(
            db,
            autor,
            "ajustar",
            tabla="observacion_dieta",
            registro_id=observacion.id,
            despues={"accion": "anadir"},
        )
        return {
            "tabla": "observacion_dieta",
            "registro_id": observacion.id,
            "antes": None,
            "despues": {
                "menu_dieta_id": observacion.menu_dieta_id,
                "cantidad": observacion.cantidad,
            },
            "cobro_antes": None,
            "cobro_despues": _cobro_observacion(observacion, dieta),
        }
    if registro_id is None:
        raise DatosInvalidos({"registros": "Indica el id del registro."})
    if accion not in ("anular", "modificar"):
        raise DatosInvalidos({"accion": "La acción debe ser anadir, anular o modificar."})
    if clase == "dieta":
        registro = bloquear(db, DietaProgramada, registro_id)
        fecha = registro.fecha
        cobro = _cobro_dieta
        antes = {"menu_dieta_id": registro.menu_dieta_id, "estado": registro.estado}
    else:
        registro = bloquear(db, ObservacionDieta, registro_id)
        dieta = db.get(DietaProgramada, registro.dieta_programada_id)
        fecha = dieta.fecha
        cobro = lambda o: _cobro_observacion(o, dieta)  # noqa: E731
        antes = {
            "menu_dieta_id": registro.menu_dieta_id,
            "cantidad": registro.cantidad,
            "estado": registro.estado,
        }
    parametros.validar_fecha_no_en_periodo_aprobado(db, fecha)
    cobro_antes = None if registro.estado == ESTADO_CANCELADA else cobro(registro)
    if accion == "anular":
        if registro.estado == ESTADO_CANCELADA:
            raise Conflicto("El registro ya está anulado.", Codigos.YA_EXISTE)
        registro.estado = ESTADO_CANCELADA
        despues = {"estado": ESTADO_CANCELADA}
        cobro_despues = None
    else:
        d = datos or {}
        if d.get("menu_dieta_id") is not None:
            registro.menu_dieta_id = int(d["menu_dieta_id"])
        if clase == "observacion" and d.get("cantidad") is not None:
            registro.cantidad = int(d["cantidad"])
        despues = {"menu_dieta_id": registro.menu_dieta_id}
        if clase == "observacion":
            despues["cantidad"] = registro.cantidad
        cobro_despues = None if registro.estado == ESTADO_CANCELADA else cobro(registro)
    db.flush()
    auditoria.registrar(
        db,
        autor,
        "ajustar",
        tabla=_TABLA_AJUSTE[clase],
        registro_id=registro.id,
        antes=antes,
        despues=despues,
    )
    return {
        "tabla": _TABLA_AJUSTE[clase],
        "registro_id": registro.id,
        "antes": antes,
        "despues": despues,
        "cobro_antes": cobro_antes,
        "cobro_despues": cobro_despues,
    }


def cobro_de_programacion(db: Session, clase: str, registro_id: int) -> dict | None:
    """Lo que se cobra hoy de una dieta u observación (previsualizar un ajuste, P9)."""
    if clase == "dieta":
        d = db.get(DietaProgramada, registro_id)
        if d is None:
            raise NoEncontrado("La dieta no existe.")
        return None if d.estado == ESTADO_CANCELADA else _cobro_dieta(d)
    o = db.get(ObservacionDieta, registro_id)
    if o is None:
        raise NoEncontrado("La observación no existe.")
    dieta = db.get(DietaProgramada, o.dieta_programada_id)
    return None if o.estado == ESTADO_CANCELADA else _cobro_observacion(o, dieta)


def liberar_envio(db: Session, envio_id: int) -> dict:
    """P5 anula un envío por ajuste (P9): sus dietas y observaciones vuelven a pendientes
    (`programada`, sin envío). No toca las marcadas ni las canceladas."""
    dietas = repositorio.dietas_de_envio(db, envio_id)
    observaciones = repositorio.observaciones_de_envio(db, envio_id)
    for elemento in (*dietas, *observaciones):
        if elemento.estado == "enviada":
            elemento.estado = "programada"
        elemento.envio_id = None
    db.flush()
    return {"dietas": [d.id for d in dietas], "observaciones": [o.id for o in observaciones]}


# --- Lecturas de solo lectura para P11 (`reportes`) ---------------------------------------


def camas_ocupadas_por_dia(db: Session, desde: date, hasta: date) -> dict[date, int]:
    """Camas ocupadas según `registro_censo` por día en `[desde, hasta]` (P11)."""
    from sqlalchemy import func, select

    from sgda.modulos.programacion.modelos import RegistroCenso

    filas = db.execute(
        select(RegistroCenso.fecha, func.count(func.distinct(RegistroCenso.cama_id)))
        .where(RegistroCenso.fecha.between(desde, hasta), RegistroCenso.cama_id.is_not(None))
        .group_by(RegistroCenso.fecha)
    ).all()
    return {fecha: int(total) for fecha, total in filas}


def dietas_por_especialidad(db: Session, desde: date, hasta: date) -> list[dict]:
    """Conteo de dietas activas por especialidad en `[desde, hasta]` (P11)."""
    from sqlalchemy import func, select

    from sgda.modulos.programacion.modelos import DietaProgramada, Especialidad

    filas = db.execute(
        select(Especialidad.nombre, func.count(DietaProgramada.id))
        .join(Especialidad, Especialidad.id == DietaProgramada.especialidad_id)
        .where(
            DietaProgramada.fecha.between(desde, hasta),
            DietaProgramada.estado != "cancelada",
        )
        .group_by(Especialidad.nombre)
        .order_by(Especialidad.nombre.asc())
    ).all()
    return [{"especialidad": nombre, "cantidad": int(cantidad)} for nombre, cantidad in filas]


def filas_para_despacho_pdf(
    db: Session,
    fecha: date,
    franja_id: int,
    servicio_id: int | None = None,
    seccion_id: int | None = None,
) -> list[dict]:
    """Filas de la guía PDF «Descargar lista» ordenadas por servicio, sección y
    `prioridad_orden` (P11, CL-08). Sin nombre ni historia clínica del paciente."""
    from sqlalchemy import select

    from sgda.modulos.programacion.modelos import Cama, DietaProgramada, Seccion, Servicio

    consulta = (
        select(
            Servicio.nombre,
            Seccion.nombre,
            DietaProgramada.prioridad_orden,
            Cama.codigo,
            DietaProgramada.dieta_texto,
            DietaProgramada.observaciones,
            DietaProgramada.restricciones,
        )
        .join(Servicio, Servicio.id == DietaProgramada.servicio_id)
        .join(Seccion, Seccion.id == DietaProgramada.seccion_id)
        .outerjoin(Cama, Cama.id == DietaProgramada.cama_id)
        .where(
            DietaProgramada.fecha == fecha,
            DietaProgramada.franja_id == franja_id,
            DietaProgramada.estado != "cancelada",
        )
        .order_by(
            Servicio.nombre.asc(),
            Seccion.nombre.asc(),
            DietaProgramada.prioridad_orden.asc(),
            Cama.codigo.asc(),
            DietaProgramada.id.asc(),
        )
    )
    if servicio_id is not None:
        consulta = consulta.where(DietaProgramada.servicio_id == servicio_id)
    if seccion_id is not None:
        consulta = consulta.where(DietaProgramada.seccion_id == seccion_id)
    return [
        {
            "servicio": serv,
            "seccion": secc,
            "prioridad_orden": int(prio) if prio is not None else 999,
            "cama": cama or "",
            "dieta": dieta_txt or "",
            "observaciones": obs,
            "restricciones": rest,
        }
        for serv, secc, prio, cama, dieta_txt, obs, rest in db.execute(consulta).all()
    ]

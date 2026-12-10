"""Semillas de `acceso`: roles, catálogo de permisos (sección 5 de la guía),
`rol_permiso`, el usuario de sistema (D8) y los usuarios del prototipo [guía B1 T20].

Los usuarios del prototipo son **datos de demostración**: no se crean con
`ENTORNO=produccion` (solo los catálogos obligatorios y el usuario de sistema).
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select

from sgda.core.tiempo import ahora_utc
from sgda.modulos.acceso.modelos import Permiso, Rol, RolPermiso, Usuario, UsuarioPermiso
from sgda.semillas import (
    ID_SISTEMA,
    Contexto,
    corregir_catalogo,
    crear_si_falta,
    registrar_grupo,
)

# codigo, nombre, rol_base (código del rol general) o None, es_lider [MD 4 `rol`].
_ROLES = (
    ("nutricion", "Nutrición", None, False),
    ("nutricion_lider", "Nutrición · líder", "nutricion", True),
    ("enfermeria", "Enfermería", None, False),
    ("enfermeria_lider", "Enfermería · líder", "enfermeria", True),
    ("contratista", "Contratista", None, False),
    ("contratista_lider", "Contratista · líder", "contratista", True),
    ("docencia", "Docencia", None, False),
    ("docencia_lider", "Docencia · líder", "docencia", True),
    ("hoteleria", "Hotelería", None, False),
    ("hoteleria_lider", "Hotelería · líder", "hoteleria", True),
    ("admin_ti", "Administración TI", None, False),
)
_PANTALLA_INICIO_POR_ROL = {
    "nutricion": "/nutricion/programacion",
    "nutricion_lider": "/nutricion/programacion",
    "enfermeria": "/enfermeria/dietas",
    "enfermeria_lider": "/enfermeria/dietas",
    "contratista": "/contratista/despacho",
    "contratista_lider": "/contratista/despacho",
    "docencia": "/docencia/convenios",
    "docencia_lider": "/docencia/convenios",
    "hoteleria": "/hoteleria/periodo",
    "hoteleria_lider": "/hoteleria/periodo",
    "admin_ti": "/admin/inicio",
}

_DESCRIPCION_Y_ALCANCE_ROL: dict[str, tuple[str, str]] = {
    "nutricion": (
        (
            "Cargar listas de Dinámica y censo, corregir inconsistencias, publicar "
            "programaciones, registrar peticiones extra y cerrar novedades."
        ),
        "Todos los pacientes y servicios asistenciales del hospital",
    ),
    "nutricion_lider": (
        (
            "Todas las funciones de Nutrición más prioridad, equivalencias, reglas de "
            "franja y creación de usuarios de Nutrición."
        ),
        "Área de Nutrición clínica (todos los servicios)",
    ),
    "enfermeria": (
        (
            "Consultar dietas publicadas, registrar y cancelar peticiones extra de "
            "pacientes y cerrar novedades de muchas peticiones."
        ),
        "Servicios asistenciales asignados",
    ),
    "enfermeria_lider": (
        "Todas las funciones de Enfermería más creación de usuarios de Enfermería.",
        "Área de Enfermería y Urgencias",
    ),
    "contratista": (
        (
            "Confirmar envíos, registrar contingencia de envíos y marcar entregas no "
            "elaboradas o no entregadas."
        ),
        "Franjas y servicios contratados",
    ),
    "contratista_lider": (
        "Todas las funciones de Contratista más creación de usuarios del contratista.",
        "Operación general del contratista",
    ),
    "docencia": (
        "Cargar y consultar convenios docente-asistenciales para rotación médica.",
        "Convenios docentes vigentes",
    ),
    "docencia_lider": (
        (
            "Todas las funciones de Docencia más edición de convenios, calendario de "
            "festivos y creación de usuarios de Docencia."
        ),
        "Gestión docente-asistencial completa",
    ),
    "hoteleria": (
        (
            "Cargar biométrico y formatos de contingencia, digitar comidas de médicos "
            "y consultar reportes."
        ),
        "Contrato y consumos hospitalarios",
    ),
    "hoteleria_lider": (
        (
            "Todas las funciones de Hotelería más parámetros del contrato, cierre y "
            "aprobación de periodos, novedades y ajustes."
        ),
        "Gestión integral del contrato de alimentación",
    ),
    "admin_ti": (
        (
            "Administrar usuarios, roles, permisos adicionales, restablecimiento de "
            "contraseñas y tiempo de inactividad."
        ),
        "Todo el sistema SGDA (sin datos clínicos)",
    ),
}

_ACCIONES_PERMISO: dict[str, str] = {
    "configuracion.consultar": "Consultar parámetros generales del sistema",
    "configuracion.editar_sesion": "Editar tiempo de inactividad de sesión",
    "configuracion.editar_nutricion": "Editar configuración de Nutrición",
    "configuracion.editar_hoteleria": "Editar configuración de Hotelería",
    "usuarios.crear_de_su_rol": "Crear usuarios de su mismo rol general",
    "usuarios.administrar": "Crear, editar, desactivar, reactivar y restablecer usuarios",
    "roles.consultar": "Consultar catálogo de roles y permisos",
    "dietas.consultar": "Consultar dietas programadas",
    "dietas.cancelar": "Cancelar dietas programadas antes del corte",
    "programacion.cargar": "Cargar archivos de programación y censo",
    "programacion.publicar": "Publicar y retirar versiones de programación",
    "prioridad.configurar": "Configurar criterios de prioridad clínica",
    "equivalencias.editar": "Editar y desactivar equivalencias de textos",
    "franjas.reglas_editar": "Editar reglas y horarios de franjas",
    "peticiones.registrar": "Registrar peticiones extra de pacientes",
    "peticiones.cancelar": "Cancelar peticiones extra",
    "peticiones.consultar": "Consultar peticiones extra",
    "novedades.cerrar_muchas_peticiones": "Cerrar novedades por exceso de peticiones",
    "envios.confirmar": "Confirmar envíos de dietas por franja",
    "envios.consultar": "Consultar historial y detalle de envíos",
    "entregas.marcar": "Marcar dietas como no elaboradas o no entregadas",
    "cargas.contingencia_envios": "Cargar formato de contingencia de envíos",
    "convenios.cargar": "Cargar archivos de convenios docentes",
    "convenios.editar": "Crear, editar y terminar convenios docentes",
    "festivos.editar": "Administrar calendario de días festivos",
    "comidas_medicos.registrar": "Registrar y editar comidas de médicos",
    "cargas.biometrico": "Cargar registro biométrico de médicos",
    "cargas.contingencia_hoteleria": "Cargar contingencias de dietas y comidas",
    "cargas.consultar": "Consultar historial y detalle de cargas de su alcance",
    "cargas.consultar_todas": "Consultar historial y detalle de todas las cargas del sistema",
    "parametros.editar": "Editar parámetros y tarifas del contrato",
    "periodos.cerrar": "Cerrar periodo mensual manualmente",
    "novedades.resolver": "Resolver novedades abiertas del periodo",
    "ajustes.registrar": "Registrar ajustes sobre periodos cerrados",
    "periodos.aprobar": "Aprobar el cierre definitivo del periodo",
    "reportes.consultar": "Consultar reportes de desempeño, consumo y presupuesto",
    "programacion.descargar_lista": "Descargar la lista de Por despachar en PDF",
}

# codigo, reservado_lider, otorgable, rol_base_permitido [guía B1 §5].
_PERMISOS = (
    ("configuracion.consultar", False, False, None),
    ("configuracion.editar_sesion", False, False, None),
    ("configuracion.editar_nutricion", True, False, None),
    ("configuracion.editar_hoteleria", True, False, None),
    ("usuarios.crear_de_su_rol", True, False, None),
    ("usuarios.administrar", False, False, None),
    ("roles.consultar", False, False, None),
    ("dietas.consultar", False, False, None),
    ("dietas.cancelar", False, True, "nutricion"),
    ("programacion.cargar", False, False, None),
    ("programacion.publicar", False, False, None),
    ("prioridad.configurar", True, False, None),
    ("equivalencias.editar", True, False, None),
    ("franjas.reglas_editar", True, False, None),
    ("peticiones.registrar", False, False, None),
    ("peticiones.cancelar", False, False, None),
    ("peticiones.consultar", False, False, None),
    ("novedades.cerrar_muchas_peticiones", False, False, None),
    ("envios.confirmar", False, False, None),
    ("envios.consultar", False, False, None),
    ("entregas.marcar", False, False, None),
    ("cargas.contingencia_envios", False, False, None),
    ("convenios.cargar", False, False, None),
    ("convenios.editar", True, False, None),
    ("festivos.editar", True, False, None),
    ("comidas_medicos.registrar", False, False, None),
    ("cargas.biometrico", False, False, None),
    ("cargas.contingencia_hoteleria", False, False, None),
    ("cargas.consultar", False, False, None),
    ("cargas.consultar_todas", False, False, None),
    ("parametros.editar", True, False, None),
    ("periodos.cerrar", True, False, None),
    ("novedades.resolver", True, False, None),
    ("ajustes.registrar", True, False, None),
    ("periodos.aprobar", True, False, None),
    ("reportes.consultar", False, False, None),
    ("programacion.descargar_lista", False, False, None),
)

# Asignación directa permiso -> roles (los líderes heredan además los de su base).
_ASIGNACIONES: dict[str, tuple[str, ...]] = {
    "configuracion.consultar": ("nutricion", "hoteleria", "admin_ti"),
    "configuracion.editar_sesion": ("admin_ti",),
    "configuracion.editar_nutricion": ("nutricion_lider",),
    "configuracion.editar_hoteleria": ("hoteleria_lider",),
    "usuarios.crear_de_su_rol": (
        "nutricion_lider",
        "enfermeria_lider",
        "contratista_lider",
        "docencia_lider",
        "hoteleria_lider",
    ),
    "usuarios.administrar": ("admin_ti",),
    "roles.consultar": ("admin_ti",),
    "dietas.consultar": ("nutricion", "enfermeria", "contratista", "hoteleria"),
    "dietas.cancelar": (),  # ninguno por rol (se otorga por usuario)
    "programacion.cargar": ("nutricion",),
    "programacion.publicar": ("nutricion",),
    "prioridad.configurar": ("nutricion_lider",),
    "equivalencias.editar": ("nutricion_lider",),
    "franjas.reglas_editar": ("nutricion_lider",),
    "peticiones.registrar": ("nutricion", "enfermeria"),
    "peticiones.cancelar": ("nutricion", "enfermeria"),
    "peticiones.consultar": ("nutricion", "enfermeria", "contratista", "hoteleria"),
    "novedades.cerrar_muchas_peticiones": ("nutricion", "enfermeria"),
    "envios.confirmar": ("contratista",),
    "envios.consultar": ("contratista", "hoteleria"),
    "entregas.marcar": ("contratista",),
    "cargas.contingencia_envios": ("contratista",),
    "convenios.cargar": ("docencia",),
    "convenios.editar": ("docencia_lider",),
    "festivos.editar": ("docencia_lider",),
    "comidas_medicos.registrar": ("hoteleria",),
    "cargas.biometrico": ("hoteleria",),
    "cargas.contingencia_hoteleria": ("hoteleria",),
    # B2: ver el historial de cargas de su propio tipo / ver las de todos los tipos [API 5].
    "cargas.consultar": ("nutricion", "docencia", "hoteleria", "contratista"),
    "cargas.consultar_todas": ("hoteleria",),
    "parametros.editar": ("hoteleria_lider",),
    "periodos.cerrar": ("hoteleria_lider",),
    "novedades.resolver": ("hoteleria_lider",),
    "ajustes.registrar": ("hoteleria_lider",),
    "periodos.aprobar": ("hoteleria_lider",),
    # P11 (D5): reportes de desempeño, consumo y presupuesto [API 14].
    "reportes.consultar": ("hoteleria", "hoteleria_lider"),
    # P11 (CL-08): «Descargar lista» de Por despachar [API 7].
    "programacion.descargar_lista": ("contratista", "nutricion", "hoteleria"),
}

# usuario, nombre, rol (demo, solo fuera de producción); documento sintético.
_USUARIOS_PROTOTIPO = (
    ("lmartinez", "Luis Martínez", "hoteleria", "D-1001"),
    ("mortega", "María Ortega", "hoteleria_lider", "D-1002"),
    ("npardo", "Natalia Pardo", "nutricion", "D-1003"),
    ("mlopez", "María López", "nutricion_lider", "D-1008"),
    ("dsuarez", "Diana Suárez", "enfermeria", "D-1004"),
    ("lrojas", "Laura Rojas", "enfermeria_lider", "D-1010"),
    ("jrios.ext", "Julián Ríos", "contratista", "D-1005"),
    ("pvega.ext", "Pedro Vega", "contratista_lider", "D-1011"),
    ("cmendez", "Carlos Méndez", "docencia", "D-1006"),
    ("aramirez", "Andrea Ramírez", "docencia_lider", "D-1009"),
    ("rgomez", "Rafael Gómez", "admin_ti", "D-1007"),
)


def _sembrar_roles(ctx: Contexto) -> dict[str, Rol]:
    por_codigo: dict[str, Rol] = {}
    # Primero los generales y admin_ti (los líderes referencian su base).
    for codigo, nombre, base, es_lider in _ROLES:
        descripcion, alcance = _DESCRIPCION_Y_ALCANCE_ROL[codigo]
        if base is None:
            por_codigo[codigo] = corregir_catalogo(
                ctx,
                Rol,
                {"codigo": codigo},
                {
                    "nombre": nombre,
                    "rol_base_id": None,
                    "es_lider": es_lider,
                    "descripcion": descripcion,
                    "alcance": alcance,
                    "pantalla_inicio": _PANTALLA_INICIO_POR_ROL[codigo],
                },
            )
    for codigo, nombre, base, es_lider in _ROLES:
        if base is not None:
            descripcion, alcance = _DESCRIPCION_Y_ALCANCE_ROL[codigo]
            por_codigo[codigo] = corregir_catalogo(
                ctx,
                Rol,
                {"codigo": codigo},
                {
                    "nombre": nombre,
                    "rol_base_id": por_codigo[base].id,
                    "es_lider": es_lider,
                    "descripcion": descripcion,
                    "alcance": alcance,
                    "pantalla_inicio": _PANTALLA_INICIO_POR_ROL[codigo],
                },
            )
    return por_codigo


def _sembrar_permisos(ctx: Contexto) -> dict[str, Permiso]:
    por_codigo: dict[str, Permiso] = {}
    for codigo, reservado, otorgable, base_permitido in _PERMISOS:
        por_codigo[codigo] = corregir_catalogo(
            ctx,
            Permiso,
            {"codigo": codigo},
            {
                "accion": _ACCIONES_PERMISO[codigo],
                "reservado_lider": reservado,
                "otorgable": otorgable,
                "rol_base_permitido": base_permitido,
            },
        )
    return por_codigo


def _pares_rol_permiso() -> set[tuple[str, str]]:
    """(rol, permiso) directos + los que cada líder hereda de su rol base."""
    pares: set[tuple[str, str]] = set()
    for permiso, roles in _ASIGNACIONES.items():
        for rol in roles:
            pares.add((rol, permiso))
    base_de = {codigo: base for codigo, _, base, _ in _ROLES}
    es_lider = {codigo: lider for codigo, _, _, lider in _ROLES}
    for rol, lider in es_lider.items():
        base = base_de[rol]
        if lider and base:
            for r, p in list(pares):
                if r == base:
                    pares.add((rol, p))
    return pares


def _usuario_sistema(ctx: Contexto, roles: dict[str, Rol]) -> int:
    # D8: id = 1, desactivado (no ingresa), solo para `creado_por`/`otorgado_por`.
    ahora = ahora_utc().replace(tzinfo=None)
    usuario, _ = crear_si_falta(
        ctx,
        Usuario,
        {"usuario": "sistema"},
        {
            "id": ID_SISTEMA,
            "nombre_completo": "Sistema",
            "documento": "SISTEMA",
            "correo": "sistema@local",
            "rol_id": roles["admin_ti"].id,
            "estado": "desactivado",
            "acceso_desde": date(2020, 1, 1),
            "contrasena_hash": "sin-acceso",
            "contrasena_cambiada_en": ahora,
            "debe_cambiar_contrasena": False,
            "creado_en": ahora,
            "creado_por": None,
            "version": 1,
        },
    )
    return usuario.id


def _sembrar_usuarios_prototipo(
    ctx: Contexto, roles: dict[str, Rol], permisos: dict[str, Permiso]
) -> None:
    ahora = ahora_utc().replace(tzinfo=None)
    usuarios: dict[str, Usuario] = {}
    for usuario, nombre, rol, documento in _USUARIOS_PROTOTIPO:
        obj, _ = crear_si_falta(
            ctx,
            Usuario,
            {"usuario": usuario},
            {
                "nombre_completo": nombre,
                "documento": documento,
                "correo": f"{usuario}@demo.local",
                "rol_id": roles[rol].id,
                "estado": "activo",
                "acceso_desde": date(2020, 1, 1),
                "contrasena_hash": ctx.clave_hash,
                "contrasena_cambiada_en": ahora,
                "debe_cambiar_contrasena": False,  # dev: no se fuerza el cambio
                "creado_en": ahora,
                "creado_por": ID_SISTEMA,
                "version": 1,
            },
        )
        usuarios[usuario] = obj
    # Demo del camino usuario_permiso: npardo (Nutrición) con dietas.cancelar.
    crear_si_falta(
        ctx,
        UsuarioPermiso,
        {"usuario_id": usuarios["npardo"].id, "permiso_id": permisos["dietas.cancelar"].id},
        {"otorgado_por": ID_SISTEMA, "otorgado_en": ahora},
    )


def sembrar(ctx: Contexto) -> None:
    roles = _sembrar_roles(ctx)
    permisos = _sembrar_permisos(ctx)
    for rol, permiso in _pares_rol_permiso():
        crear_si_falta(
            ctx, RolPermiso, {"rol_id": roles[rol].id, "permiso_id": permisos[permiso].id}, {}
        )
    _usuario_sistema(ctx, roles)
    if ctx.entorno == "produccion":
        # Datos de demostración NUNCA en producción: solo catálogos y usuario sistema.
        import logging

        logging.getLogger("sgda.semillas").warning(
            "produccion: no se crean los usuarios del prototipo (solo catálogos)"
        )
        return
    _sembrar_usuarios_prototipo(ctx, roles, permisos)


def _ya_aplicado(db) -> bool:
    return db.execute(select(Rol).filter_by(codigo="admin_ti")).first() is not None


registrar_grupo("acceso", sembrar, depende_de=("core",), ya_aplicado=_ya_aplicado)

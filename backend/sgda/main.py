"""Aplicación web (FastAPI) [LT 5.4], [guía B1 T18].

**Fábrica** `crear_app()`, no una app global: importar `sgda.main` no tiene efectos
(las pruebas crean apps distintas). Gunicorn arranca con `sgda.main:crear_app()`.

Arma la app: middleware (identificador de petición + registro de acceso), manejadores
de error, y los routers de cada módulo bajo `/api/v1`. Carga defensiva: un módulo sin
`api.py` se salta; uno que existe pero falla al importar hace **fallar el arranque**
con su nombre (un error de otro paquete no debe ocultar una ruta en silencio). Sin
trabajo en el `lifespan` (ni migraciones, ni semillas, ni conexión a MinIO).
"""

from __future__ import annotations

import logging
from importlib import import_module
from importlib.util import find_spec

from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute

from sgda.core import configuracion, salud, trabajos
from sgda.core.config import ajustes
from sgda.core.errores import (
    registrar_manejadores_error,
    url_openapi_docs,
    url_openapi_esquema,
)
from sgda.core.registro import MiddlewareRegistro

_log = logging.getLogger("sgda.main")

PREFIJO = "/api/v1"

# Routers que aporta `core` (endpoints transversales).
_ROUTERS_CORE = (salud.router, trabajos.router, configuracion.router)

# Módulos cuyo `api.py` (si existe) aporta rutas, y cuyos
# `manejadores/lector/resumen` registran manejadores y ganchos al importarse.
_MODULOS = (
    "auditoria",
    "acceso",
    "archivos",
    "inicio",
    "cargas",
    "parametros",
    "programacion",
    "convenios",
    "peticiones",
    "consumos_medicos",
    "envios",
    "cierre",
    "liquidacion",
    "reportes",
)
_SUBMODULOS_REGISTRO = ("manejadores", "lector", "resumen")


def _validar_config() -> None:
    """Validación mínima de configuración (lo único permitido al arrancar). Fuera de
    desarrollo, exige los secretos de la base de datos y S3."""
    if not ajustes.es_desarrollo:
        if not ajustes.bd_clave:
            raise RuntimeError("falta el secreto de la base de datos (bd_clave)")
        if not ajustes.s3_access_key or not ajustes.s3_secret_key:
            raise RuntimeError(
                "faltan las credenciales de almacenamiento S3 (s3_access_key / s3_secret_key)"
            )


def _cargar_modulos() -> list[APIRouter]:
    """Devuelve los routers de los módulos que tienen `api.py`, e importa sus
    `manejadores/lector/resumen` para que se registren. Un módulo ausente se salta; si
    su `api.py` existe pero falla al importar, el error se propaga (arranque fuerte)."""
    routers: list[APIRouter] = []
    for modulo in _MODULOS:
        paquete = f"sgda.modulos.{modulo}"
        if find_spec(paquete) is None:
            continue
        nombre_api = f"{paquete}.api"
        if find_spec(nombre_api) is not None:
            modulo_api = import_module(nombre_api)  # existe: si falla, que reviente
            router = getattr(modulo_api, "router", None)
            if router is not None:
                routers.append(router)
        for submodulo in _SUBMODULOS_REGISTRO:
            nombre = f"{paquete}.{submodulo}"
            if find_spec(nombre) is not None:
                import_module(nombre)  # registra manejadores/ganchos; sin efectos de trabajo
    return routers


def rutas_declaradas(routers: list[APIRouter]) -> list[tuple[str, APIRoute]]:
    """(path completo, ruta) de todas las rutas bajo `/api/v1`. Se arma desde los
    routers fuente (no desde `app.routes`, que esta versión de FastAPI anida)."""
    declaradas: list[tuple[str, APIRoute]] = []
    for router in routers:
        for ruta in router.routes:
            if isinstance(ruta, APIRoute):
                declaradas.append((PREFIJO + ruta.path, ruta))
    return declaradas


def _verificar_rutas_unicas(declaradas: list[tuple[str, APIRoute]]) -> None:
    """Dos rutas con el mismo método y path hacen fallar el arranque (no se pisan en
    silencio)."""
    vistas: set[tuple[str, str]] = set()
    for path, ruta in declaradas:
        for metodo in ruta.methods:
            clave = (metodo, path)
            if clave in vistas:
                raise RuntimeError(f"ruta duplicada: {metodo} {path}")
            vistas.add(clave)


def _conectar_verificador_periodo() -> None:
    """Conecta `parametros.periodo_de_fecha` con el gancho de `cargas` sin acoplar
    los dos módulos de nivel 2 [guía P2 §2.2]."""
    if (
        find_spec("sgda.modulos.cargas.servicio") is None
        or find_spec("sgda.modulos.parametros.servicio") is None
    ):
        return
    from sgda.modulos.cargas import servicio as cargas_servicio
    from sgda.modulos.parametros import servicio as parametros_servicio

    def _verificador(db, fecha):
        p = parametros_servicio.periodo_de_fecha(db, fecha)
        return None if p is None else cargas_servicio.PeriodoInfo(id=p.id, estado=p.estado)

    try:
        cargas_servicio.registrar_verificador_periodo(_verificador)
    except ValueError:
        pass

    def _resolver_periodos(db, ids):
        resultado = {}
        for pid in ids:
            p = parametros_servicio.obtener_periodo(db, pid)
            if p is not None:
                resultado[pid] = {"nombre": f"{p.desde} — {p.hasta}", "estado": p.estado}
        return resultado

    def _resolver_franjas(db, ids):
        franjas = parametros_servicio.obtener_franjas_por_ids(db, ids)
        return {fid: {"nombre": info["nombre"]} for fid, info in franjas.items()}

    for clase, fn in (("periodo", _resolver_periodos), ("franja", _resolver_franjas)):
        try:
            cargas_servicio.registrar_resolutor(clase, fn)
        except ValueError:
            pass

    if find_spec("sgda.modulos.programacion.servicio") is not None:
        from sgda.modulos.programacion import servicio as programacion_servicio

        def _resolver_secciones(db, ids):
            buscados = set(ids)
            resultado = {}
            for area in programacion_servicio.listar_servicios(db).areas:
                for srv in area.servicios:
                    for sec in srv.secciones:
                        if sec.id in buscados:
                            resultado[sec.id] = {"nombre": sec.nombre, "codigo": sec.codigo}
            return resultado

        try:
            cargas_servicio.registrar_resolutor("seccion", _resolver_secciones)
        except ValueError:
            pass


def crear_app() -> FastAPI:
    _validar_config()
    app = FastAPI(
        title="SGDA",
        version="1",
        docs_url=url_openapi_docs(),  # solo en desarrollo
        redoc_url=None,
        openapi_url=url_openapi_esquema(),  # solo en desarrollo
        swagger_ui_oauth2_redirect_url=None,  # sin rutas fuera de /api/v1
    )
    # El identificador de petición va primero (lo usa todo lo demás) y, al final, el
    # registro de acceso: ambos en MiddlewareRegistro, el más externo. CORS cerrado
    # (mismo origen detrás de Nginx): no se agrega allow_origins.
    app.add_middleware(MiddlewareRegistro)
    registrar_manejadores_error(app)

    routers = [*_ROUTERS_CORE, *_cargar_modulos()]
    _conectar_verificador_periodo()
    declaradas = rutas_declaradas(routers)
    _verificar_rutas_unicas(declaradas)
    for router in routers:
        app.include_router(router, prefix=PREFIJO)
    app.state.rutas_sgda = declaradas  # para la red de seguridad de rutas (pruebas)

    _log.info("aplicación lista", extra={"rutas": len(declaradas)})
    return app


__all__ = ["crear_app"]

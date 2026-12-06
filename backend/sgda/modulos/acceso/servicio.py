"""Servicio de `acceso`: sesión, ingreso y /auth/me [API 3], [D1], [guía P1].

No importa `auditoria` (mismo nivel): los eventos de seguridad pasan por el hook de
`core.seguridad` y la bitácora por `core.bitacora`.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterable
from datetime import timedelta
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from sgda.core import bitacora, eventos
from sgda.core.configuracion import Parametros, valor
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado, SinPermiso
from sgda.core.eventos import Evento
from sgda.core.paginacion import Pagina, paginar
from sgda.core.seguridad import INGRESO_FALLIDO as _INGRESO_FALLIDO
from sgda.core.seguridad import (
    PERMISO_NEGADO as _PERMISO_NEGADO,
)
from sgda.core.seguridad import (
    UsuarioActual,
    exigir_permiso,
    hash_contrasena,
    hash_token,
    necesita_rehash,
    notificar_evento_seguridad,
    registrar_resolutor_sesion,
    verificar,
)
from sgda.core.tiempo import ahora_utc, fecha_local, inicio_del_dia_local
from sgda.modulos.acceso import dominio, repositorio
from sgda.modulos.acceso.dominio import (
    MAX_CONTRASENAS_ANTERIORES,
    SESIONES_CONCURRENTES,
    VENCIMIENTO_MAX_SESION,
    CredencialesInvalidas,
    CuentaDesactivada,
    EnlaceVencido,
)
from sgda.modulos.acceso.esquemas import (
    FiltrosCambiosUsuarios,
    FiltrosUsuarios,
    UsuarioCrearEntrada,
    UsuarioEditarEntrada,
)
from sgda.modulos.acceso.modelos import Rol, Sesion, Usuario

# Hash de referencia para igualar el tiempo cuando el usuario no existe (evita
# distinguir "usuario inexistente" de "contraseña incorrecta" por el tiempo).
_HASH_FALSO = hash_contrasena("referencia-de-tiempo")

VENCIMIENTO_MAX = VENCIMIENTO_MAX_SESION

__all__ = [
    "CredencialesInvalidas",
    "CuentaDesactivada",
    "VENCIMIENTO_MAX",
    "actualizar_cuenta",
    "admin_restablecer_contrasena",
    "autenticar",
    "cambiar_contrasena_propia",
    "cerrar_sesion",
    "crear_sesion",
    "crear_usuario",
    "datos_me",
    "desactivar_usuario",
    "editar_usuario",
    "listar_usuarios",
    "listar_cambios_usuarios",
    "listar_roles",
    "obtener_cuenta",
    "obtener_rol_detalle",
    "obtener_usuario_detalle",
    "obtener_usuario_resumen",
    "obtener_usuarios_resumen",
    "reactivar_usuario",
    "resolver_sesion",
    "restablecer_contrasena",
    "solicitar_recuperacion",
]


def _como_usuario_actual(db: Session, usuario: Usuario, sesion: Sesion) -> UsuarioActual:
    rol = repositorio.obtener_rol_por_id(db, usuario.rol_id)
    assert rol is not None, f"Rol {usuario.rol_id} inexistente para usuario {usuario.id}"
    rol_base = repositorio.obtener_rol_por_id(db, rol.rol_base_id) if rol.rol_base_id else None
    permisos = repositorio.obtener_permisos_usuario(db, usuario.rol_id, usuario.id)
    return UsuarioActual(
        id=usuario.id,
        usuario=usuario.usuario,
        nombre=usuario.nombre_completo,
        rol=rol.codigo,
        rol_base=rol_base.codigo if rol_base else None,
        es_lider=rol.es_lider,
        permisos=frozenset(permisos),
        sesion_id=sesion.id,
        pantalla_inicio=rol.pantalla_inicio,
        debe_cambiar_contrasena=usuario.debe_cambiar_contrasena,
        csrf_hash=sesion.csrf_hash,
    )


def resolver_sesion(db: Session, token_hash: bytes, ahora) -> UsuarioActual | None:
    """Busca la sesión por su hash y la valida (12 h, inactividad, cuenta vigente).
    Actualiza `ultima_actividad_en` solo si pasó más de un minuto."""
    momento = ahora.replace(tzinfo=None)  # UTC sin zona, como en la base
    sesion = repositorio.obtener_sesion_por_hash(db, token_hash)
    if sesion is None or sesion.vence_en <= momento:
        return None
    inactividad = valor(db, Parametros.SESION_INACTIVIDAD_MIN)
    if sesion.ultima_actividad_en + timedelta(minutes=inactividad) <= momento:
        return None
    usuario = repositorio.obtener_usuario_por_id(db, sesion.usuario_id)
    if usuario is None or not dominio.esta_en_vigencia(usuario, fecha_local(ahora)):
        return None
    if sesion.ultima_actividad_en + timedelta(minutes=1) <= momento:
        sesion.ultima_actividad_en = momento
    return _como_usuario_actual(db, usuario, sesion)


def crear_sesion(db: Session, usuario_id: int, ip: str) -> tuple[str, str]:
    """Crea una sesión nueva (32 bytes aleatorios para sesión y CSRF); guarda solo
    los hashes y devuelve los valores para las cookies [SUP S-39]."""
    if not SESIONES_CONCURRENTES:
        repositorio.eliminar_sesiones_usuario(db, usuario_id)
    sesion_valor = secrets.token_urlsafe(32)
    csrf_valor = secrets.token_urlsafe(32)
    momento = ahora_utc().replace(tzinfo=None)
    repositorio.agregar_sesion(
        db,
        Sesion(
            token_hash=hash_token(sesion_valor),
            csrf_hash=hash_token(csrf_valor),
            usuario_id=usuario_id,
            creada_en=momento,
            ultima_actividad_en=momento,
            vence_en=momento + VENCIMIENTO_MAX,
            ip=ip,
        ),
    )
    return sesion_valor, csrf_valor


def autenticar(db: Session, nombre: str, clave: str, ip: str) -> tuple[Usuario, str, str]:
    """Ingreso [API 3]: mismo 401 para usuario o contraseña; 403 si la cuenta no
    está vigente; ingreso fallido a la bitácora; rehash si cambiaron los parámetros.
    Devuelve (usuario, valor_sesion, valor_csrf)."""
    usuario = repositorio.obtener_usuario_por_nombre(db, nombre)
    if usuario is None:
        verificar(_HASH_FALSO, clave)  # iguala el tiempo
        # Sin usuario_id ni el texto escrito (podría ser una contraseña): solo IP.
        notificar_evento_seguridad(None, _INGRESO_FALLIDO, ip=ip)
        raise CredencialesInvalidas()
    if not verificar(usuario.contrasena_hash, clave):
        notificar_evento_seguridad(None, _INGRESO_FALLIDO, ip=ip)
        raise CredencialesInvalidas()
    dominio.exigir_vigencia(usuario, fecha_local(ahora_utc()))
    if necesita_rehash(usuario.contrasena_hash):
        usuario.contrasena_hash = hash_contrasena(clave)
    usuario.ultimo_ingreso = ahora_utc().replace(tzinfo=None)
    sesion_valor, csrf_valor = crear_sesion(db, usuario.id, ip)
    return usuario, sesion_valor, csrf_valor


def cerrar_sesion(db: Session, sesion_id: int) -> None:
    # `sesion` es tabla técnica: se puede borrar (salir la elimina de inmediato).
    repositorio.eliminar_sesion(db, sesion_id)


def solicitar_recuperacion(db: Session, correo_o_usuario: str) -> None:
    """Publica el evento de recuperación si la cuenta existe y está vigente [API 3].
    El trabajador genera el enlace de 30 min y envía el correo sin revelar existencia."""
    identificador = correo_o_usuario.strip()
    usuario = repositorio.obtener_usuario_por_nombre_o_correo(db, identificador)
    ahora = ahora_utc()
    if usuario is None or not dominio.esta_en_vigencia(usuario, fecha_local(ahora)):
        return
    eventos.publicar(
        db,
        Evento.CONTRASENA_SOLICITADA,
        {"usuario_id": usuario.id, "es_temporal": False},
    )


def restablecer_contrasena(
    db: Session, token_plano: str, contrasena_nueva: str, ip: str = ""
) -> None:
    """Valida el enlace con bloqueo FOR UPDATE, actualiza la contraseña y cierra sesiones."""
    ahora = ahora_utc()
    momento = ahora.replace(tzinfo=None)
    enlace = repositorio.obtener_enlace_por_hash_bloqueado(db, hash_token(token_plano))
    if enlace is None or enlace.usado_en is not None or enlace.vence_en <= momento:
        raise EnlaceVencido()
    usuario = repositorio.obtener_usuario_por_id_bloqueado(db, enlace.usuario_id)
    if usuario is None:
        raise EnlaceVencido()
    dominio.exigir_vigencia(usuario, fecha_local(ahora))
    dominio.validar_politica_contrasena(contrasena_nueva, campo="contrasena_nueva")
    anteriores = repositorio.ultimas_contrasenas(db, usuario.id, MAX_CONTRASENAS_ANTERIORES)
    dominio.verificar_no_reutilizada(
        contrasena_nueva, anteriores, hash_actual=usuario.contrasena_hash
    )
    repositorio.registrar_contrasena_anterior(db, usuario.id, usuario.contrasena_hash, momento)
    estaba_forzado = usuario.debe_cambiar_contrasena
    usuario.contrasena_hash = hash_contrasena(contrasena_nueva)
    usuario.contrasena_cambiada_en = momento
    usuario.debe_cambiar_contrasena = False
    enlace.usado_en = momento
    repositorio.invalidar_enlaces_activos_usuario(db, usuario.id, momento)
    repositorio.eliminar_sesiones_usuario(db, usuario.id)
    rol = repositorio.obtener_rol_por_id(db, usuario.rol_id)
    actor = SimpleNamespace(id=usuario.id, rol=rol.codigo if rol else None, ip=ip)
    bitacora.registrar(
        db,
        actor,
        "modificar",
        tabla="usuario",
        registro_id=usuario.id,
        antes={"debe_cambiar_contrasena": estaba_forzado},
        despues={"debe_cambiar_contrasena": False, "restablecimiento": True},
    )


def _serializar_cuenta(db: Session, usuario: Usuario, permisos: set[str]) -> dict:
    rol = repositorio.obtener_rol_por_id(db, usuario.rol_id)
    return {
        "id": usuario.id,
        "usuario": usuario.usuario,
        "nombre_completo": usuario.nombre_completo,
        "documento": usuario.documento,
        "correo": usuario.correo,
        "telefono": usuario.telefono,
        "cargo": usuario.cargo,
        "dependencia": usuario.dependencia,
        "rol": {"codigo": rol.codigo, "nombre": rol.nombre} if rol else None,
        "permisos": sorted(permisos),
        "ultimo_ingreso": (usuario.ultimo_ingreso.isoformat() if usuario.ultimo_ingreso else None),
        "contrasena_cambiada_en": usuario.contrasena_cambiada_en.isoformat(),
        "debe_cambiar_contrasena": usuario.debe_cambiar_contrasena,
        "acceso_desde": usuario.acceso_desde.isoformat(),
        "acceso_hasta": (usuario.acceso_hasta.isoformat() if usuario.acceso_hasta else None),
        "version": usuario.version,
    }


def obtener_cuenta(db: Session, actor: UsuarioActual) -> dict:
    """Datos de Mi cuenta del usuario conectado [API 3]."""
    usuario = repositorio.obtener_usuario_por_id(db, actor.id)
    if usuario is None:
        raise NoEncontrado("Usuario no encontrado.")
    return _serializar_cuenta(db, usuario, set(actor.permisos))


def actualizar_cuenta(
    db: Session,
    actor: UsuarioActual,
    *,
    correo: str,
    telefono: str | None,
    cargo: str | None,
    version: int,
) -> dict:
    """Edita correo, teléfono y cargo del usuario conectado con control de versión."""
    usuario = repositorio.obtener_usuario_por_id_bloqueado(db, actor.id)
    if usuario is None:
        raise NoEncontrado("Usuario no encontrado.")
    if usuario.version != version:
        raise Conflicto(
            "Otra persona cambió este registro; recarga para ver sus cambios.",
            Codigos.CAMBIO_CONCURRENTE,
        )
    correo_limpio = correo.strip()
    telefono_limpio = telefono.strip() if telefono else None
    cargo_limpio = cargo.strip() if cargo else None

    antes = {
        "correo": usuario.correo,
        "telefono": usuario.telefono,
        "cargo": usuario.cargo,
    }
    despues = {
        "correo": correo_limpio,
        "telefono": telefono_limpio,
        "cargo": cargo_limpio,
    }
    cambios_antes = {k: v for k, v in antes.items() if despues[k] != v}
    cambios_despues = {k: despues[k] for k in cambios_antes}
    if cambios_despues:
        usuario.correo = correo_limpio
        usuario.telefono = telefono_limpio
        usuario.cargo = cargo_limpio
        db.flush()
        bitacora.registrar(
            db,
            actor,
            "modificar",
            tabla="usuario",
            registro_id=usuario.id,
            antes=cambios_antes,
            despues=cambios_despues,
        )
    return _serializar_cuenta(db, usuario, set(actor.permisos))


def cambiar_contrasena_propia(
    db: Session,
    actor: UsuarioActual,
    *,
    contrasena_actual: str,
    contrasena_nueva: str,
) -> None:
    """Cambia la contraseña del usuario conectado y cierra las demás sesiones [API 3], [S-39]."""
    usuario = repositorio.obtener_usuario_por_id_bloqueado(db, actor.id)
    if usuario is None:
        raise NoEncontrado("Usuario no encontrado.")
    if not verificar(usuario.contrasena_hash, contrasena_actual):
        raise DatosInvalidos(
            {"contrasena_actual": "La contraseña actual no es correcta."},
            mensaje="La contraseña actual no es correcta.",
        )
    dominio.validar_politica_contrasena(contrasena_nueva, campo="contrasena_nueva")
    anteriores = repositorio.ultimas_contrasenas(db, usuario.id, MAX_CONTRASENAS_ANTERIORES)
    dominio.verificar_no_reutilizada(
        contrasena_nueva, anteriores, hash_actual=usuario.contrasena_hash
    )
    momento = ahora_utc().replace(tzinfo=None)
    repositorio.registrar_contrasena_anterior(db, usuario.id, usuario.contrasena_hash, momento)
    estaba_forzado = usuario.debe_cambiar_contrasena
    usuario.contrasena_hash = hash_contrasena(contrasena_nueva)
    usuario.contrasena_cambiada_en = momento
    usuario.debe_cambiar_contrasena = False
    repositorio.invalidar_enlaces_activos_usuario(db, usuario.id, momento)
    repositorio.eliminar_sesiones_usuario(db, usuario.id, excepto_sesion_id=actor.sesion_id)
    bitacora.registrar(
        db,
        actor,
        "modificar",
        tabla="usuario",
        registro_id=usuario.id,
        antes={"debe_cambiar_contrasena": estaba_forzado},
        despues={"debe_cambiar_contrasena": False, "cambio_propio": True},
    )


def _exigir_gestion_usuarios(actor: UsuarioActual) -> bool:
    """Devuelve True si tiene `usuarios.administrar`, False si solo `usuarios.crear_de_su_rol`."""
    if "usuarios.administrar" in actor.permisos:
        return True
    if "usuarios.crear_de_su_rol" in actor.permisos:
        return False
    notificar_evento_seguridad(actor, _PERMISO_NEGADO)
    raise SinPermiso()


def _rol_ids_familia(db: Session, actor: UsuarioActual) -> list[int]:
    codigo_base = actor.rol_base or actor.rol
    return [r.id for r in repositorio.obtener_roles_por_familia(db, codigo_base)]


def _serializar_usuario_resumen(usuario: Usuario, roles_por_id: dict[int, Rol]) -> dict:
    rol = roles_por_id.get(usuario.rol_id)
    return {
        "id": usuario.id,
        "usuario": usuario.usuario,
        "nombre_completo": usuario.nombre_completo,
        "documento": usuario.documento,
        "correo": usuario.correo,
        "rol": {"id": rol.id, "codigo": rol.codigo, "nombre": rol.nombre} if rol else None,
        "dependencia": usuario.dependencia,
        "estado": usuario.estado,
        "acceso_desde": usuario.acceso_desde.isoformat(),
        "acceso_hasta": usuario.acceso_hasta.isoformat() if usuario.acceso_hasta else None,
        "ultimo_ingreso": (usuario.ultimo_ingreso.isoformat() if usuario.ultimo_ingreso else None),
        "version": usuario.version,
    }


def _serializar_usuario_detalle(db: Session, usuario: Usuario) -> dict:
    rol = repositorio.obtener_rol_por_id(db, usuario.rol_id)
    permisos_rol = repositorio.obtener_permisos_rol(db, usuario.rol_id)
    permisos_extra = repositorio.obtener_permisos_extra_usuario(db, usuario.id)
    cambios = repositorio.ultimos_cambios_usuario(db, usuario.id)
    return {
        "id": usuario.id,
        "usuario": usuario.usuario,
        "nombre_completo": usuario.nombre_completo,
        "documento": usuario.documento,
        "correo": usuario.correo,
        "telefono": usuario.telefono,
        "cargo": usuario.cargo,
        "dependencia": usuario.dependencia,
        "rol": (
            {
                "id": rol.id,
                "codigo": rol.codigo,
                "nombre": rol.nombre,
                "es_lider": rol.es_lider,
            }
            if rol
            else None
        ),
        "estado": usuario.estado,
        "acceso_desde": usuario.acceso_desde.isoformat(),
        "acceso_hasta": usuario.acceso_hasta.isoformat() if usuario.acceso_hasta else None,
        "permisos_rol": permisos_rol,
        "permisos_extra": permisos_extra,
        "ultimo_ingreso": (usuario.ultimo_ingreso.isoformat() if usuario.ultimo_ingreso else None),
        "contrasena_cambiada_en": usuario.contrasena_cambiada_en.isoformat(),
        "debe_cambiar_contrasena": usuario.debe_cambiar_contrasena,
        "creado_en": usuario.creado_en.isoformat(),
        "version": usuario.version,
        "ultimos_cambios": [
            {
                "id": c.id,
                "en": c.en.isoformat(),
                "accion": c.accion,
                "detalle": c.detalle,
                "motivo": c.motivo,
                "realizado_por": c.realizado_por,
            }
            for c in cambios
        ],
    }


def listar_usuarios(db: Session, actor: UsuarioActual, filtros: FiltrosUsuarios) -> dict:
    """Lista paginada de usuarios con filtros y alcance por rol [API 15]."""
    es_admin = _exigir_gestion_usuarios(actor)
    rol_ids_permitidos = None if es_admin else _rol_ids_familia(db, actor)

    rol_id_filtro = None
    if filtros.rol:
        rol_obj = repositorio.obtener_rol_por_codigo(db, filtros.rol.strip())
        if rol_obj is None or (
            rol_ids_permitidos is not None and rol_obj.id not in rol_ids_permitidos
        ):
            return Pagina(
                elementos=[], total=0, pagina=filtros.pagina, tamano=filtros.tamano
            ).model_dump()
        rol_id_filtro = rol_obj.id

    corte = (
        ahora_utc().replace(tzinfo=None) - timedelta(days=filtros.sin_actividad)
        if filtros.sin_actividad is not None
        else None
    )
    consulta = repositorio.consulta_usuarios(
        rol_ids_permitidos=rol_ids_permitidos,
        rol_id_filtro=rol_id_filtro,
        estado=filtros.estado,
        q=filtros.q,
        corte_inactividad=corte,
    )
    pagina = paginar(db, consulta, filtros)
    roles_por_id = repositorio.obtener_roles_por_ids(db, (u.rol_id for u in pagina.elementos))
    return {
        "elementos": [_serializar_usuario_resumen(u, roles_por_id) for u in pagina.elementos],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def obtener_usuario_detalle(db: Session, actor: UsuarioActual, usuario_id: int) -> dict:
    """Detalle de un usuario dentro del alcance del actor [API 15]."""
    es_admin = _exigir_gestion_usuarios(actor)
    usuario = repositorio.obtener_usuario_por_id(db, usuario_id)
    if usuario is None:
        raise NoEncontrado("Usuario no encontrado.")
    if not es_admin and usuario.rol_id not in _rol_ids_familia(db, actor):
        raise NoEncontrado("Usuario no encontrado.")
    return _serializar_usuario_detalle(db, usuario)


def crear_usuario(db: Session, actor: UsuarioActual, entrada: UsuarioCrearEntrada) -> dict:
    """Crea un usuario nuevo (`admin_ti` o líder para su rol general) [API 15], [D2]."""
    es_admin = _exigir_gestion_usuarios(actor)
    dominio.validar_rango_vigencia(entrada.acceso_desde, entrada.acceso_hasta)

    rol_obj = repositorio.obtener_rol_por_codigo(db, entrada.rol.strip())
    if rol_obj is None:
        raise DatosInvalidos(
            {"rol": "El rol indicado no existe."},
            mensaje="El rol indicado no existe.",
        )

    if not es_admin:
        codigo_base_actor = actor.rol_base or actor.rol
        if rol_obj.es_lider or rol_obj.codigo != codigo_base_actor:
            notificar_evento_seguridad(actor, _PERMISO_NEGADO)
            raise SinPermiso("Un líder solo puede crear usuarios de su rol general.")

    usuario_norm = entrada.usuario.strip()
    documento_norm = entrada.documento.strip()
    if repositorio.obtener_usuario_por_nombre(db, usuario_norm) is not None:
        raise Conflicto(
            "Ya existe un usuario con ese nombre de usuario.",
            Codigos.YA_EXISTE,
            campos={"usuario": "Ya está registrado."},
        )
    if repositorio.obtener_usuario_por_documento(db, documento_norm) is not None:
        raise Conflicto(
            "Ya existe un usuario con ese número de documento.",
            Codigos.YA_EXISTE,
            campos={"documento": "Ya está registrado."},
        )

    rol_base = (
        repositorio.obtener_rol_por_id(db, rol_obj.rol_base_id) if rol_obj.rol_base_id else None
    )
    codigo_base = rol_base.codigo if rol_base else rol_obj.codigo
    catalogo = repositorio.catalogo_permisos(db)
    permisos_objs = dominio.validar_permisos_extra(
        rol_obj, entrada.permisos_extra, catalogo, codigo_base=codigo_base
    )

    ahora = ahora_utc()
    momento = ahora.replace(tzinfo=None)
    nuevo = Usuario(
        usuario=usuario_norm,
        nombre_completo=entrada.nombre_completo.strip(),
        documento=documento_norm,
        correo=entrada.correo.strip(),
        telefono=entrada.telefono.strip() if entrada.telefono else None,
        cargo=entrada.cargo.strip() if entrada.cargo else None,
        rol_id=rol_obj.id,
        dependencia=entrada.dependencia.strip() if entrada.dependencia else None,
        estado="activo",
        acceso_desde=entrada.acceso_desde,
        acceso_hasta=entrada.acceso_hasta,
        contrasena_hash=hash_contrasena(secrets.token_urlsafe(32)),
        contrasena_cambiada_en=momento,
        debe_cambiar_contrasena=True,
        creado_por=actor.id,
        creado_en=momento,
        version=1,
    )
    db.add(nuevo)
    db.flush()

    if permisos_objs:
        repositorio.asignar_permisos_extra(
            db,
            nuevo.id,
            [p.id for p in permisos_objs],
            otorgado_por=actor.id,
            otorgado_en=momento,
        )

    motivo_limpio = entrada.motivo.strip()
    detalle_despues = {
        "usuario": nuevo.usuario,
        "rol": rol_obj.codigo,
        "estado": nuevo.estado,
        "permisos_extra": sorted(p.codigo for p in permisos_objs),
    }
    repositorio.registrar_cambio_usuario(
        db,
        usuario_id=nuevo.id,
        en=momento,
        accion="creacion",
        detalle={"despues": detalle_despues},
        motivo=motivo_limpio,
        realizado_por=actor.id,
    )
    bitacora.registrar(
        db,
        actor,
        "crear",
        tabla="usuario",
        registro_id=nuevo.id,
        despues=detalle_despues,
    )
    eventos.publicar(
        db,
        Evento.USUARIO_CREADO,
        {"usuario_id": nuevo.id},
    )
    db.flush()
    return _serializar_usuario_detalle(db, nuevo)


def _registrar_cambio_y_bitacora(
    db: Session,
    actor: UsuarioActual,
    usuario_id: int,
    *,
    accion_cambio: str,
    accion_bitacora: str,
    antes: dict | None,
    despues: dict | None,
    motivo: str,
    momento,
) -> None:
    repositorio.registrar_cambio_usuario(
        db,
        usuario_id=usuario_id,
        en=momento,
        accion=accion_cambio,
        detalle={"antes": antes, "despues": despues},
        motivo=motivo,
        realizado_por=actor.id,
    )
    bitacora.registrar(
        db,
        actor,
        accion_bitacora,
        tabla="usuario",
        registro_id=usuario_id,
        antes=antes,
        despues=despues,
    )


def _exigir_usuario_gestionable(usuario: Usuario) -> None:
    if usuario.usuario == "sistema":
        raise Conflicto(
            "No se puede modificar el usuario técnico del sistema.",
            Codigos.OPERACION_NO_PERMITIDA,
        )


def editar_usuario(
    db: Session, actor: UsuarioActual, usuario_id: int, entrada: UsuarioEditarEntrada
) -> dict:
    """Edita datos, rol, vigencia o permisos extra (solo `admin_ti`) [API 15]."""
    exigir_permiso(actor, "usuarios.administrar")
    usuario = repositorio.obtener_usuario_por_id_bloqueado(db, usuario_id)
    if usuario is None:
        raise NoEncontrado("Usuario no encontrado.")
    _exigir_usuario_gestionable(usuario)
    if usuario.version != entrada.version:
        raise Conflicto(
            "Otra persona cambió este registro; recarga para ver sus cambios.",
            Codigos.CAMBIO_CONCURRENTE,
        )

    nuevo_desde = entrada.acceso_desde or usuario.acceso_desde
    if entrada.limpiar_acceso_hasta:
        nuevo_hasta = None
    elif entrada.acceso_hasta is not None:
        nuevo_hasta = entrada.acceso_hasta
    else:
        nuevo_hasta = usuario.acceso_hasta

    dominio.validar_rango_vigencia(nuevo_desde, nuevo_hasta)

    rol_actual = repositorio.obtener_rol_por_id(db, usuario.rol_id)
    rol_nuevo = (
        repositorio.obtener_rol_por_codigo(db, entrada.rol.strip())
        if entrada.rol is not None
        else rol_actual
    )
    if rol_nuevo is None:
        raise DatosInvalidos(
            {"rol": "El rol indicado no existe."},
            mensaje="El rol indicado no existe.",
        )
    if actor.id == usuario.id and rol_nuevo.id != usuario.rol_id:
        raise Conflicto(
            "No puedes cambiar tu propio rol.",
            Codigos.OPERACION_NO_PERMITIDA,
        )

    permisos_actuales = repositorio.obtener_permisos_extra_usuario(db, usuario.id)
    rol_base = (
        repositorio.obtener_rol_por_id(db, rol_nuevo.rol_base_id) if rol_nuevo.rol_base_id else None
    )
    codigo_base = rol_base.codigo if rol_base else rol_nuevo.codigo
    catalogo = repositorio.catalogo_permisos(db)
    if rol_nuevo.id != usuario.rol_id and entrada.permisos_extra is None:
        permisos_solicitados = [
            codigo
            for codigo in permisos_actuales
            if (perm := catalogo.get(codigo)) is not None
            and perm.otorgable
            and perm.rol_base_permitido == codigo_base
        ]
    else:
        permisos_solicitados = (
            entrada.permisos_extra if entrada.permisos_extra is not None else permisos_actuales
        )
    permisos_objs = dominio.validar_permisos_extra(
        rol_nuevo, permisos_solicitados, catalogo, codigo_base=codigo_base
    )
    permisos_nuevos = sorted(p.codigo for p in permisos_objs)

    antes = {
        "nombre_completo": usuario.nombre_completo,
        "correo": usuario.correo,
        "telefono": usuario.telefono,
        "cargo": usuario.cargo,
        "dependencia": usuario.dependencia,
        "rol": rol_actual.codigo if rol_actual else None,
        "acceso_desde": usuario.acceso_desde.isoformat(),
        "acceso_hasta": usuario.acceso_hasta.isoformat() if usuario.acceso_hasta else None,
        "permisos_extra": permisos_actuales,
    }

    if entrada.nombre_completo is not None:
        usuario.nombre_completo = entrada.nombre_completo.strip()
    if entrada.correo is not None:
        usuario.correo = entrada.correo.strip()
    if entrada.telefono is not None:
        usuario.telefono = entrada.telefono.strip() or None
    if entrada.cargo is not None:
        usuario.cargo = entrada.cargo.strip() or None
    if entrada.dependencia is not None:
        usuario.dependencia = entrada.dependencia.strip() or None
    usuario.rol_id = rol_nuevo.id
    usuario.acceso_desde = nuevo_desde
    usuario.acceso_hasta = nuevo_hasta

    despues = {
        "nombre_completo": usuario.nombre_completo,
        "correo": usuario.correo,
        "telefono": usuario.telefono,
        "cargo": usuario.cargo,
        "dependencia": usuario.dependencia,
        "rol": rol_nuevo.codigo,
        "acceso_desde": usuario.acceso_desde.isoformat(),
        "acceso_hasta": usuario.acceso_hasta.isoformat() if usuario.acceso_hasta else None,
        "permisos_extra": permisos_nuevos,
    }
    cambios_antes = {k: v for k, v in antes.items() if despues[k] != v}
    cambios_despues = {k: despues[k] for k in cambios_antes}

    momento = ahora_utc().replace(tzinfo=None)
    if permisos_nuevos != permisos_actuales:
        repositorio.reemplazar_permisos_extra(
            db,
            usuario.id,
            [p.id for p in permisos_objs],
            otorgado_por=actor.id,
            otorgado_en=momento,
        )
        # Si solo cambiaron permisos_extra, forzar incremento de version en Usuario.
        if len(cambios_antes) == 1 and "permisos_extra" in cambios_antes:
            usuario.version += 1

    db.flush()
    if cambios_despues:
        if "rol" in cambios_despues:
            accion = "cambio_de_rol"
        elif "permisos_extra" in cambios_despues:
            accion = "cambio_de_permisos"
        else:
            accion = "edicion"
        _registrar_cambio_y_bitacora(
            db,
            actor,
            usuario.id,
            accion_cambio=accion,
            accion_bitacora="modificar",
            antes=cambios_antes,
            despues=cambios_despues,
            motivo=entrada.motivo.strip(),
            momento=momento,
        )
    return _serializar_usuario_detalle(db, usuario)


def desactivar_usuario(db: Session, actor: UsuarioActual, usuario_id: int, motivo: str) -> dict:
    """Desactiva una cuenta y cierra todas sus sesiones en la misma transacción [API 15]."""
    exigir_permiso(actor, "usuarios.administrar")
    if usuario_id == actor.id:
        raise Conflicto(
            "No puedes desactivar tu propia cuenta.",
            Codigos.OPERACION_NO_PERMITIDA,
        )
    usuario = repositorio.obtener_usuario_por_id_bloqueado(db, usuario_id)
    if usuario is None:
        raise NoEncontrado("Usuario no encontrado.")
    _exigir_usuario_gestionable(usuario)
    if usuario.estado == "desactivado":
        return _serializar_usuario_detalle(db, usuario)
    estado_anterior = usuario.estado
    usuario.estado = "desactivado"
    momento = ahora_utc().replace(tzinfo=None)
    repositorio.eliminar_sesiones_usuario(db, usuario.id)
    repositorio.invalidar_enlaces_activos_usuario(db, usuario.id, momento)
    db.flush()
    _registrar_cambio_y_bitacora(
        db,
        actor,
        usuario.id,
        accion_cambio="desactivacion",
        accion_bitacora="anular",
        antes={"estado": estado_anterior},
        despues={"estado": "desactivado"},
        motivo=motivo.strip(),
        momento=momento,
    )
    return _serializar_usuario_detalle(db, usuario)


def reactivar_usuario(db: Session, actor: UsuarioActual, usuario_id: int, motivo: str) -> dict:
    """Reactiva una cuenta desactivada [API 15]."""
    exigir_permiso(actor, "usuarios.administrar")
    usuario = repositorio.obtener_usuario_por_id_bloqueado(db, usuario_id)
    if usuario is None:
        raise NoEncontrado("Usuario no encontrado.")
    _exigir_usuario_gestionable(usuario)
    if usuario.estado == "activo":
        return _serializar_usuario_detalle(db, usuario)
    estado_anterior = usuario.estado
    usuario.estado = "activo"
    db.flush()
    momento = ahora_utc().replace(tzinfo=None)
    _registrar_cambio_y_bitacora(
        db,
        actor,
        usuario.id,
        accion_cambio="reactivacion",
        accion_bitacora="modificar",
        antes={"estado": estado_anterior},
        despues={"estado": "activo"},
        motivo=motivo.strip(),
        momento=momento,
    )
    return _serializar_usuario_detalle(db, usuario)


def admin_restablecer_contrasena(
    db: Session, actor: UsuarioActual, usuario_id: int, *, modo: str, motivo: str
) -> dict:
    """Restablece la contraseña de un usuario por enlace o temporal (envío por correo) [D2]."""
    exigir_permiso(actor, "usuarios.administrar")
    usuario = repositorio.obtener_usuario_por_id_bloqueado(db, usuario_id)
    if usuario is None:
        raise NoEncontrado("Usuario no encontrado.")
    _exigir_usuario_gestionable(usuario)

    ahora = ahora_utc()
    momento = ahora.replace(tzinfo=None)
    repositorio.eliminar_sesiones_usuario(db, usuario.id)
    repositorio.invalidar_enlaces_activos_usuario(db, usuario.id, momento)

    if modo == "enlace":
        eventos.publicar(
            db,
            Evento.CONTRASENA_SOLICITADA,
            {"usuario_id": usuario.id, "es_temporal": False},
        )
    else:
        repositorio.registrar_contrasena_anterior(db, usuario.id, usuario.contrasena_hash, momento)
        usuario.contrasena_hash = hash_contrasena(secrets.token_urlsafe(32))
        usuario.contrasena_cambiada_en = momento
        usuario.debe_cambiar_contrasena = True
        eventos.publicar(
            db,
            Evento.CONTRASENA_SOLICITADA,
            {"usuario_id": usuario.id, "es_temporal": True},
        )

    db.flush()
    _registrar_cambio_y_bitacora(
        db,
        actor,
        usuario.id,
        accion_cambio="restablecimiento",
        accion_bitacora="modificar",
        antes=None,
        despues={"modo": modo},
        motivo=motivo.strip(),
        momento=momento,
    )
    return {"ok": True, "modo": modo}


def listar_cambios_usuarios(
    db: Session, actor: UsuarioActual, filtros: FiltrosCambiosUsuarios
) -> dict:
    """Historial paginado de cambios sobre cuentas de usuario [API 15]."""
    exigir_permiso(actor, "usuarios.administrar")
    inicio_utc = inicio_del_dia_local(filtros.desde).replace(tzinfo=None)
    fin_utc = inicio_del_dia_local(filtros.hasta + timedelta(days=1)).replace(tzinfo=None)
    consulta = repositorio.consulta_cambios_usuarios(
        inicio_utc=inicio_utc,
        fin_utc=fin_utc,
        accion=filtros.accion,
        q=filtros.q,
    )
    pagina = paginar(db, consulta, filtros)
    ids_usuarios = {c.usuario_id for c in pagina.elementos} | {
        c.realizado_por for c in pagina.elementos
    }
    usuarios_por_id = repositorio.obtener_usuarios_por_ids(db, ids_usuarios)

    def _ref_usuario(uid: int) -> dict | None:
        u = usuarios_por_id.get(uid)
        return (
            {"id": u.id, "usuario": u.usuario, "nombre_completo": u.nombre_completo} if u else None
        )

    return {
        "elementos": [
            {
                "id": c.id,
                "en": c.en.isoformat(),
                "accion": c.accion,
                "detalle": c.detalle,
                "motivo": c.motivo,
                "usuario": _ref_usuario(c.usuario_id),
                "realizado_por": _ref_usuario(c.realizado_por),
            }
            for c in pagina.elementos
        ],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def listar_roles(db: Session, actor: UsuarioActual) -> list[dict]:
    """Lista los roles del sistema con permisos y conteo de usuarios activos [API 15]."""
    exigir_permiso(actor, "roles.consultar")
    roles = repositorio.listar_roles(db)
    conteos = repositorio.conteo_usuarios_activos_por_rol(db)
    permisos_por_rol = repositorio.permisos_detallados_por_rol(db)
    resultado = []
    for rol in roles:
        permisos = permisos_por_rol.get(rol.id, [])
        resultado.append(
            {
                "id": rol.id,
                "codigo": rol.codigo,
                "nombre": rol.nombre,
                "es_lider": rol.es_lider,
                "rol_base_id": rol.rol_base_id,
                "descripcion": rol.descripcion,
                "alcance": rol.alcance,
                "pantalla_inicio": rol.pantalla_inicio,
                "usuarios_activos": conteos.get(rol.id, 0),
                "permisos": permisos,
                "permisos_reservados_lider": [p for p in permisos if p["reservado_lider"]],
            }
        )
    return resultado


def obtener_rol_detalle(db: Session, actor: UsuarioActual, rol_id: int) -> dict:
    """Detalle de un rol con permisos y usuarios activos [API 15]."""
    exigir_permiso(actor, "roles.consultar")
    rol = repositorio.obtener_rol_por_id(db, rol_id)
    if rol is None:
        raise NoEncontrado("Rol no encontrado.")
    permisos = repositorio.permisos_detallados_de_rol(db, rol.id)
    activos = repositorio.usuarios_activos_de_rol(db, rol.id)
    return {
        "id": rol.id,
        "codigo": rol.codigo,
        "nombre": rol.nombre,
        "es_lider": rol.es_lider,
        "rol_base_id": rol.rol_base_id,
        "descripcion": rol.descripcion,
        "alcance": rol.alcance,
        "pantalla_inicio": rol.pantalla_inicio,
        "permisos": permisos,
        "usuarios_activos": [
            {
                "id": u.id,
                "usuario": u.usuario,
                "nombre_completo": u.nombre_completo,
                "dependencia": u.dependencia,
                "ultimo_ingreso": (u.ultimo_ingreso.isoformat() if u.ultimo_ingreso else None),
            }
            for u in activos
        ],
    }


def obtener_usuarios_resumen(db: Session, usuario_ids: Iterable[int]) -> dict[int, dict]:
    """Contrato interno para otros módulos (P2–P11): resumen sin datos sensibles en lote."""
    usuarios_por_id = repositorio.obtener_usuarios_por_ids(db, usuario_ids)
    if not usuarios_por_id:
        return {}
    roles_por_id = repositorio.obtener_roles_por_ids(
        db, (u.rol_id for u in usuarios_por_id.values())
    )
    return {
        uid: {
            "id": u.id,
            "usuario": u.usuario,
            "nombre_completo": u.nombre_completo,
            "estado": u.estado,
            "rol": (
                {"codigo": r.codigo, "nombre": r.nombre}
                if (r := roles_por_id.get(u.rol_id))
                else None
            ),
        }
        for uid, u in usuarios_por_id.items()
    }


def obtener_usuario_resumen(db: Session, usuario_id: int) -> dict | None:
    """Contrato interno para otros módulos [guía P1 §6]: resumen sin datos sensibles."""
    return obtener_usuarios_resumen(db, [usuario_id]).get(usuario_id)


def datos_me(usuario: UsuarioActual) -> dict:
    """Formato de GET /auth/me [API 3] + pantalla_inicio para el menú de F1.
    Incluye `debe_cambiar_contrasena` (D1, aditivo) para que F1/P1 sepan si deben
    enviar al cambio de contraseña sin pedir otro endpoint."""
    return {
        "id": usuario.id,
        "usuario": usuario.usuario,
        "nombre": usuario.nombre,
        "rol": usuario.rol,
        "rol_base": usuario.rol_base,
        "es_lider": usuario.es_lider,
        "permisos": sorted(usuario.permisos),
        "pantalla_inicio": usuario.pantalla_inicio,
        "debe_cambiar_contrasena": usuario.debe_cambiar_contrasena,
    }


# `acceso` registra su resolutor en `core.seguridad` al importarse (regla 4).
registrar_resolutor_sesion(resolver_sesion)


def nombres_de_usuarios(db: Session, ids: Iterable[int]) -> dict[int, str]:
    """Nombre completo de cada usuario, por id, para mostrar «quién» en listas de otros
    módulos. Los ids que no existen no aparecen."""
    ids = set(ids)
    if not ids:
        return {}
    filas = db.execute(select(Usuario.id, Usuario.nombre_completo).where(Usuario.id.in_(ids))).all()
    return {fila[0]: fila[1] for fila in filas}


def ids_de_usuarios_por_nombre(db: Session, prefijo: str, limite: int = 200) -> list[int]:
    """Ids de usuarios cuyo nombre completo empieza por `prefijo` (para el filtro `q` de
    listas de otros módulos)."""
    patron = prefijo.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return list(
        db.scalars(
            select(Usuario.id)
            .where(Usuario.nombre_completo.like(patron, escape="\\"))
            .order_by(Usuario.id)
            .limit(limite)
        )
    )

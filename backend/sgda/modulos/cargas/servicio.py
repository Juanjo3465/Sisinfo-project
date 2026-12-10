"""Servicio público de `cargas` (nivel 2) [LT 5.4], [guía B2 T3].

Es lo único de este módulo que otros módulos pueden importar (`import-linter`), por eso
**reexporta** los tipos del contrato del lector (`Lector`, `FilaLeida`, ...). Los dueños de
las fuentes escriben, en su `lector.py`:

    from sgda.modulos.cargas import servicio as cargas

    class LectorBiometrico: ...
    cargas.registrar_lector(LectorBiometrico())

`main.py` y `trabajador.py` importan los `lector.py` de cada módulo al arrancar, así que
los lectores quedan registrados en la web y en el trabajador.

Ganchos entre niveles [decisión D1]
-----------------------------------
`cargas` necesita saber en qué estado está un periodo y si el corte de una franja ya pasó,
pero eso vive en `parametros` y `programacion`, que `cargas` no puede importar. Cada dueño
registra su verificador:

- `registrar_verificador_periodo(fn)`: `fn(db, fecha) -> PeriodoInfo(id, estado)` o `None`.
- `registrar_verificador_corte(fn)`: `fn(db, fecha_servicio, franja_id, ahora) -> bool`.

Si se pregunta antes de que el dueño registre su verificador es un error de arranque
(`RuntimeError`), no un permiso silencioso: lo que no se puede verificar no se permite.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, BinaryIO

from sqlalchemy.orm import Session

from sgda.core import bitacora, trabajos
from sgda.core.db import caso_de_uso, cerrar_lectura
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, ErrorDominio, NoEncontrado
from sgda.core.modelos import Trabajo
from sgda.core.paginacion import Pagina, paginar
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import ZONA_LOCAL, a_iso_utc, ahora_utc
from sgda.modulos.acceso import servicio as acceso
from sgda.modulos.archivos import servicio as archivos
from sgda.modulos.cargas import dominio, esquemas, repositorio
from sgda.modulos.cargas.dominio import (
    ESTADOS,
    TIPOS,
    TIPOS_CON_APLICAR,
    TIPOS_SIN_APLICAR,
    ArchivoIlegible,
    ContextoCarga,
    FilaLeida,
    FilaParaAplicar,
    Lector,
    LectorConCorreccion,
    Lectura,
    ObservacionCorregida,
    ObservacionDetectada,
    PeriodoInfo,
    ResultadoAplicacion,
    ResultadoFila,
    TransicionInvalida,
)


class LectorNoRegistrado(ErrorDominio):
    """No hay lector para ese tipo de carga. Llega al usuario solo si un módulo olvidó
    registrar el suyo, por eso es 400 con mensaje genérico (sin nombres internos)."""

    http = 400

    def __init__(self, tipo: str) -> None:
        self.tipo = tipo
        super().__init__("Ese tipo de carga no está disponible.", {"tipo": "Tipo no disponible."})


# --- Registro de lectores [LT 5.4] ----------------------------------------------

_lectores: dict[str, Lector] = {}


def registrar_lector(lector: Lector) -> None:
    """Registra el lector de un tipo de carga. Lanza `ValueError` si no cumple el
    contrato o si ya hay otro lector para ese tipo (dos módulos peleando por el mismo
    tipo es un error de programación y debe verse al arrancar)."""
    dominio.validar_declaracion(lector)
    if lector.tipo in _lectores:
        raise ValueError(f"Ya hay un lector registrado para el tipo {lector.tipo!r}")
    _lectores[lector.tipo] = lector


def obtener_lector(tipo: str) -> Lector:
    """Lector del tipo, o `LectorNoRegistrado` (400)."""
    lector = _lectores.get(tipo)
    if lector is None:
        raise LectorNoRegistrado(tipo)
    return lector


def tipos_registrados() -> tuple[str, ...]:
    """Tipos con lector registrado, en el orden de `TIPOS`."""
    return tuple(tipo for tipo in TIPOS if tipo in _lectores)


# --- Ganchos de periodo y corte [D1] --------------------------------------------

VerificadorPeriodo = Callable[[Session, date], PeriodoInfo | None]
VerificadorCorte = Callable[[Session, date, int, datetime], bool]

_verificador_periodo: VerificadorPeriodo | None = None
_verificador_corte: VerificadorCorte | None = None


def registrar_verificador_periodo(funcion: VerificadorPeriodo) -> None:
    """`parametros` registra cómo saber el periodo que contiene una fecha: su `id` y su
    estado (`abierto`, `cerrando`, `en_revision`, `aprobado`); `None` si ninguno la contiene."""
    global _verificador_periodo
    if _verificador_periodo is not None:
        raise ValueError("Ya hay un verificador de periodo registrado")
    _verificador_periodo = funcion


def registrar_verificador_corte(funcion: VerificadorCorte) -> None:
    """`programacion` registra cómo saber si el corte de una franja, para una fecha de
    servicio, ya pasó en el instante dado."""
    global _verificador_corte
    if _verificador_corte is not None:
        raise ValueError("Ya hay un verificador de corte registrado")
    _verificador_corte = funcion


def periodo_de(db: Session, fecha: date) -> PeriodoInfo | None:
    if _verificador_periodo is None:
        raise RuntimeError("Falta registrar el verificador de periodo (lo pone `parametros`).")
    return _verificador_periodo(db, fecha)


def corte_pasado(db: Session, fecha_servicio: date, franja_id: int, ahora: datetime) -> bool:
    if _verificador_corte is None:
        raise RuntimeError("Falta registrar el verificador de corte (lo pone `programacion`).")
    return _verificador_corte(db, fecha_servicio, franja_id, ahora)


# --- Subir una carga: `POST /cargas` [API 5] -------------------------------------

TRABAJO_VALIDAR = "validar_carga"
TRABAJO_APLICAR = "aplicar_carga"
ACCION_PUBLICAR = "publicar"
ACCION_CREAR = "crear"  # [MD 14]; `cargas` no puede importar `auditoria` por nombre


@dataclass(frozen=True)
class CargaCreada:
    carga_id: int
    trabajo: Trabajo


def _fecha(valor: str) -> date:
    return date.fromisoformat(valor)


def _mes(valor: str) -> date:
    anio, _, mes = valor.partition("-")
    if len(anio) != 4 or len(mes) != 2:
        raise ValueError(valor)
    return date(int(anio), int(mes), 1)


def _franja(valor: str) -> int:
    numero = int(valor)
    if numero < 1:
        raise ValueError(valor)
    return numero


def _modo(valor: str) -> str:
    if valor not in dominio.MODOS_CONVENIOS:
        raise ValueError(valor)
    return valor


def _motivo(valor: str) -> str:
    if len(valor) > 255:
        raise ValueError(valor)
    return valor


# nombre -> (conversión, mensaje si el formato no sirve)
_CONVERSORES: dict[str, tuple[Callable[[str], Any], str]] = {
    "fecha_servicio": (_fecha, "Usa una fecha con formato AAAA-MM-DD."),
    "franja_id": (_franja, "Debe ser el número de una franja."),
    "mes": (_mes, "Usa el mes con formato AAAA-MM."),
    "modo": (_modo, "Debe ser «novedades» o «reemplazar»."),
    "motivo": (_motivo, "Máximo 255 caracteres."),
}


def interpretar_campos(lector: Lector, crudos: Mapping[str, str | None]) -> dict[str, Any]:
    """Convierte los campos del formulario que pide el lector a sus tipos. Un campo
    requerido ausente o mal formado da `DatosInvalidos` (400) con el campo señalado.
    `motivo` es opcional salvo que el lector lo pida."""
    errores: dict[str, str] = {}
    campos: dict[str, Any] = {}
    nombres = list(lector.campos_requeridos)
    if "motivo" not in nombres:
        nombres.append("motivo")
    for nombre in nombres:
        crudo = (crudos.get(nombre) or "").strip()
        if not crudo:
            if nombre in lector.campos_requeridos:
                errores[nombre] = "Requerido para este tipo de carga."
            continue
        conversor, mensaje = _CONVERSORES[nombre]
        try:
            campos[nombre] = conversor(crudo)
        except ValueError:
            errores[nombre] = mensaje
    if errores:
        raise DatosInvalidos(errores, "Revisa los datos de la carga.")
    return campos


def _interpretar_subtipo(lector: Lector, crudo: str | None) -> str | None:
    subtipo = (crudo or "").strip() or None
    if lector.subtipos:
        if subtipo not in lector.subtipos:
            raise DatosInvalidos(
                {"subtipo": f"Debe ser uno de: {', '.join(lector.subtipos)}."},
                "Revisa los datos de la carga.",
            )
        return subtipo
    if subtipo is not None:
        raise DatosInvalidos(
            {"subtipo": "Este tipo de carga no tiene subtipos."}, "Revisa los datos de la carga."
        )
    return None


def como_utc_sin_zona(instante: datetime) -> datetime:
    return instante if instante.tzinfo is None else instante.astimezone(UTC).replace(tzinfo=None)


def crear_carga(
    db: Session,
    usuario: UsuarioActual,
    *,
    tipo: str,
    nombre_archivo: str | None,
    flujo: BinaryIO,
    subtipo: str | None = None,
    campos_crudos: Mapping[str, str | None] | None = None,
) -> CargaCreada:
    """`POST /cargas`: comprueba permiso y datos, sube el archivo a S3 fuera de la
    transacción de escritura y luego crea la carga en `validando`, la deja en la
    bitácora y encola `validar_carga` en una transacción corta.

    Orden de las comprobaciones: tipo → permiso (un 403 no revela nada más) → datos del
    formulario → periodo → contenido del archivo. Un periodo `aprobado` da 409
    `periodo_aprobado`; uno `en_revision` marca la carga como tardía [API 12.1]. El
    periodo solo se revisa aquí si el formulario trae una fecha (`fecha_servicio` o
    `mes`); en el censo y el biométrico las fechas vienen en el archivo y las revisa el
    lector fila por fila."""
    lector = obtener_lector(tipo)
    subtipo = _interpretar_subtipo(lector, subtipo)
    exigir_permiso(usuario, lector.permiso_cargar(subtipo))
    campos = interpretar_campos(lector, campos_crudos or {})

    errores = lector.validar_campos(db, campos)
    if errores:
        raise DatosInvalidos(dict(errores), "Revisa los datos de la carga.")

    periodo = None
    referencia = campos.get("fecha_servicio") or campos.get("mes")
    if referencia is not None:
        periodo = periodo_de(db, referencia)
        if periodo is not None and periodo.estado == "aprobado":
            raise Conflicto(
                "El periodo de esa fecha ya está aprobado y no admite cargas.",
                Codigos.PERIODO_APROBADO,
            )
    tardia = periodo is not None and periodo.estado == "en_revision"
    periodo_id = periodo.id if periodo else None

    cerrar_lectura(db)

    subido = archivos.subir_archivo_s3(flujo)
    return _persistir_carga(
        db,
        usuario,
        tipo=tipo,
        subtipo=subtipo,
        nombre_archivo=nombre_archivo,
        subido=subido,
        periodo_id=periodo_id,
        campos=campos,
        tardia=tardia,
    )


@caso_de_uso
def _persistir_carga(
    db: Session,
    usuario: UsuarioActual,
    *,
    tipo: str,
    subtipo: str | None,
    nombre_archivo: str | None,
    subido: archivos.ArchivoSubido,
    periodo_id: int | None,
    campos: Mapping[str, Any],
    tardia: bool,
) -> CargaCreada:
    info = archivos.registrar_archivo_subido(
        db,
        nombre_original=nombre_archivo or "archivo",
        clase=archivos.CLASE_CARGA,
        subido=subido,
        subido_por=usuario.id,
    )
    carga = repositorio.crear_carga(
        db,
        tipo=tipo,
        subtipo=subtipo,
        cargada_por=usuario.id,
        cargada_en=como_utc_sin_zona(ahora_utc()),
        periodo_id=periodo_id,
        fecha_servicio=campos.get("fecha_servicio"),
        franja_id=campos.get("franja_id"),
        tardia=tardia,
        motivo=campos.get("motivo"),
        campos=dominio.campos_a_json(campos),
    )
    repositorio.vincular_archivo(db, carga.id, info.id)
    bitacora.registrar(
        db,
        usuario,
        ACCION_CREAR,
        tabla="carga",
        registro_id=carga.id,
        despues={
            "tipo": tipo,
            "subtipo": subtipo,
            "tardia": tardia,
            "archivo_id": info.id,
            "tamano_bytes": info.tamano_bytes,
        },
    )
    trabajo = trabajos.encolar(
        db,
        TRABAJO_VALIDAR,
        {"carga_id": carga.id, "campos": dominio.campos_a_json(campos)},
        creado_por=usuario.id,
    )
    return CargaCreada(carga_id=carga.id, trabajo=trabajo)


# --- Consultas: `GET /cargas...` [API 5], [guía B2 T5] ----------------------------

PERMISO_CONSULTAR = "cargas.consultar"
PERMISO_CONSULTAR_TODAS = "cargas.consultar_todas"

Resolutor = Callable[[Session, list[int]], dict[int, dict[str, Any]]]
CLASES_RESOLUTOR = ("periodo", "franja", "seccion")
_resolutores: dict[str, Resolutor] = {}


def registrar_resolutor(clase: str, funcion: Resolutor) -> None:
    """El dueño de periodos (`parametros`), franjas (`parametros`) o secciones
    (`programacion`) dice cómo mostrar un id: `fn(db, ids) -> {id: {"nombre": ...}}`
    (`periodo` también `estado`; `seccion` también `codigo`). `cargas` no puede leer
    esas tablas. Sin resolutor, la respuesta lleva solo el `id`."""
    if clase not in CLASES_RESOLUTOR:
        raise ValueError(f"Clase de referencia desconocida: {clase!r}")
    if clase in _resolutores:
        raise ValueError(f"Ya hay un resolutor registrado para {clase!r}")
    _resolutores[clase] = funcion


def _resolver(db: Session, clase: str, ids: set[int | None]) -> dict[int, dict[str, Any]]:
    limpios = sorted(i for i in ids if i is not None)
    if not limpios or clase not in _resolutores:
        return {}
    return _resolutores[clase](db, limpios)


def estado_periodo_de_carga(db: Session, carga: Any) -> str | None:
    """Estado actual del periodo de `carga` (`abierto`, `en_revision`, `aprobado`),
    consultando el resolutor de `periodo` o el verificador de periodo."""
    if carga.periodo_id is not None and "periodo" in _resolutores:
        info = _resolutores["periodo"](db, [carga.periodo_id]).get(carga.periodo_id)
        if info is not None and "estado" in info:
            return str(info["estado"])
    if _verificador_periodo is not None:
        campos = dominio.campos_desde_json(carga.campos or {})
        referencia = carga.fecha_servicio or campos.get("fecha_servicio") or campos.get("mes")
        if referencia is not None:
            periodo = _verificador_periodo(db, referencia)
            if periodo is not None:
                return periodo.estado
    return None


def _alcance(usuario: UsuarioActual) -> dominio.Alcance | None:
    """`None` = ve todas (`cargas.consultar_todas`); si no, los tipos que puede subir.
    Sin `cargas.consultar` es 403."""
    exigir_permiso(usuario, PERMISO_CONSULTAR)
    if PERMISO_CONSULTAR_TODAS in usuario.permisos:
        return None
    return dominio.alcance_de(usuario.permisos, _lectores.values())


def _visible(alcance: dominio.Alcance | None, tipo: str, subtipo: str | None) -> bool:
    return alcance is None or dominio.en_alcance(alcance, tipo, subtipo)


def puede_descargar_archivo_carga(
    db: Session, usuario: UsuarioActual, info: archivos.InfoArchivo
) -> bool:
    """Verificador de acceso (D4) para archivos `clase='carga'`: permite descargar
    a Hotelería (`cargas.consultar_todas`) o a quien tenga el permiso del `(tipo, subtipo)`."""
    carga = repositorio.carga_de_archivo(db, info.id)
    if carga is None:
        return False
    if PERMISO_CONSULTAR_TODAS in usuario.permisos:
        return True
    lector = _lectores.get(carga.tipo)
    if lector is None:
        return False
    return lector.permiso_cargar(carga.subtipo) in usuario.permisos


def _limites_utc(desde: date | None, hasta: date | None) -> tuple[datetime | None, datetime | None]:
    """Rango de fechas **locales** -> `[inicio, fin)` en UTC sin zona, para comparar con
    `cargada_en` sin perder el índice."""

    def a_utc(dia: date) -> datetime:
        local = datetime.combine(dia, time.min, tzinfo=ZONA_LOCAL)
        return local.astimezone(UTC).replace(tzinfo=None)

    return (
        a_utc(desde) if desde else None,
        a_utc(hasta + timedelta(days=1)) if hasta else None,
    )


def _items(db: Session, cargas: list[Any]) -> list[esquemas.CargaItem]:
    archivo_de = repositorio.archivo_por_carga(db, [c.id for c in cargas])
    infos = archivos.obtener_infos(db, archivo_de.values())
    usuarios = acceso.nombres_de_usuarios(db, [c.cargada_por for c in cargas])
    periodos = _resolver(db, "periodo", {c.periodo_id for c in cargas})
    franjas = _resolver(db, "franja", {c.franja_id for c in cargas})
    items = []
    for c in cargas:
        info = infos.get(archivo_de.get(c.id, 0))
        items.append(
            esquemas.CargaItem(
                id=c.id,
                tipo=c.tipo,
                subtipo=c.subtipo,
                estado=c.estado,
                fecha_servicio=c.fecha_servicio,
                franja=_ref(c.franja_id, franjas),
                archivo=(
                    esquemas.ArchivoRef(id=info.id, nombre=info.nombre_original, filas=info.filas)
                    if info
                    else None
                ),
                cargada_por=esquemas.Ref(id=c.cargada_por, nombre=usuarios.get(c.cargada_por)),
                cargada_en=a_iso_utc(c.cargada_en) or "",
                tardia=c.tardia,
                periodo=(
                    esquemas.PeriodoRef(id=c.periodo_id, **periodos.get(c.periodo_id, {}))
                    if c.periodo_id is not None
                    else None
                ),
                filas_leidas=c.filas_leidas,
                filas_validas=c.filas_validas,
                filas_con_error=c.filas_con_error,
                filas_novedad=c.filas_novedad,
                mensaje_rechazo=c.mensaje_rechazo,
            )
        )
    return items


def _ref(id_: int | None, resueltos: dict[int, dict[str, Any]]) -> esquemas.Ref | None:
    if id_ is None:
        return None
    return esquemas.Ref(id=id_, nombre=resueltos.get(id_, {}).get("nombre"))


def listar_cargas(
    db: Session, usuario: UsuarioActual, filtros: esquemas.FiltrosCargas
) -> Pagina[esquemas.CargaItem]:
    """`GET /cargas`: historial paginado, lo más reciente primero. Cada persona ve solo
    los tipos de su alcance (`cargas.consultar_todas` ve todos)."""
    alcance = _alcance(usuario)
    desde_utc, hasta_utc = _limites_utc(filtros.desde, filtros.hasta)
    por_q: set[int] | None = None
    usuarios_q: set[int] | None = None
    if filtros.q:
        consulta_base = repositorio.consulta_cargas(
            alcance=alcance,
            tipo=filtros.tipo,
            tipos=filtros.lista_tipos,
            estado=filtros.estado,
            periodo_id=filtros.periodo_id,
            fecha_servicio=filtros.fecha_servicio,
            franja_id=filtros.franja_id,
            tardia=filtros.tardia,
            desde_utc=desde_utc,
            hasta_utc=hasta_utc,
            carga_ids_por_q=None,
            cargada_por_ids=None,
        )
        candidatos_archivo = repositorio.archivo_ids_de_consulta(db, consulta_base)
        por_q = repositorio.cargas_de_archivos(
            db, archivos.ids_por_nombre(db, filtros.q, limite=None, solo_ids=candidatos_archivo)
        )
        usuarios_q = set(acceso.ids_de_usuarios_por_nombre(db, filtros.q))
    consulta = repositorio.consulta_cargas(
        alcance=alcance,
        tipo=filtros.tipo,
        tipos=filtros.lista_tipos,
        estado=filtros.estado,
        periodo_id=filtros.periodo_id,
        fecha_servicio=filtros.fecha_servicio,
        franja_id=filtros.franja_id,
        tardia=filtros.tardia,
        desde_utc=desde_utc,
        hasta_utc=hasta_utc,
        carga_ids_por_q=por_q,
        cargada_por_ids=usuarios_q,
    )
    pagina = paginar(db, consulta, filtros)
    return Pagina[esquemas.CargaItem](
        elementos=_items(db, pagina.elementos),
        total=pagina.total,
        pagina=pagina.pagina,
        tamano=pagina.tamano,
    )


def _carga_visible(db: Session, usuario: UsuarioActual, carga_id: int) -> Any:
    """La carga si existe **y** está en el alcance de la persona; si no, 404 (no se
    revela que existe)."""
    alcance = _alcance(usuario)
    carga = repositorio.obtener(db, carga_id)
    if carga is None or not _visible(alcance, carga.tipo, carga.subtipo):
        raise NoEncontrado()
    return carga


def obtener_carga(db: Session, usuario: UsuarioActual, carga_id: int) -> esquemas.CargaDetalle:
    """`GET /cargas/{id}`: la carga con archivo, secciones, periodo, contadores y el
    `resumen` propio del tipo (lo arma su lector)."""
    carga = _carga_visible(db, usuario, carga_id)
    base = _items(db, [carga])[0]
    secciones_ids = repositorio.secciones_del_alcance(db, carga_id)
    resueltas = _resolver(db, "seccion", set(secciones_ids))
    lector = _lectores.get(carga.tipo)
    return esquemas.CargaDetalle(
        **base.model_dump(),
        motivo=carga.motivo,
        generado_en=a_iso_utc(carga.generado_en),
        secciones=[esquemas.SeccionRef(id=i, **resueltas.get(i, {})) for i in secciones_ids],
        resumen=dict(lector.resumen(db, carga_id)) if lector else {},
    )


def observacion_item(
    o: Any, numero_fila: int, nombre_corrector: str | None
) -> esquemas.ObservacionItem:
    """Una observación tal como la devuelve la API."""
    return esquemas.ObservacionItem(
        id=o.id,
        fila=esquemas.FilaRef(id=o.fila_carga_id, numero_fila=numero_fila),
        tipo=o.tipo,
        campo=o.campo,
        valor_archivo=o.valor_archivo,
        que_corregir=o.que_corregir,
        sugerencia=o.sugerencia,
        guardar_equivalencia=o.guardar_equivalencia,
        correccion=o.correccion,
        nota=o.nota,
        estado=o.estado,
        bloquea=o.estado == "por_corregir" and o.tipo not in dominio.TIPOS_QUE_NO_BLOQUEAN,
        corregida_por=(
            esquemas.Ref(id=o.corregida_por, nombre=nombre_corrector)
            if o.corregida_por is not None
            else None
        ),
        corregida_en=a_iso_utc(o.corregida_en),
    )


def listar_observaciones(
    db: Session,
    usuario: UsuarioActual,
    carga_id: int,
    filtros: esquemas.FiltrosObservaciones,
) -> Pagina[esquemas.ObservacionItem]:
    """`GET /cargas/{id}/observaciones`: por fila y campo, en el orden del archivo."""
    _carga_visible(db, usuario, carga_id)
    consulta = repositorio.consulta_observaciones(carga_id, filtros.tipo, filtros.estado)
    pagina = paginar(db, consulta, filtros)  # type: ignore[arg-type]  # mismos atributos
    filas = repositorio.numeros_de_fila(db, [o.fila_carga_id for o in pagina.elementos])
    nombres = acceso.nombres_de_usuarios(
        db, [o.corregida_por for o in pagina.elementos if o.corregida_por is not None]
    )
    elementos = [
        observacion_item(o, filas[o.fila_carga_id], nombres.get(o.corregida_por))
        for o in pagina.elementos
    ]
    return Pagina[esquemas.ObservacionItem](
        elementos=elementos, total=pagina.total, pagina=pagina.pagina, tamano=pagina.tamano
    )


# --- Lo que `cargas` publica para `programacion` y `cierre` [guía B2 §6] -----------


def marcar_publicadas(db: Session, usuario: UsuarioActual, carga_ids: Iterable[int]) -> int:
    """`programacion` la llama al publicar una versión: pasa a `publicada` las cargas de
    Dinámica y censo que la incluyen. Corre en la transacción de quien llama y bloquea las
    cargas con `FOR UPDATE`. Es idempotente con las que ya están `publicada`; una carga
    que no puede publicarse (descartada, rechazada, de otro tipo) lanza
    `TransicionInvalida`, que es un error de programación de quien llama. Devuelve cuántas
    cambió."""
    ids = set(carga_ids)
    cargas = repositorio.obtener_bloqueadas(db, ids)
    faltan = ids - {c.id for c in cargas}
    if faltan:
        raise ValueError(f"Cargas inexistentes: {sorted(faltan)}")
    cambiadas = 0
    for carga in cargas:
        if carga.estado == dominio.PUBLICADA:
            continue
        dominio.exigir_transicion(carga.tipo, carga.estado, dominio.PUBLICADA)
        anterior = carga.estado
        carga.estado = dominio.PUBLICADA
        bitacora.registrar(
            db,
            usuario,
            ACCION_PUBLICAR,
            tabla="carga",
            registro_id=carga.id,
            antes={"estado": anterior},
            despues={"estado": carga.estado},
        )
        cambiadas += 1
    db.flush()
    return cambiadas


def hay_cargas_aplicando(db: Session, periodo_id: int | None = None) -> bool:
    """`cierre` la consulta antes de cerrar un periodo: mientras una carga se aplica no
    se puede cerrar [API 5 `/aplicar`]. Sin `periodo_id` mira todas."""
    return repositorio.hay_cargas_en_estado(db, dominio.APLICANDO, periodo_id)


def listar_filas_validas(
    db: Session,
    carga_id: int,
    *,
    despues_de_id: int = 0,
    limite: int = 500,
    incluir_incluidas: bool = False,
) -> list[dominio.FilaParaAplicar]:
    """Filas válidas, corregidas o de novedad de la carga, en orden, de a `limite`.
    Se pide la siguiente tanda con el `id` de la última. Trae lo corregido en
    `correcciones`. Con `incluir_incluidas=True` incluye las ya aplicadas."""
    filas = repositorio.filas_aplicables(
        db,
        carga_id,
        despues_de_id=despues_de_id,
        limite=limite,
        incluir_incluidas=incluir_incluidas,
    )
    correcciones = repositorio.correcciones_por_fila(db, [f.id for f in filas])
    return [
        dominio.FilaParaAplicar(
            id=f.id,
            numero_fila=f.numero_fila,
            datos=f.datos_originales,
            vinculos={
                "seccion_id": f.seccion_id,
                "paciente_id": f.paciente_id,
                "cama_id": f.cama_id,
                "medico_id": f.medico_id,
                "fecha": f.fecha,
                "franja_id": f.franja_id,
                "menu_dieta_id": f.menu_dieta_id,
                "cantidad": f.cantidad,
            },
            resultado=f.resultado,
            correcciones=correcciones.get(f.id, {}),
        )
        for f in filas
    ]


def rango_fechas_validas_carga(
    db: Session,
    carga_id: int,
    *,
    excluir_numero_fila: int | None = None,
) -> tuple[date | None, date | None]:
    """Rango `(min_fecha, max_fecha)` de filas válidas/aplicables ya guardadas en la carga."""
    return repositorio.rango_fechas_validas_carga(
        db, carga_id, excluir_numero_fila=excluir_numero_fila
    )


def filas_de_carga_por_medico_fecha(
    db: Session,
    carga_id: int,
    medico_id: int,
    fecha: date,
    *,
    excluir_numero_fila: int | None = None,
) -> list[dominio.FilaParaAplicar]:
    """Filas válidas/aplicables de una carga filtradas puntualmente por `(medico_id, fecha)`."""
    filas = repositorio.filas_de_carga_por_medico_fecha(
        db, carga_id, medico_id, fecha, excluir_numero_fila=excluir_numero_fila
    )
    if not filas:
        return []
    correcciones = repositorio.correcciones_por_fila(db, [f.id for f in filas])
    return [
        dominio.FilaParaAplicar(
            id=f.id,
            numero_fila=f.numero_fila,
            datos=f.datos_originales,
            vinculos={
                "seccion_id": f.seccion_id,
                "paciente_id": f.paciente_id,
                "cama_id": f.cama_id,
                "medico_id": f.medico_id,
                "fecha": f.fecha,
                "franja_id": f.franja_id,
                "menu_dieta_id": f.menu_dieta_id,
                "cantidad": f.cantidad,
            },
            resultado=f.resultado,
            correcciones=correcciones.get(f.id, {}),
        )
        for f in filas
    ]


def cargas_de_origen(
    db: Session, carga_ids: Iterable[int] = (), fila_carga_id: int | None = None
) -> list[dict[str, Any]]:
    """Cargas de origen de un registro (Trazabilidad, P8): las de su versión y la de su
    fila, con el número de fila. Solo lectura."""
    fila = repositorio.fila_por_id(db, fila_carga_id) if fila_carga_id is not None else None
    ids = list(dict.fromkeys([*carga_ids, *([fila.carga_id] if fila is not None else [])]))
    cargas = [c for c in (repositorio.obtener(db, i) for i in ids) if c is not None]
    if not cargas:
        return []
    numero = {fila.carga_id: fila.numero_fila} if fila is not None else {}
    return [
        {**item.model_dump(mode="json"), "numero_fila": numero.get(item.id)}
        for item in _items(db, cargas)
    ]


def cargas_del_periodo(db: Session, periodo_id: int) -> list[dict[str, Any]]:
    """Cargas de un periodo, lo más reciente primero (P9: «Detalle del periodo», fuentes
    con su última carga y cargas tardías). Solo lectura; usa el índice de `periodo_id`."""
    consulta = repositorio.consulta_cargas(
        alcance=None,
        tipo=None,
        estado=None,
        periodo_id=periodo_id,
        fecha_servicio=None,
        franja_id=None,
        tardia=None,
        desde_utc=None,
        hasta_utc=None,
        carga_ids_por_q=None,
        cargada_por_ids=None,
    )
    cargas = list(db.scalars(consulta))
    if not cargas:
        return []
    return [item.model_dump(mode="json") for item in _items(db, cargas)]


def contingencias_por_tipo_en_rango(db: Session, desde: date, hasta: date) -> dict[str, int]:
    """Conteo de cargas de contingencia incluidas por subtipo en `[desde, hasta]` (P11)."""
    from sqlalchemy import func, select

    from sgda.modulos.cargas.modelos import Carga

    filas = db.execute(
        select(Carga.subtipo, func.count(Carga.id))
        .where(
            Carga.tipo == "contingencia",
            Carga.estado == "incluida",
            Carga.fecha_servicio.between(desde, hasta),
        )
        .group_by(Carga.subtipo)
    ).all()
    return {subtipo or "contingencia": int(total) for subtipo, total in filas}


__all__ = [
    "TRABAJO_APLICAR",
    "cargas_del_periodo",
    "contingencias_por_tipo_en_rango",
    "cargas_de_origen",
    "filas_de_carga_por_medico_fecha",
    "hay_cargas_aplicando",
    "listar_filas_validas",
    "marcar_publicadas",
    "rango_fechas_validas_carga",
    "CargaCreada",
    "PERMISO_CONSULTAR",
    "PERMISO_CONSULTAR_TODAS",
    "TRABAJO_VALIDAR",
    "crear_carga",
    "interpretar_campos",
    "listar_cargas",
    "listar_observaciones",
    "obtener_carga",
    "puede_descargar_archivo_carga",
    "registrar_resolutor",
    "ESTADOS",
    "TIPOS",
    "TIPOS_CON_APLICAR",
    "TIPOS_SIN_APLICAR",
    "ArchivoIlegible",
    "ContextoCarga",
    "FilaLeida",
    "FilaParaAplicar",
    "Lectura",
    "Lector",
    "LectorConCorreccion",
    "LectorNoRegistrado",
    "ObservacionCorregida",
    "ObservacionDetectada",
    "PeriodoInfo",
    "ResultadoAplicacion",
    "ResultadoFila",
    "TransicionInvalida",
    "corte_pasado",
    "periodo_de",
    "obtener_lector",
    "registrar_lector",
    "registrar_verificador_corte",
    "registrar_verificador_periodo",
    "tipos_registrados",
]

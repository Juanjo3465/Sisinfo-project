"""Casos de uso de `parametros`: periodos, contrato, catálogo, costos, incrementos,
impuestos y franjas [guía P2], [API 6], [MD 6].

`parametros` es nivel 2: solo importa `core` (y `auditoria`/`acceso`/`archivos`/
`inicio` si hiciera falta). No importa `cargas` ni módulos de nivel ≥ 3 [LT 5.1].

La bitácora va por `core.bitacora` (gancho), en la misma transacción del caso de uso.
Toda escritura exige `parametros.editar` (líder de hotelería), salvo las reglas de
franja, que exigen `franjas.reglas_editar` (líder de Nutrición, S-27).

Funciones públicas para los demás módulos (sin `@caso_de_uso`: corren dentro de la
transacción de quien las llama):
- `periodo_de_fecha`, `validar_fecha_no_en_periodo_aprobado`;
- `cambiar_estado_periodo` (lo usa `cierre`, P9);
- `estado_periodo_de_fecha` (lo usan T2–T5 de este mismo paquete).
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date, time, timedelta

from sqlalchemy.orm import Session

from sgda.core import bitacora
from sgda.core.configuracion import Parametros, valor
from sgda.core.errores import (
    Codigos,
    Conflicto,
    DatosInvalidos,
    NoEncontrado,
    SinPermiso,
)
from sgda.core.paginacion import Pagina, paginar
from sgda.core.seguridad import (
    PERMISO_NEGADO,
    UsuarioActual,
    exigir_permiso,
    notificar_evento_seguridad,
)
from sgda.core.tiempo import a_local, ahora_utc, fecha_local
from sgda.modulos.acceso.servicio import obtener_usuario_resumen
from sgda.modulos.parametros import dominio, repositorio
from sgda.modulos.parametros.esquemas import (
    ContratoEditar,
    ContratoNuevo,
    FiltrosPeriodos,
    PeriodoNuevo,
    PeriodoSalida,
    PeriodoSalidaReducida,
)
from sgda.modulos.parametros.modelos import (
    CambioPeriodo,
    Contrato,
    Costo,
    Franja,
    HorarioFranja,
    Impuesto,
    IncrementoPrecio,
    MenuDieta,
    MenuFranja,
    Periodo,
    ReglaFranja,
    VigenciaPresupuestal,
)

PERMISO_EDITAR = "parametros.editar"
_UN_DIA = timedelta(days=1)
_MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def _instante_naive():
    """Instante actual UTC sin zona, como se guardan los `_en` en la base."""
    return ahora_utc().replace(tzinfo=None)


def fecha_hoy() -> date:
    """Fecha de servicio de hoy (día local de Bogotá)."""
    return fecha_local(ahora_utc())


_FAMILIAS_PERIODOS = frozenset({"hoteleria", "nutricion", "docencia"})
_FAMILIA_HOTELERIA = frozenset({"hoteleria"})
_FAMILIAS_REGLAS = frozenset({"nutricion", "hoteleria"})


def _familia(usuario: UsuarioActual) -> str:
    return usuario.rol_base or usuario.rol


def _exigir_familia(usuario: UsuarioActual, familias: frozenset[str]) -> str:
    familia = _familia(usuario)
    if familia not in familias:
        notificar_evento_seguridad(usuario, PERMISO_NEGADO)
        raise SinPermiso()
    return familia


def _detalle_aprobacion(db: Session, periodo: Periodo | None) -> str | None:
    if periodo is None or periodo.estado != dominio.ESTADO_APROBADO:
        return None
    partes: list[str] = []
    if periodo.aprobado_por is not None:
        aprobador = obtener_usuario_resumen(db, periodo.aprobado_por)
        if aprobador is not None:
            partes.append(f"por {aprobador['nombre']}")
    if periodo.aprobado_en is not None:
        local = a_local(periodo.aprobado_en)
        partes.append(f"el {local.strftime('%Y-%m-%d %H:%M')}")
    return " ".join(partes) if partes else None


# --- Funciones públicas (sin transacción propia) --------------------------------


def periodo_de_fecha(db: Session, fecha: date) -> Periodo | None:
    """Periodo cuyo rango contiene `fecha`, o `None` si no hay ninguno."""
    return repositorio.periodo_de_fecha(db, fecha)


def bloquear_periodo(db: Session, periodo_id: int, *, compartido: bool = False) -> Periodo | None:
    """Bloquea el periodo primero (`ORDEN_BLOQUEO`: `periodo -> registros`) [LT 7.4]:
    `FOR UPDATE` para cerrarlo o aprobarlo; `FOR SHARE` (`compartido`) para resolver
    novedades o registrar ajustes sin que cambie de estado a la vez. Público para P9."""
    return repositorio.bloquear_periodo(db, periodo_id, compartido=compartido)


def obtener_periodo(db: Session, periodo_id: int) -> Periodo | None:
    """Periodo por id, o `None` si no existe. Getter público para `cierre` (P9) y
    `liquidacion` (P10), que no importan `parametros.modelos` directamente [LT 5.3]."""
    return db.get(Periodo, periodo_id)


def periodos_en_estado(db: Session, estado: str) -> list[tuple[int, date]]:
    """`(id, hasta)` de los periodos en un estado dado. Lo usa `cierre` (P9) para la
    tarea automática `cerrar_periodos` sin importar `parametros.modelos` [LT 5.3]."""
    from sqlalchemy import select

    return [
        (int(pid), hasta)
        for pid, hasta in db.execute(
            select(Periodo.id, Periodo.hasta).where(Periodo.estado == estado)
        ).all()
    ]


def estado_periodo_de_fecha(db: Session, fecha: date) -> str | None:
    """Estado del periodo de `fecha` (`abierto`/`cerrando`/`en_revision`/`aprobado`)
    o `None` si la fecha no cae en ningún periodo."""
    periodo = repositorio.periodo_de_fecha(db, fecha)
    return periodo.estado if periodo is not None else None


def bloquear_periodos_en_rango(
    db: Session,
    desde: date,
    hasta: date,
    *,
    bloqueo_compartido: bool = True,
) -> list[Periodo]:
    """Bloquea los periodos que traslapan `[desde, hasta]` en orden determinista por `id ASC`
    (`ORDEN_BLOQUEO`: `periodo -> registros`) [LT 7.4]. Usa `FOR SHARE` por defecto."""
    return repositorio.bloquear_periodos_en_rango(
        db, desde, hasta, bloqueo_compartido=bloqueo_compartido
    )


def validar_fecha_no_en_periodo_aprobado(db: Session, fecha: date) -> None:
    """Lanza 409 `periodo_aprobado` si `fecha` cae en un periodo aprobado (con `FOR SHARE`).
    La usan las escrituras de P3–P9, el gancho de B2 y las propias escrituras de P2
    (cambios de costo, incremento, impuesto, horario, regla)."""
    periodo = repositorio.periodo_de_fecha(db, fecha, bloqueo_compartido=True)
    estado = periodo.estado if periodo is not None else None
    descripcion = periodo.nombre if periodo is not None else "del día"
    dominio.exigir_fecha_no_en_periodo_aprobado(
        estado, descripcion, _detalle_aprobacion(db, periodo)
    )


def exigir_periodo_abierto(db: Session, fecha: date) -> Periodo | None:
    """Exige con `FOR SHARE` que el periodo de `fecha` esté `abierto` (o no exista aún).
    Lanza 409 `tarea_en_curso` si `cerrando`, `periodo_en_revision` si `en_revision`,
    o `periodo_aprobado` si `aprobado` [API 1.10], [guía P2 §6]."""
    periodo = repositorio.periodo_de_fecha(db, fecha, bloqueo_compartido=True)
    estado = periodo.estado if periodo is not None else None
    descripcion = periodo.nombre if periodo is not None else "del día"
    dominio.exigir_estado_periodo_abierto(estado, descripcion, _detalle_aprobacion(db, periodo))
    return periodo


def cambiar_estado_periodo(
    db: Session,
    periodo_id: int,
    de_estado: str,
    a_estado: str,
    usuario_id: int | None = None,
    justificacion: str | None = None,
) -> Periodo:
    """Transición de estado de un periodo, con bloqueo y registro en `cambio_periodo`.
    La usa `cierre` (P9) para `abierto→cerrando→en_revision→aprobado` (y `cerrando→abierto`).
    Corre dentro de la transacción del caso de uso del que llama (no abre una nueva)."""
    periodo = repositorio.bloquear_periodo(db, periodo_id)
    if periodo is None:
        raise NoEncontrado("El periodo no existe.")
    if periodo.estado != de_estado:
        raise Conflicto(
            f"El periodo {periodo.nombre} ya no está en estado «{de_estado}» "
            f"(ahora es «{periodo.estado}»).",
            codigo=Codigos.CAMBIO_CONCURRENTE,
        )
    dominio.exigir_transicion_periodo_valida(de_estado, a_estado)
    periodo.estado = a_estado
    db.add(
        CambioPeriodo(
            periodo_id=periodo.id,
            en=_instante_naive(),
            de_estado=de_estado,
            a_estado=a_estado,
            usuario_id=usuario_id,
            justificacion=justificacion,
        )
    )
    db.flush()
    return periodo


# --- GET /periodos --------------------------------------------------------------


def listar_periodos(db: Session, usuario: UsuarioActual, filtros: FiltrosPeriodos) -> dict:
    """Lista de periodos. `hoteleria` ve todos los campos; `nutricion` y `docencia`
    reciben solo nombre, fechas y estado [API 6]. Otros roles reciben 403."""
    familia = _exigir_familia(usuario, _FAMILIAS_PERIODOS)
    consulta = repositorio.consulta_periodos(
        db, filtros.estado, filtros.desde, filtros.hasta, filtros.q
    )
    pagina: Pagina[Periodo] = paginar(db, consulta, filtros)
    reducido = familia != "hoteleria"
    esquema = PeriodoSalidaReducida if reducido else PeriodoSalida
    return {
        "elementos": [esquema.model_validate(p).model_dump() for p in pagina.elementos],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


# --- POST /periodos (abrir periodo) ---------------------------------------------


def _nombre_periodo(desde: date, hasta: date, tipo: str) -> str:
    """Nombre legible del periodo. Mensual: «Noviembre 2026»; si no, el rango."""
    if tipo == "mensual" and desde.month == hasta.month and desde.year == hasta.year:
        return f"{_MESES[desde.month - 1].capitalize()} {desde.year}"
    return f"{desde.isoformat()} a {hasta.isoformat()}"


def abrir_periodo(db: Session, usuario: UsuarioActual, datos: PeriodoNuevo) -> dict:
    """Abre un periodo: valida no traslape (409 `ya_existe`), lo asocia al contrato
    vigente que cubre el rango completo, lo crea en estado `abierto` y registra
    `cambio_periodo` y bitácora [API 6], [MD 6]."""
    exigir_permiso(usuario, PERMISO_EDITAR)

    contrato = repositorio.contrato_que_cubre_rango(db, datos.desde, datos.hasta)
    if contrato is None:
        raise DatosInvalidos(
            {
                "desde": (
                    "No hay un contrato cuya vigencia cubra el rango completo del periodo "
                    f"({datos.desde.isoformat()} a {datos.hasta.isoformat()})."
                )
            }
        )
    # Bloquear primero, validar después [LT 7.4]: dos aperturas simultáneas se
    # serializan sobre el contrato, así el chequeo de traslape no tiene carrera (no
    # hay un UNIQUE que exprese «rangos sin traslape»). El chequeo usa FOR UPDATE
    # para leer el estado actual (no el snapshot de REPEATABLE READ).
    repositorio.bloquear_contrato(db, contrato.id)

    traslape = repositorio.periodos_que_traslapan(db, datos.desde, datos.hasta, bloquear=True)
    if traslape is not None:
        raise Conflicto(
            f"El periodo se traslapa con «{traslape.nombre}» "
            f"({traslape.desde.isoformat()} a {traslape.hasta.isoformat()}).",
            codigo=Codigos.YA_EXISTE,
        )

    tipo = datos.tipo or valor(db, Parametros.PERIODO_DURACION_PREDETERMINADA)
    nombre = datos.nombre or _nombre_periodo(datos.desde, datos.hasta, tipo)
    periodo = Periodo(
        contrato_id=contrato.id,
        nombre=nombre,
        tipo=tipo,
        desde=datos.desde,
        hasta=datos.hasta,
        observacion=datos.observacion,
        estado=dominio.ESTADO_ABIERTO,
        version=1,
    )
    db.add(periodo)
    db.flush()
    db.add(
        CambioPeriodo(
            periodo_id=periodo.id,
            en=_instante_naive(),
            de_estado="",
            a_estado=dominio.ESTADO_ABIERTO,
            usuario_id=usuario.id,
            justificacion=datos.observacion,
        )
    )
    bitacora.registrar(
        db,
        usuario,
        "crear",
        tabla="periodo",
        registro_id=periodo.id,
        despues={
            "nombre": nombre,
            "tipo": tipo,
            "desde": datos.desde.isoformat(),
            "hasta": datos.hasta.isoformat(),
        },
    )
    return PeriodoSalida.model_validate(periodo).model_dump()


# --- Contrato [API 6], [MD 6 `contrato`, `vigencia_presupuestal`] ---------------


def _estado_contrato(contrato: Contrato, hoy: date) -> str:
    if contrato.vigente_desde <= hoy <= contrato.vigente_hasta:
        return "vigente"
    return "terminado" if contrato.vigente_hasta < hoy else "siguiente"


def _contrato_a_dict(db: Session, contrato: Contrato, hoy: date) -> dict:
    vigencias = repositorio.vigencias_de(db, contrato.id)
    return {
        "id": contrato.id,
        "numero": contrato.numero,
        "contratista": contrato.contratista,
        "nombre": contrato.nombre,
        "vigente_desde": contrato.vigente_desde.isoformat(),
        "vigente_hasta": contrato.vigente_hasta.isoformat(),
        "valor_total": str(contrato.valor_total),
        "estado": _estado_contrato(contrato, hoy),
        "version": contrato.version,
        "vigencias": [
            {"anio": v.anio, "valor": str(v.valor), "motivo": v.motivo} for v in vigencias
        ],
    }


def obtener_contrato(db: Session, usuario: UsuarioActual) -> dict:
    """Contrato vigente a hoy (o el más reciente si no hay vigente) con sus
    vigencias presupuestales [API 6]. Solo `hoteleria`."""
    _exigir_familia(usuario, _FAMILIA_HOTELERIA)
    hoy = fecha_hoy()
    contrato = repositorio.contrato_vigente_en(db, hoy) or repositorio.contrato_mas_reciente(db)
    if contrato is None:
        raise NoEncontrado("No hay un contrato registrado.")
    return _contrato_a_dict(db, contrato, hoy)


def listar_contratos(db: Session, usuario: UsuarioActual) -> dict:
    """Lista de contratos (anteriores, vigente, siguiente) [API 6]. Solo `hoteleria`."""
    _exigir_familia(usuario, _FAMILIA_HOTELERIA)
    hoy = fecha_hoy()
    contratos = repositorio.listar_contratos(db)
    return {"elementos": [_contrato_a_dict(db, c, hoy) for c in contratos]}


@contextmanager
def serializar_creacion_contrato(db: Session):
    """Serializa `POST /contratos` fuera de `@caso_de_uso` para que `RELEASE_LOCK`
    ocurra después del COMMIT o ROLLBACK."""
    conn = repositorio.adquirir_lock_contrato(db)
    if conn is None:
        raise Conflicto(
            "Otro usuario está creando un contrato; intenta de nuevo.",
            codigo=Codigos.TAREA_EN_CURSO,
        )
    try:
        yield
    finally:
        repositorio.liberar_lock_contrato(db, conn)


def crear_contrato(db: Session, usuario: UsuarioActual, datos: ContratoNuevo) -> dict:
    """Crea un contrato nuevo y sus vigencias; con `copiar_de`, copia del contrato
    origen el catálogo, costos, franjas, horarios, reglas e impuestos (D1) [API 6]."""
    exigir_permiso(usuario, PERMISO_EDITAR)

    traslape = repositorio.contratos_que_traslapan(db, datos.vigente_desde, datos.vigente_hasta)
    if traslape is not None:
        raise Conflicto(
            f"La vigencia se traslapa con el contrato «{traslape.nombre}» "
            f"({traslape.vigente_desde.isoformat()} a {traslape.vigente_hasta.isoformat()}).",
            codigo=Codigos.YA_EXISTE,
        )

    contrato = Contrato(
        numero=datos.numero,
        contratista=datos.contratista,
        nombre=datos.nombre,
        vigente_desde=datos.vigente_desde,
        vigente_hasta=datos.vigente_hasta,
        valor_total=datos.valor_total,
        version=1,
    )
    db.add(contrato)
    db.flush()
    for v in datos.vigencias:
        db.add(
            VigenciaPresupuestal(
                contrato_id=contrato.id, anio=v.anio, valor=v.valor, motivo=v.motivo
            )
        )

    if datos.copiar_de is not None:
        _copiar_contrato(db, usuario, datos.copiar_de, contrato)

    db.flush()
    bitacora.registrar(
        db,
        usuario,
        "crear",
        tabla="contrato",
        registro_id=contrato.id,
        despues={
            "numero": datos.numero,
            "nombre": datos.nombre,
            "copiado_de": datos.copiar_de,
        },
    )
    return _contrato_a_dict(db, contrato, fecha_hoy())


def _copiar_contrato(db: Session, usuario: UsuarioActual, origen_id: int, nuevo: Contrato) -> None:
    """Copia catálogo vigente, costos vigentes al fin del origen, franjas activas con
    sus horarios y reglas vigentes, e impuestos vigentes, todo con
    `vigente_desde = nuevo.vigente_desde` (D1). En la misma transacción."""
    origen = repositorio.obtener_contrato_por_id(db, origen_id)
    if origen is None:
        raise NoEncontrado("El contrato a copiar no existe.")
    inicio = nuevo.vigente_desde
    fecha_costos = origen.vigente_hasta  # costos vigentes al cierre del origen
    ahora = _instante_naive()

    # Franjas: se copian primero solo las normales activas (D1) y luego se regeneran
    # sus franjas intermedias en el contrato nuevo.
    mapa_franjas: dict[int, int] = {}
    franjas_origen = repositorio.franjas_de_contrato(db, origen_id)
    for f in [x for x in franjas_origen if x.tipo == "normal" and x.activa]:
        nueva_f = Franja(
            contrato_id=nuevo.id,
            tipo=f.tipo,
            nombre=f.nombre,
            orden=f.orden,
            aplica_a=f.aplica_a,
            activa=f.activa,
            version=1,
        )
        db.add(nueva_f)
        db.flush()
        mapa_franjas[f.id] = nueva_f.id
        horario = repositorio.horario_vigente(db, f.id, fecha_costos)
        if horario is not None:
            db.add(
                HorarioFranja(
                    franja_id=nueva_f.id,
                    desde=horario.desde,
                    hasta=horario.hasta,
                    vigente_desde=inicio,
                    motivo=f"Copiado de {origen.nombre}",
                    registrado_por=usuario.id,
                    registrado_en=ahora,
                )
            )
        regla = repositorio.regla_vigente(db, f.id, fecha_costos)
        if regla is not None and f.aplica_a in ("pacientes", "ambos"):
            db.add(
                ReglaFranja(
                    franja_id=nueva_f.id,
                    antelacion_corte_min=regla.antelacion_corte_min,
                    ventana_dietas_min=regla.ventana_dietas_min,
                    vigente_desde=inicio,
                    motivo=f"Copiado de {origen.nombre}",
                    registrado_por=usuario.id,
                    registrado_en=ahora,
                )
            )

    db.flush()
    _regenerar_intermedias(db, nuevo, inicio)

    # Catálogo vigente según D1 (`disponible_hasta IS NULL` o `>= nuevo.vigente_desde`)
    # y sus costos vigentes al cierre del origen.
    for item in repositorio.items_vigentes_en(db, origen_id, inicio):
        nuevo_item = MenuDieta(
            contrato_id=nuevo.id,
            categoria=item.categoria,
            nombre=item.nombre,
            codigo=item.codigo,
            descripcion=item.descripcion,
            cantidad_maxima=item.cantidad_maxima,
            sin_servicio=item.sin_servicio,
            disponible_desde=inicio,
            disponible_hasta=None,
            motivo=f"Copiado de {origen.nombre}",
            version=1,
        )
        db.add(nuevo_item)
        db.flush()
        if item.categoria == "adicional":
            # Adicional: un solo costo sin franja.
            costo = repositorio.costo_vigente(db, item.id, None, fecha_costos)
            if costo is not None and not item.sin_servicio:
                db.add(
                    Costo(
                        menu_dieta_id=nuevo_item.id,
                        franja_id=None,
                        valor=costo.valor,
                        vigente_desde=inicio,
                        motivo=f"Copiado de {origen.nombre}",
                        registrado_por=usuario.id,
                        registrado_en=ahora,
                    )
                )
        else:
            for franja_id in repositorio.franjas_de_menu(db, item.id):
                nueva_franja_id = mapa_franjas.get(franja_id)
                if nueva_franja_id is None:
                    continue
                db.add(MenuFranja(menu_dieta_id=nuevo_item.id, franja_id=nueva_franja_id))
                costo = repositorio.costo_vigente(db, item.id, franja_id, fecha_costos)
                if costo is not None and not item.sin_servicio:
                    db.add(
                        Costo(
                            menu_dieta_id=nuevo_item.id,
                            franja_id=nueva_franja_id,
                            valor=costo.valor,
                            vigente_desde=inicio,
                            motivo=f"Copiado de {origen.nombre}",
                            registrado_por=usuario.id,
                            registrado_en=ahora,
                        )
                    )

    # Impuestos vigentes por concepto: se cierra el vigente anterior en inicio - 1 día
    # para evitar traslapes en la tabla global `impuesto`.
    for imp in repositorio.impuestos_vigentes(db, fecha_costos):
        if imp.vigente_desde >= inicio:
            continue
        if imp.vigente_hasta is None or imp.vigente_hasta >= inicio:
            imp.vigente_hasta = inicio - _UN_DIA
        db.add(
            Impuesto(
                concepto=imp.concepto,
                nombre=imp.nombre,
                porcentaje=imp.porcentaje,
                vigente_desde=inicio,
                motivo=f"Copiado de {origen.nombre}",
                registrado_por=usuario.id,
                registrado_en=ahora,
            )
        )


def editar_contrato(db: Session, usuario: UsuarioActual, datos: ContratoEditar) -> dict:
    """Edita el contrato vigente (o el más reciente) y sus vigencias. Exige `version`
    (409 `cambio_concurrente`) y `motivo` [API 6]."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    hoy = fecha_hoy()
    contrato = repositorio.contrato_vigente_en(db, hoy) or repositorio.contrato_mas_reciente(db)
    if contrato is None:
        raise NoEncontrado("No hay un contrato registrado.")
    if contrato.version != datos.version:
        raise Conflicto(
            "Otra persona cambió este contrato; recarga para ver sus cambios.",
            codigo=Codigos.CAMBIO_CONCURRENTE,
        )

    antes: dict = {}
    despues: dict = {"motivo": datos.motivo}
    if datos.vigente_desde or datos.vigente_hasta:
        nuevo_desde = datos.vigente_desde or contrato.vigente_desde
        nuevo_hasta = datos.vigente_hasta or contrato.vigente_hasta
        dominio.rango_valido(nuevo_desde, nuevo_hasta)
        traslape = repositorio.contratos_que_traslapan(
            db, nuevo_desde, nuevo_hasta, excluir_id=contrato.id
        )
        if traslape is not None:
            raise Conflicto(
                f"La vigencia se traslapa con el contrato «{traslape.nombre}».",
                codigo=Codigos.YA_EXISTE,
            )
        periodo_fuera = repositorio.periodo_fuera_de_rango(
            db, contrato.id, nuevo_desde, nuevo_hasta
        )
        if periodo_fuera is not None:
            raise Conflicto(
                f"El periodo «{periodo_fuera.nombre}» ({periodo_fuera.desde.isoformat()} a "
                f"{periodo_fuera.hasta.isoformat()}) quedaría fuera de la vigencia del contrato.",
                codigo=Codigos.OPERACION_NO_PERMITIDA,
            )

    mod_escalares = False
    for campo in (
        "numero",
        "contratista",
        "nombre",
        "vigente_desde",
        "vigente_hasta",
        "valor_total",
    ):
        valor_nuevo = getattr(datos, campo)
        if valor_nuevo is not None:
            valor_actual = getattr(contrato, campo)
            antes[campo] = (
                valor_actual.isoformat()
                if hasattr(valor_actual, "isoformat")
                else str(valor_actual)
            )
            despues[campo] = (
                valor_nuevo.isoformat() if hasattr(valor_nuevo, "isoformat") else str(valor_nuevo)
            )
            setattr(contrato, campo, valor_nuevo)
            mod_escalares = True

    if datos.vigencias is not None:
        vigencias_antes = [
            {"anio": v.anio, "valor": str(v.valor), "motivo": v.motivo}
            for v in repositorio.vigencias_de(db, contrato.id)
        ]
        repositorio.reemplazar_vigencias(db, contrato.id, datos.vigencias)
        antes["vigencias"] = vigencias_antes
        despues["vigencias"] = [
            {"anio": v.anio, "valor": str(v.valor), "motivo": v.motivo} for v in datos.vigencias
        ]
        if not mod_escalares:
            contrato.version = contrato.version + 1

    db.flush()  # StaleDataError -> 409 cambio_concurrente
    bitacora.registrar(
        db,
        usuario,
        "modificar",
        tabla="contrato",
        registro_id=contrato.id,
        antes=antes,
        despues=despues,
    )
    return _contrato_a_dict(db, contrato, hoy)


def _contrato_vigente_o_reciente(db: Session) -> Contrato:
    contrato = repositorio.contrato_vigente_en(
        db, fecha_hoy()
    ) or repositorio.contrato_mas_reciente(db)
    if contrato is None:
        raise NoEncontrado("No hay un contrato registrado; crea el contrato primero.")
    return contrato


# --- Catálogo de dietas/menús [API 6], [MD 6 `menu_dieta`, `costo`] -------------


def obtener_costo_vigente(
    db: Session, menu_dieta_id: int, franja_id: int | None, fecha: date
) -> Costo | None:
    """Costo vigente de un ítem (y franja) a `fecha`. Público para P3 (dieta de mayor
    costo, S-31) y P10 (liquidación)."""
    return repositorio.costo_vigente(db, menu_dieta_id, franja_id, fecha)


def obtener_item(db: Session, menu_dieta_id: int, vigente_en: date | None = None) -> MenuDieta:
    """Ítem del catálogo (público para P4: validar adicional). 404 si no existe o,
    cuando se pide `vigente_en`, si no está vigente a esa fecha."""
    item = repositorio.obtener_item(db, menu_dieta_id)
    if item is None:
        raise NoEncontrado("El ítem del catálogo no existe.")
    if vigente_en is not None:
        fin = item.disponible_hasta
        if item.disponible_desde > vigente_en or (fin is not None and fin < vigente_en):
            raise NoEncontrado("El ítem no está vigente en esa fecha.")
    return item


def obtener_franja(db: Session, franja_id: int) -> Franja:
    """Franja por id (público para P3: validar equivalencias). 404 si no existe."""
    franja = repositorio.obtener_franja(db, franja_id)
    if franja is None:
        raise NoEncontrado("La franja no existe.")
    return franja


def items_vigentes_para_programacion(db: Session, fecha: date | None = None) -> list[MenuDieta]:
    """Ítems vigentes de `dieta` y `adicional` del contrato vigente (público para P3)."""
    dia = fecha or fecha_hoy()
    contrato = repositorio.contrato_vigente_en(db, dia) or repositorio.contrato_mas_reciente(db)
    if contrato is None:
        return []
    consulta = repositorio.consulta_items(db, contrato.id, vigente=True, hoy=dia).where(
        MenuDieta.categoria.in_(("dieta", "adicional"))
    )
    return list(db.scalars(consulta))


def obtener_items_por_ids(db: Session, item_ids) -> dict[int, dict]:
    """Resuelve ítems del catálogo en lote por id (público para P7/P10)."""
    ids_unicos = list({int(iid) for iid in item_ids})
    if not ids_unicos:
        return {}
    return {
        item.id: {
            "id": item.id,
            "categoria": item.categoria,
            "nombre": item.nombre,
            "codigo": item.codigo,
            "sin_servicio": item.sin_servicio,
        }
        for item in repositorio.items_por_ids(db, ids_unicos)
    }


def obtener_menus_medicos_franja(db: Session, franja_id: int, fecha: date) -> list[dict]:
    """Menús de médicos (`categoria == 'menu_medico'`) vigentes en `fecha` para `franja_id`
    (público para P7 `consumos_medicos`)."""
    items = repositorio.menus_medicos_en_franja(db, franja_id, fecha)
    return [
        {
            "id": item.id,
            "categoria": item.categoria,
            "nombre": item.nombre,
            "codigo": item.codigo,
            "sin_servicio": item.sin_servicio,
        }
        for item in items
    ]


def _validar_franjas_del_contrato(
    db: Session,
    contrato_id: int,
    franja_ids: list[int],
    categoria: str | None = None,
    campo: str = "franjas",
) -> None:
    """Valida que `franja_ids` no tenga duplicados, existan, sean `tipo == 'normal'`,
    pertenezcan a `contrato_id` y sean compatibles con `categoria` (400 `datos_invalidos`)."""
    if not franja_ids:
        return
    if len(franja_ids) != len(set(franja_ids)):
        raise DatosInvalidos({campo: "No puede haber franjas duplicadas."})
    encontradas = repositorio.franjas_normales_de(db, franja_ids)
    validas = {f.id for f in encontradas if f.contrato_id == contrato_id and f.tipo == "normal"}
    if validas != set(franja_ids):
        raise DatosInvalidos(
            {campo: "Una o más franjas no existen, no son normales o no pertenecen al contrato."}
        )
    if categoria == "dieta":
        permitidos = ("pacientes", "ambos")
    elif categoria == "menu_medico":
        permitidos = ("medicos", "ambos")
    else:
        permitidos = ("pacientes", "medicos", "ambos")
    if any(f.aplica_a not in permitidos for f in encontradas):
        raise DatosInvalidos({campo: "Una o más franjas no aplican para la categoría del ítem."})


def _item_a_dict(
    db: Session,
    item: MenuDieta,
    hoy: date,
    franjas_item: list[int] | None = None,
    costos_mapa: dict[tuple[int, int | None], Costo] | None = None,
) -> dict:
    """Ítem con sus franjas y el costo vigente por franja (o único si adicional)."""
    if franjas_item is not None:
        franjas = franjas_item
    elif item.categoria == "adicional" or item.sin_servicio:
        franjas = []
    else:
        franjas = repositorio.franjas_de_menu(db, item.id)
    costos: list[dict] = []
    if item.sin_servicio:
        pass  # Nada vía oral: sin precio
    elif item.categoria == "adicional":
        c = (
            costos_mapa.get((item.id, None))
            if costos_mapa is not None
            else repositorio.costo_vigente(db, item.id, None, hoy)
        )
        if c is not None:
            costos.append({"franja_id": None, "valor": str(c.valor)})
    else:
        for franja_id in franjas:
            c = (
                costos_mapa.get((item.id, franja_id))
                if costos_mapa is not None
                else repositorio.costo_vigente(db, item.id, franja_id, hoy)
            )
            costos.append(
                {"franja_id": franja_id, "valor": str(c.valor) if c is not None else None}
            )
    return {
        "id": item.id,
        "categoria": item.categoria,
        "nombre": item.nombre,
        "codigo": item.codigo,
        "descripcion": item.descripcion,
        "cantidad_maxima": item.cantidad_maxima,
        "sin_servicio": item.sin_servicio,
        "disponible_desde": item.disponible_desde.isoformat(),
        "disponible_hasta": item.disponible_hasta.isoformat() if item.disponible_hasta else None,
        "franjas": franjas,
        "costos": costos,
        "version": item.version,
    }


def obtener_menu_dieta(db: Session, usuario: UsuarioActual, menu_dieta_id: int) -> dict:
    """Detalle de un ítem del catálogo con sus franjas y costo vigente [API 6]."""
    item = obtener_item(db, menu_dieta_id)
    return _item_a_dict(db, item, fecha_hoy())


def buscar_items_por_nombre(db: Session, q: str) -> list[int]:
    """Ids de ítems del catálogo cuyo nombre o código coincide con `q` (prefijo, como el
    catálogo). Contrato público de P2 para la búsqueda `q` de P4 [API 8]."""
    return repositorio.ids_de_items_por_nombre(db, q)


def franjas_de_item(db: Session, menu_dieta_id: int) -> list[int]:
    """Franjas normales (`menu_franja`) en las que se ofrece un ítem del catálogo.

    Contrato público de P2 para P4/P5 (MD 6): un adicional o un «Nada vía oral»
    (`sin_servicio`) no lleva franjas y devuelve `[]`. Evita que otros módulos tengan que
    leer el detalle completo (`obtener_menu_dieta`) solo para conocer sus franjas."""
    item = obtener_item(db, menu_dieta_id)
    if item.categoria == "adicional" or item.sin_servicio:
        return []
    return repositorio.franjas_de_menu(db, item.id)


def listar_menus_dietas(db: Session, usuario: UsuarioActual, filtros) -> dict:
    """Catálogo del contrato vigente con costo vigente por franja. Lectura abierta a
    cualquier usuario autenticado (filtros con lista blanca) [API 6]."""
    contrato = _contrato_vigente_o_reciente(db)
    hoy = fecha_hoy()
    consulta = repositorio.consulta_items(
        db,
        contrato.id,
        categoria=filtros.categoria,
        franja_id=filtros.franja_id,
        vigente=filtros.vigente,
        q=filtros.q,
        hoy=hoy,
    )
    pagina = paginar(db, consulta, filtros)
    ids = [i.id for i in pagina.elementos]
    franjas_mapa = repositorio.franjas_de_menus(db, ids)
    costos_mapa = repositorio.costos_vigentes_de_menus(db, ids, hoy)
    return {
        "elementos": [
            _item_a_dict(
                db, i, hoy, franjas_item=franjas_mapa.get(i.id, []), costos_mapa=costos_mapa
            )
            for i in pagina.elementos
        ],
        "total": pagina.total,
        "pagina": pagina.pagina,
        "tamano": pagina.tamano,
    }


def crear_menu_dieta(db: Session, usuario: UsuarioActual, datos) -> dict:
    """Crea un ítem del catálogo con sus franjas y costos iniciales [API 6]."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    contrato = _contrato_vigente_o_reciente(db)

    if repositorio.existe_item_con_nombre(db, contrato.id, datos.categoria, datos.nombre):
        raise Conflicto(
            f"Ya existe un ítem «{datos.nombre}» en esa categoría.", codigo=Codigos.YA_EXISTE
        )
    if datos.codigo and repositorio.existe_item_con_codigo(db, contrato.id, datos.codigo):
        raise Conflicto(
            f"Ya existe un ítem con el código «{datos.codigo}».", codigo=Codigos.YA_EXISTE
        )
    if not datos.sin_servicio and datos.categoria != "adicional":
        _validar_franjas_del_contrato(
            db, contrato.id, [fc.franja_id for fc in datos.franjas], categoria=datos.categoria
        )
    # El costo inicial no puede caer en un periodo aprobado.
    validar_fecha_no_en_periodo_aprobado(db, datos.disponible_desde)

    item = MenuDieta(
        contrato_id=contrato.id,
        categoria=datos.categoria,
        nombre=datos.nombre,
        codigo=datos.codigo,
        descripcion=datos.descripcion,
        cantidad_maxima=datos.cantidad_maxima,
        sin_servicio=datos.sin_servicio,
        disponible_desde=datos.disponible_desde,
        disponible_hasta=None,
        motivo=datos.motivo,
        version=1,
    )
    db.add(item)
    db.flush()

    ahora = _instante_naive()
    if datos.sin_servicio:
        pass  # Nada vía oral: sin franjas ni costo
    elif datos.categoria == "adicional":
        db.add(
            Costo(
                menu_dieta_id=item.id,
                franja_id=None,
                valor=datos.costo,
                vigente_desde=datos.disponible_desde,
                motivo=datos.motivo,
                registrado_por=usuario.id,
                registrado_en=ahora,
            )
        )
    else:
        for fc in datos.franjas:
            db.add(MenuFranja(menu_dieta_id=item.id, franja_id=fc.franja_id))
            db.add(
                Costo(
                    menu_dieta_id=item.id,
                    franja_id=fc.franja_id,
                    valor=fc.costo,
                    vigente_desde=datos.disponible_desde,
                    motivo=datos.motivo,
                    registrado_por=usuario.id,
                    registrado_en=ahora,
                )
            )

    db.flush()
    bitacora.registrar(
        db,
        usuario,
        "crear",
        tabla="menu_dieta",
        registro_id=item.id,
        despues={"nombre": datos.nombre, "categoria": datos.categoria, "codigo": datos.codigo},
    )
    return _item_a_dict(db, item, fecha_hoy())


def editar_menu_dieta(db: Session, usuario: UsuarioActual, menu_dieta_id: int, datos) -> dict:
    """Edita metadatos y franjas de un ítem, o lo deja de ofrecer (`disponible_hasta`,
    "Eliminar"). Exige `version` y `motivo`. Nunca borra [API 6], [LT 9.1]."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    item = repositorio.bloquear_item(db, menu_dieta_id)
    if item is None:
        raise NoEncontrado("El ítem del catálogo no existe.")
    if item.version != datos.version:
        raise Conflicto(
            "Otra persona cambió este ítem; recarga para ver sus cambios.",
            codigo=Codigos.CAMBIO_CONCURRENTE,
        )

    antes: dict = {}
    despues: dict = {"motivo": datos.motivo}
    if datos.nombre is not None and datos.nombre != item.nombre:
        if repositorio.existe_item_con_nombre(
            db, item.contrato_id, item.categoria, datos.nombre, excluir_id=item.id
        ):
            raise Conflicto(
                f"Ya existe un ítem «{datos.nombre}» en esa categoría.", codigo=Codigos.YA_EXISTE
            )
        antes["nombre"] = item.nombre
        despues["nombre"] = datos.nombre
        item.nombre = datos.nombre
    if datos.codigo is not None and datos.codigo != item.codigo:
        if repositorio.existe_item_con_codigo(
            db, item.contrato_id, datos.codigo, excluir_id=item.id
        ):
            raise Conflicto(
                f"Ya existe un ítem con el código «{datos.codigo}».", codigo=Codigos.YA_EXISTE
            )
        antes["codigo"] = item.codigo
        despues["codigo"] = datos.codigo
        item.codigo = datos.codigo
    if datos.descripcion is not None:
        antes["descripcion"] = item.descripcion
        despues["descripcion"] = datos.descripcion
        item.descripcion = datos.descripcion
    if datos.cantidad_maxima is not None:
        if item.categoria != "adicional":
            raise DatosInvalidos(
                {"cantidad_maxima": "La cantidad máxima solo aplica a adicionales."}
            )
        antes["cantidad_maxima"] = item.cantidad_maxima
        despues["cantidad_maxima"] = datos.cantidad_maxima
        item.cantidad_maxima = datos.cantidad_maxima
    if datos.disponible_hasta is not None:
        dominio.rango_valido(
            item.disponible_desde, datos.disponible_hasta, campo="disponible_hasta"
        )
        validar_fecha_no_en_periodo_aprobado(db, datos.disponible_hasta)
        antes["disponible_hasta"] = (
            item.disponible_hasta.isoformat() if item.disponible_hasta else None
        )
        despues["disponible_hasta"] = datos.disponible_hasta.isoformat()
        item.disponible_hasta = datos.disponible_hasta
    if datos.franjas is not None:
        if item.sin_servicio:
            raise DatosInvalidos(
                {"franjas": "Un ítem sin servicio (Nada vía oral) no lleva franjas."}
            )
        if item.categoria == "adicional":
            raise DatosInvalidos({"franjas": "Un adicional no lleva franjas."})
        _validar_franjas_del_contrato(db, item.contrato_id, datos.franjas, categoria=item.categoria)
        franjas_antes = repositorio.franjas_de_menu(db, item.id)
        repositorio.reemplazar_menu_franjas(db, item.id, datos.franjas)
        antes["franjas"] = franjas_antes
        despues["franjas"] = list(datos.franjas)

    mod_escalares = any(k != "franjas" for k in antes) or (datos.motivo != item.motivo)
    item.motivo = datos.motivo
    if datos.franjas is not None and not mod_escalares:
        item.version = item.version + 1
    db.flush()  # StaleDataError -> 409
    bitacora.registrar(
        db,
        usuario,
        "modificar",
        tabla="menu_dieta",
        registro_id=item.id,
        antes=antes,
        despues=despues,
    )
    return _item_a_dict(db, item, fecha_hoy())


def historial_costos(db: Session, usuario: UsuarioActual, menu_dieta_id: int) -> dict:
    """Historial de costos de un ítem por franja, con vigencia y motivo [API 6].
    Solo `hoteleria`."""
    _exigir_familia(usuario, _FAMILIA_HOTELERIA)
    item = repositorio.obtener_item(db, menu_dieta_id)
    if item is None:
        raise NoEncontrado("El ítem del catálogo no existe.")
    costos = repositorio.costos_de_item(db, menu_dieta_id)
    return {
        "elementos": [
            {
                "id": c.id,
                "franja_id": c.franja_id,
                "valor": str(c.valor),
                "vigente_desde": c.vigente_desde.isoformat(),
                "vigente_hasta": c.vigente_hasta.isoformat() if c.vigente_hasta else None,
                "motivo": c.motivo,
            }
            for c in costos
        ]
    }


def registrar_costo(db: Session, usuario: UsuarioActual, menu_dieta_id: int, datos) -> dict:
    """Registra un costo nuevo de una franja (o único en adicionales) desde una
    fecha; cierra el costo anterior. Valida periodo aprobado y motivo [API 6]."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    item = repositorio.bloquear_item(db, menu_dieta_id)
    if item is None:
        raise NoEncontrado("El ítem del catálogo no existe.")
    if item.sin_servicio:
        raise DatosInvalidos({"valor": "Este ítem no se cobra (Nada vía oral)."})
    if item.categoria == "adicional":
        if datos.franja_id is not None:
            raise DatosInvalidos({"franja_id": "Un adicional tiene un costo único sin franja."})
    else:
        if datos.franja_id is None:
            raise DatosInvalidos({"franja_id": "Debe indicar la franja para este ítem."})
        _validar_franjas_del_contrato(
            db, item.contrato_id, [datos.franja_id], categoria=item.categoria, campo="franja_id"
        )
        if datos.franja_id not in repositorio.franjas_de_menu(db, item.id):
            raise DatosInvalidos({"franja_id": "La franja no está asociada a este ítem."})
    validar_fecha_no_en_periodo_aprobado(db, datos.vigente_desde)

    # Cierra el costo abierto anterior en el día previo a la nueva vigencia.
    anterior = repositorio.costo_abierto(db, menu_dieta_id, datos.franja_id)
    if anterior is not None:
        if anterior.vigente_desde >= datos.vigente_desde:
            raise DatosInvalidos(
                {"vigente_desde": "Debe ser posterior a la vigencia del costo actual."}
            )
        anterior.vigente_hasta = datos.vigente_desde - _UN_DIA

    costo = Costo(
        menu_dieta_id=menu_dieta_id,
        franja_id=datos.franja_id,
        valor=datos.valor,
        vigente_desde=datos.vigente_desde,
        motivo=datos.motivo,
        registrado_por=usuario.id,
        registrado_en=_instante_naive(),
    )
    db.add(costo)
    db.flush()
    bitacora.registrar(
        db,
        usuario,
        "crear",
        tabla="costo",
        registro_id=costo.id,
        despues={
            "menu_dieta_id": menu_dieta_id,
            "franja_id": datos.franja_id,
            "valor": str(datos.valor),
            "vigente_desde": datos.vigente_desde.isoformat(),
            "motivo": datos.motivo,
        },
    )
    return {
        "id": costo.id,
        "menu_dieta_id": menu_dieta_id,
        "franja_id": datos.franja_id,
        "valor": str(datos.valor),
        "vigente_desde": datos.vigente_desde.isoformat(),
    }


# --- Incrementos de precio [API 6 §7.2], [guía P2 D2] ---------------------------


def _filas_incremento(
    db: Session,
    contrato_id: int,
    categoria,
    porcentaje,
    desde: date,
    bloquear: bool = False,
):
    """Calcula (ítem, franja, costo actual, costo nuevo) para un incremento, sin
    escribir. Lo comparten previsualizar y aplicar, así que coinciden exacto."""
    filas = []
    for costo, item in repositorio.costos_abiertos_del_contrato(
        db, contrato_id, desde, categoria=categoria, bloquear=bloquear
    ):
        nuevo = dominio.aplicar_incremento(costo.valor, porcentaje)
        filas.append(
            {
                "menu_dieta_id": item.id,
                "nombre": item.nombre,
                "categoria": item.categoria,
                "franja_id": costo.franja_id,
                "costo_actual": str(costo.valor),
                "costo_nuevo": str(nuevo),
                "_costo": costo,
                "_nuevo": nuevo,
            }
        )
    return filas


def previsualizar_incremento(db: Session, usuario: UsuarioActual, datos) -> dict:
    """Muestra los costos nuevos de un incremento sin guardarlo [API 6]."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    contrato = _contrato_vigente_o_reciente(db)
    validar_fecha_no_en_periodo_aprobado(db, datos.desde)
    filas = _filas_incremento(db, contrato.id, datos.categoria, datos.porcentaje, datos.desde)
    return {
        "porcentaje": str(datos.porcentaje),
        "categoria": datos.categoria,
        "desde": datos.desde.isoformat(),
        "total": len(filas),
        "elementos": [{k: v for k, v in f.items() if not k.startswith("_")} for f in filas],
    }


def aplicar_incremento(db: Session, usuario: UsuarioActual, datos) -> dict:
    """Aplica el incremento: crea `incremento_precio` y un costo nuevo por cada ítem
    y franja (cerrando el anterior en `desde - 1 día`), en la misma transacción.
    Valida que `desde` no caiga en un periodo aprobado [API 6]."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    contrato = _contrato_vigente_o_reciente(db)
    validar_fecha_no_en_periodo_aprobado(db, datos.desde)

    filas = _filas_incremento(
        db, contrato.id, datos.categoria, datos.porcentaje, datos.desde, bloquear=True
    )
    if not filas:
        raise DatosInvalidos({"categoria": "No hay costos vigentes para aplicar el incremento."})

    ahora = _instante_naive()
    incremento = IncrementoPrecio(
        contrato_id=contrato.id,
        porcentaje=datos.porcentaje,
        categoria=datos.categoria,
        desde=datos.desde,
        motivo=datos.motivo,
        registrado_por=usuario.id,
        registrado_en=ahora,
    )
    db.add(incremento)
    db.flush()

    creados = 0
    for fila in filas:
        anterior: Costo = fila["_costo"]
        anterior.vigente_hasta = datos.desde - _UN_DIA
        db.add(
            Costo(
                menu_dieta_id=anterior.menu_dieta_id,
                franja_id=anterior.franja_id,
                valor=fila["_nuevo"],
                vigente_desde=datos.desde,
                motivo=datos.motivo,
                incremento_id=incremento.id,
                registrado_por=usuario.id,
                registrado_en=ahora,
            )
        )
        creados += 1

    db.flush()
    bitacora.registrar(
        db,
        usuario,
        "crear",
        tabla="incremento_precio",
        registro_id=incremento.id,
        despues={
            "porcentaje": str(datos.porcentaje),
            "categoria": datos.categoria,
            "desde": datos.desde.isoformat(),
            "costos_creados": creados,
            "motivo": datos.motivo,
        },
    )
    return {
        "id": incremento.id,
        "porcentaje": str(datos.porcentaje),
        "categoria": datos.categoria,
        "desde": datos.desde.isoformat(),
        "costos_creados": creados,
    }


# --- Impuestos [API 6], [MD 6 `impuesto`], [SUP S-23] ---------------------------


def obtener_impuesto_vigente(db: Session, concepto: str, fecha: date) -> Impuesto | None:
    """Impuesto vigente de un concepto a `fecha`. Público para P10 (liquidación)."""
    return repositorio.impuesto_vigente(db, concepto, fecha)


def listar_impuestos(db: Session, usuario: UsuarioActual) -> dict:
    """Impuestos vigentes y programados a futuro por concepto [API 6]. Solo `hoteleria`."""
    _exigir_familia(usuario, _FAMILIA_HOTELERIA)
    hoy = fecha_hoy()
    impuestos = repositorio.listar_impuestos_vigentes(db, hoy)
    return {
        "elementos": [
            {
                "id": imp.id,
                "concepto": imp.concepto,
                "nombre": imp.nombre,
                "porcentaje": str(imp.porcentaje),
                "vigente_desde": imp.vigente_desde.isoformat(),
                "vigente_hasta": imp.vigente_hasta.isoformat() if imp.vigente_hasta else None,
                "motivo": imp.motivo,
            }
            for imp in impuestos
        ]
    }


def registrar_impuesto(db: Session, usuario: UsuarioActual, datos) -> dict:
    """Registra el porcentaje de un concepto desde una fecha; cierra el anterior sin
    traslapes y valida periodo aprobado [API 6]."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    validar_fecha_no_en_periodo_aprobado(db, datos.vigente_desde)

    anterior = repositorio.impuesto_abierto(db, datos.concepto, bloquear=True)
    if anterior is not None:
        if anterior.vigente_desde >= datos.vigente_desde:
            raise DatosInvalidos(
                {"vigente_desde": "Debe ser posterior a la vigencia del impuesto actual."}
            )
        anterior.vigente_hasta = datos.vigente_desde - _UN_DIA

    impuesto = Impuesto(
        concepto=datos.concepto,
        nombre=datos.nombre,
        porcentaje=datos.porcentaje,
        vigente_desde=datos.vigente_desde,
        motivo=datos.motivo,
        registrado_por=usuario.id,
        registrado_en=_instante_naive(),
    )
    db.add(impuesto)
    db.flush()
    bitacora.registrar(
        db,
        usuario,
        "crear",
        tabla="impuesto",
        registro_id=impuesto.id,
        despues={
            "concepto": datos.concepto,
            "nombre": datos.nombre,
            "porcentaje": str(datos.porcentaje),
            "vigente_desde": datos.vigente_desde.isoformat(),
            "motivo": datos.motivo,
        },
    )
    return {
        "id": impuesto.id,
        "concepto": datos.concepto,
        "nombre": datos.nombre,
        "porcentaje": str(datos.porcentaje),
        "vigente_desde": datos.vigente_desde.isoformat(),
        "motivo": datos.motivo,
    }


# --- Franjas, horarios y reglas [API 6], [MD 6], [SUP S-08, S-24, S-27] ----------

PERMISO_REGLAS = "franjas.reglas_editar"


def _regenerar_intermedias(db: Session, contrato: Contrato, fecha: date) -> None:
    """Actualiza/crea (upsert) las franjas intermedias del contrato a partir de las
    franjas normales de pacientes activas, con sus vecinas (`anterior_id`/
    `siguiente_id`), y desactiva (`activa=False`) las que sobren sin usar `DELETE`
    para preservar FKs de P4/P5 [guía P2 §2.7]."""
    normales = repositorio.franjas_normales_activas(db, contrato.id, aplica_a="pacientes")
    como_dominio: list[dominio.FranjaNormal] = []
    for f in normales:
        horario = repositorio.horario_vigente(db, f.id, fecha)
        if horario is None:
            continue
        como_dominio.append(
            dominio.FranjaNormal(
                id=f.id, nombre=f.nombre, orden=f.orden, desde=horario.desde, hasta=horario.hasta
            )
        )
    # Ordenar cronológicamente por `desde` para que insertar una franja en medio del
    # día nunca rompa `calcular_intermedias`.
    como_dominio.sort(key=lambda x: (x.desde, x.orden))
    como_dominio_ordenado = [
        dominio.FranjaNormal(id=x.id, nombre=x.nombre, orden=idx + 1, desde=x.desde, hasta=x.hasta)
        for idx, x in enumerate(como_dominio)
    ]
    intermedias = dominio.calcular_intermedias(como_dominio_ordenado)

    existentes = repositorio.franjas_intermedias(db, contrato.id)
    por_vecinas: dict[tuple[int | None, int | None], Franja] = {}
    sobrantes: list[Franja] = []
    for ex in existentes:
        clave = (ex.anterior_id, ex.siguiente_id)
        if clave not in por_vecinas:
            por_vecinas[clave] = ex
        else:
            sobrantes.append(ex)

    usadas: set[tuple[int | None, int | None]] = set()
    for i, inter in enumerate(intermedias):
        clave = (inter.anterior_id, inter.siguiente_id)
        usadas.add(clave)
        existente = por_vecinas.get(clave)
        if existente is not None:
            existente.nombre = inter.nombre
            existente.orden = i
            existente.activa = True
        else:
            db.add(
                Franja(
                    contrato_id=contrato.id,
                    tipo="intermedia",
                    nombre=inter.nombre,
                    orden=i,
                    aplica_a="pacientes",
                    anterior_id=inter.anterior_id,
                    siguiente_id=inter.siguiente_id,
                    activa=True,
                    version=1,
                )
            )
    for clave, ex in por_vecinas.items():
        if clave not in usadas:
            sobrantes.append(ex)
    for ex in sobrantes:
        ex.activa = False
    db.flush()


def _hora(t) -> str:
    return t.strftime("%H:%M")


def _restar_min(t: time, minutos: int) -> str:
    total = t.hour * 60 + t.minute - minutos
    total %= 24 * 60
    return f"{total // 60:02d}:{total % 60:02d}"


def _sumar_min(t: time, minutos: int) -> str:
    total = t.hour * 60 + t.minute + minutos
    total %= 24 * 60
    return f"{total // 60:02d}:{total % 60:02d}"


def obtener_franjas_por_ids(db: Session, franja_ids) -> dict[int, dict]:
    """Resuelve `Franja` por id (sin filtrar por `HorarioFranja` ni `activa`) para
    consumidores mensuales o históricos (p. ej. `convenios` P6)."""
    ids_unicos = list({int(fid) for fid in franja_ids})
    if not ids_unicos:
        return {}
    franjas = repositorio.franjas_normales_de(db, ids_unicos)
    return {
        f.id: {
            "id": f.id,
            "contrato_id": f.contrato_id,
            "tipo": f.tipo,
            "nombre": f.nombre,
            "aplica_a": f.aplica_a,
            "orden": f.orden,
            "activa": f.activa,
        }
        for f in franjas
    }


def obtener_franjas_activas_en_rango(
    db: Session,
    desde: date,
    hasta: date,
    *,
    aplica_a: str | None = None,
) -> list[dict]:
    """Franjas normales activas de los contratos que traslapan `[desde, hasta]` cuyo
    primer `HorarioFranja.vigente_desde <= hasta`. Público para consumidores mensuales
    (p. ej. `convenios` P6)."""
    contratos = repositorio.listar_contratos_que_traslapan(db, desde, hasta)
    if not contratos:
        return []
    franjas = repositorio.franjas_activas_con_horario_hasta(
        db, [c.id for c in contratos], hasta, aplica_a=aplica_a
    )
    return [
        {
            "id": f.id,
            "contrato_id": f.contrato_id,
            "tipo": f.tipo,
            "nombre": f.nombre,
            "aplica_a": f.aplica_a,
            "orden": f.orden,
            "activa": f.activa,
        }
        for f in franjas
    ]


def obtener_franjas_del_dia(
    db: Session, fecha: date, incluir_inactivas: bool = False
) -> list[dict]:
    """Franjas del día en orden: normales con horario vigente, corte y ventana de
    dietas; intermedias activas con el horario calculado de sus vecinas [API 6].
    Público para P3/P4/P5 y la cabecera de F1."""
    contrato = repositorio.contrato_vigente_en(db, fecha) or repositorio.contrato_mas_reciente(db)
    if contrato is None:
        return []

    todas = repositorio.todas_las_franjas(db, contrato.id)
    nombres_por_id = {f.id: f.nombre for f in todas}
    normales = [f for f in todas if f.tipo == "normal" and (incluir_inactivas or f.activa)]
    horario_por_franja: dict[int, tuple[time, time]] = {}
    salida_normales: dict[str, list[dict]] = {"pacientes": [], "medicos": []}
    for f in normales:
        horario = repositorio.horario_vigente(db, f.id, fecha)
        if horario is None:
            continue
        if f.activa:
            horario_por_franja[f.id] = (horario.desde, horario.hasta)
        datos = {
            "id": f.id,
            "tipo": "normal",
            "nombre": f.nombre,
            "desde": _hora(horario.desde),
            "hasta": _hora(horario.hasta),
            "aplica_a": f.aplica_a,
            "orden": f.orden,
            "activa": f.activa,
            "version": f.version,
        }
        if f.aplica_a in ("pacientes", "ambos"):
            regla = repositorio.regla_vigente(db, f.id, fecha)
            if regla is not None:
                datos["corte"] = _restar_min(horario.desde, regla.antelacion_corte_min)
                datos["ventana_dietas_hasta"] = _sumar_min(horario.hasta, regla.ventana_dietas_min)
        grupo = "medicos" if f.aplica_a == "medicos" else "pacientes"
        salida_normales[grupo].append(datos)

    # Intermedias de pacientes activas: su desde/hasta se calcula de las vecinas vigentes.
    intermedias = []
    for inter in repositorio.franjas_intermedias(db, contrato.id, solo_activas=True):
        ant = horario_por_franja.get(inter.anterior_id) if inter.anterior_id else None
        sig = horario_por_franja.get(inter.siguiente_id) if inter.siguiente_id else None
        desde = _hora(ant[1]) if ant else "00:00"
        hasta = _hora(sig[0]) if sig else "23:59"
        intermedias.append(
            {
                "id": inter.id,
                "tipo": "intermedia",
                "nombre": inter.nombre,
                "desde": desde,
                "hasta": hasta,
                "anterior": (
                    {"id": inter.anterior_id, "nombre": nombres_por_id.get(inter.anterior_id)}
                    if inter.anterior_id
                    else None
                ),
                "siguiente": (
                    {"id": inter.siguiente_id, "nombre": nombres_por_id.get(inter.siguiente_id)}
                    if inter.siguiente_id
                    else None
                ),
            }
        )

    # Orden del día: pacientes (normales + intermedias) por hora de inicio, luego
    # médicos por hora de inicio.
    pacientes = salida_normales["pacientes"] + intermedias
    pacientes.sort(key=lambda d: d["desde"])
    medicos = sorted(salida_normales["medicos"], key=lambda d: d["desde"])
    return pacientes + medicos


def listar_franjas(
    db: Session,
    usuario: UsuarioActual,
    fecha: date | None,
    incluir_inactivas: bool = False,
) -> dict:
    """`GET /franjas?fecha=`: lectura abierta a cualquier usuario autenticado.
    `incluir_inactivas=True` solo para `hoteleria`."""
    if incluir_inactivas:
        _exigir_familia(usuario, _FAMILIA_HOTELERIA)
    f = fecha or fecha_hoy()
    return {"elementos": obtener_franjas_del_dia(db, f, incluir_inactivas=incluir_inactivas)}


def obtener_corte_franja(db: Session, franja_id: int, fecha: date):
    """Instante de corte de una franja normal activa de pacientes a `fecha` (hora local),
    o `None` si no aplica o no tiene regla/horario. Público para P3/P4."""
    franja = repositorio.obtener_franja(db, franja_id)
    if (
        franja is None
        or franja.tipo != "normal"
        or not franja.activa
        or franja.aplica_a == "medicos"
    ):
        return None
    horario = repositorio.horario_vigente(db, franja_id, fecha)
    regla = repositorio.regla_vigente(db, franja_id, fecha)
    if horario is None or regla is None:
        return None
    return _restar_min(horario.desde, regla.antelacion_corte_min)


def _exigir_no_traslape(
    otra: Franja, desde: time, hasta: time, otro_desde: time, otro_hasta: time
) -> None:
    if dominio.horarios_se_traslapan(desde, hasta, otro_desde, otro_hasta):
        raise DatosInvalidos(
            {
                "desde": f"El horario se traslapa con «{otra.nombre}» "
                f"({_hora(otro_desde)}–{_hora(otro_hasta)})."
            }
        )


def _validar_sin_traslape_horario(
    db: Session,
    contrato: Contrato,
    aplica_a: str,
    desde: time,
    hasta: time,
    vigente_desde: date,
    excluir_franja_id: int | None,
) -> None:
    """Un horario no puede traslaparse con el horario vigente en `vigente_desde` ni
    con horarios futuros ya programados en las demás franjas normales activas del
    mismo grupo (D3). Si `aplica_a == 'ambos'`, valida contra todas las activas."""
    prox_propio: date | None = None
    if excluir_franja_id is not None:
        futuros_propios = repositorio.horarios_futuros(db, excluir_franja_id, vigente_desde)
        if futuros_propios:
            prox_propio = futuros_propios[0].vigente_desde

    for otra in repositorio.franjas_normales_activas(db, contrato.id, aplica_a):
        if otra.id == excluir_franja_id:
            continue
        horario = repositorio.horario_vigente(db, otra.id, vigente_desde)
        if horario is not None:
            _exigir_no_traslape(otra, desde, hasta, horario.desde, horario.hasta)
        for h_fut in repositorio.horarios_futuros(db, otra.id, vigente_desde):
            if prox_propio is not None and h_fut.vigente_desde >= prox_propio:
                break
            _exigir_no_traslape(otra, desde, hasta, h_fut.desde, h_fut.hasta)


def crear_franja(db: Session, usuario: UsuarioActual, datos) -> dict:
    """Crea una franja normal con su horario inicial y regenera las intermedias
    [API 6]. Valida periodo aprobado y no traslape de horarios (400)."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    contrato = _contrato_vigente_o_reciente(db)
    dominio.exigir_horario_valido(datos.desde, datos.hasta)
    validar_fecha_no_en_periodo_aprobado(db, datos.vigente_desde)
    _validar_sin_traslape_horario(
        db, contrato, datos.aplica_a, datos.desde, datos.hasta, datos.vigente_desde, None
    )

    existentes = repositorio.franjas_normales_activas(db, contrato.id, datos.aplica_a)
    con_hora = []
    for ex in existentes:
        h = repositorio.horario_vigente(db, ex.id, datos.vigente_desde)
        con_hora.append((h.desde if h is not None else time(23, 59), ex.orden, ex))
    con_hora.sort(key=lambda t: (t[0], t[1]))
    orden = 1 + sum(1 for d, _, _ in con_hora if d <= datos.desde)
    for idx, (d, _, ex) in enumerate(con_hora, start=1):
        nuevo_orden = idx if d <= datos.desde else idx + 1
        if ex.orden != nuevo_orden:
            ex.orden = nuevo_orden

    franja = Franja(
        contrato_id=contrato.id,
        tipo="normal",
        nombre=datos.nombre,
        orden=orden,
        aplica_a=datos.aplica_a,
        activa=True,
        version=1,
    )
    db.add(franja)
    db.flush()
    ahora = _instante_naive()
    db.add(
        HorarioFranja(
            franja_id=franja.id,
            desde=datos.desde,
            hasta=datos.hasta,
            vigente_desde=datos.vigente_desde,
            motivo=datos.motivo,
            registrado_por=usuario.id,
            registrado_en=ahora,
        )
    )
    db.flush()
    if datos.aplica_a in ("pacientes", "ambos"):
        _regenerar_intermedias(db, contrato, datos.vigente_desde)
    bitacora.registrar(
        db,
        usuario,
        "crear",
        tabla="franja",
        registro_id=franja.id,
        despues={"nombre": datos.nombre, "aplica_a": datos.aplica_a, "orden": orden},
    )
    return {"id": franja.id, "nombre": franja.nombre, "aplica_a": franja.aplica_a, "orden": orden}


def editar_franja(db: Session, usuario: UsuarioActual, franja_id: int, datos) -> dict:
    """Edita nombre, `aplica_a`, `orden` o `activa` de una franja normal. Valida
    traslape al reactivar o cambiar `aplica_a` y regenera intermedias. Exige `version`."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    franja = repositorio.bloquear_franja(db, franja_id)
    if franja is None:
        raise NoEncontrado("La franja no existe.")
    if franja.tipo != "normal":
        raise DatosInvalidos({"id": "Las franjas intermedias no se editan."})
    if franja.version != datos.version:
        raise Conflicto(
            "Otra persona cambió esta franja; recarga para ver sus cambios.",
            codigo=Codigos.CAMBIO_CONCURRENTE,
        )

    antes: dict = {}
    despues: dict = {"motivo": datos.motivo}
    era_pacientes = franja.aplica_a in ("pacientes", "ambos")
    cambia_intermedias = False

    if datos.nombre is not None and datos.nombre != franja.nombre:
        antes["nombre"] = franja.nombre
        despues["nombre"] = datos.nombre
        franja.nombre = datos.nombre
        if era_pacientes:
            cambia_intermedias = True
    if datos.aplica_a is not None and datos.aplica_a != franja.aplica_a:
        antes["aplica_a"] = franja.aplica_a
        despues["aplica_a"] = datos.aplica_a
        franja.aplica_a = datos.aplica_a
        cambia_intermedias = True
    if datos.orden is not None and datos.orden != franja.orden:
        antes["orden"] = franja.orden
        despues["orden"] = datos.orden
        franja.orden = datos.orden
        if era_pacientes or franja.aplica_a in ("pacientes", "ambos"):
            cambia_intermedias = True
    if datos.activa is not None and datos.activa != franja.activa:
        antes["activa"] = franja.activa
        despues["activa"] = datos.activa
        franja.activa = datos.activa
        cambia_intermedias = True

    contrato = repositorio.obtener_contrato_por_id(db, franja.contrato_id)
    hoy = fecha_hoy()
    if contrato is not None and franja.activa and ("activa" in antes or "aplica_a" in antes):
        horario = repositorio.horario_vigente(db, franja.id, hoy)
        if horario is not None:
            _validar_sin_traslape_horario(
                db, contrato, franja.aplica_a, horario.desde, horario.hasta, hoy, franja.id
            )

    db.flush()  # StaleDataError -> 409
    if cambia_intermedias and contrato is not None:
        _regenerar_intermedias(db, contrato, hoy)
    bitacora.registrar(
        db,
        usuario,
        "modificar",
        tabla="franja",
        registro_id=franja.id,
        antes=antes,
        despues=despues,
    )
    return {
        "id": franja.id,
        "nombre": franja.nombre,
        "aplica_a": franja.aplica_a,
        "orden": franja.orden,
        "activa": franja.activa,
        "version": franja.version,
    }


def registrar_horario(db: Session, usuario: UsuarioActual, franja_id: int, datos) -> dict:
    """Registra un horario nuevo de una franja normal desde una fecha. Valida no
    traslape (D3), unicidad `(franja_id, vigente_desde)` y periodo aprobado [API 6]."""
    exigir_permiso(usuario, PERMISO_EDITAR)
    franja = repositorio.obtener_franja(db, franja_id)
    if franja is None:
        raise NoEncontrado("La franja no existe.")
    if franja.tipo != "normal":
        raise DatosInvalidos({"id": "Las franjas intermedias no tienen horario propio."})
    dominio.exigir_horario_valido(datos.desde, datos.hasta)
    validar_fecha_no_en_periodo_aprobado(db, datos.vigente_desde)
    if repositorio.existe_horario_en(db, franja.id, datos.vigente_desde):
        raise Conflicto(
            "Ya existe un horario para esa fecha de vigencia.", codigo=Codigos.YA_EXISTE
        )
    contrato = repositorio.obtener_contrato_por_id(db, franja.contrato_id)
    _validar_sin_traslape_horario(
        db, contrato, franja.aplica_a, datos.desde, datos.hasta, datos.vigente_desde, franja.id
    )

    horario = HorarioFranja(
        franja_id=franja.id,
        desde=datos.desde,
        hasta=datos.hasta,
        vigente_desde=datos.vigente_desde,
        motivo=datos.motivo,
        registrado_por=usuario.id,
        registrado_en=_instante_naive(),
    )
    db.add(horario)
    db.flush()
    if franja.aplica_a in ("pacientes", "ambos"):
        hoy = fecha_hoy()
        fecha_ref = hoy if datos.vigente_desde > hoy else datos.vigente_desde
        _regenerar_intermedias(db, contrato, fecha_ref)
    bitacora.registrar(
        db,
        usuario,
        "crear",
        tabla="horario_franja",
        registro_id=horario.id,
        despues={
            "franja_id": franja.id,
            "desde": _hora(datos.desde),
            "hasta": _hora(datos.hasta),
            "vigente_desde": datos.vigente_desde.isoformat(),
            "motivo": datos.motivo,
        },
    )
    return {
        "id": horario.id,
        "franja_id": franja.id,
        "desde": _hora(datos.desde),
        "hasta": _hora(datos.hasta),
        "vigente_desde": datos.vigente_desde.isoformat(),
    }


def historial_reglas(db: Session, usuario: UsuarioActual, franja_id: int) -> dict:
    """Historial del corte y la ventana de dietas de una franja [API 6].
    Solo `nutricion` y `hoteleria`."""
    _exigir_familia(usuario, _FAMILIAS_REGLAS)
    franja = repositorio.obtener_franja(db, franja_id)
    if franja is None:
        raise NoEncontrado("La franja no existe.")
    reglas = repositorio.reglas_de_franja(db, franja_id)
    return {
        "elementos": [
            {
                "id": r.id,
                "antelacion_corte_min": r.antelacion_corte_min,
                "ventana_dietas_min": r.ventana_dietas_min,
                "vigente_desde": r.vigente_desde.isoformat(),
                "motivo": r.motivo,
            }
            for r in reglas
        ]
    }


def registrar_regla(db: Session, usuario: UsuarioActual, franja_id: int, datos) -> dict:
    """Registra el corte y la ventana de dietas de una franja normal de pacientes.
    Exige `franjas.reglas_editar` (líder de Nutrición, S-27). Valida periodo aprobado
    y unicidad `(franja_id, vigente_desde)` [API 6], [SUP S-27]."""
    exigir_permiso(usuario, PERMISO_REGLAS)
    franja = repositorio.obtener_franja(db, franja_id)
    if franja is None:
        raise NoEncontrado("La franja no existe.")
    if franja.tipo != "normal" or franja.aplica_a == "medicos":
        raise DatosInvalidos(
            {"id": "Las reglas de corte solo aplican a franjas normales de pacientes."}
        )
    validar_fecha_no_en_periodo_aprobado(db, datos.vigente_desde)
    if repositorio.existe_regla_en(db, franja_id, datos.vigente_desde):
        raise Conflicto("Ya hay una regla para esa fecha de vigencia.", codigo=Codigos.YA_EXISTE)

    regla = ReglaFranja(
        franja_id=franja_id,
        antelacion_corte_min=datos.antelacion_corte_min,
        ventana_dietas_min=datos.ventana_dietas_min,
        vigente_desde=datos.vigente_desde,
        motivo=datos.motivo,
        registrado_por=usuario.id,
        registrado_en=_instante_naive(),
    )
    db.add(regla)
    db.flush()
    bitacora.registrar(
        db,
        usuario,
        "crear",
        tabla="regla_franja",
        registro_id=regla.id,
        despues={
            "franja_id": franja_id,
            "antelacion_corte_min": datos.antelacion_corte_min,
            "ventana_dietas_min": datos.ventana_dietas_min,
            "vigente_desde": datos.vigente_desde.isoformat(),
            "motivo": datos.motivo,
        },
    )
    return {
        "id": regla.id,
        "franja_id": franja_id,
        "antelacion_corte_min": datos.antelacion_corte_min,
        "ventana_dietas_min": datos.ventana_dietas_min,
        "vigente_desde": datos.vigente_desde.isoformat(),
    }


def contrato_vigente_en_fecha(db: Session, fecha: date) -> dict | None:
    """Contrato vigente en `fecha` con sus vigencias presupuestales (solo lectura, P11)."""
    from decimal import Decimal

    from sqlalchemy import select

    from sgda.modulos.parametros.modelos import Contrato, VigenciaPresupuestal

    contrato = db.execute(
        select(Contrato)
        .where(Contrato.vigente_desde <= fecha, Contrato.vigente_hasta >= fecha)
        .order_by(Contrato.vigente_desde.desc(), Contrato.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if contrato is None:
        return None
    vigencias = db.execute(
        select(VigenciaPresupuestal)
        .where(VigenciaPresupuestal.contrato_id == contrato.id)
        .order_by(VigenciaPresupuestal.anio.asc())
    ).scalars()
    return {
        "contrato_id": contrato.id,
        "valor_total": Decimal(str(contrato.valor_total)),
        "vigencias": [(int(v.anio), Decimal(str(v.valor))) for v in vigencias],
    }

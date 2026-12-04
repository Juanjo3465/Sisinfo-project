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

from datetime import date

from sqlalchemy.orm import Session

from sgda.core import bitacora
from sgda.core.configuracion import Parametros, valor
from sgda.core.errores import Conflicto, DatosInvalidos, NoEncontrado
from sgda.core.paginacion import Pagina, paginar
from sgda.core.seguridad import UsuarioActual, exigir_permiso
from sgda.core.tiempo import ahora_utc, fecha_local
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
    MenuDieta,
    MenuFranja,
    Periodo,
    ReglaFranja,
    VigenciaPresupuestal,
)

PERMISO_EDITAR = "parametros.editar"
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


def _familia(usuario: UsuarioActual) -> str:
    return usuario.rol_base or usuario.rol


# --- Funciones públicas (sin transacción propia) --------------------------------


def periodo_de_fecha(db: Session, fecha: date) -> Periodo | None:
    """Periodo cuyo rango contiene `fecha`, o `None` si no hay ninguno."""
    return repositorio.periodo_de_fecha(db, fecha)


def estado_periodo_de_fecha(db: Session, fecha: date) -> str | None:
    """Estado del periodo de `fecha` (`abierto`/`cerrando`/`en_revision`/`aprobado`)
    o `None` si la fecha no cae en ningún periodo."""
    periodo = repositorio.periodo_de_fecha(db, fecha)
    return periodo.estado if periodo is not None else None


def validar_fecha_no_en_periodo_aprobado(db: Session, fecha: date) -> None:
    """Lanza 409 `periodo_aprobado` si `fecha` cae en un periodo aprobado. La usan
    las escrituras de P3–P9 y el gancho de B2, y las propias escrituras de P2
    (cambios de costo, incremento, impuesto, horario, regla)."""
    periodo = repositorio.periodo_de_fecha(db, fecha)
    estado = periodo.estado if periodo is not None else None
    descripcion = periodo.nombre if periodo is not None else "del día"
    dominio.exigir_fecha_no_en_periodo_aprobado(estado, descripcion)


def cambiar_estado_periodo(
    db: Session,
    periodo_id: int,
    de_estado: str,
    a_estado: str,
    usuario_id: int,
    justificacion: str | None = None,
) -> Periodo:
    """Transición de estado de un periodo, con bloqueo y registro en `cambio_periodo`.
    La usa `cierre` (P9) para `abierto→cerrando→en_revision→aprobado`. Corre dentro
    de la transacción del caso de uso del que llama (no abre una nueva)."""
    periodo = repositorio.bloquear_periodo(db, periodo_id)
    if periodo is None:
        raise NoEncontrado("El periodo no existe.")
    if periodo.estado != de_estado:
        raise Conflicto(
            f"El periodo {periodo.nombre} ya no está en estado «{de_estado}» "
            f"(ahora es «{periodo.estado}»).",
            codigo="cambio_concurrente",
        )
    if a_estado not in dominio.ESTADOS_PERIODO:
        raise DatosInvalidos({"estado": f"Estado no válido: {a_estado}."})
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
    reciben solo nombre, fechas y estado [API 6].

    Lectura abierta a cualquier usuario autenticado (no hay un permiso nombrado para
    consultar periodos en el catálogo de B1): la protección es la sesión válida y el
    alcance de datos (reducido fuera de hotelería)."""
    consulta = repositorio.consulta_periodos(db, filtros.estado, filtros.desde, filtros.hasta)
    pagina: Pagina[Periodo] = paginar(db, consulta, filtros)
    reducido = _familia(usuario) != "hoteleria"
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
    vigente para el rango, lo crea en estado `abierto` y registra `cambio_periodo` y
    bitácora [API 6], [MD 6]."""
    exigir_permiso(usuario, PERMISO_EDITAR)

    traslape = repositorio.periodos_que_traslapan(db, datos.desde, datos.hasta)
    if traslape is not None:
        raise Conflicto(
            f"El periodo se traslapa con «{traslape.nombre}» "
            f"({traslape.desde.isoformat()} a {traslape.hasta.isoformat()}).",
            codigo="ya_existe",
        )

    # El periodo pertenece al contrato vigente al inicio del rango (o al más reciente).
    contrato = repositorio.contrato_vigente_en(
        db, datos.desde
    ) or repositorio.contrato_mas_reciente(db)
    if contrato is None:
        raise Conflicto(
            "No hay un contrato registrado para asociar el periodo; crea el contrato primero.",
            codigo="ya_existe",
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
    vigencias presupuestales [API 6]."""
    hoy = fecha_hoy()
    contrato = repositorio.contrato_vigente_en(db, hoy) or repositorio.contrato_mas_reciente(db)
    if contrato is None:
        raise NoEncontrado("No hay un contrato registrado.")
    return _contrato_a_dict(db, contrato, hoy)


def listar_contratos(db: Session, usuario: UsuarioActual) -> dict:
    """Lista de contratos (anteriores, vigente, siguiente) [API 6]."""
    hoy = fecha_hoy()
    contratos = repositorio.listar_contratos(db)
    return {"elementos": [_contrato_a_dict(db, c, hoy) for c in contratos]}


def crear_contrato(db: Session, usuario: UsuarioActual, datos: ContratoNuevo) -> dict:
    """Crea un contrato nuevo y sus vigencias; con `copiar_de`, copia del contrato
    origen el catálogo, costos, franjas, horarios, reglas e impuestos (D1) [API 6]."""
    exigir_permiso(usuario, PERMISO_EDITAR)

    traslape = repositorio.contratos_que_traslapan(db, datos.vigente_desde, datos.vigente_hasta)
    if traslape is not None:
        raise Conflicto(
            f"La vigencia se traslapa con el contrato «{traslape.nombre}» "
            f"({traslape.vigente_desde.isoformat()} a {traslape.vigente_hasta.isoformat()}).",
            codigo="ya_existe",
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

    # Franjas: se copian primero para poder mapear ids viejos -> nuevos en costos.
    mapa_franjas: dict[int, int] = {}
    franjas_origen = repositorio.franjas_de_contrato(db, origen_id)
    # Primero las normales (para que las intermedias puedan referenciar sus vecinas).
    for f in [x for x in franjas_origen if x.tipo == "normal"]:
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
        if regla is not None and f.aplica_a == "pacientes":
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

    # Catálogo vigente y sus costos vigentes al cierre del origen.
    for item in repositorio.items_vigentes_en(db, origen_id, fecha_costos):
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

    # Impuestos vigentes por concepto.
    for imp in repositorio.impuestos_vigentes(db, fecha_costos):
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
            codigo="cambio_concurrente",
        )

    antes: dict = {}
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
                codigo="ya_existe",
            )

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
            antes[campo] = str(getattr(contrato, campo))
            setattr(contrato, campo, valor_nuevo)

    if datos.vigencias is not None:
        repositorio.reemplazar_vigencias(db, contrato.id, datos.vigencias)
        antes["vigencias"] = "reemplazadas"

    db.flush()  # StaleDataError -> 409 cambio_concurrente
    bitacora.registrar(
        db,
        usuario,
        "modificar",
        tabla="contrato",
        registro_id=contrato.id,
        antes=antes,
        despues={"motivo": datos.motivo},
    )
    return _contrato_a_dict(db, contrato, hoy)

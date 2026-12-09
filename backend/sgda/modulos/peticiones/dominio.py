"""Reglas puras de peticiones extra [MD 2.5], [API 8], [LT 14].

Reciben datos ya leídos (dataclasses inmutables) y devuelven un resultado o lanzan
un error de dominio. No importan SQLAlchemy ni FastAPI: se prueban sin base de datos.

Instantes siempre en UTC con zona; la fecha de servicio y los mensajes en hora de
Bogotá con `core.tiempo` [MD 1]. Las franjas del día son intervalos semiabiertos
`[inicio, fin)` que, entre normales e intermedias, cubren `[00:00, 24:00)` (CL-05).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sgda.core.errores import Codigos, Conflicto, DatosInvalidos
from sgda.core.tiempo import ZONA_LOCAL, a_local, fecha_local

ENTREGA_AHORA = "ahora"
ENTREGA_FRANJA = "franja"
ENTREGA_HORA = "hora"

FRANJA_NORMAL = "normal"
FRANJA_INTERMEDIA = "intermedia"

CATEGORIA_DIETA = "dieta"
CATEGORIA_ADICIONAL = "adicional"
CATEGORIA_MENU_MEDICO = "menu_medico"

ESTADO_REGISTRADA = "registrada"
ESTADO_ENVIADA = "enviada"
ESTADO_CANCELADA = "cancelada"

# Estados en los que la petición ya no admite cambios ni cancelación (CL-14).
_MENSAJE_ESTADO_FINAL = {
    "cancelada": "La petición ya está cancelada.",
    "no_elaborada": "La petición está marcada como no elaborada.",
    "no_entregada": "La petición está marcada como no entregada.",
}

# Estados de una dieta de la lista que cuentan como «ya enviada» (exigen justificación y
# marcan `cambio_dieta_enviada`) [API 8], [SUP S-30]: `enviada` y `no_entregada` (salió
# de cocina aunque no llegó). `no_elaborada` NO cuenta: no se preparó ni se envió. Se
# calcula aquí, no con el booleano `dieta_ya_enviada` de P3 (que cuenta `no_elaborada`).
ESTADOS_DIETA_ENVIADA = frozenset({"enviada", "no_entregada"})
# Estados de dietas u observaciones de la lista que ya no se reemplazan ni cancelan.
ESTADOS_LISTA_INACTIVOS = frozenset({"cancelada", "reemplazada"})

# `motivo_cancelacion` [MD 8]: la cancela quien la pidió, la reemplaza un cambio de dieta
# o la cancela P9 al resolver una novedad.
MOTIVO_USUARIO = "usuario"
MOTIVO_CAMBIO_DE_DIETA = "cambio_de_dieta"
MOTIVO_NOVEDAD = "novedad"

# Periodo que P9 está cerrando: no admite cargas de contingencia (igual que P3).
PERIODO_CERRANDO = "cerrando"


# --- Datos de entrada ----------------------------------------------------------------


@dataclass(frozen=True)
class FranjaDelDia:
    """Franja de pacientes de un día con sus instantes en UTC."""

    id: int
    nombre: str
    tipo: str  # normal | intermedia
    inicio: datetime
    fin: datetime
    corte: datetime | None = None  # solo normales con regla vigente
    ventana_dietas_hasta: datetime | None = None


@dataclass(frozen=True)
class ProductoCatalogo:
    """Ítem del catálogo que se pide (adicional o dieta)."""

    id: int
    nombre: str
    categoria: str  # dieta | adicional | menu_medico
    cantidad_maxima: int | None
    sin_servicio: bool
    franjas_normales: frozenset[int]  # `menu_franja`


@dataclass(frozen=True)
class EntregaResuelta:
    hora_entrega: datetime
    franja: FranjaDelDia


@dataclass(frozen=True)
class EstadoPeticion:
    """Lo que hace falta de una petición para decidir si se modifica o cancela.

    `mensaje_envio`: texto ya armado con `mensaje_conflicto` (quién y hora local) para
    el 409 `ya_enviado`; lo arma el servicio, que es quien puede leer el envío.
    """

    estado: str
    entrega_tipo: str
    editable_hasta: datetime | None
    mensaje_envio: str | None = None
    es_dieta: bool = False


@dataclass(frozen=True)
class DietaDeLista:
    id: int
    nombre: str
    registro: int
    estado: str


@dataclass(frozen=True)
class ObservacionDeLista:
    id: int
    producto: str
    estado: str


@dataclass(frozen=True)
class PeticionDeFranja:
    id: int
    producto: str
    es_dieta: bool
    estado: str


@dataclass(frozen=True)
class ResumenDietasFranja:
    """Lo que el paciente tiene en la franja antes de pedir una dieta (S-30: varios registros)."""

    dietas: tuple[DietaDeLista, ...] = ()
    observaciones: tuple[ObservacionDeLista, ...] = ()
    peticiones: tuple[PeticionDeFranja, ...] = ()


@dataclass(frozen=True)
class ResultadoEfectosDieta:
    """Formato unificado de `efectos` del 409 `requiere_confirmacion` [guía P4 §7.6]."""

    dietas_reemplazadas: tuple[DietaDeLista, ...]
    observaciones_canceladas: tuple[ObservacionDeLista, ...]
    peticiones_canceladas: tuple[PeticionDeFranja, ...]
    dieta_ya_enviada: bool

    @property
    def hay_efectos(self) -> bool:
        return bool(
            self.dietas_reemplazadas or self.observaciones_canceladas or self.peticiones_canceladas
        )

    def a_dict(self) -> dict:
        return {
            "dietas_reemplazadas": [
                {"id": d.id, "dieta": d.nombre, "registro": d.registro}
                for d in self.dietas_reemplazadas
            ],
            "observaciones_canceladas": [
                {"id": o.id, "producto": o.producto} for o in self.observaciones_canceladas
            ],
            "peticiones_canceladas": [
                {"id": p.id, "producto": p.producto} for p in self.peticiones_canceladas
            ],
            "dieta_ya_enviada": self.dieta_ya_enviada,
        }


# --- Franjas del día -------------------------------------------------------------------


def _instante(fecha: date, hhmm: str) -> datetime:
    hora = time.fromisoformat(hhmm)
    return datetime.combine(fecha, hora, tzinfo=ZONA_LOCAL).astimezone(UTC)


def franjas_desde_parametros(datos: Iterable[dict], fecha: date) -> list[FranjaDelDia]:
    """Convierte la salida de `parametros.obtener_franjas_del_dia` (horas locales "HH:MM")
    en franjas de pacientes con instantes UTC.

    - Descarta las franjas de médicos y las inactivas.
    - Una franja cuyo fin no es posterior a su inicio termina al día siguiente; la
      intermedia del final del día (P2 la cierra en "23:59") termina a las 24:00, para
      que el día quede cubierto sin huecos (CL-05).
    - El corte queda antes del inicio y la ventana de dietas no antes del fin.
    """
    franjas: list[FranjaDelDia] = []
    for d in datos:
        if d.get("aplica_a") == "medicos" or d.get("activa") is False:
            continue
        inicio = _instante(fecha, d["desde"])
        cierra_el_dia = d["tipo"] == FRANJA_INTERMEDIA and d.get("siguiente") is None
        if cierra_el_dia:
            fin = _instante(fecha + timedelta(days=1), "00:00")
        else:
            fin = _instante(fecha, d["hasta"])
            if fin <= inicio:
                fin += timedelta(days=1)
        corte = _instante(fecha, d["corte"]) if d.get("corte") else None
        if corte is not None and corte > inicio:
            corte -= timedelta(days=1)
        ventana = (
            _instante(fecha, d["ventana_dietas_hasta"]) if d.get("ventana_dietas_hasta") else None
        )
        if ventana is not None and ventana < fin:
            ventana += timedelta(days=1)
        franjas.append(FranjaDelDia(d["id"], d["nombre"], d["tipo"], inicio, fin, corte, ventana))
    return sorted(franjas, key=lambda f: f.inicio)


def _utc(instante: datetime) -> datetime:
    return instante.replace(tzinfo=UTC) if instante.tzinfo is None else instante.astimezone(UTC)


def validar_datos_de_entrega(
    entrega_tipo: str, franja_id: int | None, hora_entrega: datetime | None
) -> None:
    """Coherencia de `entrega_tipo` con `franja_id` / `hora_entrega` [API 8], con el campo
    exacto en el 400 (un validador de modelo de Pydantic lo reportaría como `body`)."""
    campos: dict[str, str] = {}
    if entrega_tipo == ENTREGA_FRANJA and franja_id is None:
        campos["franja_id"] = "Elige la franja de entrega."
    if entrega_tipo == ENTREGA_HORA and hora_entrega is None:
        campos["hora_entrega"] = "Elige la hora de entrega."
    if entrega_tipo != ENTREGA_FRANJA and franja_id is not None:
        campos["franja_id"] = "Solo se indica con entrega en una franja."
    if entrega_tipo != ENTREGA_HORA and hora_entrega is not None:
        campos["hora_entrega"] = "Solo se indica con entrega a una hora."
    if campos:
        raise DatosInvalidos(campos)


def fecha_de_consulta(entrega_tipo: str, ahora: datetime, hora_pedida: datetime | None) -> date:
    """Fecha local (Bogotá) cuyas franjas se consultan (CL-01): la de la hora pedida o la
    de hoy. Nunca `.date()` de un instante UTC."""
    if entrega_tipo == ENTREGA_HORA and hora_pedida is not None:
        return fecha_local(hora_pedida)
    return fecha_local(ahora)


def franja_que_contiene(
    franjas: Sequence[FranjaDelDia], instante: datetime, campo: str = "hora_entrega"
) -> FranjaDelDia:
    """Franja (normal o intermedia) con `inicio <= instante < fin` (CL-05)."""
    instante = _utc(instante)
    for franja in franjas:
        if franja.inicio <= instante < franja.fin:
            return franja
    raise DatosInvalidos({campo: "No hay una franja de pacientes para esa hora."})


def resolver_entrega_y_franja(
    entrega_tipo: str,
    ahora: datetime,
    franjas: Sequence[FranjaDelDia],
    franja_id: int | None = None,
    hora_pedida: datetime | None = None,
    es_dieta: bool = False,
) -> EntregaResuelta:
    """Hora de entrega y franja de la petición (CL-01 a CL-05, D2).

    - `ahora`: la hora de registro; franja la que la contiene.
    - `hora`: la pedida (400 si ya pasó); franja la que la contiene.
    - `franja`: adicionales exigen que la franja no haya empezado (inicio = entrega);
      dietas aceptan una franja ya empezada o terminada (su ventana la valida
      `validar_ventana_dieta`): entrega `max(inicio, ahora)` y se conserva la franja
      elegida aunque la entrega quede después de su fin (D2).
    """
    ahora = _utc(ahora)
    if entrega_tipo == ENTREGA_AHORA:
        return EntregaResuelta(ahora, franja_que_contiene(franjas, ahora, campo="entrega_tipo"))

    if entrega_tipo == ENTREGA_HORA:
        if hora_pedida is None:
            raise DatosInvalidos({"hora_entrega": "Elige la hora de entrega."})
        hora = _utc(hora_pedida)
        if hora < ahora:
            raise DatosInvalidos({"hora_entrega": "La hora de entrega ya pasó."})
        return EntregaResuelta(hora, franja_que_contiene(franjas, hora))

    if entrega_tipo != ENTREGA_FRANJA:
        raise DatosInvalidos({"entrega_tipo": "Tipo de entrega no válido."})
    elegida = next((f for f in franjas if f.id == franja_id), None)
    if elegida is None:
        raise DatosInvalidos({"franja_id": "La franja no existe para ese día."})
    if es_dieta:
        return EntregaResuelta(max(elegida.inicio, ahora), elegida)
    if elegida.fin <= ahora:
        raise DatosInvalidos({"franja_id": "La franja ya terminó."})
    if elegida.inicio <= ahora:
        raise DatosInvalidos(
            {"franja_id": "La franja ya empezó: elige «Ahora» o una hora de entrega."}
        )
    return EntregaResuelta(elegida.inicio, elegida)


# --- Producto, cantidad y ventana de dietas --------------------------------------------


def adicional_se_ofrece_en(producto: ProductoCatalogo, franja: FranjaDelDia) -> bool:
    """S-43 (provisional): un adicional vigente se ofrece en cualquier franja, normal o
    intermedia. P2 no asigna franjas a los adicionales (sin `menu_franja`), aunque
    [MD 6] y [API 8] los limitan en las normales a los ofrecidos en ellas.

    Si el hospital confirma la restricción por franja, aquí va
    `franja.tipo == FRANJA_INTERMEDIA or franja.id in producto.franjas_normales`
    y el servicio debe llenar `franjas_normales` desde P2.
    """
    return True


def validar_producto_y_cantidad(
    producto: ProductoCatalogo, franja: FranjaDelDia, cantidad: int
) -> bool:
    """Valida el ítem pedido para la franja y la cantidad (CL-06, CL-07, D5).

    Devuelve `es_dieta`.
    """
    if producto.categoria == CATEGORIA_MENU_MEDICO:
        raise DatosInvalidos(
            {"menu_dieta_id": "Los menús de médicos no se piden como petición extra."}
        )
    if producto.categoria == CATEGORIA_DIETA:
        if producto.sin_servicio:  # D5
            raise DatosInvalidos(
                {
                    "menu_dieta_id": "Para suspender la dieta usa Cancelar dieta o la lista "
                    "de Nutrición."
                }
            )
        if franja.tipo != FRANJA_NORMAL:
            raise DatosInvalidos(
                {"menu_dieta_id": "Las dietas solo se piden para una franja normal."}
            )
        if franja.id not in producto.franjas_normales:
            raise DatosInvalidos(
                {"menu_dieta_id": f"{producto.nombre} no se sirve en {franja.nombre.lower()}."}
            )
        if cantidad != 1:
            raise DatosInvalidos({"cantidad": "Una dieta se pide de a una."})
        return True

    if not adicional_se_ofrece_en(producto, franja):
        raise DatosInvalidos(
            {"menu_dieta_id": f"{producto.nombre} no se ofrece en {franja.nombre.lower()}."}
        )
    if producto.cantidad_maxima is not None and cantidad > producto.cantidad_maxima:
        raise DatosInvalidos({"cantidad": f"Máximo {producto.cantidad_maxima} por petición."})
    return False


def _hora_local(instante: datetime) -> str:
    return a_local(instante).strftime("%H:%M")


def validar_ventana_dieta(ahora: datetime, franja: FranjaDelDia) -> None:
    """Una dieta se pide desde el corte hasta el fin de la franja más su ventana (CL-08,
    S-24). Los extremos se admiten."""
    if franja.corte is None or franja.ventana_dietas_hasta is None:
        raise DatosInvalidos({"franja_id": "Esta franja no admite cambios de dieta."})
    ahora = _utc(ahora)
    if ahora < franja.corte:
        raise Conflicto(
            "Antes del corte el cambio se hace en la lista.", codigo=Codigos.ANTES_DEL_CORTE
        )
    if ahora > franja.ventana_dietas_hasta:
        raise Conflicto(
            f"{franja.nombre} admite cambios de dieta hasta las "
            f"{_hora_local(franja.ventana_dietas_hasta)}.",
            codigo=Codigos.FUERA_DE_VENTANA,
        )


def calcular_editable_hasta(
    entrega_tipo: str,
    hora_entrega: datetime,
    antelacion_min: int,
    ahora: datetime,
    es_dieta: bool = False,
) -> datetime | None:
    """Hora de entrega menos la antelación (S-16); vacío en «Ahora» (CL-15).

    En una dieta sin margen (`entrega - antelación <= ahora`) queda vacío (D2). En un
    adicional se guarda aunque ya haya pasado: la petición queda registrada pero no se
    puede editar ni cancelar (CL-13).
    """
    if entrega_tipo == ENTREGA_AHORA:
        return None
    limite = _utc(hora_entrega) - timedelta(minutes=antelacion_min)
    if es_dieta and limite <= _utc(ahora):
        return None
    return limite


# --- Modificar y cancelar ----------------------------------------------------------------


def _validar_estado_editable(peticion: EstadoPeticion) -> None:
    if peticion.estado == ESTADO_ENVIADA:
        raise Conflicto(
            peticion.mensaje_envio or "La petición ya fue enviada.", codigo=Codigos.YA_ENVIADO
        )
    if peticion.estado in _MENSAJE_ESTADO_FINAL:
        raise Conflicto(
            _MENSAJE_ESTADO_FINAL[peticion.estado], codigo=Codigos.OPERACION_NO_PERMITIDA
        )


def _vencida(peticion: EstadoPeticion, ahora: datetime) -> bool:
    return peticion.editable_hasta is None or _utc(ahora) > _utc(peticion.editable_hasta)


def puede_modificar(peticion: EstadoPeticion, ahora: datetime) -> bool:
    """¿Se puede editar ahora? Registrada, no «Ahora» y dentro de `editable_hasta` (CL-14,
    CL-15). Es el booleano que el servidor manda a la UI (M-4): la UI no decide con el reloj
    del navegador, y el `PATCH` igual revalida con `validar_puede_modificar`."""
    if peticion.estado != ESTADO_REGISTRADA:
        return False
    if peticion.entrega_tipo == ENTREGA_AHORA:
        return False
    return not _vencida(peticion, ahora)


def validar_puede_modificar(peticion: EstadoPeticion, ahora: datetime) -> None:
    """Se modifica hasta `editable_hasta` (inclusive); una «Ahora» nunca (CL-14, CL-15)."""
    _validar_estado_editable(peticion)
    if peticion.entrega_tipo == ENTREGA_AHORA:
        raise Conflicto("Una petición «Ahora» no se modifica.", codigo=Codigos.EDICION_VENCIDA)
    if _vencida(peticion, ahora):
        raise Conflicto(
            "Ya pasó la hora límite para modificar la petición.", codigo=Codigos.EDICION_VENCIDA
        )


def puede_cancelar(peticion: EstadoPeticion, ahora: datetime) -> bool:
    """Regla única de cancelación (D1, S-42, S-44): una petición de dieta no se cancela
    (S-44, ver `validar_puede_cancelar`); una «Ahora» se cancela mientras siga registrada
    (no salió de cocina); las demás, hasta su `editable_hasta`.

    Para bloquear también la cancelación de «Ahora», basta devolver `False` en ese caso.
    """
    if peticion.es_dieta:
        return False
    if peticion.estado != ESTADO_REGISTRADA:
        return False
    if peticion.entrega_tipo == ENTREGA_AHORA:
        return True
    return not _vencida(peticion, ahora)


def validar_puede_cancelar(peticion: EstadoPeticion, ahora: datetime) -> None:
    """409 `ya_enviado`, `operacion_no_permitida` o `edicion_vencida` (CL-14, CL-15, D1).

    Provisional (S-44; S-13 es otro caso): una petición de dieta NO se cancela
    directamente, porque la dieta se reemplazó en la lista
    y cancelarla sin restaurarla dejaría al paciente sin dieta activa en la franja. El
    cambio se hace en la lista o pidiendo otra dieta. Cuando el cliente confirme la regla
    (si cancelar debe restaurar la dieta anterior), se ajusta en esta única función."""
    if peticion.es_dieta:
        raise Conflicto(
            "Una petición de dieta no se cancela aquí: cambia la dieta en la lista o pide "
            "otra dieta para esa franja.",
            codigo=Codigos.OPERACION_NO_PERMITIDA,
        )
    _validar_estado_editable(peticion)
    if not puede_cancelar(peticion, ahora):
        raise Conflicto(
            "Ya pasó la hora límite para cancelar la petición.", codigo=Codigos.EDICION_VENCIDA
        )


# --- Alcance y umbral --------------------------------------------------------------------


def validar_alcance_rol(
    rol_base: str | None, ahora_local: datetime, producto: ProductoCatalogo
) -> None:
    """S-20: Enfermería registra peticiones extra igual que Nutrición, a cualquier hora y
    de cualquier producto. Si el hospital aplica el contrato (Enfermería solo de 19:00 a
    21:00 y solo refrigerio reforzado), la restricción va aquí y en ningún otro lugar.
    El permiso (`peticiones.registrar`) se exige antes, en el servicio.

    Firma: la guía P4 (T1) la describe como `validar_alcance_rol(usuario, ...)`, pero aquí
    recibe `rol_base: str` para que `dominio.py` siga puro (sin importar `UsuarioActual` de
    `core.seguridad`); el servicio pasa `usuario.rol_base`. Los parámetros `ahora_local` y
    `producto` hoy no se usan: quedan reservados para reactivar la restricción horaria y por
    producto en este único lugar sin cambiar la firma (de ahí `# noqa` de argumentos sin
    uso si el linter lo pidiera)."""
    return None


def supera_umbral_muchas_peticiones(productos_distintos: int, umbral: int) -> bool:
    """S-14: solo al llegar exactamente al umbral de productos distintos, para avisar una
    sola vez (el 4.º producto no repite el aviso) (CL-16)."""
    return productos_distintos == umbral


def novedad_muchas_peticiones(es_dieta: bool, productos_distintos: int, umbral: int) -> bool:
    """`novedad_creada` de la respuesta: una petición de dieta no cuenta en S-14 (CL-16)."""
    return not es_dieta and supera_umbral_muchas_peticiones(productos_distintos, umbral)


# --- Petición de dieta: efectos y confirmación -------------------------------------------


def calcular_efectos_dieta(resumen: ResumenDietasFranja) -> ResultadoEfectosDieta:
    """Lo que reemplaza y cancela pedir una dieta (CL-09, S-30).

    Reemplaza todas las dietas activas de la lista (todos sus registros), cancela las
    observaciones aún programadas y las demás peticiones activas del paciente en la
    franja. Si ya hay otra petición de dieta activa → 409 `cambio_dieta_repetido`.
    """
    if any(p.es_dieta and p.estado != ESTADO_CANCELADA for p in resumen.peticiones):
        raise Conflicto(
            "Ya hay un cambio de dieta para el paciente en esa franja.",
            codigo=Codigos.CAMBIO_DIETA_REPETIDO,
        )
    dietas = tuple(
        sorted(
            (d for d in resumen.dietas if d.estado not in ESTADOS_LISTA_INACTIVOS),
            key=lambda d: d.registro,
        )
    )
    observaciones = tuple(o for o in resumen.observaciones if o.estado == "programada")
    peticiones = tuple(p for p in resumen.peticiones if p.estado == ESTADO_REGISTRADA)
    return ResultadoEfectosDieta(
        dietas_reemplazadas=dietas,
        observaciones_canceladas=observaciones,
        peticiones_canceladas=peticiones,
        dieta_ya_enviada=any(d.estado in ESTADOS_DIETA_ENVIADA for d in dietas),
    )


def exigir_confirmacion_dieta(
    efectos: ResultadoEfectosDieta,
    *,
    confirmar: bool,
    justificacion: str | None,
    nombre_dieta: str,
    nombre_franja: str,
) -> None:
    """Sin `confirmar` y con efectos → 409 `requiere_confirmacion` (D4: sin efectos se
    registra directo). Si una dieta de la lista ya salió, `justificacion` es obligatoria."""
    if efectos.hay_efectos and not confirmar:
        raise Conflicto(
            f"Pedir {nombre_dieta} para {nombre_franja.lower()} reemplaza la dieta de la lista "
            "y cancela lo siguiente.",
            codigo=Codigos.REQUIERE_CONFIRMACION,
            efectos=efectos.a_dict(),
        )
    if efectos.dieta_ya_enviada and not (justificacion or "").strip():
        raise DatosInvalidos(
            {"justificacion": "La dieta de la lista ya se envió: escribe la justificación."}
        )


# --- Envío y marcas (servicios para P5 y P9) ---------------------------------------------

MARCAS_ENTREGA = {"no_elaborada": ESTADO_REGISTRADA, "no_entregada": ESTADO_ENVIADA}


def validar_puede_enviarse(peticion: EstadoPeticion) -> None:
    """Solo una petición `registrada` se envía; ya enviada → 409 `ya_enviado`."""
    _validar_estado_editable(peticion)


def validar_cancelacion_por_novedad(peticion: EstadoPeticion) -> None:
    """Al resolver una novedad se cancela mientras siga `registrada`, sin mirar
    `editable_hasta` (lo decide quien resuelve la novedad)."""
    _validar_estado_editable(peticion)


def validar_marca_entrega(estado_actual: str, marca: str, justificacion: str | None) -> None:
    """[API 9]: `no_elaborada` solo desde `registrada`; `no_entregada` solo desde `enviada`;
    siempre con justificación."""
    if marca not in MARCAS_ENTREGA:
        raise DatosInvalidos({"estado": "Marca no válida."})
    if not (justificacion or "").strip():
        raise DatosInvalidos({"justificacion": "Escribe la justificación."})
    if estado_actual != MARCAS_ENTREGA[marca]:
        raise Conflicto(
            f"No se puede marcar como {marca.replace('_', ' ')} una petición {estado_actual}.",
            codigo=Codigos.OPERACION_NO_PERMITIDA,
        )

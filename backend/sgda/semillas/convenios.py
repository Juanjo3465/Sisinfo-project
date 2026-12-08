"""Semillas de `convenios` (P6): festivos oficiales de Colombia 2026–2027 (S-07),
especialidades médicas (`servicio_medico`, S-12) y convenios sintéticos del mes del
prototipo para desbloquear pruebas de P7 [LT 13.6], [SUP S-07, S-12], [guía P6 T4].

Idempotente: correr `python -m sgda.semillas --grupo convenios` dos veces no duplica nada.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from sgda.core.tiempo import ahora_utc
from sgda.modulos.convenios.modelos import (
    CambioConvenio,
    Convenio,
    CupoComida,
    FechaEspecial,
    Festivo,
    Medico,
    ServicioMedico,
)
from sgda.modulos.parametros import servicio as parametros_servicio
from sgda.semillas import ID_SISTEMA, Contexto, crear_si_falta, registrar_grupo

# Mes del prototipo (inicio del contrato 2026-2030).
MES_PROTOTIPO = date(2026, 12, 1)

# Festivos oficiales de Colombia (Ley 51 de 1983 / Ley Emiliani) 2026 y 2027 [SUP S-07].
FESTIVOS_COLOMBIA: tuple[tuple[date, str], ...] = (
    # --- 2026 (Domingo de Pascua: 5 de abril) ---
    (date(2026, 1, 1), "Año Nuevo"),
    (date(2026, 1, 12), "Día de los Reyes Magos"),
    (date(2026, 3, 23), "Día de San José"),
    (date(2026, 4, 2), "Jueves Santo"),
    (date(2026, 4, 3), "Viernes Santo"),
    (date(2026, 5, 1), "Día del Trabajo"),
    (date(2026, 5, 18), "Ascensión del Señor"),
    (date(2026, 6, 8), "Corpus Christi"),
    (date(2026, 6, 15), "Sagrado Corazón de Jesús"),
    (date(2026, 6, 29), "San Pedro y San Pablo"),
    (date(2026, 7, 20), "Día de la Independencia"),
    (date(2026, 8, 7), "Batalla de Boyacá"),
    (date(2026, 8, 17), "Asunción de la Virgen"),
    (date(2026, 10, 12), "Día de la Raza"),
    (date(2026, 11, 2), "Día de Todos los Santos"),
    (date(2026, 11, 16), "Independencia de Cartagena"),
    (date(2026, 12, 8), "Inmaculada Concepción"),
    (date(2026, 12, 25), "Navidad"),
    # --- 2027 (Domingo de Pascua: 28 de marzo) ---
    (date(2027, 1, 1), "Año Nuevo"),
    (date(2027, 1, 11), "Día de los Reyes Magos"),
    (date(2027, 3, 22), "Día de San José"),
    (date(2027, 3, 25), "Jueves Santo"),
    (date(2027, 3, 26), "Viernes Santo"),
    (date(2027, 5, 1), "Día del Trabajo"),
    (date(2027, 5, 10), "Ascensión del Señor"),
    (date(2027, 5, 31), "Corpus Christi"),
    (date(2027, 6, 7), "Sagrado Corazón de Jesús"),
    (date(2027, 7, 5), "San Pedro y San Pablo"),
    (date(2027, 7, 20), "Día de la Independencia"),
    (date(2027, 8, 7), "Batalla de Boyacá"),
    (date(2027, 8, 16), "Asunción de la Virgen"),
    (date(2027, 10, 18), "Día de la Raza"),
    (date(2027, 11, 1), "Día de Todos los Santos"),
    (date(2027, 11, 15), "Independencia de Cartagena"),
    (date(2027, 12, 8), "Inmaculada Concepción"),
    (date(2027, 12, 25), "Navidad"),
)

# Catálogo independiente de especialidades médicas (S-12).
SERVICIOS_MEDICOS: tuple[str, ...] = (
    "ENDOCRINOLOGÍA",
    "PEDIATRÍA",
    "CIRUGÍA GENERAL",
    "MEDICINA INTERNA",
    "GINECOLOGÍA Y OBSTETRICIA",
    "ORTOPEDIA",
)

# Convenios sintéticos del mes del prototipo (solo datos ficticios, Ley 1581 de 2012).
# Incluye: normal vigente + fechas especiales, vegetariano, cupo bajo (P7 sobre_limite),
# normal con fin de semana, y terminado (P7 sin_convenio).
_CONVENIOS_DEMO: tuple[dict, ...] = (
    {
        "documento": "0010987654",
        "nombre_completo": "CARLOS ALBERTO GÓMEZ",
        "servicio": "ENDOCRINOLOGÍA",
        "tipo_menu": "normal",
        "estado": "vigente",
        "observaciones": "Turno diurno con festivo",
        "cupos": {"desayuno": 20, "almuerzo": 20, "cena": 10},
        "fechas_especiales": (date(2026, 12, 5), date(2026, 12, 8)),
    },
    {
        "documento": "1020304050",
        "nombre_completo": "LAURA PATRICIA DÍAZ",
        "servicio": "PEDIATRÍA",
        "tipo_menu": "vegetariano",
        "estado": "vigente",
        "observaciones": "Menú vegetariano",
        "cupos": {"desayuno": 15, "almuerzo": 20, "refrigerio": 8},
        "fechas_especiales": (),
    },
    {
        "documento": "1030405060",
        "nombre_completo": "ANDRÉS FELIPE RAMOS",
        "servicio": "MEDICINA INTERNA",
        "tipo_menu": "normal",
        "estado": "vigente",
        "observaciones": "Rotación corta (cupo bajo para pruebas P7)",
        "cupos": {"almuerzo": 2, "cena": 1},
        "fechas_especiales": (),
    },
    {
        "documento": "1040506070",
        "nombre_completo": "SOFÍA ALEJANDRA VEGA",
        "servicio": "CIRUGÍA GENERAL",
        "tipo_menu": "normal",
        "estado": "vigente",
        "observaciones": "Turnos de fin de semana",
        "cupos": {"desayuno": 10, "almuerzo": 20},
        "fechas_especiales": (date(2026, 12, 12), date(2026, 12, 13)),
    },
    {
        "documento": "1050607080",
        "nombre_completo": "DIEGO FERNANDO RUIZ",
        "servicio": "ORTOPEDIA",
        "tipo_menu": "normal",
        "estado": "terminado",
        "observaciones": "Finalizó rotación anticipadamente",
        "cupos": {"almuerzo": 10},
        "fechas_especiales": (),
    },
)


def _franjas_medicos(db: Session) -> dict[str, int]:
    import calendar

    from sgda.modulos.convenios import dominio

    ultimo = date(
        MES_PROTOTIPO.year,
        MES_PROTOTIPO.month,
        calendar.monthrange(MES_PROTOTIPO.year, MES_PROTOTIPO.month)[1],
    )
    franjas = parametros_servicio.obtener_franjas_activas_en_rango(
        db, MES_PROTOTIPO, ultimo, aplica_a="medicos"
    )
    mapa = {dominio.normalizar_texto_sin_tildes(str(f["nombre"])): int(f["id"]) for f in franjas}
    # Alias obligatorio: en P2 la franja de médicos se llama "Comida" y en convenios/Excel "Cena".
    if "comida" in mapa and "cena" not in mapa:
        mapa["cena"] = mapa["comida"]
    elif "cena" in mapa and "comida" not in mapa:
        mapa["comida"] = mapa["cena"]
    return mapa


def sembrar(ctx: Contexto) -> None:
    ahora = ahora_utc().replace(tzinfo=None)

    # 1) Festivos oficiales de Colombia 2026–2027 (S-07)
    for fecha_festivo, nombre_festivo in FESTIVOS_COLOMBIA:
        crear_si_falta(
            ctx,
            Festivo,
            {"fecha": fecha_festivo},
            {
                "nombre": nombre_festivo,
                "activo": True,
                "registrado_por": ID_SISTEMA,
                "registrado_en": ahora,
            },
        )

    # 2) Especialidades médicas (S-12; `nombre_normalizado` es columna generada)
    servicios_por_nombre: dict[str, ServicioMedico] = {}
    for nombre_srv in SERVICIOS_MEDICOS:
        srv = ctx.db.execute(
            select(ServicioMedico).where(ServicioMedico.nombre_normalizado == nombre_srv.lower())
        ).scalar_one_or_none()
        if srv is None:
            srv = ServicioMedico(nombre=nombre_srv)
            ctx.db.add(srv)
            ctx.db.flush()
            ctx.creados += 1
        servicios_por_nombre[nombre_srv] = srv

    # 3) Convenios sintéticos del mes del prototipo (nunca en producción)
    if ctx.entorno == "produccion":
        return

    franjas = _franjas_medicos(ctx.db)
    franja_almuerzo = franjas.get("almuerzo")

    for item in _CONVENIOS_DEMO:
        medico, _ = crear_si_falta(
            ctx,
            Medico,
            {"documento": item["documento"]},
            {"nombre_completo": item["nombre_completo"]},
        )
        srv = servicios_por_nombre.get(item["servicio"])
        convenio, creado = crear_si_falta(
            ctx,
            Convenio,
            {"medico_id": medico.id, "mes": MES_PROTOTIPO},
            {
                "servicio_medico_id": srv.id if srv is not None else None,
                "tipo_menu": item["tipo_menu"],
                "observaciones": item["observaciones"],
                "estado": item["estado"],
            },
        )
        if not creado:
            continue

        for clave_franja, cantidad in item["cupos"].items():
            fid = franjas.get(clave_franja)
            if fid is not None:
                ctx.db.add(CupoComida(convenio_id=convenio.id, franja_id=fid, cantidad=cantidad))
                ctx.creados += 1

        if franja_almuerzo is not None:
            for fe in item["fechas_especiales"]:
                ctx.db.add(
                    FechaEspecial(convenio_id=convenio.id, fecha=fe, franja_id=franja_almuerzo)
                )
                ctx.creados += 1

        ctx.db.add(
            CambioConvenio(
                convenio_id=convenio.id,
                en=ahora,
                cambio="creado",
                antes=None,
                despues={"mes": "2026-12", "estado": item["estado"]},
                origen="formulario",
                fila_carga_id=None,
                usuario_id=ID_SISTEMA,
                motivo="Semilla del prototipo P6",
            )
        )
        ctx.creados += 1
        ctx.db.flush()


def _ya_aplicado(db: Session) -> bool:
    return db.execute(select(Festivo.fecha).limit(1)).scalar_one_or_none() is not None


registrar_grupo(
    "convenios",
    sembrar,
    depende_de=("acceso", "parametros"),
    ya_aplicado=_ya_aplicado,
)

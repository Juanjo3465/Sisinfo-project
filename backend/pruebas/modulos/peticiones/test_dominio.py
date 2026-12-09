"""Reglas puras de `peticiones` (sin base de datos) [guía P4 T1, §2B].

Las franjas replican las semillas del contrato (S-24) en el formato de
`parametros.obtener_franjas_del_dia`. Día de prueba: 8 nov 2026, Bogotá = UTC-5.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from sgda.core.errores import Codigos, Conflicto, DatosInvalidos
from sgda.core.tiempo import ZONA_LOCAL
from sgda.modulos.peticiones import dominio as d

DIA = date(2026, 11, 8)

DESAYUNO, NUEVES, ALMUERZO, ONCES, COMIDA, REFRIGERIO = 1, 2, 3, 4, 5, 6
ANTES_DESAYUNO, ENTRE_ALMUERZO_ONCES, DESPUES_REFRIGERIO = 11, 14, 17


def _normal(id_, nombre, desde, hasta, corte, ventana):
    return {
        "id": id_, "tipo": "normal", "nombre": nombre, "desde": desde, "hasta": hasta,
        "aplica_a": "pacientes", "activa": True, "corte": corte, "ventana_dietas_hasta": ventana,
    }  # fmt: skip


def _inter(id_, nombre, desde, hasta, anterior, siguiente):
    return {
        "id": id_, "tipo": "intermedia", "nombre": nombre, "desde": desde, "hasta": hasta,
        "anterior": {"id": anterior} if anterior else None,
        "siguiente": {"id": siguiente} if siguiente else None,
    }  # fmt: skip


DATOS_FRANJAS = [
    _inter(ANTES_DESAYUNO, "Antes del desayuno", "00:00", "07:00", None, DESAYUNO),
    _normal(DESAYUNO, "Desayuno", "07:00", "08:30", "06:30", "09:00"),
    _inter(12, "Entre desayuno y nueves", "08:30", "10:00", DESAYUNO, NUEVES),
    _normal(NUEVES, "Nueves", "10:00", "10:30", "09:30", "10:30"),
    _inter(13, "Entre nueves y almuerzo", "10:30", "12:00", NUEVES, ALMUERZO),
    _normal(ALMUERZO, "Almuerzo", "12:00", "13:30", "11:30", "15:00"),
    _inter(ENTRE_ALMUERZO_ONCES, "Entre almuerzo y onces", "13:30", "15:00", ALMUERZO, ONCES),
    _normal(ONCES, "Onces", "15:00", "15:30", "14:30", "15:30"),
    _inter(15, "Entre onces y comida", "15:30", "17:30", ONCES, COMIDA),
    _normal(COMIDA, "Comida", "17:30", "19:00", "17:00", "19:00"),
    _inter(16, "Entre comida y refrigerio", "19:00", "19:30", COMIDA, REFRIGERIO),
    _normal(REFRIGERIO, "Refrigerio", "19:30", "20:00", "19:00", "20:00"),
    _inter(DESPUES_REFRIGERIO, "Después del refrigerio", "20:00", "23:59", REFRIGERIO, None),
    {
        "id": 21,
        "tipo": "normal",
        "nombre": "Almuerzo médicos",
        "desde": "12:00",
        "hasta": "14:30",
        "aplica_a": "medicos",
        "activa": True,
    },  # fmt: skip
]

FRANJAS = d.franjas_desde_parametros(DATOS_FRANJAS, DIA)


def bog(h: int, m: int = 0, s: int = 0, dia: date = DIA) -> datetime:
    """Instante UTC de una hora local de Bogotá."""
    return datetime(dia.year, dia.month, dia.day, h, m, s, tzinfo=ZONA_LOCAL).astimezone(UTC)


def franja(id_: int) -> d.FranjaDelDia:
    return next(f for f in FRANJAS if f.id == id_)


def producto(categoria="adicional", franjas=(), maximo=None, sin_servicio=False, nombre="Gelatina"):
    return d.ProductoCatalogo(1, nombre, categoria, maximo, sin_servicio, frozenset(franjas))


def codigo_conflicto(funcion, *args, **kwargs) -> str:
    with pytest.raises(Conflicto) as e:
        funcion(*args, **kwargs)
    return e.value.codigo


def campos_invalidos(funcion, *args, **kwargs) -> dict:
    with pytest.raises(DatosInvalidos) as e:
        funcion(*args, **kwargs)
    return e.value.campos


# --- Franjas del día ------------------------------------------------------------------


def test_franjas_excluye_medicos_y_quedan_ordenadas():
    assert 21 not in {f.id for f in FRANJAS}
    assert [f.inicio for f in FRANJAS] == sorted(f.inicio for f in FRANJAS)


def test_franjas_cubren_el_dia_sin_huecos():
    assert FRANJAS[0].inicio == bog(0)
    assert FRANJAS[-1].fin == bog(0, dia=DIA + timedelta(days=1))
    for anterior, siguiente in zip(FRANJAS, FRANJAS[1:], strict=False):
        assert anterior.fin == siguiente.inicio


def test_franja_normal_trae_corte_y_ventana_en_utc():
    almuerzo = franja(ALMUERZO)
    assert (almuerzo.corte, almuerzo.ventana_dietas_hasta) == (bog(11, 30), bog(15))
    assert franja(ANTES_DESAYUNO).corte is None


# --- CL-01 · Medianoche Bogotá vs UTC -------------------------------------------------


def test_cl01_fecha_de_consulta_es_la_local_de_bogota():
    ahora = bog(20, 30)  # 01:30 UTC del 9 nov
    assert ahora.date() == date(2026, 11, 9)
    assert d.fecha_de_consulta("ahora", ahora, None) == DIA
    assert d.fecha_de_consulta("hora", bog(6), bog(21, 15)) == DIA


def test_cl01_peticion_ahora_a_las_2030_cae_en_la_intermedia_del_dia_local():
    entrega = d.resolver_entrega_y_franja("ahora", bog(20, 30), FRANJAS)
    assert entrega.franja.id == DESPUES_REFRIGERIO
    assert entrega.hora_entrega == bog(20, 30)


# --- CL-05 · Bordes semiabiertos -------------------------------------------------------


@pytest.mark.parametrize(
    ("instante", "esperada"),
    [
        (bog(0), ANTES_DESAYUNO),
        (bog(12), ALMUERZO),
        (bog(13, 29, 59), ALMUERZO),
        (bog(13, 30), ENTRE_ALMUERZO_ONCES),  # instante == fin → la siguiente
        (bog(23, 59, 59), DESPUES_REFRIGERIO),
    ],
)
def test_cl05_borde_exacto_pertenece_a_la_franja_siguiente(instante, esperada):
    assert d.franja_que_contiene(FRANJAS, instante).id == esperada


def test_cl05_sin_franjas_responde_400():
    assert "hora_entrega" in campos_invalidos(d.franja_que_contiene, [], bog(12))


# --- CL-04 · Hora en el pasado ----------------------------------------------------------


def test_cl04_hora_de_entrega_pasada_responde_400():
    campos = campos_invalidos(
        d.resolver_entrega_y_franja, "hora", bog(12), FRANJAS, None, bog(11, 59)
    )
    assert campos == {"hora_entrega": "La hora de entrega ya pasó."}


def test_cl04_hora_igual_a_ahora_se_admite():
    assert d.resolver_entrega_y_franja("hora", bog(14), FRANJAS, None, bog(14)).franja.id == (
        ENTRE_ALMUERZO_ONCES
    )


def test_hora_futura_toma_la_franja_que_la_contiene():
    entrega = d.resolver_entrega_y_franja("hora", bog(9), FRANJAS, None, bog(19, 45))
    assert (entrega.hora_entrega, entrega.franja.id) == (bog(19, 45), REFRIGERIO)


# --- CL-03 · Adicional con «franja» ya empezada o terminada (D2) -------------------------


def test_cl03_adicional_para_franja_terminada_responde_400():
    campos = campos_invalidos(d.resolver_entrega_y_franja, "franja", bog(8, 45), FRANJAS, DESAYUNO)
    assert campos == {"franja_id": "La franja ya terminó."}


def test_cl03_adicional_para_franja_en_curso_responde_400():
    campos = campos_invalidos(d.resolver_entrega_y_franja, "franja", bog(8, 15), FRANJAS, DESAYUNO)
    assert "ya empezó" in campos["franja_id"]


def test_adicional_para_franja_futura_entrega_en_su_inicio():
    entrega = d.resolver_entrega_y_franja("franja", bog(9), FRANJAS, ALMUERZO)
    assert (entrega.hora_entrega, entrega.franja.id) == (bog(12), ALMUERZO)


def test_franja_inexistente_responde_400():
    assert "franja_id" in campos_invalidos(
        d.resolver_entrega_y_franja, "franja", bog(9), FRANJAS, 21
    )


# --- CL-02 · Dieta con «franja» ya empezada (D2) -----------------------------------------


def test_cl02_dieta_en_franja_en_curso_entrega_ahora_y_conserva_la_franja():
    entrega = d.resolver_entrega_y_franja("franja", bog(12, 45), FRANJAS, ALMUERZO, es_dieta=True)
    assert (entrega.hora_entrega, entrega.franja.id) == (bog(12, 45), ALMUERZO)


def test_cl02_dieta_despues_del_fin_dentro_de_ventana_conserva_la_franja_elegida():
    # La entrega (14:00) cae fuera de [12:00, 13:30): la franja es la elegida, no la que
    # contiene la hora (sería la intermedia).
    entrega = d.resolver_entrega_y_franja("franja", bog(14), FRANJAS, ALMUERZO, es_dieta=True)
    assert (entrega.hora_entrega, entrega.franja.id) == (bog(14), ALMUERZO)
    d.validar_ventana_dieta(bog(14), entrega.franja)  # no lanza


def test_cl02_dieta_antes_del_inicio_entrega_al_inicio():
    entrega = d.resolver_entrega_y_franja("franja", bog(11, 40), FRANJAS, ALMUERZO, es_dieta=True)
    assert entrega.hora_entrega == bog(12)


# --- CL-06 · Adicional en franja normal vs intermedia -------------------------------------


@pytest.mark.parametrize("franja_id", [f.id for f in FRANJAS])
def test_s43_adicional_sin_franjas_se_ofrece_en_todas(franja_id):
    # S-43 (provisional): P2 no asigna franjas a los adicionales; uno vigente se pide en
    # cualquier franja, normal o intermedia, aunque `franjas_normales` esté vacío.
    gelatina = producto(franjas=())
    assert d.adicional_se_ofrece_en(gelatina, franja(franja_id))
    assert d.validar_producto_y_cantidad(gelatina, franja(franja_id), 1) is False


def test_cl06_en_franja_intermedia_cualquier_adicional_vigente():
    assert d.validar_producto_y_cantidad(producto(), franja(ENTRE_ALMUERZO_ONCES), 1) is False


@pytest.mark.skip(
    reason="S-43 provisional: hoy los adicionales se ofrecen en toda franja. Quitar el skip "
    "el día que el hospital confirme la restricción por franja (CL-06, MD 6): este test fija "
    "el comportamiento objetivo y es el interruptor de la regla."
)
def test_cl06_adicional_en_franja_normal_no_ofrecida_responde_400():
    # Objetivo si S-43 se confirma: un adicional cuyo `franjas_normales` no incluye la
    # franja normal pedida debe dar 400 en `menu_dieta_id`. Hoy `adicional_se_ofrece_en`
    # devuelve True siempre, por eso el test queda en skip hasta activar la restricción.
    solo_desayuno = producto(franjas={DESAYUNO})
    campos = campos_invalidos(d.validar_producto_y_cantidad, solo_desayuno, franja(ALMUERZO), 1)
    assert "menu_dieta_id" in campos


def test_cantidad_mayor_al_maximo_responde_400():
    campos = campos_invalidos(d.validar_producto_y_cantidad, producto(maximo=2), franja(14), 3)
    assert campos == {"cantidad": "Máximo 2 por petición."}


def test_cantidad_igual_al_maximo_o_sin_maximo_se_admite():
    d.validar_producto_y_cantidad(producto(maximo=2), franja(14), 2)
    d.validar_producto_y_cantidad(producto(), franja(14), 9)


# --- CL-07 y D5 · Dietas ---------------------------------------------------------------------


def dieta(franjas=(ALMUERZO,), sin_servicio=False):
    return producto("dieta", franjas, sin_servicio=sin_servicio, nombre="Líquida")


def test_cl07_dieta_en_franja_intermedia_responde_400():
    assert "menu_dieta_id" in campos_invalidos(
        d.validar_producto_y_cantidad, dieta(), franja(14), 1
    )


def test_cl07_menu_medico_responde_400():
    assert "menu_dieta_id" in campos_invalidos(
        d.validar_producto_y_cantidad, producto("menu_medico"), franja(ALMUERZO), 1
    )


def test_cl07_dieta_con_cantidad_distinta_de_uno_responde_400():
    assert "cantidad" in campos_invalidos(
        d.validar_producto_y_cantidad, dieta(), franja(ALMUERZO), 2
    )


def test_dieta_que_no_se_sirve_en_la_franja_responde_400():
    campos = campos_invalidos(
        d.validar_producto_y_cantidad, dieta(franjas={DESAYUNO}), franja(ALMUERZO), 1
    )
    assert campos == {"menu_dieta_id": "Líquida no se sirve en almuerzo."}


def test_dieta_valida_devuelve_es_dieta():
    assert d.validar_producto_y_cantidad(dieta(), franja(ALMUERZO), 1) is True


def test_d5_nada_via_oral_no_se_pide_como_peticion():
    campos = campos_invalidos(
        d.validar_producto_y_cantidad, dieta(sin_servicio=True), franja(ALMUERZO), 1
    )
    assert "Cancelar dieta" in campos["menu_dieta_id"]


# --- CL-08 y S-24 · Ventana de dietas ---------------------------------------------------------


def test_cl08_dieta_antes_del_corte_responde_409():
    assert codigo_conflicto(d.validar_ventana_dieta, bog(11, 29), franja(ALMUERZO)) == (
        Codigos.ANTES_DEL_CORTE
    )


def test_cl08_dieta_justo_en_el_corte_se_admite():
    d.validar_ventana_dieta(bog(11, 30), franja(ALMUERZO))


def test_cl08_dieta_despues_de_la_ventana_responde_409_con_hora_local():
    with pytest.raises(Conflicto) as e:
        d.validar_ventana_dieta(bog(15, 1), franja(ALMUERZO))
    assert e.value.codigo == Codigos.FUERA_DE_VENTANA
    assert e.value.mensaje == "Almuerzo admite cambios de dieta hasta las 15:00."


def test_franja_sin_regla_no_admite_dietas():
    assert "franja_id" in campos_invalidos(d.validar_ventana_dieta, bog(12), franja(14))


@pytest.mark.parametrize(
    ("franja_id", "ultimo_minuto"),
    [(DESAYUNO, bog(9)), (ALMUERZO, bog(15)), (COMIDA, bog(19))],
)
def test_s24_ventanas_de_dietas_semilla(franja_id, ultimo_minuto):
    d.validar_ventana_dieta(ultimo_minuto, franja(franja_id))
    assert (
        codigo_conflicto(
            d.validar_ventana_dieta, ultimo_minuto + timedelta(minutes=1), franja(franja_id)
        )
        == Codigos.FUERA_DE_VENTANA
    )


def test_s24_corte_semilla_treinta_minutos_antes():
    for f in FRANJAS:
        if f.tipo == "normal":
            assert f.inicio - f.corte == timedelta(minutes=30)


# --- editable_hasta (CL-02, CL-13, CL-15) ----------------------------------------------------


def test_cl15_ahora_no_es_editable():
    assert d.calcular_editable_hasta("ahora", bog(12), 30, bog(12)) is None


def test_editable_hasta_es_entrega_menos_antelacion():
    assert d.calcular_editable_hasta("hora", bog(19, 30), 30, bog(9)) == bog(19)


def test_cl13_adicional_sin_margen_guarda_editable_hasta_vencido():
    assert d.calcular_editable_hasta("hora", bog(12, 10), 30, bog(12)) == bog(11, 40)


def test_d2_dieta_sin_margen_queda_sin_editable_hasta():
    assert d.calcular_editable_hasta("franja", bog(12, 45), 30, bog(12, 45), es_dieta=True) is None


def test_d2_dieta_con_margen_conserva_editable_hasta():
    assert d.calcular_editable_hasta("franja", bog(12), 30, bog(11, 15), es_dieta=True) == bog(
        11, 30
    )


# --- Modificar y cancelar (CL-14, CL-15, D1) ---------------------------------------------------


LIMITE_19 = bog(19)


def estado(estado="registrada", tipo="hora", hasta=LIMITE_19, mensaje=None, es_dieta=False):
    return d.EstadoPeticion(estado, tipo, hasta, mensaje, es_dieta)


def test_cl15_peticion_ahora_no_se_modifica():
    assert codigo_conflicto(
        d.validar_puede_modificar, estado(tipo="ahora", hasta=None), bog(9)
    ) == (Codigos.EDICION_VENCIDA)


def test_cl14_modificar_enviada_responde_ya_enviado_con_mensaje():
    with pytest.raises(Conflicto) as e:
        d.validar_puede_modificar(
            estado("enviada", mensaje="La petición ya fue enviada por J. Ríos a las 12:48."), bog(9)
        )
    assert e.value.codigo == Codigos.YA_ENVIADO
    assert "J. Ríos" in e.value.mensaje


@pytest.mark.parametrize("final", ["cancelada", "no_elaborada", "no_entregada"])
@pytest.mark.parametrize("validar", [d.validar_puede_modificar, d.validar_puede_cancelar])
def test_cl14_estados_finales_responden_operacion_no_permitida(validar, final):
    assert codigo_conflicto(validar, estado(final), bog(9)) == Codigos.OPERACION_NO_PERMITIDA


@pytest.mark.parametrize("validar", [d.validar_puede_modificar, d.validar_puede_cancelar])
def test_vencida_responde_edicion_vencida(validar):
    assert (
        codigo_conflicto(validar, estado(hasta=bog(19)), bog(19, 0, 1)) == Codigos.EDICION_VENCIDA
    )


@pytest.mark.parametrize("validar", [d.validar_puede_modificar, d.validar_puede_cancelar])
def test_justo_en_editable_hasta_se_admite(validar):
    validar(estado(hasta=bog(19)), bog(19))


def test_sin_editable_hasta_no_se_modifica_ni_cancela():
    assert codigo_conflicto(
        d.validar_puede_modificar, estado(tipo="franja", hasta=None), bog(9)
    ) == (Codigos.EDICION_VENCIDA)
    assert codigo_conflicto(
        d.validar_puede_cancelar, estado(tipo="franja", hasta=None), bog(9)
    ) == (Codigos.EDICION_VENCIDA)


def test_s42_peticion_ahora_se_cancela_mientras_siga_registrada():
    d.validar_puede_cancelar(estado(tipo="ahora", hasta=None), bog(23))
    assert d.puede_cancelar(estado(tipo="ahora", hasta=None), bog(23))


def test_s42_peticion_ahora_enviada_no_se_cancela():
    assert codigo_conflicto(d.validar_puede_cancelar, estado("enviada", "ahora", None), bog(9)) == (
        Codigos.YA_ENVIADO
    )


def test_s44_peticion_de_dieta_no_se_cancela_directamente():
    # F1/M1 (provisional, S-44; S-13 es otro caso): cancelar una petición de dieta dejaría
    # al paciente sin dieta activa en la franja, así que se bloquea con 409
    # operacion_no_permitida. La regla está en la fuente única `puede_cancelar` (D1) y el
    # código 409 correcto lo pone `validar_puede_cancelar` (F-a).
    assert d.puede_cancelar(estado(es_dieta=True), bog(9)) is False
    assert (
        codigo_conflicto(d.validar_puede_cancelar, estado(es_dieta=True), bog(9))
        == Codigos.OPERACION_NO_PERMITIDA
    )


def test_s44_una_dieta_sigue_siendo_modificable():
    # El bloqueo es solo de cancelación: editar una dieta (cantidad/hora dentro de su
    # ventana) se permite como antes.
    d.validar_puede_modificar(estado(es_dieta=True), bog(9))


# --- S-14, S-16, S-20 (CL-16) --------------------------------------------------------------------


@pytest.mark.parametrize(("distintos", "esperado"), [(2, False), (3, True), (4, False)])
def test_s14_novedad_solo_al_llegar_al_umbral_de_productos_distintos(distintos, esperado):
    assert d.supera_umbral_muchas_peticiones(distintos, 3) is esperado
    assert d.novedad_muchas_peticiones(False, distintos, 3) is esperado


def test_s14_peticion_de_dieta_no_cuenta_para_muchas_peticiones():
    assert d.novedad_muchas_peticiones(True, 3, 3) is False


def test_s16_valores_iniciales_de_parametros_de_peticiones():
    from sgda.semillas.core import _PARAMETROS

    valores = {clave: valor for clave, valor, _tipo, _permiso in _PARAMETROS}
    assert valores["peticiones_antelacion_min"] == "30"
    assert valores["muchas_peticiones_umbral"] == "3"
    assert valores["peticiones_plazo_entrega_min"] == "30"


@pytest.mark.parametrize("rol", ["enfermeria", "nutricion"])
@pytest.mark.parametrize("hora", [3, 12, 22])
@pytest.mark.parametrize("item", [producto(), dieta()])
def test_s20_enfermeria_pide_como_nutricion_a_cualquier_hora(rol, hora, item):
    d.validar_alcance_rol(rol, datetime(2026, 11, 8, hora, tzinfo=ZONA_LOCAL), item)


# --- CL-09, S-30 y D4 · Efectos de pedir una dieta ---------------------------------------------


def resumen(dietas=(), observaciones=(), peticiones=()):
    return d.ResumenDietasFranja(tuple(dietas), tuple(observaciones), tuple(peticiones))


def confirmar_dieta(efectos, confirmar=False, justificacion=None):
    d.exigir_confirmacion_dieta(
        efectos, confirmar=confirmar, justificacion=justificacion,
        nombre_dieta="Líquida", nombre_franja="Almuerzo",
    )  # fmt: skip


def test_s30_dieta_reemplaza_todos_los_registros_del_paciente():
    efectos = d.calcular_efectos_dieta(
        resumen(
            dietas=[
                d.DietaDeLista(11, "Nada vía oral", 2, "programada"),
                d.DietaDeLista(10, "Hipograsa", 1, "programada"),
                d.DietaDeLista(9, "Blanda", 3, "reemplazada"),
            ],
            observaciones=[
                d.ObservacionDeLista(30, "Caldo", "programada"),
                d.ObservacionDeLista(31, "Jugo", "cancelada"),
            ],
            peticiones=[
                d.PeticionDeFranja(40, "Gelatina", False, "registrada"),
                d.PeticionDeFranja(41, "Yogur", False, "cancelada"),
            ],
        )
    )
    assert efectos.a_dict() == {
        "dietas_reemplazadas": [
            {"id": 10, "dieta": "Hipograsa", "registro": 1},
            {"id": 11, "dieta": "Nada vía oral", "registro": 2},
        ],
        "observaciones_canceladas": [{"id": 30, "producto": "Caldo"}],
        "peticiones_canceladas": [{"id": 40, "producto": "Gelatina"}],
        "dieta_ya_enviada": False,
    }


def test_cl09_sin_confirmar_con_efectos_responde_requiere_confirmacion():
    efectos = d.calcular_efectos_dieta(resumen([d.DietaDeLista(10, "Diabética", 1, "programada")]))
    with pytest.raises(Conflicto) as e:
        confirmar_dieta(efectos)
    assert e.value.codigo == Codigos.REQUIERE_CONFIRMACION
    assert e.value.efectos["dietas_reemplazadas"] == [
        {"id": 10, "dieta": "Diabética", "registro": 1}
    ]


def test_cl09_confirmado_sin_dieta_enviada_no_exige_justificacion():
    efectos = d.calcular_efectos_dieta(resumen([d.DietaDeLista(10, "Diabética", 1, "programada")]))
    confirmar_dieta(efectos, confirmar=True)


@pytest.mark.parametrize("justificacion", [None, "", "   "])
def test_cl09_dieta_ya_enviada_exige_justificacion(justificacion):
    efectos = d.calcular_efectos_dieta(resumen([d.DietaDeLista(10, "Diabética", 1, "enviada")]))
    assert efectos.dieta_ya_enviada
    with pytest.raises(DatosInvalidos) as e:
        confirmar_dieta(efectos, confirmar=True, justificacion=justificacion)
    assert "justificacion" in e.value.campos


def test_cl09_dieta_ya_enviada_con_justificacion_se_admite():
    efectos = d.calcular_efectos_dieta(
        resumen([d.DietaDeLista(10, "Diabética", 1, "no_entregada")])
    )
    confirmar_dieta(efectos, confirmar=True, justificacion="Cambio por indicación médica.")


def test_cl11_d4_sin_efectos_se_registra_sin_confirmacion():
    efectos = d.calcular_efectos_dieta(resumen())
    assert not efectos.hay_efectos
    confirmar_dieta(efectos)  # no lanza


def test_cambio_de_dieta_repetido_responde_409():
    con_otra = resumen(peticiones=[d.PeticionDeFranja(50, "Blanda", True, "registrada")])
    assert codigo_conflicto(d.calcular_efectos_dieta, con_otra) == Codigos.CAMBIO_DIETA_REPETIDO


def test_cl12_dieta_cancelada_no_impide_otro_cambio():
    cancelada = resumen(peticiones=[d.PeticionDeFranja(50, "Blanda", True, "cancelada")])
    assert not d.calcular_efectos_dieta(cancelada).hay_efectos


def test_s30_no_elaborada_no_cuenta_como_dieta_ya_enviada():
    # [API 8], [SUP S-30]: solo `enviada` y `no_entregada` salieron de cocina.
    efectos = d.calcular_efectos_dieta(
        resumen([d.DietaDeLista(10, "Diabética", 1, "no_elaborada")])
    )
    assert [x.id for x in efectos.dietas_reemplazadas] == [10]
    assert efectos.dieta_ya_enviada is False
    confirmar_dieta(efectos, confirmar=True)  # sin justificación


# --- Coherencia de los datos de entrega ------------------------------------------------------


@pytest.mark.parametrize(
    ("tipo", "franja_id", "hora", "campo"),
    [
        ("franja", None, None, "franja_id"),
        ("hora", None, None, "hora_entrega"),
        ("ahora", 3, None, "franja_id"),
        ("ahora", None, bog(12), "hora_entrega"),
        ("franja", 3, bog(12), "hora_entrega"),
        ("hora", 3, bog(12), "franja_id"),
    ],
)
def test_datos_de_entrega_incoherentes_responden_400_con_el_campo(tipo, franja_id, hora, campo):
    assert campo in campos_invalidos(d.validar_datos_de_entrega, tipo, franja_id, hora)


@pytest.mark.parametrize(
    ("tipo", "franja_id", "hora"),
    [("ahora", None, None), ("franja", 3, None), ("hora", None, bog(12))],
)
def test_datos_de_entrega_coherentes(tipo, franja_id, hora):
    d.validar_datos_de_entrega(tipo, franja_id, hora)

"""Cruce de cierre con los servicios reales de P7 (sin dobles): integración de P9.

Antes de integrar, `cruzar_periodo` solo creaba novedades si alguien registraba un puerto
de médicos, y en producción nadie lo hacía. Ahora el adaptador real lee
`consumos_medicos.comidas_del_periodo_para_cruce`.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import select

from pruebas.modulos.cierre.test_lector_contingencia_t1 import _medico, _menu_medicos, _periodo
from pruebas.modulos.programacion.test_versiones_t4 import FECHA, base
from sgda.modulos.cierre import servicio
from sgda.modulos.cierre.modelos import Novedad, NovedadDestino
from sgda.modulos.consumos_medicos.modelos import ComidaMedico
from sgda.modulos.parametros.modelos import Costo, Periodo

assert base

AHORA = datetime(2026, 12, 20, 15, 0)


def _comida(db, datos, medico_id, menu_id, estado_convenio, *, marcacion_id=None, anulada=False):
    comida = ComidaMedico(
        medico_id=medico_id,
        fecha=FECHA,
        franja_id=datos["almuerzo"],
        menu_dieta_id=menu_id,
        menu_de_convenio=True,
        origen="sistema",
        estado_convenio=estado_convenio,
        marcacion_id=marcacion_id,
        anulada=anulada,
        registrada_por=datos["usuario"],
        registrada_en=AHORA,
    )
    db.add(comida)
    db.flush()
    return comida.id


def test_cruce_con_p7_real_crea_las_novedades_de_cierre(fabrica_sesion_pruebas, base):
    periodo_id = _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "cerrando")
    menu = _menu_medicos(fabrica_sesion_pruebas, base)
    uno = _medico(fabrica_sesion_pruebas, "0010987654", "CARLOS PRUEBA")
    dos = _medico(fabrica_sesion_pruebas, "1020304050", "LAURA PRUEBA")
    tres = _medico(fabrica_sesion_pruebas, "1030405060", "ANA PRUEBA")
    cuatro = _medico(fabrica_sesion_pruebas, "1040506070", "LUIS PRUEBA")
    with fabrica_sesion_pruebas() as db, db.begin():
        db.add(
            Costo(
                menu_dieta_id=menu,
                franja_id=None,
                valor=Decimal("15000"),
                vigente_desde=date(2026, 1, 1),
                motivo="semilla",
                registrado_por=base["usuario"],
                registrado_en=AHORA,
            )
        )
        sin_convenio = _comida(db, base, uno, menu, "sin_convenio")
        sobre = _comida(db, base, dos, menu, "sobre_limite")
        sin_marcacion = _comida(db, base, tres, menu, "dentro")
        _comida(db, base, cuatro, menu, "sin_convenio", anulada=True)  # anulada: no cuenta
    trabajo = SimpleNamespace(datos={"periodo_id": periodo_id})
    with fabrica_sesion_pruebas() as db:
        resultado = servicio.cruzar_periodo(db, trabajo, "prueba")
    assert resultado == {"novedades_creadas": 3}
    with fabrica_sesion_pruebas() as db:
        novedades = {n.tipo: n for n in db.scalars(select(Novedad))}
        assert set(novedades) == {
            "comida_sin_convenio",
            "comida_sobre_limite",
            "diferencia_biometrico",
        }
        assert novedades["comida_sin_convenio"].comida_medico_id == sin_convenio
        assert novedades["comida_sobre_limite"].comida_medico_id == sobre
        assert novedades["diferencia_biometrico"].comida_medico_id == sin_marcacion
        assert novedades["diferencia_biometrico"].valor_en_juego == Decimal("15000.00")
        destinos = set(db.scalars(select(NovedadDestino.rol_codigo)))
        assert destinos == {"hoteleria", "docencia"}
        assert db.get(Periodo, periodo_id).estado == "en_revision"
    # Reiniciable: correrlo otra vez no duplica nada (CL-02).
    with fabrica_sesion_pruebas() as db:
        assert servicio.cruzar_periodo(db, trabajo, "prueba") == {"novedades_creadas": 0}

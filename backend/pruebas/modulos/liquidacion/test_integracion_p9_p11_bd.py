"""Integración real P9 ↔ P10 ↔ P11 contra MySQL 8.

Comprueba sin dobles:
1. Ajustes de solo valor de P9 (`accion='valor'`, S-26) entran en `puertos.ajustes_de_valor`.
2. `solicitar_exportacion_periodo` deja fila `accion='exportar'` en `bitacora`.
3. `AdaptadorLiquidacion` (P11) lee `valores_servidos` y `liquidaciones_de_periodos` reales
   de P10 dejando `fuentes_pendientes == []` en `consumo` y `presupuesto`.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select

from pruebas.modulos.cierre.test_lector_contingencia_t1 import _medico, _menu_medicos, _periodo
from pruebas.modulos.programacion.test_consultas_t5 import publicada
from pruebas.modulos.programacion.test_versiones_t4 import FECHA, base
from sgda.core.seguridad import UsuarioActual
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.cierre.modelos import Ajuste
from sgda.modulos.consumos_medicos.modelos import ComidaMedico
from sgda.modulos.liquidacion import actualizacion, puertos
from sgda.modulos.liquidacion import servicio as liq_servicio
from sgda.modulos.parametros.modelos import Contrato, VigenciaPresupuestal
from sgda.modulos.reportes import adaptadores
from sgda.modulos.reportes import puertos as rep_puertos
from sgda.modulos.reportes import servicio as rep_servicio
from sgda.modulos.reportes.esquemas import FiltrosReportes

assert base
assert publicada


def _usuario_hoteleria(uid: int) -> UsuarioActual:
    return UsuarioActual(
        id=uid,
        usuario="hoteleria_p10",
        nombre="Hotelería P10",
        rol="hoteleria_lider",
        rol_base="hoteleria",
        es_lider=True,
        permisos=frozenset({"reportes.consultar"}),
        sesion_id=1,
    )


def test_integracion_real_p9_p10_p11(fabrica_sesion_pruebas, publicada):
    puertos.registrar_fuente_cierre(None)
    puertos.registrar_fuente_resoluciones(None)
    adaptadores.conectar()
    try:
        periodo_id = _periodo(
            fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto"
        )
        usuario = _usuario_hoteleria(publicada["usuario"])

        # Vigencia presupuestal + ajuste de solo valor en P9 + comida de médico liquidable en P7.
        with fabrica_sesion_pruebas() as db, db.begin():
            contrato = db.scalars(select(Contrato)).first()
            db.add(
                VigenciaPresupuestal(
                    contrato_id=contrato.id,
                    anio=2026,
                    valor=Decimal("100000000.00"),
                    motivo="Vigencia 2026.",
                )
            )
            db.add(
                Ajuste(
                    periodo_id=periodo_id,
                    novedad_id=None,
                    accion="valor",
                    concepto="otro",
                    observacion="Ajuste valor real P9.",
                    registros=0,
                    valor=Decimal("50000.00000"),
                    registrado_por=publicada["usuario"],
                    registrado_en=datetime(2026, 12, 20, 18, 0),
                )
            )

        medico_id = _medico(fabrica_sesion_pruebas, "0077665544", "MEDICO P10")
        menu_med = _menu_medicos(fabrica_sesion_pruebas, publicada)
        from sgda.modulos.parametros.modelos import Costo

        with fabrica_sesion_pruebas() as db, db.begin():
            db.add(
                Costo(
                    menu_dieta_id=menu_med,
                    franja_id=publicada["almuerzo"],
                    valor=Decimal("12000.00000"),
                    vigente_desde=date(2026, 1, 1),
                    motivo="Tarifa inicial de prueba",
                    registrado_por=publicada["usuario"],
                    registrado_en=datetime(2026, 1, 1, 12, 0),
                )
            )
            comida = ComidaMedico(
                medico_id=medico_id,
                fecha=FECHA,
                franja_id=publicada["almuerzo"],
                menu_dieta_id=menu_med,
                menu_de_convenio=True,
                origen="sistema",
                estado_convenio="dentro",
                marcacion_id=None,
                registrada_por=publicada["usuario"],
                registrada_en=datetime(2026, 12, 20, 17, 0),
            )
            db.add(comida)
            db.flush()
            comida_id = comida.id

        with fabrica_sesion_pruebas() as db, db.begin():
            actualizacion.aplicar_comida(db, comida_id)

        # 1. Liquidación del periodo incluye el ajuste real de solo valor de P9 (50.000).
        with fabrica_sesion_pruebas() as db, db.begin():
            liq = liq_servicio.obtener_liquidacion_periodo(db, usuario, periodo_id)
        assert Decimal(liq["valor_ajustes"]) == Decimal("50000.00000")
        assert Decimal(liq["total"]) == Decimal(liq["subtotal"]) + Decimal("50000")

        # 2. Exportación de liquidación deja fila en bitácora (API 1.11 / LT 11.4).
        with fabrica_sesion_pruebas() as db, db.begin():
            liq_servicio.solicitar_exportacion_periodo(db, usuario, periodo_id, "factura")
        with fabrica_sesion_pruebas() as db:
            filas_bit = db.scalars(
                select(Bitacora).where(
                    Bitacora.tabla == "liquidacion",
                    Bitacora.registro_id == periodo_id,
                    Bitacora.accion == "exportar",
                )
            ).all()
            assert len(filas_bit) == 1

        # 3. P11 (`reportes`) lee Consumo y Presupuesto con P10 real (0 fuentes pendientes).
        with fabrica_sesion_pruebas() as db:
            cons = rep_servicio.consumo(db, usuario, FiltrosReportes(periodo_id=periodo_id))
            pres = rep_servicio.presupuesto(db, usuario, FiltrosReportes(periodo_id=periodo_id))
        assert cons["fuentes_pendientes"] == []
        assert pres["fuentes_pendientes"] == []
        assert len(pres["vigencias"]) == 1
        assert Decimal(pres["vigencias"][0]["ejecutado"]) == Decimal("50000.00")
    finally:
        rep_puertos.limpiar_puertos()

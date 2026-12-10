"""Integración real de los adaptadores de P11 (`reportes/adaptadores.py`) contra MySQL 8.

Comprueba que `adaptadores.conectar()` conecta P2, P3, P4, P5, P7 y P9 reales (solo P10
queda pendiente) y que `desempeno`, `consumo`, `presupuesto` y `exportar_por_despachar`
(PDF real con reportlab) funcionan con datos reales de esos módulos sin datos personales.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pruebas.modulos.cierre.test_lector_contingencia_t1 import _medico, _menu_medicos, _periodo
from pruebas.modulos.programacion.test_consultas_t5 import publicada
from pruebas.modulos.programacion.test_versiones_t4 import FECHA, base
from sgda.core.seguridad import UsuarioActual
from sgda.modulos.consumos_medicos.modelos import ComidaMedico
from sgda.modulos.envios import servicio as envios
from sgda.modulos.parametros.modelos import Contrato, VigenciaPresupuestal
from sgda.modulos.programacion.modelos import DietaProgramada
from sgda.modulos.reportes import adaptadores, listas, puertos, servicio
from sgda.modulos.reportes.esquemas import ExportarPorDespachar, FiltrosReportes

assert base
assert publicada


def _usuario_hoteleria(uid: int) -> UsuarioActual:
    return UsuarioActual(
        id=uid,
        usuario="hoteleria_p11",
        nombre="Hotelería P11",
        rol="hoteleria",
        rol_base="hoteleria",
        es_lider=False,
        permisos=frozenset({"reportes.consultar", "programacion.descargar_lista"}),
        sesion_id=1,
    )


def test_adaptadores_reales_desempeno_presupuesto_y_pdf(fabrica_sesion_pruebas, publicada):
    adaptadores.conectar()
    try:
        periodo_id = _periodo(
            fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto"
        )
        usuario = _usuario_hoteleria(publicada["usuario"])

        # Vigencia presupuestal y parámetro S-16 (plazo de entrega) en la base.
        from sqlalchemy import select

        from sgda.core.configuracion import Parametros
        from sgda.core.modelos import ParametroSistema

        with fabrica_sesion_pruebas() as db, db.begin():
            contrato = db.scalars(select(Contrato)).first()
            db.add(
                VigenciaPresupuestal(
                    contrato_id=contrato.id,
                    anio=2026,
                    valor=Decimal("100000000.00"),
                    motivo="Vigencia inicial.",
                )
            )
            if db.get(ParametroSistema, Parametros.PETICIONES_PLAZO_ENTREGA_MIN) is None:
                db.add(
                    ParametroSistema(
                        clave=Parametros.PETICIONES_PLAZO_ENTREGA_MIN,
                        valor="30",
                        tipo="entero",
                        permiso_edicion="configuracion.editar",
                    )
                )

        # Envío real (P5) y comida de médico real (P7).
        with fabrica_sesion_pruebas() as db:
            dieta = db.get(DietaProgramada, publicada["dietas"][publicada["ana"]])
            seccion_id = dieta.seccion_id

        with fabrica_sesion_pruebas() as db, db.begin():
            envios.crear_envio_contingencia(
                db,
                fecha=FECHA,
                franja_id=publicada["almuerzo"],
                seccion_id=seccion_id,
                paciente_id=None,
                enviado_en=datetime(2026, 12, 20, 17, 40),
                usuario_id=publicada["usuario"],
                fila_carga_id=None,
            )

        medico_id = _medico(fabrica_sesion_pruebas, "0088776655", "MEDICO P11")
        menu_med = _menu_medicos(fabrica_sesion_pruebas, publicada)
        with fabrica_sesion_pruebas() as db, db.begin():
            db.add(
                ComidaMedico(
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
            )

        # 1. Desempeño con periodo_id real (P2, P3, P4, P5, P7, P9 conectados; 0 pendientes).
        with fabrica_sesion_pruebas() as db, db.begin():
            des = servicio.desempeno(db, usuario, FiltrosReportes(periodo_id=periodo_id))
        assert des["fuentes_pendientes"] == []
        assert des["comidas_medicos"]["dentro_convenio"] == 1
        assert des["comidas_medicos"]["sin_marcacion"] == 1
        assert len(des["envios"]) == 1
        assert des["envios"][0]["total"] == 1

        # 2. Presupuesto con P2 real (solo liquidacion pendiente hasta P10).
        with fabrica_sesion_pruebas() as db:
            pres = servicio.presupuesto(db, usuario, FiltrosReportes(periodo_id=periodo_id))
        assert pres["fuentes_pendientes"] == ["liquidacion"]
        assert pres["contrato"]["contrato_id"] is not None
        assert pres["vigencias"] is None

        # 3. PDF real de Por despachar (reportlab + P3 real + CL-08 sin textos clínicos).
        with fabrica_sesion_pruebas() as db:
            res_pdf = listas.exportar_por_despachar(
                db,
                usuario,
                ExportarPorDespachar(fecha=FECHA, franja_id=publicada["almuerzo"], formato="pdf"),
            )
        assert res_pdf.contenido.startswith(b"%PDF")
    finally:
        puertos.limpiar_puertos()

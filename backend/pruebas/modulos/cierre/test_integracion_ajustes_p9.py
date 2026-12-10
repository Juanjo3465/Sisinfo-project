"""Ajustes que cambian de verdad los registros en sus módulos dueños (P3, P4, P5, P7).

Antes de integrar, «añadir/anular/modificar» solo guardaban el ajuste con valor 0,
`ajuste_detalle.tabla` guardaba la clase (`dieta`) en vez de la tabla del modelo y la
previsualización usaba el costo que mandaba el cliente.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select

from pruebas.modulos.cierre.test_lector_contingencia_t1 import _periodo
from pruebas.modulos.programacion.test_consultas_t5 import publicada
from pruebas.modulos.programacion.test_versiones_t4 import FECHA, base
from sgda.core.errores import DatosInvalidos
from sgda.core.seguridad import UsuarioActual
from sgda.modulos.cierre import repositorio_registros, servicio
from sgda.modulos.cierre.esquemas import AjusteEntrada, AjustePrevisualizarEntrada
from sgda.modulos.cierre.modelos import Ajuste, AjusteDetalle
from sgda.modulos.consumos_medicos.modelos import ComidaMedico
from sgda.modulos.envios import servicio as envios
from sgda.modulos.peticiones.modelos import PeticionExtra
from sgda.modulos.programacion.modelos import DietaProgramada

assert base
assert publicada


def _lider(datos) -> UsuarioActual:
    return UsuarioActual(
        id=datos["usuario"],
        usuario="lider",
        nombre="Líder de hotelería",
        rol="hoteleria_lider",
        rol_base="hoteleria",
        es_lider=True,
        permisos=frozenset({"ajustes.registrar"}),
        sesion_id=1,
    )


@pytest.fixture
def datos(fabrica_sesion_pruebas, publicada):
    periodo_id = _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto")
    with fabrica_sesion_pruebas() as db:
        dieta = db.get(DietaProgramada, publicada["dietas"][publicada["ana"]])
        return {
            **publicada,
            "periodo": periodo_id,
            "dieta_id": dieta.id,
            "paciente_id": dieta.paciente_id,
            "seccion_id": dieta.seccion_id,
        }


def _ajuste(fabrica, datos, accion, registros):
    cuerpo = {
        "periodo_id": datos["periodo"],
        "accion": accion,
        "observacion": "Ajuste de prueba.",
        "registros": registros,
    }
    with fabrica() as db:
        previa = servicio.previsualizar_ajuste(
            db, _lider(datos), AjustePrevisualizarEntrada(**cuerpo)
        )
    with fabrica() as db:
        creado = servicio.registrar_ajuste(db, _lider(datos), AjusteEntrada(**cuerpo))
    with fabrica() as db:
        ajuste = db.get(Ajuste, creado["id"])
        detalles = db.scalars(
            select(AjusteDetalle).where(AjusteDetalle.ajuste_id == ajuste.id)
        ).all()
        # La previsualización y el ajuste real valen lo mismo (el servidor calcula).
        assert Decimal(previa["valor"]) == ajuste.valor
        return ajuste, list(detalles)


def test_anular_dieta_la_cancela_y_resta_su_costo(fabrica_sesion_pruebas, datos):
    ajuste, (detalle,) = _ajuste(
        fabrica_sesion_pruebas, datos, "anular", [{"clase": "dieta", "id": datos["dieta_id"]}]
    )
    assert ajuste.valor == Decimal("-12800")
    assert (detalle.tabla, detalle.registro_id) == ("dieta_programada", datos["dieta_id"])
    assert detalle.antes["estado"] == "programada"
    assert detalle.despues == {"estado": "cancelada"}
    with fabrica_sesion_pruebas() as db:
        assert db.get(DietaProgramada, datos["dieta_id"]).estado == "cancelada"
        # Integración P8–P9: la Trazabilidad del registro encuentra el ajuste.
        assert repositorio_registros.ajustes_del_registro(db, "dieta_programada", datos["dieta_id"])


def test_modificar_dieta_suma_la_diferencia(fabrica_sesion_pruebas, datos):
    ajuste, (detalle,) = _ajuste(
        fabrica_sesion_pruebas,
        datos,
        "modificar",
        [
            {
                "clase": "dieta",
                "id": datos["dieta_id"],
                "datos": {"menu_dieta_id": datos["HIPOGLUCIDA"]},
            }
        ],
    )
    assert ajuste.valor == Decimal("700")  # 13.500 − 12.800
    assert detalle.despues["menu_dieta_id"] == datos["HIPOGLUCIDA"]


def test_anadir_peticion_que_falto(fabrica_sesion_pruebas, datos):
    ajuste, (detalle,) = _ajuste(
        fabrica_sesion_pruebas,
        datos,
        "anadir",
        [
            {
                "clase": "peticion",
                "datos": {
                    "fecha": FECHA.isoformat(),
                    "franja_id": datos["almuerzo"],
                    "paciente_id": datos["paciente_id"],
                    "menu_dieta_id": datos["PALETA DE AGUA"],
                    "cantidad": 2,
                },
            }
        ],
    )
    assert ajuste.valor == Decimal("3000")  # 2 × 1.500
    assert detalle.tabla == "peticion_extra"
    with fabrica_sesion_pruebas() as db:
        peticion = db.get(PeticionExtra, detalle.registro_id)
        assert (peticion.cantidad, peticion.estado) == (2, "registrada")


def test_anular_envio_devuelve_sus_dietas_a_pendientes(fabrica_sesion_pruebas, datos):
    with fabrica_sesion_pruebas() as db, db.begin():
        envio_id = envios.crear_envio_contingencia(
            db,
            fecha=FECHA,
            franja_id=datos["almuerzo"],
            seccion_id=datos["seccion_id"],
            paciente_id=None,
            enviado_en=datetime(2026, 12, 20, 17, 40),
            usuario_id=datos["usuario"],
            fila_carga_id=None,
        )
    with fabrica_sesion_pruebas() as db:
        assert db.get(DietaProgramada, datos["dieta_id"]).estado == "enviada"
    ajuste, (detalle,) = _ajuste(
        fabrica_sesion_pruebas, datos, "anular", [{"clase": "envio", "id": envio_id}]
    )
    assert ajuste.valor < 0
    assert detalle.despues == {"elementos": 0}
    with fabrica_sesion_pruebas() as db:
        dieta = db.get(DietaProgramada, datos["dieta_id"])
        assert (dieta.estado, dieta.envio_id) == ("programada", None)


def test_anular_comida_de_medico(fabrica_sesion_pruebas, datos):
    from pruebas.modulos.cierre.test_lector_contingencia_t1 import _medico, _menu_medicos

    medico = _medico(fabrica_sesion_pruebas, "0010987654", "CARLOS PRUEBA")
    menu = _menu_medicos(fabrica_sesion_pruebas, datos)
    with fabrica_sesion_pruebas() as db, db.begin():
        comida = ComidaMedico(
            medico_id=medico,
            fecha=FECHA,
            franja_id=datos["almuerzo"],
            menu_dieta_id=menu,
            menu_de_convenio=False,
            origen="sistema",
            estado_convenio="sin_convenio",
            registrada_por=datos["usuario"],
            registrada_en=datetime(2026, 12, 20, 15, 0),
        )
        db.add(comida)
        db.flush()
        comida_id = comida.id
    ajuste, (detalle,) = _ajuste(
        fabrica_sesion_pruebas, datos, "anular", [{"clase": "comida_medico", "id": comida_id}]
    )
    assert ajuste.valor == 0  # no era liquidable
    assert (detalle.tabla, detalle.registro_id) == ("comida_medico", comida_id)
    with fabrica_sesion_pruebas() as db:
        assert db.get(ComidaMedico, comida_id).anulada is True


def test_registro_fuera_del_periodo_400(fabrica_sesion_pruebas, datos):
    noviembre = _periodo(fabrica_sesion_pruebas, date(2026, 11, 1), date(2026, 11, 30), "abierto")
    cuerpo = AjusteEntrada(
        periodo_id=noviembre,
        accion="anular",
        observacion="x",
        registros=[{"clase": "dieta", "id": datos["dieta_id"]}],
    )
    with fabrica_sesion_pruebas() as db, pytest.raises(DatosInvalidos):
        servicio.registrar_ajuste(db, _lider(datos), cuerpo)
    with fabrica_sesion_pruebas() as db:
        assert db.get(DietaProgramada, datos["dieta_id"]).estado == "programada"

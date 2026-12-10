"""Novedades operativas desde los eventos de P4 y P5, con los servicios reales de P3 y P4.

Antes de integrar, P9 no escuchaba `PETICION_REGISTRADA`, `ENTREGA_MARCADA` ni
`LIMITE_ENVIO_PASADO`: 5 de los 8 tipos de novedad nunca se creaban.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select

from pruebas.modulos.cierre.test_lector_contingencia_t1 import _periodo
from pruebas.modulos.programacion.test_consultas_t5 import publicada
from pruebas.modulos.programacion.test_versiones_t4 import FECHA, base
from sgda.modulos.cierre import operativas
from sgda.modulos.cierre.modelos import Novedad, NovedadDestino, SeguimientoNovedad
from sgda.modulos.peticiones import servicio as peticiones_servicio
from sgda.modulos.peticiones.modelos import PeticionExtra
from sgda.modulos.programacion.modelos import DietaProgramada

assert base
assert publicada


@pytest.fixture
def datos(fabrica_sesion_pruebas, publicada):
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto")
    with fabrica_sesion_pruebas() as db:
        dieta = db.get(DietaProgramada, publicada["dietas"][publicada["ana"]])
        return {
            **publicada,
            "dieta_id": dieta.id,
            "paciente_id": dieta.paciente_id,
            "seccion_id": dieta.seccion_id,
            "servicio_id": dieta.servicio_id,
        }


def _peticion(fabrica, datos, **extra) -> int:
    with fabrica() as db, db.begin():
        peticion = PeticionExtra(
            paciente_id=datos["paciente_id"],
            servicio_id=datos["servicio_id"],
            seccion_id=datos["seccion_id"],
            menu_dieta_id=datos["PALETA DE AGUA"],
            es_dieta=False,
            cantidad=2,
            fecha=FECHA,
            entrega_tipo="franja",
            hora_entrega=datetime(2026, 12, 20, 17, 0),
            franja_id=datos["almuerzo"],
            registrada_por=datos["usuario"],
            registrada_en=datetime(2026, 12, 20, 12, 0),
            **{"estado": "registrada", **extra},
        )
        db.add(peticion)
        db.flush()
        return peticion.id


def _novedades(fabrica) -> list[Novedad]:
    with fabrica() as db:
        return list(db.scalars(select(Novedad).order_by(Novedad.id)))


def test_entrega_marcada_crea_no_entregada_y_no_elaborada(fabrica_sesion_pruebas, datos):
    evento = {
        "dieta_id": datos["dieta_id"],
        "fecha": FECHA.isoformat(),
        "franja_id": datos["almuerzo"],
        "seccion_id": datos["seccion_id"],
        "no_elaborada": False,
    }
    for _ in range(2):  # un evento repetido no duplica (idempotente)
        with fabrica_sesion_pruebas() as db, db.begin():
            operativas.al_entrega_marcada(db, evento)
    peticion = _peticion(fabrica_sesion_pruebas, datos)
    with fabrica_sesion_pruebas() as db, db.begin():
        operativas.al_entrega_marcada(
            db, {**evento, "dieta_id": None, "peticion_id": peticion, "no_elaborada": True}
        )
    no_entregada, no_elaborada = _novedades(fabrica_sesion_pruebas)
    assert (no_entregada.tipo, no_entregada.dieta_programada_id) == (
        "no_entregada",
        datos["dieta_id"],
    )
    assert no_entregada.seccion_id == datos["seccion_id"]
    assert no_entregada.valor_en_juego == Decimal("12800.00")  # costo vigente de BLANDA
    assert (no_elaborada.tipo, no_elaborada.peticion_extra_id) == ("no_elaborada", peticion)
    assert no_elaborada.valor_en_juego == Decimal("3000.00")  # 2 × PALETA DE AGUA
    with fabrica_sesion_pruebas() as db:
        destinos = set(
            db.scalars(
                select(NovedadDestino.rol_codigo).where(
                    NovedadDestino.novedad_id == no_entregada.id
                )
            )
        )
        assert destinos == {"nutricion", "hoteleria"}


def test_limite_envio_pasado_crea_envio_sin_confirmar(fabrica_sesion_pruebas, datos):
    evento = {
        "fecha": FECHA.isoformat(),
        "franja_id": datos["almuerzo"],
        "seccion_id": datos["seccion_id"],
    }
    with fabrica_sesion_pruebas() as db, db.begin():
        operativas.al_limite_envio_pasado(db, evento)
    (novedad,) = _novedades(fabrica_sesion_pruebas)
    assert novedad.tipo == "envio_sin_confirmar"
    assert (novedad.franja_id, novedad.seccion_id) == (datos["almuerzo"], datos["seccion_id"])
    assert novedad.registros_afectados >= 1
    assert novedad.valor_en_juego > 0


def test_peticion_registrada_crea_cambio_dieta_y_muchas_peticiones(
    fabrica_sesion_pruebas, datos, monkeypatch
):
    # Umbral S-14 en 1 producto distinto para la prueba.
    monkeypatch.setattr(peticiones_servicio, "valor", lambda db, parametro: 1)
    peticion = _peticion(fabrica_sesion_pruebas, datos)
    evento = {
        "peticion_id": peticion,
        "paciente_id": datos["paciente_id"],
        "fecha": FECHA.isoformat(),
        "franja_id": datos["almuerzo"],
        "es_dieta": False,
        "cambio_dieta_enviada": True,
    }
    with fabrica_sesion_pruebas() as db, db.begin():
        operativas.al_peticion_registrada(db, evento)
    tipos = {n.tipo: n for n in _novedades(fabrica_sesion_pruebas)}
    assert set(tipos) == {"cambio_dieta_enviada", "muchas_peticiones"}
    assert tipos["cambio_dieta_enviada"].peticion_extra_id == peticion
    muchas = tipos["muchas_peticiones"]
    assert muchas.paciente_id == datos["paciente_id"]

    # P9-D5: al cancelar, las peticiones bajan del umbral y la novedad se cierra sola.
    with fabrica_sesion_pruebas() as db, db.begin():
        db.get(PeticionExtra, peticion).estado = "cancelada"
    with fabrica_sesion_pruebas() as db, db.begin():
        operativas.al_peticion_cancelada(db, evento)
    with fabrica_sesion_pruebas() as db:
        cerrada = db.get(Novedad, muchas.id)
        assert cerrada.estado == "cerrada"
        assert cerrada.resolucion_observacion == operativas.CERRADA_BAJO_UMBRAL
        seguimientos = db.scalars(
            select(SeguimientoNovedad).where(SeguimientoNovedad.novedad_id == muchas.id)
        ).all()
        assert [s.descripcion for s in seguimientos] == [operativas.CERRADA_BAJO_UMBRAL]
        from sgda.modulos.auditoria.modelos import Bitacora

        bitacora = db.scalars(
            select(Bitacora).where(
                Bitacora.tabla == "novedad",
                Bitacora.registro_id == muchas.id,
                Bitacora.accion == "cerrar",
            )
        ).all()
        assert len(bitacora) == 1
        assert bitacora[0].usuario_id is None


def test_novedad_no_se_crea_en_periodo_aprobado(fabrica_sesion_pruebas, publicada):
    _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "aprobado")
    with fabrica_sesion_pruebas() as db:
        dieta = db.get(DietaProgramada, publicada["dietas"][publicada["ana"]])
        evento = {
            "dieta_id": dieta.id,
            "fecha": FECHA.isoformat(),
            "franja_id": publicada["almuerzo"],
            "seccion_id": dieta.seccion_id,
            "no_elaborada": False,
        }
    with fabrica_sesion_pruebas() as db, db.begin():
        operativas.al_entrega_marcada(db, evento)
    assert _novedades(fabrica_sesion_pruebas) == []


def test_revision_tardia_cierra_envio_sin_confirmar_cubierto_por_pc02(
    fabrica_sesion_pruebas, datos
):
    """CL-10 de punta a punta con P5 real: la sección no confirmó su envío (novedad), luego
    llega un envío de contingencia que la cubre y `revisar_periodo` la cierra sola."""
    from types import SimpleNamespace

    from sgda.modulos.cierre import revision
    from sgda.modulos.envios import servicio as envios

    evento = {
        "fecha": FECHA.isoformat(),
        "franja_id": datos["almuerzo"],
        "seccion_id": datos["seccion_id"],
    }
    with fabrica_sesion_pruebas() as db, db.begin():
        operativas.al_limite_envio_pasado(db, evento)
    (novedad,) = _novedades(fabrica_sesion_pruebas)
    with fabrica_sesion_pruebas() as db, db.begin():
        envios.crear_envio_contingencia(
            db,
            fecha=FECHA,
            franja_id=datos["almuerzo"],
            seccion_id=datos["seccion_id"],
            paciente_id=None,
            enviado_en=datetime(2026, 12, 20, 17, 40),
            usuario_id=datos["usuario"],
            fila_carga_id=None,
        )
    periodo_id = novedad.periodo_id
    with fabrica_sesion_pruebas() as db:
        resultado = revision.revisar_periodo(
            db, SimpleNamespace(datos={"periodo_id": periodo_id, "carga_id": None}), "yo"
        )
    assert resultado["cerradas"] == 1
    with fabrica_sesion_pruebas() as db:
        cerrada = db.get(Novedad, novedad.id)
        assert cerrada.estado == "cerrada"
        assert cerrada.resolucion_observacion == "Resuelta por datos tardíos."

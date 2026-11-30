"""Pruebas de `core.db` contra MySQL en Docker [LT 13.2], [guía B1 T4]."""

from __future__ import annotations

import threading
import time

import pytest
from sqlalchemy import Integer
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sgda.core.concurrencia import bloquear
from sgda.core.db import caso_de_uso


class BasePrueba(DeclarativeBase):
    """Base aparte: no contamina la metadata real del esquema (T7)."""


class CuentaPrueba(BasePrueba):
    __tablename__ = "t_cuenta_prueba"
    id: Mapped[int] = mapped_column(primary_key=True)
    saldo: Mapped[int] = mapped_column(Integer, default=0)


@pytest.fixture
def tabla_cuentas(motor_mysql):
    BasePrueba.metadata.drop_all(motor_mysql)
    BasePrueba.metadata.create_all(motor_mysql)
    yield
    BasePrueba.metadata.drop_all(motor_mysql)


def test_una_excepcion_en_caso_de_uso_deja_la_base_sin_cambios(
    fabrica_sesion_pruebas, tabla_cuentas
):
    @caso_de_uso
    def inserta_y_falla(db):
        db.add(CuentaPrueba(id=1, saldo=10))
        raise RuntimeError("algo falló a mitad del caso de uso")

    with fabrica_sesion_pruebas() as db, pytest.raises(RuntimeError):
        inserta_y_falla(db)

    with fabrica_sesion_pruebas() as db:
        assert db.get(CuentaPrueba, 1) is None


def test_deadlock_cruzado_se_reintenta_una_vez_y_termina(fabrica_sesion_pruebas, tabla_cuentas):
    with fabrica_sesion_pruebas() as db:
        db.add_all([CuentaPrueba(id=1, saldo=0), CuentaPrueba(id=2, saldo=0)])
        db.commit()

    errores: list[Exception] = []

    def operacion(primero: int, segundo: int):
        @caso_de_uso
        def cuerpo(db):
            a = bloquear(db, CuentaPrueba, primero)
            time.sleep(0.5)  # fuerza el cruce de bloqueos entre los dos hilos
            b = bloquear(db, CuentaPrueba, segundo)
            a.saldo += 1
            b.saldo += 1

        try:
            with fabrica_sesion_pruebas() as db:
                cuerpo(db)
        except Exception as error:  # noqa: BLE001
            errores.append(error)

    hilo_a = threading.Thread(target=operacion, args=(1, 2))
    hilo_b = threading.Thread(target=operacion, args=(2, 1))
    hilo_a.start()
    hilo_b.start()
    hilo_a.join()
    hilo_b.join()

    # Ninguna operación falla: la víctima del deadlock se reintenta y termina.
    assert not errores, f"una operación falló pese al reintento: {errores}"
    # Y nada se pierde: cada cuenta recibió +1 de cada operación.
    with fabrica_sesion_pruebas() as db:
        assert db.get(CuentaPrueba, 1).saldo == 2
        assert db.get(CuentaPrueba, 2).saldo == 2

from datetime import UTC, datetime

from sgda.core.concurrencia import mensaje_conflicto


def test_mensaje_conflicto_usa_la_hora_de_bogota():
    # 2026-01-15 17:48 UTC == 12:48 en Bogotá (UTC-5).
    cuando = datetime(2026, 1, 15, 17, 48, tzinfo=UTC)
    texto = mensaje_conflicto("Este piso", "J. Ríos", cuando)
    assert texto == "Este piso ya fue confirmado por J. Ríos a las 12:48."


def test_mensaje_conflicto_admite_otra_accion():
    cuando = datetime(2026, 1, 15, 17, 48, tzinfo=UTC)
    texto = mensaje_conflicto("El periodo", "M. Ortega", cuando, accion="aprobado")
    assert texto == "El periodo ya fue aprobado por M. Ortega a las 12:48."

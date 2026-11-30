from datetime import UTC, date, datetime

from sgda.core import tiempo


def test_fecha_local_a_las_2330_de_bogota_es_el_dia_anterior_en_utc():
    # 2026-01-15 23:30 en Bogotá == 2026-01-16 04:30 UTC (Bogotá es UTC-5).
    instante_utc = datetime(2026, 1, 16, 4, 30, tzinfo=UTC)
    assert tiempo.fecha_local(instante_utc) == date(2026, 1, 15)


def test_a_local_interpreta_un_instante_sin_zona_como_utc():
    sin_zona = datetime(2026, 1, 16, 4, 30)
    local = tiempo.a_local(sin_zona)
    assert local.date() == date(2026, 1, 15)
    assert local.hour == 23


def test_inicio_del_dia_local_es_las_0500_utc():
    inicio = tiempo.inicio_del_dia_local(date(2026, 1, 15))
    assert inicio == datetime(2026, 1, 15, 5, 0, tzinfo=UTC)


def test_ahora_utc_tiene_zona_utc():
    ahora = tiempo.ahora_utc()
    assert ahora.tzinfo is UTC

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest

from sgda.core.errores import DatosInvalidos
from sgda.modulos.programacion import dominio
from sgda.modulos.programacion.dominio import Termino
from sgda.modulos.programacion.lector import leer_lista_dinamica

NORMAL, BLANDA, HIPO, HIPOSODICA, NTC, NVO, BLANDA_CLARA = 1, 2, 3, 4, 5, 6, 7
PALETA, AGUA, GELATINA, FRUTA, CALDO = 21, 22, 23, 24, 25
DESAYUNO, ALMUERZO, ONCES, CENA = 31, 33, 34, 35

DICCIONARIO = dominio.diccionario_de(
    [
        Termino("NORMAL", "dieta", NORMAL),
        Termino("BLANDA", "dieta", BLANDA),
        Termino("BLANDA CLARA", "dieta", BLANDA_CLARA),
        Termino("HIPOGLUCIDA O HIPOCALORICA", "dieta", HIPO),
        Termino("DIABETICA II O HIPOCALORICA", "dieta", HIPO),
        Termino("HIPOSODICA", "dieta", HIPOSODICA),
        Termino("NORMAL TODO COCIDO", "dieta", NTC),
        Termino("NTC", "dieta", NTC),
        Termino("NADA VIA ORAL", "dieta", NVO),
        Termino("TODO COCIDO", "derivacion"),
        Termino("SUAVE", "derivacion"),
        Termino("TRASTORNO DE DEGLUCION", "derivacion"),
        Termino("PALETA DE AGUA", "adicional", PALETA),
        Termino("PALETA", "adicional", PALETA),
        Termino("BOTELLA DE AGUA", "adicional", AGUA),
        Termino("GELATINA", "adicional", GELATINA),
        Termino("FRUTA", "adicional", FRUTA),
        Termino("CALDO", "adicional", CALDO),
    ]
)
PREFIJOS = {
    "DESAYUNO": DESAYUNO,
    "ALMUERZO": ALMUERZO,
    "ONCES": ONCES,
    "CENA": CENA,
    "COMIDA": CENA,
}
COSTOS = {
    NORMAL: Decimal("12000"),
    BLANDA: Decimal("12800"),
    HIPO: Decimal("13500"),
    HIPOSODICA: Decimal("13000"),
    NTC: Decimal("12500"),
    NVO: Decimal("0"),
    BLANDA_CLARA: Decimal("12800"),
}


def _lista(ruta: Path, filas: list[list]) -> Path:
    libro = openpyxl.Workbook()
    hoja = libro.active
    for fila in filas:
        hoja.append(fila)
    libro.save(ruta)
    return ruta


ENCABEZADO_DIETA = ["Dieta", "Observaciones", "Restricciones", "Espacio Servicio de Alimentos"]


@pytest.fixture
def lista(tmp_path) -> Path:
    return _lista(
        tmp_path / "lista.xlsx",
        [
            ["SOLICITUD DE DIETAS HOSPITALIZACION"],
            [],
            ["TRIANGULO: 05C QUINTO CENTRAL"],
            ["Cama", "50501"],
            ["Paciente", "ANA PRUEBA UNO"],
            ["Área de servicio", "ESTANCIA GENERAL"],
            ["Fecha", "4 de mayo de 2026 15:43"],
            ENCABEZADO_DIETA,
            [
                "BLANDA / HIPOGLUCIDA O HIPOCALORICA / HIPOSODICA",
                "ALMUERZO Y CENA: + PALETA DE AGUA",
                "NO LÁCTEOS",
                "Kiwi + Paleta",
            ],
            ["Cama", "50502", "Paciente", "LUIS PRUEBA DOS"],
            ["Área de servicio", "CUIDADOS INTENSIVOS MÉDICOS (ADULTOS)"],
            ["Fecha", "5 de mayo de 2026 08:10"],
            ENCABEZADO_DIETA,
            ["HIPOGRASA", "", "", ""],
            ["Fecha", "4 de mayo de 2026 22:00"],
            ENCABEZADO_DIETA,
            ["NADA VIA ORAL", "1 BOTELLA DE AGUA PARA LA JEFE", "", ""],
            ["TRIANGULO:", "02C UCI POS QUIRURGICA"],
            ["Cama", "CICO05"],
            ["Paciente", "SOFIA PRUEBA TRES"],
            ["Área de servicio", "ESTANCIA GENERAL"],
            ["Fecha", ""],
            ENCABEZADO_DIETA,
            ["NORMAL TODO COCIDO\nBLANDA CLARA", "DAR ONCES", "1 LIQUIDO", ""],
        ],
    )


def test_s28_lee_los_bloques_de_la_lista(lista):
    filas = leer_lista_dinamica(lista).filas()
    assert [(f["seccion_codigo"], f["cama"], f["registro"]) for f in filas] == [
        ("05C", "50501", 1),
        ("05C", "50502", 1),
        ("05C", "50502", 2),
        ("02C", "CICO05", 1),
    ]
    ana = filas[0]
    assert ana["seccion_nombre"] == "QUINTO CENTRAL"
    assert ana["paciente"] == "ANA PRUEBA UNO"
    assert ana["area_servicio"] == "ESTANCIA GENERAL"
    assert ana["ordenada_en"] == "2026-05-04T15:43"
    assert ana["dieta_texto"] == "BLANDA / HIPOGLUCIDA O HIPOCALORICA / HIPOSODICA"
    assert ana["observaciones_texto"] == "ALMUERZO Y CENA: + PALETA DE AGUA"
    assert ana["restricciones"] == "NO LÁCTEOS"
    assert filas[1]["paciente"] == "LUIS PRUEBA DOS"
    assert filas[3]["seccion_nombre"] == "UCI POS QUIRURGICA"
    assert filas[3]["dieta_texto"] == "NORMAL TODO COCIDO\nBLANDA CLARA"
    assert filas[3]["ordenada_en"] is None


def test_s35_no_lee_espacio_servicio_de_alimentos(lista):
    for fila in leer_lista_dinamica(lista).filas():
        assert "Kiwi" not in " ".join(str(v) for v in fila.values())


def test_s30_dos_registros_del_mismo_paciente_son_dos_filas(lista):
    luis = [f for f in leer_lista_dinamica(lista).filas() if f["cama"] == "50502"]
    assert [(f["registro"], f["dieta_texto"]) for f in luis] == [
        (1, "HIPOGRASA"),
        (2, "NADA VIA ORAL"),
    ]
    assert luis[1]["ordenada_en"] == "2026-05-04T22:00"


def test_s34_area_de_servicio_se_guarda_tal_cual(lista):
    luis = leer_lista_dinamica(lista).filas()[1]
    assert luis["area_servicio"] == "CUIDADOS INTENSIVOS MÉDICOS (ADULTOS)"
    assert luis["seccion_codigo"] == "05C"


def test_lista_sin_triangulo_se_rechaza(tmp_path):
    ruta = _lista(tmp_path / "x.xlsx", [["SOLICITUD"], ["Cama", "1"]])
    with pytest.raises(DatosInvalidos) as error:
        leer_lista_dinamica(ruta)
    assert "no está debajo de ningún «TRIANGULO»" in error.value.mensaje


def test_lista_vacia_se_rechaza(tmp_path):
    ruta = _lista(tmp_path / "vacia.xlsx", [["SOLICITUD DE DIETAS"]])
    with pytest.raises(DatosInvalidos) as error:
        leer_lista_dinamica(ruta)
    assert error.value.mensaje == "No se pudo leer «vacia.xlsx»: no trae ninguna fila «TRIANGULO»."


def test_cama_sin_dieta_se_rechaza(tmp_path):
    ruta = _lista(
        tmp_path / "x.xlsx",
        [["TRIANGULO: 05C QUINTO CENTRAL"], ["Cama", "50501"], ["Paciente", "ANA"]],
    )
    with pytest.raises(DatosInvalidos) as error:
        leer_lista_dinamica(ruta)
    assert error.value.mensaje == "La cama 50501 de QUINTO CENTRAL no trae dieta."


def test_triangulo_sin_codigo_se_rechaza(tmp_path):
    ruta = _lista(tmp_path / "x.xlsx", [["TRIANGULO: QUINTO CENTRAL"]])
    with pytest.raises(DatosInvalidos):
        leer_lista_dinamica(ruta)


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("4 de mayo de 2026 15:43", datetime(2026, 5, 4, 15, 43)),
        ("12 de diciembre de 2026", datetime(2026, 12, 12, 0, 0)),
        ("04/12/2026 07:05", datetime(2026, 12, 4, 7, 5)),
        ("", None),
        ("31 de febrero de 2026 10:00", None),
        ("4 de brumario de 2026", None),
    ],
)
def test_fecha_de_la_orden(texto, esperado):
    assert dominio.fecha_de_orden(texto) == esperado


def test_s31_combinacion_con_barras():
    resultado = dominio.reconocer_dietas(
        "BLANDA / HIPOGLUCIDA O HIPOCALORICA / HIPOSODICA", DICCIONARIO
    )
    assert resultado.dietas == [BLANDA, HIPO, HIPOSODICA]
    assert resultado.desconocidos == []


def test_s31_combinacion_en_renglones_y_espacios():
    resultado = dominio.reconocer_dietas("NORMAL TODO COCIDO\nBLANDA CLARA", DICCIONARIO)
    assert resultado.dietas == [NTC, BLANDA_CLARA]


def test_s19_el_nombre_mas_largo_gana_y_las_derivaciones_no_se_cobran():
    assert dominio.reconocer_dietas("NORMAL TODO COCIDO", DICCIONARIO).dietas == [NTC]
    blanda = dominio.reconocer_dietas("Blanda todo cocido", DICCIONARIO)
    assert blanda.dietas == [BLANDA]
    assert blanda.derivaciones == ["TODO COCIDO"]
    deglucion = dominio.reconocer_dietas("BLANDA SUAVE TRASTORNO DE DEGLUCION", DICCIONARIO)
    assert deglucion.dietas == [BLANDA]
    assert deglucion.derivaciones == ["SUAVE", "TRASTORNO DE DEGLUCION"]


def test_las_tildes_y_mayusculas_no_importan():
    assert dominio.reconocer_dietas("hipoglúcida o hipocalórica", DICCIONARIO).dietas == [HIPO]


def test_un_texto_aprendido_cuenta_como_la_dieta():
    assert dominio.reconocer_dietas("DIABETICA II O HIPOCALORICA", DICCIONARIO).dietas == [HIPO]


def test_termino_desconocido_trae_sugerencia():
    resultado = dominio.reconocer_dietas("BLANDA / HIPOSODIKA", DICCIONARIO)
    assert resultado.dietas == [BLANDA]
    assert resultado.desconocidos == [
        dominio.TerminoDesconocido(texto="HIPOSODIKA", sugerencia="HIPOSODICA")
    ]
    raro = dominio.reconocer_dietas("XYZ", DICCIONARIO)
    assert raro.desconocidos == [dominio.TerminoDesconocido(texto="XYZ", sugerencia=None)]


def test_la_misma_dieta_dos_veces_cuenta_una():
    assert dominio.reconocer_dietas("BLANDA / BLANDA", DICCIONARIO).dietas == [BLANDA]


def test_s31_se_cobra_la_mas_cara():
    dietas = [BLANDA, HIPO, HIPOSODICA]
    assert dominio.dieta_que_se_cobra(dietas, COSTOS, {NVO}) == HIPO


def test_s31_empate_se_cobra_la_primera_del_texto():
    assert dominio.dieta_que_se_cobra([BLANDA_CLARA, BLANDA], COSTOS, {NVO}) == BLANDA_CLARA


def test_s31_una_dieta_sin_precio_en_la_franja_no_cuenta():
    costos = {**COSTOS, HIPO: None}
    assert dominio.dieta_que_se_cobra([BLANDA, HIPO], costos, {NVO}) == BLANDA


def test_s31_nada_via_oral_combinada_cobra_la_otra_y_avisa():
    assert dominio.dieta_que_se_cobra([NVO, BLANDA], COSTOS, {NVO}) == BLANDA
    assert dominio.aviso_nada_via_oral([NVO, BLANDA], {NVO}) is True
    assert dominio.aviso_nada_via_oral([BLANDA], {NVO}) is False


def test_s33_nada_via_oral_sola_queda_como_nada_via_oral():
    assert dominio.dieta_que_se_cobra([NVO], COSTOS, {NVO}) == NVO
    assert dominio.aviso_nada_via_oral([NVO], {NVO}) is False


def test_sin_dietas_no_hay_nada_que_cobrar():
    assert dominio.dieta_que_se_cobra([], COSTOS, {NVO}) is None


def test_s32_observaciones_por_franja():
    partes = dominio.partir_observaciones(
        "LLEVAR LOS ALIMENTOS CALIENTES. DESAYUNO: INCLUIR CALDO ALMUERZO Y CENA: + PALETA DE AGUA",
        PREFIJOS,
    )
    assert partes == [
        dominio.ParteObservacion(franjas=None, texto="LLEVAR LOS ALIMENTOS CALIENTES"),
        dominio.ParteObservacion(franjas=frozenset({DESAYUNO}), texto="INCLUIR CALDO"),
        dominio.ParteObservacion(franjas=frozenset({ALMUERZO, CENA}), texto="+ PALETA DE AGUA"),
    ]
    assert dominio.observaciones_de_la_franja(partes, ALMUERZO) == [
        "LLEVAR LOS ALIMENTOS CALIENTES",
        "+ PALETA DE AGUA",
    ]
    assert dominio.observaciones_de_la_franja(partes, DESAYUNO) == [
        "LLEVAR LOS ALIMENTOS CALIENTES",
        "INCLUIR CALDO",
    ]
    assert dominio.observaciones_de_la_franja(partes, ONCES) == ["LLEVAR LOS ALIMENTOS CALIENTES"]


def test_s32_sin_prefijo_vale_para_todas():
    partes = dominio.partir_observaciones("AISLAMIENTO AMARILLO - PROTECTIVO", PREFIJOS)
    assert partes == [
        dominio.ParteObservacion(franjas=None, texto="AISLAMIENTO AMARILLO - PROTECTIVO")
    ]
    assert dominio.partir_observaciones("", PREFIJOS) == []


def test_s32_adicionales_con_cantidad():
    adicionales = dominio.detectar_adicionales(
        ["+ PALETA DE AGUA", "1 BOTELLA DE AGUA PARA LA JEFE", "2 gelatinas no", "GELATINA"],
        DICCIONARIO,
    )
    assert adicionales == [
        dominio.AdicionalDetectado(menu_dieta_id=PALETA, cantidad=1, texto="PALETA DE AGUA"),
        dominio.AdicionalDetectado(menu_dieta_id=AGUA, cantidad=1, texto="BOTELLA DE AGUA"),
        dominio.AdicionalDetectado(menu_dieta_id=GELATINA, cantidad=1, texto="GELATINA"),
    ]
    dos = dominio.detectar_adicionales(["3 CALDO"], DICCIONARIO)
    assert dos == [dominio.AdicionalDetectado(menu_dieta_id=CALDO, cantidad=3, texto="CALDO")]


def test_s32_lo_que_no_se_reconoce_no_es_adicional():
    assert dominio.detectar_adicionales(["PORCIONES PEDIATRICAS", "***PQD***"], DICCIONARIO) == []


def test_s33_nada_via_oral_conserva_sus_adicionales(lista):
    nvo = leer_lista_dinamica(lista).filas()[2]
    partes = dominio.partir_observaciones(nvo["observaciones_texto"], PREFIJOS)
    textos = dominio.observaciones_de_la_franja(partes, ALMUERZO)
    assert dominio.detectar_adicionales(textos, DICCIONARIO) == [
        dominio.AdicionalDetectado(menu_dieta_id=AGUA, cantidad=1, texto="BOTELLA DE AGUA")
    ]


@pytest.mark.parametrize(
    ("observaciones", "esperado"),
    [
        ("DAR ONCES", True),
        ("ONCES: FRUTA", True),
        ("ALMUERZO: FRUTA", False),
        ("LLEVAR CALIENTE", False),
    ],
)
def test_s36_onces_pedidas_por_observacion(observaciones, esperado):
    partes = dominio.partir_observaciones(observaciones, PREFIJOS)
    assert dominio.pide_onces(partes, ONCES) is esperado


def test_s37_la_misma_lista_sirve_para_varias_franjas(lista):
    ana = leer_lista_dinamica(lista).filas()[0]
    partes = dominio.partir_observaciones(ana["observaciones_texto"], PREFIJOS)
    almuerzo = dominio.detectar_adicionales(
        dominio.observaciones_de_la_franja(partes, ALMUERZO), DICCIONARIO
    )
    desayuno = dominio.detectar_adicionales(
        dominio.observaciones_de_la_franja(partes, DESAYUNO), DICCIONARIO
    )
    assert [a.menu_dieta_id for a in almuerzo] == [PALETA]
    assert desayuno == []


def test_palabras_tolera_puntuacion_comun():
    reconocida = dominio.reconocer_dietas("BLANDA, HIPOSODICA; (NORMAL).", DICCIONARIO)
    assert reconocida.dietas == [BLANDA, HIPOSODICA, NORMAL]
    assert reconocida.desconocidos == []


def test_leer_csv_soporta_latin1_y_punto_y_coma():
    from sgda.modulos.programacion.lector import tabla_desde_bytes

    contenido = "Sección;Paciente;Dieta\n05C;Ána Ñuñez;BLANDA\n".encode("latin-1")
    filas = tabla_desde_bytes(contenido, "lista.csv")
    assert filas == [["Sección", "Paciente", "Dieta"], ["05C", "Ána Ñuñez", "BLANDA"]]

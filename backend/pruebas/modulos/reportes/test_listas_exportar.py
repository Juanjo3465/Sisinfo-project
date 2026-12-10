"""Listas exportables de [API 16] y Por despachar, sin base de datos [guía P11 T3b].

- Los **espejos** de filtros de `reportes/esquemas.py` no se separan de la lista blanca
  del `GET` de su dueño (las pruebas sí pueden importar los `esquemas` ajenos).
- Columnas: los textos clínicos solo para quien ve datos de salud (CL-08), nunca la
  historia clínica ni documentos.
- Orden de la guía del carro.
"""

from __future__ import annotations

import inspect
from datetime import date

import pytest
from pydantic import BaseModel, ValidationError

from sgda.core.seguridad import UsuarioActual
from sgda.modulos.acceso.esquemas import FiltrosCambiosUsuarios
from sgda.modulos.cargas.esquemas import FiltrosCargas
from sgda.modulos.consumos_medicos.esquemas import FiltrosComidasMedico
from sgda.modulos.convenios.esquemas import FiltrosCambiosConvenio
from sgda.modulos.programacion.esquemas import FiltrosConsumos, FiltrosDietas, FiltrosVersiones
from sgda.modulos.reportes import esquemas, exportacion, listas
from sgda.modulos.reportes.puertos import FilaDespacho

PARES = [
    (esquemas.EspejoDietas, FiltrosDietas),
    (esquemas.EspejoVersiones, FiltrosVersiones),
    (esquemas.EspejoConsumos, FiltrosConsumos),
    (esquemas.EspejoCargas, FiltrosCargas),
    (esquemas.EspejoCambiosConvenio, FiltrosCambiosConvenio),
    (esquemas.EspejoComidasMedico, FiltrosComidasMedico),
    (esquemas.EspejoCambiosUsuarios, FiltrosCambiosUsuarios),
]


def _forma(modelo: type[BaseModel]) -> dict:
    return {
        nombre: (str(campo.annotation), campo.default, tuple(map(str, campo.metadata)))
        for nombre, campo in modelo.model_fields.items()
    }


def _propiedades(modelo: type[BaseModel]) -> set[str]:
    return {n for n, v in inspect.getmembers(modelo) if isinstance(v, property)}


@pytest.mark.parametrize(("espejo", "dueno"), PARES, ids=[d.__name__ for _, d in PARES])
def test_espejo_igual_a_la_lista_blanca_del_dueno(espejo, dueno):
    assert _forma(espejo) == _forma(dueno)
    assert espejo.model_config.get("extra") == dueno.model_config.get("extra") == "forbid"
    assert _propiedades(dueno) <= _propiedades(espejo)
    assert getattr(espejo, "tope_dias", None) == getattr(dueno, "tope_dias", None)
    # Mismo resultado por defecto (rango resuelto, etc.).
    assert espejo().model_dump() == dueno().model_dump()


@pytest.mark.parametrize(("espejo", "dueno"), PARES, ids=[d.__name__ for _, d in PARES])
def test_exportar_es_el_espejo_mas_formato(espejo, dueno):
    exportar = next(
        c for c in vars(esquemas).values() if isinstance(c, type) and espejo in c.__bases__
    )
    assert set(exportar.model_fields) == set(dueno.model_fields) | {"formato"}
    assert exportar.model_config.get("extra") == "forbid"
    with pytest.raises(ValidationError):
        exportar(formato="csv")  # D4: CSV no se expone


@pytest.mark.parametrize(
    "datos",
    [
        {"tipos": "censo_urgencias, biometrico"},
        {"tipos": " , "},
        {"periodo_id": 3},
        {"fecha_servicio": "2026-11-10"},
        {"desde": "2026-11-01", "hasta": "2026-11-10"},
    ],
)
def test_espejo_de_cargas_valida_igual(datos):
    assert esquemas.EspejoCargas(**datos).model_dump() == FiltrosCargas(**datos).model_dump()
    assert esquemas.EspejoCargas(**datos).lista_tipos == FiltrosCargas(**datos).lista_tipos


@pytest.mark.parametrize(
    "datos", [{"tipos": "otro"}, {"desde": "2026-01-01", "hasta": "2026-12-31"}]
)
def test_espejo_de_cargas_rechaza_igual(datos):
    with pytest.raises(Exception) as del_dueno:  # noqa: PT011 - ValidationError o RangoInvalido
        FiltrosCargas(**datos)
    with pytest.raises(type(del_dueno.value)):
        esquemas.EspejoCargas(**datos)


def test_catalogo_cubre_api_16_sin_liquidacion():
    assert set(listas.LISTAS) == {
        "dietas_programadas",
        "versiones_programacion",
        "consumos_paciente",
        "cargas",
        "cambios_convenio",
        "comidas_medico",
        "cambios_usuarios",
        "historial_reportes",
        "peticiones_extra",
        "envios",
        "novedades",
        "ajustes_periodo",
    }
    for fuente in [*listas.LISTAS, listas.FUENTE_POR_DESPACHAR]:
        assert exportacion.obtener_fuente(fuente).nombre == fuente
    assert not any("liquidacion" in f for f in listas.LISTAS)


# --- Columnas: Ley 1581 y CL-08 ---------------------------------------------------------


def _usuario(rol: str, permisos: set[str]) -> UsuarioActual:
    return UsuarioActual(
        id=1,
        usuario="u",
        nombre="u",
        rol=rol,
        rol_base=None,
        es_lider=False,
        permisos=frozenset(permisos),
        sesion_id=1,
    )


HOTELERIA = _usuario("hoteleria", {"dietas.consultar", listas.PERMISO_DESCARGAR_LISTA})
NUTRICION = _usuario(
    "nutricion", {"dietas.consultar", "programacion.cargar", listas.PERMISO_DESCARGAR_LISTA}
)
CONTRATISTA = _usuario(
    "contratista", {"dietas.consultar", "envios.confirmar", listas.PERMISO_DESCARGAR_LISTA}
)


def _titulos(fuente: str, usuario: UsuarioActual) -> list[str]:
    return [col.titulo for col in listas.LISTAS[fuente].columnas(usuario)]


def test_cl08_hoteleria_no_recibe_columnas_clinicas_y_nutricion_si():
    clinicas = {"Dieta ordenada", "Observaciones", "Restricciones"}
    assert not clinicas & set(_titulos("dietas_programadas", HOTELERIA))
    assert clinicas <= set(_titulos("dietas_programadas", NUTRICION))


@pytest.mark.parametrize("fuente", sorted(listas.LISTAS))
@pytest.mark.parametrize("usuario", [HOTELERIA, NUTRICION])
def test_ley_1581_ninguna_lista_exporta_historia_clinica_ni_documento(fuente, usuario):
    elemento = {
        "paciente": {"nombre": "Paciente Sintético", "historia_clinica": "HC-000"},
        "medico": {"documento": "1000000000", "nombre_completo": "Médico Sintético"},
        "historia_clinica": "HC-000",
        "documento": "1000000000",
    }
    valores = [col.extraer(elemento) for col in listas.LISTAS[fuente].columnas(usuario)]
    assert "HC-000" not in map(str, valores)
    assert "1000000000" not in map(str, valores)


def test_celdas_con_diccionarios_van_como_json_texto():
    col = listas.c("Antes", "antes")
    assert col.extraer({"antes": {"b": 1, "a": "=1+1"}}) == '{"a": "=1+1", "b": 1}'
    assert listas.c("X", "a.b", "c").extraer({"a": {"b": None}, "c": 3}) == 3
    assert listas.c("X", "a.b").extraer({"a": "texto"}) is None


# --- Por despachar --------------------------------------------------------------------


def _fila(servicio, seccion, prioridad, cama="101"):
    return FilaDespacho(servicio, seccion, prioridad, cama, "BLANDA", "Sin sal", "Alergia X")


def test_cl08_orden_por_grupo_de_p3_y_prioridad_estricta():
    filas = [
        _fila("Piso 4", "Norte", 3),
        _fila("Piso 10", "Sur", 1),
        _fila("Piso 4", "Norte", 1),
        _fila("Piso 10", "Sur", 2),
        _fila("Piso 4", "Norte", 2),
    ]
    ordenadas = listas.ordenar_despacho(filas)
    assert [(f.servicio, f.prioridad_orden) for f in ordenadas] == [
        ("Piso 4", 1),
        ("Piso 4", 2),
        ("Piso 4", 3),
        ("Piso 10", 1),
        ("Piso 10", 2),
    ]


class _DobleDespacho:
    def __init__(self, filas):
        self.filas = filas
        self.pedido = None

    def lista_por_despachar(self, db, fecha, franja_id, servicio_id=None, seccion_id=None):
        self.pedido = (fecha, franja_id, servicio_id, seccion_id)
        return list(self.filas)


@pytest.fixture
def despacho(monkeypatch):
    doble = _DobleDespacho([_fila("Piso 4", "Norte", 2), _fila("Piso 4", "Norte", 1)])
    monkeypatch.setattr(listas.puertos, "puerto_programacion", lambda: doble)
    return doble


FILTROS = {"fecha": "2026-11-10", "franja_id": 3, "servicio_id": 4}


@pytest.mark.parametrize(
    ("usuario", "clinico"), [(HOTELERIA, False), (NUTRICION, True), (CONTRATISTA, True)]
)
def test_cl08_pdf_omite_textos_clinicos_para_hoteleria(despacho, usuario, clinico):
    tabla = listas._generar_despacho(None, exportacion.Solicitante.de_usuario(usuario), FILTROS)
    assert ("Dieta" in tabla.columnas) is clinico
    textos = {str(v) for fila in tabla.filas for v in fila}
    assert ({"BLANDA", "Sin sal", "Alergia X"} <= textos) is clinico
    assert [fila[2] for fila in tabla.filas] == [1, 2]
    assert despacho.pedido == (date(2026, 11, 10), 3, 4, None)


def test_por_despachar_sin_permiso_tambien_en_el_trabajador(despacho):
    from sgda.core.errores import SinPermiso

    sin = exportacion.Solicitante(1, "enfermeria", None, frozenset({"dietas.consultar"}))
    with pytest.raises(SinPermiso):
        listas._generar_despacho(None, sin, FILTROS)


def test_por_despachar_sin_puerto_responde_no_disponible(monkeypatch):
    monkeypatch.setattr(listas.puertos, "puerto_programacion", lambda: None)
    with pytest.raises(listas.FuenteNoDisponible) as error:
        listas._generar_despacho(None, exportacion.Solicitante.de_usuario(HOTELERIA), FILTROS)
    assert error.value.http == 503


def test_solicitante_conserva_lider_y_rehace_el_usuario():
    lider = _usuario("hoteleria_lider", {"reportes.consultar"})
    lider = UsuarioActual(**{**lider.__dict__, "es_lider": True, "rol_base": "hoteleria"})
    solicitante = exportacion.Solicitante.de_usuario(lider)
    vuelta = exportacion.Solicitante.desde_json(solicitante.a_json()).como_usuario()
    assert (vuelta.id, vuelta.rol, vuelta.rol_base, vuelta.es_lider) == (
        1,
        "hoteleria_lider",
        "hoteleria",
        True,
    )
    assert vuelta.permisos == lider.permisos and vuelta.nombre == ""
    # Un trabajo encolado antes de T3b (sin `es_lider`) sigue leyéndose.
    assert not exportacion.Solicitante.desde_json({"id": 1, "rol": "x"}).es_lider

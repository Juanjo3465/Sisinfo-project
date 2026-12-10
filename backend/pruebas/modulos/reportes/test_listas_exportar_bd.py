"""`…/exportar` de las listas de [API 16] y Por despachar contra MySQL 8 [guía P11 T3b].

Las listas que ya están en `main` leen del servicio real de su dueño (base vacía o
con su servicio sustituido por filas sintéticas cuando hace falta contenido); las de
P4, P5 y P9 van por los dobles de los puertos. Casos: lista vacía, más filas que el
umbral (202 y paginado completo), filtros inválidos, permisos del dueño e inyección de
fórmulas. Requiere `SGDA_TEST_BD_URL`; sin ella se omite. Datos sintéticos.
"""

from __future__ import annotations

import io
from dataclasses import replace
from datetime import date, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import func, select

from sgda.core.db import sesion_bd
from sgda.core.errores import registrar_manejadores_error
from sgda.core.modelos import Trabajo
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.acceso.modelos import Rol, Usuario
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.reportes import exportacion, listas, puertos
from sgda.modulos.reportes.api import router
from sgda.modulos.reportes.puertos import FilaDespacho

from .dobles import todos_los_dobles

PREFIJO = "/api/v1"
MALICIOSO = '=HYPERLINK("http://ejemplo.test","clic")'


@pytest.fixture
def base(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr(
        "sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas, raising=False
    )
    from sgda.modulos.auditoria import manejadores as _auditoria  # noqa: F401

    with fabrica_sesion_pruebas() as db, db.begin():
        rol = Rol(
            codigo="hoteleria",
            nombre="Hotelería",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/inicio",
        )
        db.add(rol)
        db.flush()
        fila = Usuario(
            usuario="uexporta",
            nombre_completo="Usuario Exporta",
            documento="D-901",
            correo="uexporta@example.test",
            rol_id=rol.id,
            estado="activo",
            acceso_desde=date(2020, 1, 1),
            contrasena_hash="no-se-usa",
            contrasena_cambiada_en=datetime(2026, 1, 1),
            debe_cambiar_contrasena=False,
            creado_en=datetime(2026, 1, 1),
            version=1,
        )
        db.add(fila)
        db.flush()
        usuario_id = fila.id

    puertos.limpiar_puertos()
    dobles = todos_los_dobles()
    for nombre, doble in dobles.items():
        puertos.registrar_puerto(nombre, doble)

    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router, prefix=PREFIJO)

    def abrir():
        with fabrica_sesion_pruebas() as db:
            yield db

    app.dependency_overrides[sesion_bd] = abrir
    cliente = TestClient(app)

    def como(rol: str, permisos: set[str], rol_base: str | None = None) -> None:
        usuario = UsuarioActual(
            id=usuario_id,
            usuario="uexporta",
            nombre="Usuario Exporta",
            rol=rol,
            rol_base=rol_base,
            es_lider=False,
            permisos=frozenset(permisos),
            sesion_id=1,
        )
        app.dependency_overrides[usuario_actual] = lambda: usuario

    yield {"cliente": cliente, "como": como, "dobles": dobles, "fabrica": fabrica_sesion_pruebas}
    puertos.limpiar_puertos()


def _filas(respuesta) -> list[tuple]:
    hoja = load_workbook(io.BytesIO(respuesta.content)).active
    return list(hoja.iter_rows(values_only=True))


def _exportaciones(fabrica) -> list[Bitacora]:
    with fabrica() as db:
        return list(db.scalars(select(Bitacora).where(Bitacora.accion == "exportar")))


# Ruta, quién la puede pedir (rol, permisos) según el servicio de su dueño.
EN_MAIN = [
    ("/dietas-programadas/exportar", "hoteleria", {"dietas.consultar"}),
    ("/versiones-programacion/exportar", "nutricion", {"programacion.cargar"}),
    ("/cargas/exportar", "hoteleria", {"cargas.consultar", "cargas.consultar_todas"}),
    ("/convenios/cambios/exportar", "docencia", {"convenios.cargar"}),
    ("/usuarios/cambios/exportar", "admin_ti", {"usuarios.administrar"}),
    ("/reportes/exportar", "hoteleria", {"reportes.consultar"}),
]


# --- Lista vacía y permisos con los servicios reales de los dueños -----------------


@pytest.mark.parametrize(("ruta", "rol", "permisos"), EN_MAIN)
def test_lista_vacia_200_solo_encabezados_y_bitacora(base, ruta, rol, permisos):
    base["como"](rol, permisos)
    respuesta = base["cliente"].get(PREFIJO + ruta, params={"formato": "xlsx"})
    assert respuesta.status_code == 200, respuesta.text
    filas = _filas(respuesta)
    assert len(filas) == 1 and all(filas[0])  # solo la fila de títulos
    (registro,) = _exportaciones(base["fabrica"])
    assert registro.despues["filas"] == 0 and registro.despues["modo"] == "directa"


@pytest.mark.parametrize(("ruta", "rol", "permisos"), EN_MAIN)
def test_sin_el_permiso_del_get_del_dueno_403_sin_bitacora(base, ruta, rol, permisos):
    base["como"]("enfermeria", {"peticiones.registrar"})
    respuesta = base["cliente"].get(PREFIJO + ruta, params={"formato": "xlsx"})
    assert respuesta.status_code == 403
    assert _exportaciones(base["fabrica"]) == []


@pytest.mark.parametrize(
    ("ruta", "rol", "permisos"),
    [
        ("/pacientes/999999/consumos/exportar", "nutricion", {"peticiones.registrar"}),
        ("/medicos/999999/comidas/exportar", "hoteleria", {"comidas_medicos.registrar"}),
    ],
)
def test_recurso_de_la_ruta_inexistente_404_como_el_dueno(base, ruta, rol, permisos):
    base["como"](rol, permisos)
    assert base["cliente"].get(PREFIJO + ruta, params={"formato": "xlsx"}).status_code == 404


# --- Filtros inválidos ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("ruta", "params", "codigo"),
    [
        ("/dietas-programadas/exportar", {"formato": "csv"}, "datos_invalidos"),
        ("/dietas-programadas/exportar", {}, "datos_invalidos"),
        ("/dietas-programadas/exportar", {"formato": "xlsx", "otro": "1"}, "filtro_no_permitido"),
        ("/dietas-programadas/exportar", {"formato": "xlsx", "estado": "x"}, "datos_invalidos"),
        ("/cargas/exportar", {"formato": "xlsx", "tipos": "otro"}, "datos_invalidos"),
        (
            "/usuarios/cambios/exportar",
            {"formato": "xlsx", "desde": "2026-01-01", "hasta": "2026-12-31"},
            "rango_invalido",
        ),
        (
            "/reportes/exportar",
            {"formato": "xlsx", "periodo_id": 1, "desde": "2026-11-01"},
            "datos_invalidos",
        ),
        ("/peticiones-extra/exportar", {"formato": "xlsx", "pagina": 0}, "datos_invalidos"),
        (
            "/periodos/7/ajustes/exportar",
            {"formato": "xlsx", "desde": "2026-11-01"},
            "filtro_no_permitido",
        ),
        (
            "/programacion/exportar",
            {"formato": "xlsx", "fecha": "2026-11-10", "franja_id": 1},
            "datos_invalidos",
        ),
        ("/programacion/exportar", {"formato": "pdf", "fecha": "2026-11-10"}, "datos_invalidos"),
    ],
)
def test_filtros_invalidos_400(base, ruta, params, codigo):
    base["como"]("hoteleria", {"dietas.consultar", "reportes.consultar", "usuarios.administrar"})
    respuesta = base["cliente"].get(PREFIJO + ruta, params=params)
    assert respuesta.status_code == 400, respuesta.text
    assert respuesta.json()["error"]["codigo"] == codigo
    assert _exportaciones(base["fabrica"]) == []


def test_bitacora_guarda_filtros_sin_texto_libre_e_ids_de_ruta(base):
    base["dobles"]["cierre"].ajustes = {7: []}
    base["como"]("hoteleria", set())
    assert (
        base["cliente"]
        .get(f"{PREFIJO}/periodos/7/ajustes/exportar", params={"formato": "xlsx"})
        .status_code
        == 200
    )
    base["como"]("hoteleria", {"dietas.consultar"})
    base["cliente"].get(
        f"{PREFIJO}/dietas-programadas/exportar",
        params={"formato": "xlsx", "q": "Paciente Sintético", "franja_id": 2},
    )
    ajustes, dietas = sorted(_exportaciones(base["fabrica"]), key=lambda b: b.id)
    assert ajustes.despues["filtros"] == {"periodo_id": 7}
    assert dietas.despues["filtros"] == {"q": "[omitido]", "franja_id": 2}


# --- Contenido: columnas, CL-08 e inyección de fórmulas -----------------------------


def _dieta(i: int) -> dict:
    return {
        "id": i,
        "fecha": "2026-11-10",
        "franja_id": None,
        "paciente": {"id": i, "nombre": MALICIOSO, "historia_clinica": "HC-SINT-1"},
        "servicio": {"id": 4, "piso": "Piso 4"},
        "seccion": {"id": 1, "codigo": "N", "nombre": "Norte"},
        "cama": "401",
        "dieta": {"id": 9, "nombre": "BLANDA"},
        "estado": "programada",
        "adicionales": [{"id": 1}, {"id": 2}],
        "prioridad": None,
        "cambio": None,
        "dieta_texto": "-1+1 texto clínico",
        "observaciones": "Sin sal",
        "restricciones": "Alergia sintética",
    }


@pytest.fixture
def dietas_sinteticas(monkeypatch):
    """Sustituye el servicio de P3 por filas sintéticas que pagina igual que él."""
    datos = {"elementos": [_dieta(i) for i in range(1, 4)], "llamadas": []}

    def listar(db, usuario, filtros):
        datos["llamadas"].append((usuario, filtros))
        inicio = (filtros.pagina - 1) * filtros.tamano
        todos = datos["elementos"]
        return {
            "elementos": todos[inicio : inicio + filtros.tamano],
            "total": len(todos),
            "pagina": filtros.pagina,
            "tamano": filtros.tamano,
        }

    lista = listas.LISTAS["dietas_programadas"]
    monkeypatch.setitem(
        listas.LISTAS, "dietas_programadas", replace(lista, leer=listas._de(listar))
    )
    monkeypatch.setitem(
        exportacion._fuentes,
        "dietas_programadas",
        exportacion.FuenteExportacion(
            "dietas_programadas",
            "dietas-programadas",
            listas._contar(listas.LISTAS["dietas_programadas"]),
            listas._generar(listas.LISTAS["dietas_programadas"]),
        ),
    )
    return datos


def test_cl02_formula_en_un_campo_del_dueno_queda_como_texto(base, dietas_sinteticas):
    base["como"]("hoteleria", {"dietas.consultar"})
    respuesta = base["cliente"].get(
        f"{PREFIJO}/dietas-programadas/exportar", params={"formato": "xlsx"}
    )
    assert respuesta.status_code == 200
    hoja = load_workbook(io.BytesIO(respuesta.content)).active
    titulos = [c.value for c in hoja[1]]
    celda = hoja.cell(row=2, column=titulos.index("Paciente") + 1)
    assert celda.value == MALICIOSO and celda.data_type == "s"
    assert "HC-SINT-1" not in {str(c.value) for fila in hoja.iter_rows() for c in fila}
    assert (
        titulos[titulos.index("Adicionales")]
        and hoja.cell(row=2, column=titulos.index("Adicionales") + 1).value == 2
    )


def test_cl08_hoteleria_sin_textos_clinicos_nutricion_con_ellos(base, dietas_sinteticas):
    base["como"]("hoteleria", {"dietas.consultar"})
    hoteleria = _filas(
        base["cliente"].get(f"{PREFIJO}/dietas-programadas/exportar", params={"formato": "xlsx"})
    )
    assert "Observaciones" not in hoteleria[0]
    assert "Sin sal" not in {v for fila in hoteleria for v in fila}

    base["como"]("nutricion", {"dietas.consultar", "programacion.cargar"})
    nutricion = _filas(
        base["cliente"].get(f"{PREFIJO}/dietas-programadas/exportar", params={"formato": "xlsx"})
    )
    assert {"Dieta ordenada", "Observaciones", "Restricciones"} <= set(nutricion[0])
    assert "Sin sal" in {v for fila in nutricion for v in fila}


def test_el_dueno_recibe_el_mismo_usuario_y_los_filtros(base, dietas_sinteticas):
    base["como"]("hoteleria", {"dietas.consultar"})
    base["cliente"].get(
        f"{PREFIJO}/dietas-programadas/exportar",
        params={"formato": "xlsx", "servicio_id": 4, "estado": "programada"},
    )
    usuario, filtros = dietas_sinteticas["llamadas"][-1]
    assert usuario.permisos == frozenset({"dietas.consultar"}) and usuario.rol == "hoteleria"
    assert (filtros.servicio_id, filtros.estado, filtros.tamano) == (4, "programada", 200)


# --- Más filas que el umbral ------------------------------------------------------------


def test_mas_filas_que_el_umbral_202_con_trabajo_y_pdf_400(base, dietas_sinteticas, monkeypatch):
    monkeypatch.setattr(exportacion, "UMBRAL_EXPORTACION_SYNC", 2)
    base["como"]("hoteleria", {"dietas.consultar"})
    respuesta = base["cliente"].get(
        f"{PREFIJO}/dietas-programadas/exportar", params={"formato": "xlsx"}
    )
    assert respuesta.status_code == 202
    with base["fabrica"]() as db:
        trabajo = db.scalars(select(Trabajo)).one()
    assert trabajo.datos["fuente"] == "dietas_programadas"
    assert trabajo.datos["solicitante"]["permisos"] == ["dietas.consultar"]
    assert "Paciente" not in str(trabajo.datos)  # sin datos personales en el trabajo

    pdf = base["cliente"].get(f"{PREFIJO}/dietas-programadas/exportar", params={"formato": "pdf"})
    assert pdf.status_code == 400 and "formato" in pdf.json()["error"]["campos"]


def test_el_trabajo_lee_todas_las_paginas(base, dietas_sinteticas, monkeypatch):
    """Lo que hace el trabajador con un 202: recorre la lista del dueño página a página
    (aquí de 2 en 2) con el permiso del solicitante y arma todas las filas."""
    monkeypatch.setattr(listas, "TAMANO_MAXIMO", 2)
    dietas_sinteticas["elementos"] = [_dieta(i) for i in range(1, 6)]
    solicitante = exportacion.Solicitante(9, "hoteleria", None, frozenset({"dietas.consultar"}))
    with base["fabrica"]() as db:
        archivo = exportacion.generar_archivo(
            db, solicitante, exportacion.obtener_fuente("dietas_programadas"), "xlsx", {}
        )
    assert archivo.filas == 5
    assert [f.pagina for _, f in dietas_sinteticas["llamadas"]] == [1, 2, 3]


# --- Listas de P4, P5 y P9 por sus puertos ------------------------------------------------


def _peticion(i: int) -> dict:
    return {
        "id": i,
        "fecha": "2026-11-10",
        "franja": {"id": 3, "nombre": "Almuerzo"},
        "servicio": {"id": 4, "nombre": "Piso 4"},
        "seccion": {"id": 1, "nombre": "Norte"},
        "cama": {"id": 1, "codigo": "401"},
        "producto": {"id": 7, "nombre": "@SUM(1+1)"},
        "cantidad": 2,
        "entrega_tipo": "ahora",
        "estado": "enviada",
        "registrada_en": "2026-11-10T12:00:00",
    }


def test_peticiones_por_puerto_200_con_formula_neutralizada(base):
    base["dobles"]["peticiones"].lista = [_peticion(1), _peticion(2)]
    base["como"]("enfermeria", {"peticiones.consultar"})
    respuesta = base["cliente"].get(
        f"{PREFIJO}/peticiones-extra/exportar", params={"formato": "xlsx", "estado": "enviada"}
    )
    assert respuesta.status_code == 200
    hoja = load_workbook(io.BytesIO(respuesta.content)).active
    producto = hoja.cell(row=2, column=[c.value for c in hoja[1]].index("Producto") + 1)
    assert producto.value == "@SUM(1+1)" and producto.data_type == "s"
    assert hoja.max_row == 3
    filtros = base["dobles"]["peticiones"].llamadas[-1]
    assert filtros.estado == "enviada"


@pytest.mark.parametrize(
    ("ruta", "rol", "permisos"),
    [
        ("/peticiones-extra/exportar", "hoteleria", {"dietas.consultar"}),
        ("/envios/exportar", "hoteleria", {"dietas.consultar"}),
        ("/novedades/exportar", "admin_ti", {"usuarios.administrar"}),
        ("/periodos/7/ajustes/exportar", "nutricion", {"dietas.consultar"}),
    ],
)
def test_puertos_aplican_el_permiso_del_get_del_dueno(base, ruta, rol, permisos):
    base["como"](rol, permisos)
    assert base["cliente"].get(PREFIJO + ruta, params={"formato": "xlsx"}).status_code == 403
    assert _exportaciones(base["fabrica"]) == []


@pytest.mark.parametrize(
    "ruta",
    [
        "/peticiones-extra/exportar",
        "/envios/exportar",
        "/novedades/exportar",
        "/periodos/7/ajustes/exportar",
    ],
)
def test_sin_puerto_conectado_503_sin_bitacora(base, ruta):
    puertos.limpiar_puertos()
    base["como"]("hoteleria", {"peticiones.consultar", "envios.confirmar"})
    respuesta = base["cliente"].get(PREFIJO + ruta, params={"formato": "xlsx"})
    assert respuesta.status_code == 503
    assert respuesta.json()["error"]["codigo"] == "servicio_no_disponible"
    assert _exportaciones(base["fabrica"]) == []


@pytest.mark.parametrize(
    ("ruta", "rol", "permisos", "llenar"),
    [
        (
            "/envios/exportar",
            "contratista",
            {"envios.confirmar"},
            lambda d: setattr(d["envios"], "lista", []),
        ),
        (
            "/novedades/exportar",
            "enfermeria",
            set(),
            lambda d: setattr(d["cierre"], "lista_novedades", []),
        ),
        ("/periodos/7/ajustes/exportar", "hoteleria", set(), lambda d: None),
    ],
)
def test_puertos_lista_vacia_200(base, ruta, rol, permisos, llenar):
    llenar(base["dobles"])
    base["como"](rol, permisos)
    respuesta = base["cliente"].get(PREFIJO + ruta, params={"formato": "xlsx"})
    assert respuesta.status_code == 200
    assert len(_filas(respuesta)) == 1


def test_ajustes_de_un_periodo_con_filas(base):
    base["dobles"]["cierre"].ajustes = {
        7: [
            {
                "registrado_en": "2026-11-30T15:00:00",
                "accion": "valor",
                "concepto": "dieta",
                "observacion": "+Ajuste sintético",
                "valor": "-1500.00",
                "registros": [1, 2, 3],
            }
        ]
    }
    base["como"]("hoteleria", set())
    filas = _filas(
        base["cliente"].get(f"{PREFIJO}/periodos/7/ajustes/exportar", params={"formato": "xlsx"})
    )
    assert filas[1][3] == "+Ajuste sintético" and filas[1][5] == 3


# --- Por despachar (CL-08) ------------------------------------------------------------


def _despacho(n: int) -> list[FilaDespacho]:
    return [
        FilaDespacho("Piso 4", "Norte", i, f"40{i}", "BLANDA", "Sin sal", None) for i in range(n)
    ]


def test_por_despachar_mas_filas_que_el_umbral_400_sin_bitacora(base, monkeypatch):
    monkeypatch.setattr(exportacion, "UMBRAL_EXPORTACION_SYNC", 2)
    base["dobles"]["programacion"].despacho = _despacho(3)
    base["como"]("contratista", {listas.PERMISO_DESCARGAR_LISTA, "envios.confirmar"})
    respuesta = base["cliente"].get(
        f"{PREFIJO}/programacion/exportar",
        params={"formato": "pdf", "fecha": "2026-11-10", "franja_id": 3},
    )
    assert respuesta.status_code == 400
    assert _exportaciones(base["fabrica"]) == []


def test_por_despachar_sin_permiso_403(base):
    base["como"]("enfermeria", {"dietas.consultar"})
    respuesta = base["cliente"].get(
        f"{PREFIJO}/programacion/exportar",
        params={"formato": "pdf", "fecha": "2026-11-10", "franja_id": 3},
    )
    assert respuesta.status_code == 403


def test_por_despachar_sin_puerto_503(base):
    puertos.limpiar_puertos()
    base["como"]("hoteleria", {listas.PERMISO_DESCARGAR_LISTA})
    respuesta = base["cliente"].get(
        f"{PREFIJO}/programacion/exportar",
        params={"formato": "pdf", "fecha": "2026-11-10", "franja_id": 3},
    )
    assert respuesta.status_code == 503


@pytest.mark.parametrize("filas", [0, 3])
def test_por_despachar_pdf_200(base, filas):
    pytest.importorskip("reportlab")
    base["dobles"]["programacion"].despacho = _despacho(filas)
    base["como"]("hoteleria", {listas.PERMISO_DESCARGAR_LISTA})
    respuesta = base["cliente"].get(
        f"{PREFIJO}/programacion/exportar",
        params={"formato": "pdf", "fecha": "2026-11-10", "franja_id": 3},
    )
    assert respuesta.status_code == 200
    assert respuesta.content.startswith(b"%PDF")
    with base["fabrica"]() as db:
        assert db.scalar(select(func.count()).select_from(Bitacora)) == 1

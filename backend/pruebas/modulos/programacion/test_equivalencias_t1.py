from __future__ import annotations

from datetime import date, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, registrar_manejadores_error
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.acceso.modelos import Rol, Usuario
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.parametros.modelos import Contrato, Franja, MenuDieta
from sgda.modulos.programacion import dominio
from sgda.modulos.programacion import servicio as servicio_programacion
from sgda.modulos.programacion.api import router
from sgda.modulos.programacion.modelos import EquivalenciaTexto

PERMISOS_LIDER = frozenset({"programacion.cargar", "equivalencias.editar"})
PERMISOS_NUTRICION = frozenset({"programacion.cargar"})


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Hipoglúcida  o hipocalórica", "HIPOGLUCIDA O HIPOCALORICA"),
        ("  todo   cocido ", "TODO COCIDO"),
        ("Niño\tñame", "NINO NAME"),
        ("   ", ""),
    ],
)
def test_normalizar_texto(texto, esperado):
    assert dominio.normalizar_texto(texto) == esperado


@pytest.fixture
def datos(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.FabricaSesion", fabrica_sesion_pruebas)
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    import sgda.modulos.auditoria.manejadores  # noqa: F401

    ahora = datetime(2026, 11, 1, 12, 0)
    with fabrica_sesion_pruebas() as db:
        rol = Rol(
            codigo="nutricion",
            nombre="Nutrición",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/nutricion/programacion",
        )
        db.add(rol)
        db.flush()
        usuarios = [
            Usuario(
                usuario=nombre,
                nombre_completo=nombre,
                documento=documento,
                correo=f"{nombre}@example.test",
                rol_id=rol.id,
                estado="activo",
                acceso_desde=date(2020, 1, 1),
                contrasena_hash="-",
                contrasena_cambiada_en=ahora,
                debe_cambiar_contrasena=False,
                creado_en=ahora,
                version=1,
            )
            for nombre, documento in (("lider", "7001"), ("nutri", "7002"))
        ]
        db.add_all(usuarios)
        contrato = Contrato(
            numero="C-1",
            contratista="Contratista",
            nombre="Alimentación",
            vigente_desde=date(2026, 1, 1),
            vigente_hasta=date(2026, 12, 31),
            valor_total=1000,
        )
        db.add(contrato)
        db.flush()
        hipo = MenuDieta(
            contrato_id=contrato.id,
            categoria="dieta",
            nombre="Hipoglúcida",
            disponible_desde=date(2026, 1, 1),
            motivo="semilla",
        )
        blanda = MenuDieta(
            contrato_id=contrato.id,
            categoria="dieta",
            nombre="Blanda",
            disponible_desde=date(2026, 1, 1),
            motivo="semilla",
        )
        vencida = MenuDieta(
            contrato_id=contrato.id,
            categoria="dieta",
            nombre="Dieta vencida",
            disponible_desde=date(2025, 1, 1),
            disponible_hasta=date(2025, 12, 31),
            motivo="semilla",
        )
        yogur = MenuDieta(
            contrato_id=contrato.id,
            categoria="adicional",
            nombre="Yogur",
            disponible_desde=date(2026, 1, 1),
            motivo="semilla",
        )
        menu_medico = MenuDieta(
            contrato_id=contrato.id,
            categoria="menu_medico",
            nombre="Almuerzo médico",
            disponible_desde=date(2026, 1, 1),
            motivo="semilla",
        )
        almuerzo = Franja(
            contrato_id=contrato.id,
            tipo="normal",
            nombre="Almuerzo",
            orden=3,
            aplica_a="ambos",
            activa=True,
        )
        franja_inactiva = Franja(
            contrato_id=contrato.id,
            tipo="normal",
            nombre="Inactiva",
            orden=9,
            aplica_a="pacientes",
            activa=False,
        )
        franja_medicos = Franja(
            contrato_id=contrato.id,
            tipo="normal",
            nombre="Cena médicos",
            orden=10,
            aplica_a="medicos",
            activa=True,
        )
        db.add_all(
            [
                hipo,
                blanda,
                vencida,
                yogur,
                menu_medico,
                almuerzo,
                franja_inactiva,
                franja_medicos,
            ]
        )
        db.commit()
        return {
            "lider": usuarios[0].id,
            "nutri": usuarios[1].id,
            "hipo": hipo.id,
            "blanda": blanda.id,
            "vencida": vencida.id,
            "yogur": yogur.id,
            "menu_medico": menu_medico.id,
            "almuerzo": almuerzo.id,
            "franja_inactiva": franja_inactiva.id,
            "franja_medicos": franja_medicos.id,
        }


def _cliente(fabrica_sesion_pruebas, usuario_id: int, permisos: frozenset[str]) -> TestClient:
    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router)

    def _db():
        with fabrica_sesion_pruebas() as s:
            yield s

    app.dependency_overrides[sesion_bd] = _db
    app.dependency_overrides[usuario_actual] = lambda: UsuarioActual(
        id=usuario_id,
        usuario="u",
        nombre="U",
        rol="nutricion",
        rol_base=None,
        es_lider="equivalencias.editar" in permisos,
        permisos=permisos,
        sesion_id=1,
    )
    return TestClient(app)


@pytest.fixture
def lider(datos, fabrica_sesion_pruebas):
    return _cliente(fabrica_sesion_pruebas, datos["lider"], PERMISOS_LIDER)


@pytest.fixture
def nutri(datos, fabrica_sesion_pruebas):
    return _cliente(fabrica_sesion_pruebas, datos["nutri"], PERMISOS_NUTRICION)


def _crear(cliente: TestClient, cuerpo: dict, clave: str):
    return cliente.post("/equivalencias", json=cuerpo, headers={"Idempotency-Key": clave})


def test_lider_crea_equivalencia_normalizada_y_queda_en_bitacora(
    lider, datos, fabrica_sesion_pruebas
):
    r = _crear(
        lider,
        {
            "tipo": "dieta",
            "texto": "  Hipoglúcida  o hipocalórica ",
            "menu_dieta_id": datos["hipo"],
        },
        "crear-hipo-0001",
    )
    assert r.status_code == 201, r.text
    cuerpo = r.json()
    assert cuerpo["texto"] == "Hipoglúcida  o hipocalórica"
    assert cuerpo["texto_normalizado"] == "HIPOGLUCIDA O HIPOCALORICA"
    assert cuerpo["menu_dieta_id"] == datos["hipo"]
    assert cuerpo["activa"] is True
    assert cuerpo["creada_por"] == datos["lider"]
    assert cuerpo["version"] == 1

    with fabrica_sesion_pruebas() as db:
        fila = db.scalar(select(Bitacora).where(Bitacora.tabla == "equivalencia_texto"))
        assert fila.accion == "crear"
        assert fila.registro_id == cuerpo["id"]
        assert fila.usuario_id == datos["lider"]


def test_misma_clave_devuelve_lo_mismo_sin_duplicar(lider, datos, fabrica_sesion_pruebas):
    cuerpo = {"tipo": "derivacion", "texto": "Todo cocido"}
    primera = _crear(lider, cuerpo, "crear-cocido-01")
    segunda = _crear(lider, cuerpo, "crear-cocido-01")
    assert primera.status_code == segunda.status_code == 201
    assert primera.json() == segunda.json()
    with fabrica_sesion_pruebas() as db:
        assert len(db.scalars(select(EquivalenciaTexto)).all()) == 1


def test_texto_repetido_del_mismo_tipo_es_409(lider, datos):
    assert (
        _crear(lider, {"tipo": "derivacion", "texto": "TODO COCIDO"}, "rep-000001").status_code
        == 201
    )
    r = _crear(lider, {"tipo": "derivacion", "texto": "todo  cocído"}, "rep-000002")
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == Codigos.YA_EXISTE
    r_franja = _crear(
        lider,
        {"tipo": "franja", "texto": "Todo cocido", "franja_id": datos["almuerzo"]},
        "rep-000003",
    )
    assert r_franja.status_code == 201


@pytest.mark.parametrize(
    ("cuerpo", "campo"),
    [
        ({"tipo": "dieta", "texto": "HIPO"}, "menu_dieta_id"),
        ({"tipo": "franja", "texto": "ALMUERZO"}, "franja_id"),
        ({"tipo": "derivacion", "texto": "COCIDO", "menu_dieta_id": "hipo"}, "menu_dieta_id"),
        (
            {
                "tipo": "adicional",
                "texto": "YOGUR",
                "menu_dieta_id": "yogur",
                "franja_id": "almuerzo",
            },
            "franja_id",
        ),
        ({"tipo": "dieta", "texto": "   ", "menu_dieta_id": "hipo"}, "texto"),
    ],
)
def test_combinaciones_invalidas_son_400(lider, datos, cuerpo, campo):
    cuerpo = {k: datos[v] if k.endswith("_id") else v for k, v in cuerpo.items()}
    r = _crear(lider, cuerpo, f"inval-{campo}-{cuerpo['tipo']}")
    assert r.status_code == 400, r.text
    assert campo in r.json()["error"]["campos"]


def test_item_que_no_existe_es_400(lider, datos):
    r = _crear(lider, {"tipo": "dieta", "texto": "FANTASMA", "menu_dieta_id": 99999}, "fantasma-01")
    assert r.status_code == 400
    assert "menu_dieta_id" in r.json()["error"]["campos"]


@pytest.mark.parametrize(
    ("tipo", "texto", "clave_destino", "campo"),
    [
        ("dieta", "DIETA A YOGUR", "yogur", "menu_dieta_id"),
        ("dieta", "DIETA A MEDICO", "menu_medico", "menu_dieta_id"),
        ("dieta", "DIETA VENCIDA", "vencida", "menu_dieta_id"),
        ("adicional", "ADICIONAL A DIETA", "hipo", "menu_dieta_id"),
        ("adicional", "ADICIONAL A MEDICO", "menu_medico", "menu_dieta_id"),
        ("franja", "FRANJA INACTIVA", "franja_inactiva", "franja_id"),
        ("franja", "FRANJA MEDICOS", "franja_medicos", "franja_id"),
    ],
)
def test_rechaza_categoria_cruzada_o_destino_inactivo(
    lider, datos, tipo, texto, clave_destino, campo
):
    cuerpo = {"tipo": tipo, "texto": texto, campo: datos[clave_destino]}
    r = _crear(lider, cuerpo, f"cruz-{tipo}-{clave_destino}")
    assert r.status_code == 400, r.text
    assert campo in r.json()["error"]["campos"]


def test_sin_idempotency_key_es_400(lider, datos):
    r = lider.post("/equivalencias", json={"tipo": "derivacion", "texto": "COCIDO"})
    assert r.status_code == 400


def test_nutricionista_no_lider_no_puede_crear(nutri, datos):
    r = _crear(nutri, {"tipo": "derivacion", "texto": "COCIDO"}, "nolider-0001")
    assert r.status_code == 403


def test_listar_filtra_busca_y_ordena(lider, nutri, datos):
    _crear(
        lider,
        {"tipo": "dieta", "texto": "Hipoglúcida", "menu_dieta_id": datos["hipo"]},
        "l-00000001",
    )
    _crear(lider, {"tipo": "derivacion", "texto": "Todo cocido"}, "l-00000002")
    _crear(
        lider,
        {"tipo": "adicional", "texto": "Yogur griego", "menu_dieta_id": datos["yogur"]},
        "l-00000003",
    )

    r = nutri.get("/equivalencias")
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["total"] == 3
    assert [e["texto"] for e in cuerpo["elementos"]] == [
        "Yogur griego",
        "Todo cocido",
        "Hipoglúcida",
    ]
    assert {"elementos", "total", "pagina", "tamano"} <= cuerpo.keys()

    assert [
        e["texto"] for e in nutri.get("/equivalencias?tipo=derivacion").json()["elementos"]
    ] == ["Todo cocido"]
    assert nutri.get("/equivalencias?q=hipoglu").json()["total"] == 1
    assert nutri.get("/equivalencias?q=cocido").json()["total"] == 1
    assert nutri.get("/equivalencias?q=griego").json()["total"] == 1
    assert nutri.get("/equivalencias?tamano=2").json()["elementos"].__len__() == 2


def test_listar_filtro_desconocido_es_400(nutri, datos):
    r = nutri.get("/equivalencias?inventado=1")
    assert r.status_code == 400
    assert r.json()["error"]["codigo"] == Codigos.FILTRO_NO_PERMITIDO


def test_listar_sin_permiso_es_403(datos, fabrica_sesion_pruebas):
    enfermeria = _cliente(fabrica_sesion_pruebas, datos["nutri"], frozenset({"dietas.consultar"}))
    assert enfermeria.get("/equivalencias").status_code == 403


def _hipo(lider, datos) -> dict:
    r = _crear(
        lider,
        {"tipo": "dieta", "texto": "Hipoglúcida", "menu_dieta_id": datos["hipo"]},
        "e-00000001",
    )
    return r.json()


def test_lider_desactiva_con_motivo_y_version(lider, datos, fabrica_sesion_pruebas):
    creada = _hipo(lider, datos)
    r = lider.patch(
        f"/equivalencias/{creada['id']}",
        json={"activa": False, "motivo": "Ya no viene así en las listas", "version": 1},
    )
    assert r.status_code == 200, r.text
    assert r.json()["activa"] is False
    assert r.json()["version"] == 2

    with fabrica_sesion_pruebas() as db:
        fila = db.scalar(select(Bitacora).where(Bitacora.accion == "modificar"))
        assert fila.antes == {"activa": True}
        assert fila.despues == {"activa": False, "motivo": "Ya no viene así en las listas"}

    r_dup = _crear(
        lider,
        {"tipo": "dieta", "texto": "HIPOGLUCIDA", "menu_dieta_id": datos["hipo"]},
        "e-00000002",
    )
    assert r_dup.status_code == 409
    assert "actívala" in r_dup.json()["error"]["mensaje"]


def test_lider_cambia_el_item(lider, datos):
    creada = _hipo(lider, datos)
    r = lider.patch(
        f"/equivalencias/{creada['id']}",
        json={"menu_dieta_id": datos["blanda"], "motivo": "Corrección", "version": 1},
    )
    assert r.status_code == 200
    assert r.json()["menu_dieta_id"] == datos["blanda"]

    r_cruzada = lider.patch(
        f"/equivalencias/{creada['id']}",
        json={"menu_dieta_id": datos["yogur"], "motivo": "Cruzada", "version": 2},
    )
    assert r_cruzada.status_code == 400
    assert "menu_dieta_id" in r_cruzada.json()["error"]["campos"]


def test_version_vieja_es_409(lider, datos):
    creada = _hipo(lider, datos)
    lider.patch(
        f"/equivalencias/{creada['id']}", json={"activa": False, "motivo": "uno", "version": 1}
    )
    r = lider.patch(
        f"/equivalencias/{creada['id']}", json={"activa": True, "motivo": "dos", "version": 1}
    )
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == Codigos.CAMBIO_CONCURRENTE


def test_editar_sin_motivo_o_sin_version_es_400(lider, datos):
    creada = _hipo(lider, datos)
    assert (
        lider.patch(
            f"/equivalencias/{creada['id']}", json={"activa": False, "version": 1}
        ).status_code
        == 400
    )
    assert (
        lider.patch(
            f"/equivalencias/{creada['id']}", json={"activa": False, "motivo": "x y z"}
        ).status_code
        == 400
    )


def test_editar_no_permite_poner_franja_a_una_dieta(lider, datos):
    creada = _hipo(lider, datos)
    r = lider.patch(
        f"/equivalencias/{creada['id']}",
        json={"franja_id": datos["almuerzo"], "motivo": "Prueba", "version": 1},
    )
    assert r.status_code == 400


def test_editar_inexistente_es_404(lider, datos):
    r = lider.patch("/equivalencias/9999", json={"activa": False, "motivo": "nada", "version": 1})
    assert r.status_code == 404


def test_lider_puede_desactivar_equivalencia_con_item_vencido(lider, datos, fabrica_sesion_pruebas):
    with fabrica_sesion_pruebas() as db, db.begin():
        eq = EquivalenciaTexto(
            tipo="dieta",
            texto_normalizado="DIETA VENCIDA",
            texto_ejemplo="Dieta vencida",
            menu_dieta_id=datos["vencida"],
            activa=True,
            creada_por=datos["lider"],
            creada_en=datetime(2025, 6, 1, 12, 0),
        )
        db.add(eq)
        db.flush()
        eq_id = eq.id

    r = lider.patch(
        f"/equivalencias/{eq_id}",
        json={"activa": False, "motivo": "Item vencido", "version": 1},
    )
    assert r.status_code == 200, r.text
    assert r.json()["activa"] is False


def test_nutricionista_no_lider_no_puede_editar(lider, nutri, datos):
    creada = _hipo(lider, datos)
    r = nutri.patch(
        f"/equivalencias/{creada['id']}", json={"activa": False, "motivo": "Sin uso", "version": 1}
    )
    assert r.status_code == 403


def test_guardar_desde_carga_aprende_reactiva_y_actualiza_menu(
    lider, datos, fabrica_sesion_pruebas
):
    import sgda.modulos.auditoria.manejadores  # noqa: F401
    from sgda.core.errores import DatosInvalidos

    with fabrica_sesion_pruebas() as db, pytest.raises(DatosInvalidos):
        servicio_programacion.guardar_equivalencia_desde_carga(
            db, "Yogur no es dieta", datos["yogur"], datos["nutri"]
        )

    with fabrica_sesion_pruebas() as db, db.begin():
        primera = servicio_programacion.guardar_equivalencia_desde_carga(
            db, "Hipo  glúcida especial", datos["hipo"], datos["nutri"]
        )
    with fabrica_sesion_pruebas() as db, db.begin():
        segunda = servicio_programacion.guardar_equivalencia_desde_carga(
            db, "HIPO GLUCIDA ESPECIAL", datos["hipo"], datos["nutri"]
        )
    assert primera == segunda

    lider.patch(
        f"/equivalencias/{primera}",
        json={"activa": False, "motivo": "Desactivar para prueba", "version": 1},
    )

    with fabrica_sesion_pruebas() as db, db.begin():
        reactivada = servicio_programacion.guardar_equivalencia_desde_carga(
            db, "HIPO GLUCIDA ESPECIAL", datos["blanda"], datos["nutri"]
        )
    assert reactivada == primera

    with fabrica_sesion_pruebas() as db:
        fila = db.get(EquivalenciaTexto, primera)
        assert fila.tipo == "dieta"
        assert fila.texto_normalizado == "HIPO GLUCIDA ESPECIAL"
        assert fila.activa is True
        assert fila.menu_dieta_id == datos["blanda"]
        bitacoras = list(
            db.scalars(
                select(Bitacora).where(Bitacora.registro_id == primera).order_by(Bitacora.id)
            )
        )
        assert bitacoras[0].despues["origen"] == "correccion_de_carga"
        assert bitacoras[-1].accion == "modificar"
        assert bitacoras[-1].antes == {"activa": False, "menu_dieta_id": datos["hipo"]}
        assert bitacoras[-1].despues == {
            "activa": True,
            "menu_dieta_id": datos["blanda"],
            "origen": "correccion_de_carga",
        }

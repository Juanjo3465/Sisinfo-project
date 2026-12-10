from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from sgda.core.db import sesion_bd
from sgda.core.errores import Codigos, Conflicto, registrar_manejadores_error
from sgda.core.modelos import EventoPendiente
from sgda.core.seguridad import UsuarioActual, usuario_actual
from sgda.modulos.acceso.modelos import Rol, Usuario
from sgda.modulos.cargas import servicio as cargas
from sgda.modulos.cargas.modelos import Carga, FilaCarga
from sgda.modulos.parametros.modelos import (
    Contrato,
    Costo,
    Franja,
    HorarioFranja,
    MenuDieta,
    ReglaFranja,
)
from sgda.modulos.programacion import servicio
from sgda.modulos.programacion.api import router
from sgda.modulos.programacion.esquemas import FiltrosVersiones
from sgda.modulos.programacion.lector import LECTORES_DINAMICA
from sgda.modulos.programacion.modelos import (
    CriterioPrioridad,
    DietaProgramada,
    EquivalenciaTexto,
    ObservacionDieta,
    Paciente,
    VersionProgramacion,
)

FECHA = date(2026, 12, 20)
ANTES_DEL_CORTE = datetime(2026, 12, 20, 13, 0, tzinfo=UTC)
DESPUES_DEL_CORTE = datetime(2026, 12, 20, 14, 30, tzinfo=UTC)
PERMISOS = frozenset(
    {"programacion.cargar", "programacion.publicar", "envios.confirmar", "cargas.consultar"}
)


def _usuario(base: dict, permisos: frozenset[str] = PERMISOS) -> UsuarioActual:
    return UsuarioActual(
        id=base["usuario"],
        usuario="nutri",
        nombre="Nutri",
        rol="nutricion",
        rol_base=None,
        es_lider=False,
        permisos=permisos,
        sesion_id=1,
    )


def _carga(db, usuario_id: int, tipo: str, **extra) -> Carga:
    carga = Carga(
        tipo=tipo,
        cargada_por=usuario_id,
        cargada_en=datetime.now(UTC).replace(tzinfo=None),
        tardia=False,
        filas_leidas=0,
        filas_validas=0,
        filas_con_error=0,
        filas_novedad=0,
        estado="lista",
        **extra,
    )
    db.add(carga)
    db.flush()
    return carga


def _censo(db, usuario_id: int, pacientes: list[tuple[str, str, str, str, int]]) -> None:
    carga = _carga(db, usuario_id, "censo_hospitalizacion")
    for numero, (seccion, cama, historia, nombre, edad) in enumerate(pacientes, start=1):
        db.add(
            FilaCarga(
                carga_id=carga.id,
                numero_fila=numero,
                estado="valida",
                datos_originales={
                    "seccion_codigo": seccion,
                    "seccion_nombre": "QUINTO CENTRAL" if seccion == "05C" else "DOCE SUR",
                    "cama": cama,
                    "numero_ingreso": f"7{numero}",
                    "historia_clinica": historia,
                    "nombre": nombre,
                    "edad": str(edad),
                    "fecha_ingreso": "",
                    "especialidad": "MEDICINA",
                    "generado_en": "2026-12-20T05:30",
                },
            )
        )
    db.flush()


@pytest.fixture
def base(fabrica_sesion_pruebas, esquema_creable, monkeypatch):
    monkeypatch.setattr("sgda.core.idempotencia.FabricaSesion", fabrica_sesion_pruebas)
    ahora = datetime(2026, 12, 1, 12, 0)
    with fabrica_sesion_pruebas() as db, db.begin():
        rol = Rol(
            codigo="nutricion",
            nombre="Nutrición",
            es_lider=False,
            descripcion="-",
            alcance="-",
            pantalla_inicio="/",
        )
        db.add(rol)
        db.flush()
        usuario = Usuario(
            usuario="nutri",
            nombre_completo="Nutri",
            documento="9301",
            correo="nutri@example.test",
            rol_id=rol.id,
            estado="activo",
            acceso_desde=date(2020, 1, 1),
            contrasena_hash="-",
            contrasena_cambiada_en=ahora,
            debe_cambiar_contrasena=False,
            creado_en=ahora,
            version=1,
        )
        contrato = Contrato(
            numero="C-1",
            contratista="Contratista",
            nombre="Alimentación",
            vigente_desde=date(2026, 1, 1),
            vigente_hasta=date(2026, 12, 31),
            valor_total=1000,
        )
        db.add_all([usuario, contrato])
        db.flush()
        almuerzo = Franja(
            contrato_id=contrato.id,
            tipo="normal",
            nombre="Almuerzo",
            orden=3,
            aplica_a="ambos",
            activa=True,
        )
        db.add(almuerzo)
        db.flush()
        db.add_all(
            [
                HorarioFranja(
                    franja_id=almuerzo.id,
                    desde=time(12, 0),
                    hasta=time(14, 0),
                    vigente_desde=date(2026, 1, 1),
                    motivo="semilla",
                    registrado_por=usuario.id,
                    registrado_en=ahora,
                ),
                ReglaFranja(
                    franja_id=almuerzo.id,
                    antelacion_corte_min=180,
                    ventana_dietas_min=60,
                    vigente_desde=date(2026, 1, 1),
                    motivo="semilla",
                    registrado_por=usuario.id,
                    registrado_en=ahora,
                ),
            ]
        )
        items = {}
        for nombre, categoria, valor in (
            ("BLANDA", "dieta", 12800),
            ("HIPOGLUCIDA", "dieta", 13500),
            ("PALETA DE AGUA", "adicional", 1500),
        ):
            item = MenuDieta(
                contrato_id=contrato.id,
                categoria=categoria,
                nombre=nombre,
                disponible_desde=date(2026, 1, 1),
                motivo="semilla",
            )
            db.add(item)
            db.flush()
            db.add(
                Costo(
                    menu_dieta_id=item.id,
                    franja_id=almuerzo.id if categoria == "dieta" else None,
                    valor=valor,
                    vigente_desde=date(2026, 1, 1),
                    motivo="semilla",
                    registrado_por=usuario.id,
                    registrado_en=ahora,
                )
            )
            items[nombre] = item.id
        for texto, tipo, menu, franja in (
            ("BLANDA", "dieta", items["BLANDA"], None),
            ("HIPOGLUCIDA", "dieta", items["HIPOGLUCIDA"], None),
            ("PALETA DE AGUA", "adicional", items["PALETA DE AGUA"], None),
            ("ALMUERZO", "franja", None, almuerzo.id),
        ):
            db.add(
                EquivalenciaTexto(
                    tipo=tipo,
                    texto_normalizado=texto,
                    texto_ejemplo=texto,
                    menu_dieta_id=menu,
                    franja_id=franja,
                    activa=True,
                    creada_por=usuario.id,
                    creada_en=ahora,
                )
            )
        db.add(
            CriterioPrioridad(
                codigo="adultos_mayores",
                nombre="Adultos mayores",
                tipo="edad",
                edad_desde=60,
                orden=2,
                activo=True,
            )
        )
        _censo(
            db,
            usuario.id,
            [
                ("05C", "50501", "1000000001", "ANA PRUEBA UNO", 45),
                ("05C", "50502", "1000000002", "LUIS PRUEBA DOS", 72),
                ("12S", "122701", "1000000003", "SOFIA PRUEBA TRES", 30),
            ],
        )
        ids = {"usuario": usuario.id, "almuerzo": almuerzo.id, **items}
    with fabrica_sesion_pruebas() as db, db.begin():
        servicio.sincronizar_censos(db, _usuario(ids))
    with fabrica_sesion_pruebas() as db:
        for paciente in db.scalars(select(Paciente)):
            ids[paciente.nombre.split()[0].lower()] = paciente.id
    return ids


_numero = iter(range(1, 100000))


def _lista(fabrica_sesion_pruebas, base, filas: list[dict]) -> int:
    lector = LECTORES_DINAMICA[0]
    with fabrica_sesion_pruebas() as db, db.begin():
        carga = _carga(
            db,
            base["usuario"],
            "dinamica_hospitalizacion",
            fecha_servicio=FECHA,
            franja_id=base["almuerzo"],
        )
        contexto = cargas.ContextoCarga(
            carga_id=carga.id,
            tipo=carga.tipo,
            subtipo=None,
            cargada_por=base["usuario"],
            fecha_servicio=FECHA,
            franja_id=base["almuerzo"],
        )
        for datos in filas:
            numero = next(_numero)
            completos = {
                "numero_fila": numero,
                "seccion_nombre": "",
                "area_servicio": "ESTANCIA GENERAL",
                "registro": 1,
                "ordenada_en": "2026-12-19T15:43",
                "ordenada_texto": "",
                "observaciones_texto": "",
                "restricciones": "",
                **datos,
            }
            resultado = lector.validar(
                db, contexto, cargas.FilaLeida(numero_fila=numero, datos=completos)
            )
            assert resultado.estado_fila == "valida", resultado.observaciones
            db.add(
                FilaCarga(
                    carga_id=carga.id,
                    numero_fila=numero,
                    datos_originales=completos,
                    estado="valida",
                    **resultado.vinculos,
                )
            )
        db.flush()
        return carga.id


def _fila(seccion: str, cama: str, paciente: str, dieta: str, **extra) -> dict:
    return {
        "seccion_codigo": seccion,
        "cama": cama,
        "paciente": paciente,
        "dieta_texto": dieta,
        **extra,
    }


def _borrador(fabrica_sesion_pruebas, base) -> dict:
    with fabrica_sesion_pruebas() as db, db.begin():
        return servicio.ver_borrador(db, _usuario(base), FECHA, base["almuerzo"])


def _publicar(fabrica_sesion_pruebas, base, version_id: int, ahora=ANTES_DEL_CORTE) -> dict:
    with fabrica_sesion_pruebas() as db, db.begin():
        return servicio.publicar_version(db, _usuario(base), version_id, ahora)


def _dietas(fabrica_sesion_pruebas, version_id: int) -> dict[int, DietaProgramada]:
    with fabrica_sesion_pruebas() as db:
        return {
            d.paciente_id: d
            for d in db.scalars(
                select(DietaProgramada).where(DietaProgramada.version_id == version_id)
            )
        }


def _primera_version(fabrica_sesion_pruebas, base) -> dict:
    _lista(
        fabrica_sesion_pruebas,
        base,
        [
            _fila(
                "05C",
                "50501",
                "ANA PRUEBA UNO",
                "BLANDA",
                observaciones_texto="LLEVAR CALIENTE. ALMUERZO: + PALETA DE AGUA",
                restricciones="NO LACTEOS",
            ),
            _fila("05C", "50502", "LUIS PRUEBA DOS", "BLANDA / HIPOGLUCIDA"),
            _fila("12S", "122701", "SOFIA PRUEBA TRES", "BLANDA"),
        ],
    )
    borrador = _borrador(fabrica_sesion_pruebas, base)
    return _publicar(fabrica_sesion_pruebas, base, borrador["id"])


def test_el_borrador_junta_las_listas_de_la_fecha_y_franja(fabrica_sesion_pruebas, base):
    carga_id = _lista(
        fabrica_sesion_pruebas,
        base,
        [
            _fila("05C", "50501", "ANA PRUEBA UNO", "BLANDA"),
            _fila("05C", "50502", "LUIS PRUEBA DOS", "HIPOGLUCIDA"),
        ],
    )
    borrador = _borrador(fabrica_sesion_pruebas, base)
    assert [c["id"] for c in borrador["cargas"]] == [carga_id]
    assert [s["codigo"] for s in borrador["secciones"]] == ["05C"]
    assert borrador["dietas"] == 2
    assert len(borrador["cambios"]["ingresos"]) == 2
    assert borrador["version_vigente_id"] is None
    assert borrador["corte"] == "2026-12-20T14:00:00Z"
    otra_vez = _borrador(fabrica_sesion_pruebas, base)
    assert otra_vez["id"] == borrador["id"]


def test_publicar_crea_las_dietas_con_prioridad_y_adicionales(fabrica_sesion_pruebas, base):
    version = _primera_version(fabrica_sesion_pruebas, base)
    assert version["estado"] == "vigente"
    assert version["tardia"] is False
    assert version["dietas"] == 3
    assert [s["codigo"] for s in version["secciones"]] == ["05C", "12S"]

    dietas = _dietas(fabrica_sesion_pruebas, version["id"])
    ana, luis = dietas[base["ana"]], dietas[base["luis"]]
    assert ana.menu_dieta_id == base["BLANDA"]
    assert ana.observaciones == "LLEVAR CALIENTE; + PALETA DE AGUA"
    assert ana.restricciones == "NO LACTEOS"
    assert ana.cambio == "ingreso"
    assert ana.prioridad_orden is None
    assert luis.menu_dieta_id == base["HIPOGLUCIDA"]
    assert luis.prioridad_orden == 2
    assert luis.dietas_reconocidas == {
        "dietas": [base["BLANDA"], base["HIPOGLUCIDA"]],
        "derivaciones": [],
    }
    assert luis.ordenada_en == datetime(2026, 12, 19, 20, 43)
    assert luis.numero_ingreso == "72"

    with fabrica_sesion_pruebas() as db:
        adicionales = db.scalars(
            select(ObservacionDieta).where(ObservacionDieta.dieta_programada_id == ana.id)
        ).all()
        assert [(a.menu_dieta_id, a.cantidad) for a in adicionales] == [(base["PALETA DE AGUA"], 1)]
        cargas_publicadas = db.scalars(
            select(Carga.estado).where(Carga.tipo == "dinamica_hospitalizacion")
        ).all()
        assert cargas_publicadas == ["publicada"]
        evento = db.scalar(
            select(EventoPendiente).where(EventoPendiente.nombre == "version_publicada")
        )
        assert evento.datos["version_id"] == version["id"]


def test_una_nueva_lista_reemplaza_solo_sus_secciones(fabrica_sesion_pruebas, base):
    primera = _primera_version(fabrica_sesion_pruebas, base)
    _lista(
        fabrica_sesion_pruebas,
        base,
        [_fila("05C", "50501", "ANA PRUEBA UNO", "HIPOGLUCIDA")],
    )
    borrador = _borrador(fabrica_sesion_pruebas, base)
    assert borrador["version_vigente_id"] == primera["id"]
    assert borrador["cambios"]["cambios_dieta"] == [
        {
            "paciente_id": base["ana"],
            "seccion_id": borrador["secciones"][0]["id"],
            "antes": base["BLANDA"],
            "despues": base["HIPOGLUCIDA"],
        }
    ]
    assert [a["paciente_id"] for a in borrador["cambios"]["altas"]] == [base["luis"]]

    segunda = _publicar(fabrica_sesion_pruebas, base, borrador["id"])
    assert segunda["numero"] == primera["numero"] + 1
    dietas = _dietas(fabrica_sesion_pruebas, segunda["id"])
    assert set(dietas) == {base["ana"], base["sofia"]}
    assert dietas[base["ana"]].cambio == "cambio"
    assert dietas[base["ana"]].dieta_anterior_id == base["BLANDA"]
    assert dietas[base["sofia"]].cambio == "sin_cambios"
    with fabrica_sesion_pruebas() as db:
        assert db.get(VersionProgramacion, primera["id"]).estado == "reemplazada"


def test_retirar_vuelve_a_la_anterior(fabrica_sesion_pruebas, base):
    primera = _primera_version(fabrica_sesion_pruebas, base)
    _lista(fabrica_sesion_pruebas, base, [_fila("05C", "50501", "ANA PRUEBA UNO", "HIPOGLUCIDA")])
    segunda = _publicar(fabrica_sesion_pruebas, base, _borrador(fabrica_sesion_pruebas, base)["id"])
    with fabrica_sesion_pruebas() as db, db.begin():
        retirada = servicio.retirar_version(
            db, _usuario(base), segunda["id"], "Lista equivocada", ANTES_DEL_CORTE
        )
    assert retirada["estado"] == "retirada"
    assert retirada["motivo_retiro"] == "Lista equivocada"
    with fabrica_sesion_pruebas() as db:
        assert db.get(VersionProgramacion, primera["id"]).estado == "vigente"


def test_no_se_publica_despues_del_corte(fabrica_sesion_pruebas, base):
    _lista(fabrica_sesion_pruebas, base, [_fila("05C", "50501", "ANA PRUEBA UNO", "BLANDA")])
    borrador = _borrador(fabrica_sesion_pruebas, base)
    with pytest.raises(Conflicto) as error:
        _publicar(fabrica_sesion_pruebas, base, borrador["id"], DESPUES_DEL_CORTE)
    assert error.value.codigo == Codigos.CORTE_PASADO


def test_no_se_retira_despues_del_corte(fabrica_sesion_pruebas, base):
    version = _primera_version(fabrica_sesion_pruebas, base)
    with fabrica_sesion_pruebas() as db, pytest.raises(Conflicto) as error:
        servicio.retirar_version(db, _usuario(base), version["id"], "Tarde", DESPUES_DEL_CORTE)
    assert error.value.codigo == Codigos.CORTE_PASADO


def test_si_otro_publico_antes_es_version_no_vigente(fabrica_sesion_pruebas, base):
    _lista(fabrica_sesion_pruebas, base, [_fila("05C", "50501", "ANA PRUEBA UNO", "BLANDA")])
    borrador = _borrador(fabrica_sesion_pruebas, base)
    with fabrica_sesion_pruebas() as db, db.begin():
        db.add(
            VersionProgramacion(
                fecha=FECHA,
                franja_id=base["almuerzo"],
                numero=99,
                estado="vigente",
                tardia=False,
            )
        )
    with pytest.raises(Conflicto) as error:
        _publicar(fabrica_sesion_pruebas, base, borrador["id"])
    assert error.value.codigo == Codigos.VERSION_NO_VIGENTE


def test_una_lista_que_vuelve_a_tener_errores_bloquea_la_publicacion(fabrica_sesion_pruebas, base):
    carga_id = _lista(
        fabrica_sesion_pruebas, base, [_fila("05C", "50501", "ANA PRUEBA UNO", "BLANDA")]
    )
    borrador = _borrador(fabrica_sesion_pruebas, base)
    with fabrica_sesion_pruebas() as db, db.begin():
        db.get(Carga, carga_id).estado = "por_corregir"
    with pytest.raises(Conflicto) as error:
        _publicar(fabrica_sesion_pruebas, base, borrador["id"])
    assert error.value.codigo == Codigos.OBSERVACIONES_ABIERTAS


def test_una_version_publicada_no_se_vuelve_a_publicar(fabrica_sesion_pruebas, base):
    version = _primera_version(fabrica_sesion_pruebas, base)
    with pytest.raises(Conflicto) as error:
        _publicar(fabrica_sesion_pruebas, base, version["id"])
    assert error.value.codigo == Codigos.VERSION_NO_VIGENTE


def test_al_corte_la_vigente_pasa_a_definitiva(fabrica_sesion_pruebas, base):
    version = _primera_version(fabrica_sesion_pruebas, base)
    with fabrica_sesion_pruebas() as db, db.begin():
        assert servicio.marcar_versiones_definitivas(db, ANTES_DEL_CORTE) == 0
    with fabrica_sesion_pruebas() as db, db.begin():
        assert servicio.marcar_versiones_definitivas(db, DESPUES_DEL_CORTE) == 1
    with fabrica_sesion_pruebas() as db:
        definitiva = db.get(VersionProgramacion, version["id"])
        assert definitiva.estado == "definitiva"
        assert definitiva.definitiva_en == datetime(2026, 12, 20, 14, 30)
        assert db.scalar(
            select(EventoPendiente).where(EventoPendiente.nombre == "version_definitiva")
        )
        assert servicio.corte_ya_paso(db, FECHA, base["almuerzo"], DESPUES_DEL_CORTE)
        assert not servicio.corte_ya_paso(db, FECHA, base["almuerzo"], ANTES_DEL_CORTE)


def test_la_cocina_marca_la_version_como_vista_una_sola_vez(fabrica_sesion_pruebas, base):
    version = _primera_version(fabrica_sesion_pruebas, base)
    with fabrica_sesion_pruebas() as db, db.begin():
        primera = servicio.marcar_vista(db, _usuario(base), version["id"])
    with fabrica_sesion_pruebas() as db, db.begin():
        segunda = servicio.marcar_vista(db, _usuario(base), version["id"])
    assert primera["vista_por_cocina_en"] is not None
    assert segunda == primera


def test_historial_y_detalle(fabrica_sesion_pruebas, base):
    version = _primera_version(fabrica_sesion_pruebas, base)
    with fabrica_sesion_pruebas() as db:
        historial = servicio.listar_versiones(db, _usuario(base), FiltrosVersiones())
        assert [v["id"] for v in historial["elementos"]] == [version["id"]]
        vigentes = servicio.listar_versiones(
            db, _usuario(base), FiltrosVersiones(estado="retirada")
        )
        assert vigentes["total"] == 0
        detalle = servicio.obtener_version(db, _usuario(base), version["id"])
        assert detalle["cambios"] == {"ingreso": 3, "cambio": 0}


def _cliente(fabrica_sesion_pruebas, base, permisos=PERMISOS) -> TestClient:
    app = FastAPI()
    registrar_manejadores_error(app)
    app.include_router(router)

    def _db():
        with fabrica_sesion_pruebas() as s:
            yield s

    app.dependency_overrides[sesion_bd] = _db
    app.dependency_overrides[usuario_actual] = lambda: _usuario(base, permisos)
    return TestClient(app)


def test_api_borrador_y_permisos(fabrica_sesion_pruebas, base):
    _lista(fabrica_sesion_pruebas, base, [_fila("05C", "50501", "ANA PRUEBA UNO", "BLANDA")])
    cliente = _cliente(fabrica_sesion_pruebas, base)
    r = cliente.get(f"/versiones-programacion/borrador?fecha={FECHA}&franja_id={base['almuerzo']}")
    assert r.status_code == 200, r.text
    borrador = r.json()

    sin_permiso = _cliente(fabrica_sesion_pruebas, base, frozenset({"programacion.cargar"}))
    r = sin_permiso.post(
        f"/versiones-programacion/{borrador['id']}/publicar",
        headers={"Idempotency-Key": "publicar-0001"},
    )
    assert r.status_code == 403

    r = cliente.get(f"/versiones-programacion/{borrador['id']}")
    assert r.status_code == 200
    assert cliente.get("/versiones-programacion?inventado=1").status_code == 400
    r = cliente.post(
        "/versiones-programacion/999999/retirar",
        json={"motivo": "No existe"},
        headers={"Idempotency-Key": "retirar-0001"},
    )
    assert r.status_code == 404
    r = cliente.get(f"/versiones-programacion/borrador?fecha={FECHA}&franja_id=99999")
    assert r.status_code == 400


def test_publicar_y_retirar_en_periodo_cerrando_dan_409_tarea_en_curso(
    fabrica_sesion_pruebas, base
):
    from sgda.modulos.parametros.modelos import Contrato, Periodo

    _lista(fabrica_sesion_pruebas, base, [_fila("05C", "50501", "ANA PRUEBA UNO", "BLANDA")])
    with fabrica_sesion_pruebas() as db, db.begin():
        borrador = servicio.ver_borrador(db, _usuario(base), FECHA, base["almuerzo"])
        contrato_id = db.scalar(select(Contrato.id))
        periodo = Periodo(
            contrato_id=contrato_id,
            nombre="Diciembre 2026",
            tipo="mensual",
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
            estado="cerrando",
        )
        db.add(periodo)
        db.flush()
        periodo_id = periodo.id

    with fabrica_sesion_pruebas() as db:
        with pytest.raises(Conflicto) as error:
            servicio.publicar_version(db, _usuario(base), borrador["id"], ahora=ANTES_DEL_CORTE)
        assert error.value.codigo == Codigos.TAREA_EN_CURSO

    with fabrica_sesion_pruebas() as db, db.begin():
        db.get(Periodo, periodo_id).estado = "abierto"
    with fabrica_sesion_pruebas() as db, db.begin():
        publicada = servicio.publicar_version(
            db, _usuario(base), borrador["id"], ahora=ANTES_DEL_CORTE
        )
    with fabrica_sesion_pruebas() as db, db.begin():
        db.get(Periodo, periodo_id).estado = "cerrando"

    with fabrica_sesion_pruebas() as db:
        with pytest.raises(Conflicto) as error_retiro:
            servicio.retirar_version(
                db,
                _usuario(base),
                publicada["id"],
                "Cierre en curso",
                ahora=ANTES_DEL_CORTE,
            )
        assert error_retiro.value.codigo == Codigos.TAREA_EN_CURSO

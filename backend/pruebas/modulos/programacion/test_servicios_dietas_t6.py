from __future__ import annotations

from datetime import date, datetime

import pytest
from sqlalchemy import func, select, text

from sgda.core.db import cerrar_lectura
from sgda.core.errores import Codigos, Conflicto, DatosInvalidos, NoEncontrado
from sgda.modulos.envios.modelos import Envio
from sgda.modulos.programacion import servicio
from sgda.modulos.programacion.modelos import (
    Area,
    CriterioPrioridad,
    DietaProgramada,
    EquivalenciaTexto,
    ObservacionDieta,
    VersionProgramacion,
)
from sgda.semillas import Contexto, aplicar
from sgda.semillas import programacion as semillas_programacion

from .test_consultas_t5 import publicada
from .test_versiones_t4 import FECHA, base

assert base and publicada


def _dieta(fabrica, dieta_id: int) -> DietaProgramada:
    with fabrica() as db:
        return db.get(DietaProgramada, dieta_id)


def _adicionales(fabrica, dieta_id: int) -> list[ObservacionDieta]:
    with fabrica() as db:
        return list(
            db.scalars(
                select(ObservacionDieta).where(ObservacionDieta.dieta_programada_id == dieta_id)
            )
        )


def _envio(fabrica, datos) -> int:
    with fabrica() as db, db.begin():
        dieta = db.get(DietaProgramada, datos["dietas"][datos["ana"]])
        envio = Envio(
            fecha=FECHA,
            franja_id=datos["almuerzo"],
            servicio_id=dieta.servicio_id,
            seccion_id=dieta.seccion_id,
            modo="seccion",
            origen="sistema",
            elementos=2,
            tardio=False,
            confirmado_por=datos["usuario"],
            confirmado_en=datetime(2026, 12, 20, 17, 0),
        )
        db.add(envio)
        db.flush()
        return envio.id


def test_version_definitiva_para_peticiones(fabrica_sesion_pruebas, publicada):
    with fabrica_sesion_pruebas() as db:
        version = servicio.obtener_version_definitiva(db, FECHA, publicada["almuerzo"])
        assert version["id"] == publicada["version"]
        assert version["definitiva"] is False
        assert servicio.obtener_version_definitiva(db, date(2026, 12, 21), 1) is None


def test_dieta_para_peticion_trae_sus_adicionales(fabrica_sesion_pruebas, publicada):
    with fabrica_sesion_pruebas() as db, db.begin():
        dietas = servicio.obtener_dieta_para_peticion(
            db, publicada["ana"], FECHA, publicada["almuerzo"]
        )
    assert [d["registro"] for d in dietas] == [1]
    assert dietas[0]["menu_dieta_id"] == publicada["BLANDA"]
    assert [o["menu_dieta_id"] for o in dietas[0]["observaciones"]] == [publicada["PALETA DE AGUA"]]


def test_reemplazar_dieta_por_peticion(fabrica_sesion_pruebas, publicada):
    with fabrica_sesion_pruebas() as db, db.begin():
        db.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        efectos = servicio.reemplazar_dieta_por_peticion(
            db, publicada["ana"], FECHA, publicada["almuerzo"], 777
        )
        db.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
    dieta_id = publicada["dietas"][publicada["ana"]]
    assert efectos["dietas_reemplazadas"] == [
        {"id": dieta_id, "menu_dieta_id": publicada["BLANDA"], "registro": 1}
    ]
    assert len(efectos["observaciones_canceladas"]) == 1
    assert efectos["dieta_ya_enviada"] is False
    dieta = _dieta(fabrica_sesion_pruebas, dieta_id)
    assert (dieta.estado, dieta.reemplazada_por_peticion_id) == ("reemplazada", 777)
    assert [o.estado for o in _adicionales(fabrica_sesion_pruebas, dieta_id)] == ["cancelada"]
    with fabrica_sesion_pruebas() as db, db.begin():
        otra_vez = servicio.reemplazar_dieta_por_peticion(
            db, publicada["ana"], FECHA, publicada["almuerzo"], 778
        )
    assert otra_vez["dietas_reemplazadas"] == []


def test_marcar_enviadas_y_no_entregada(fabrica_sesion_pruebas, publicada):
    envio_id = _envio(fabrica_sesion_pruebas, publicada)
    dieta_id = publicada["dietas"][publicada["ana"]]
    obs_id = _adicionales(fabrica_sesion_pruebas, dieta_id)[0].id
    with fabrica_sesion_pruebas() as db, db.begin():
        assert servicio.marcar_enviadas(db, envio_id, [dieta_id], [obs_id]) == {
            "dietas": 1,
            "observaciones": 1,
        }
    assert _dieta(fabrica_sesion_pruebas, dieta_id).envio_id == envio_id
    with fabrica_sesion_pruebas() as db, pytest.raises(Conflicto) as error:
        servicio.marcar_enviadas(db, envio_id, [dieta_id], [])
    assert error.value.codigo == Codigos.YA_ENVIADO
    with fabrica_sesion_pruebas() as db, db.begin():
        servicio.marcar_entrega(
            db, "no_entregada", [dieta_id], [], publicada["usuario"], "Paciente en cirugía"
        )
    dieta = _dieta(fabrica_sesion_pruebas, dieta_id)
    assert (dieta.estado, dieta.justificacion) == ("no_entregada", "Paciente en cirugía")


def test_no_elaborada_solo_antes_de_enviar(fabrica_sesion_pruebas, publicada):
    luis = publicada["dietas"][publicada["luis"]]
    with fabrica_sesion_pruebas() as db, pytest.raises(Conflicto) as error:
        servicio.marcar_entrega(db, "no_entregada", [luis], [], publicada["usuario"], "x")
    assert error.value.codigo == Codigos.OPERACION_NO_PERMITIDA
    with fabrica_sesion_pruebas() as db, db.begin():
        servicio.marcar_entrega(db, "no_elaborada", [luis], [], publicada["usuario"], "Sin insumos")
    assert _dieta(fabrica_sesion_pruebas, luis).estado == "no_elaborada"
    with fabrica_sesion_pruebas() as db:
        with pytest.raises(DatosInvalidos):
            servicio.marcar_entrega(db, "perdida", [luis], [], publicada["usuario"], "x")
        with pytest.raises(NoEncontrado):
            servicio.marcar_enviadas(db, 1, [999999], [])


def test_dieta_de_contingencia(fabrica_sesion_pruebas, publicada):
    otro_dia = date(2026, 12, 19)
    with fabrica_sesion_pruebas() as db, db.begin():
        primera = servicio.crear_dieta_contingencia(
            db,
            fecha=otro_dia,
            franja_id=publicada["almuerzo"],
            paciente_id=publicada["luis"],
            menu_dieta_id=publicada["BLANDA"],
            usuario_id=publicada["usuario"],
        )
        segunda = servicio.crear_dieta_contingencia(
            db,
            fecha=otro_dia,
            franja_id=publicada["almuerzo"],
            paciente_id=publicada["luis"],
            menu_dieta_id=None,
            usuario_id=publicada["usuario"],
            observaciones="1 BOTELLA DE AGUA",
        )
    uno, dos = _dieta(fabrica_sesion_pruebas, primera), _dieta(fabrica_sesion_pruebas, segunda)
    assert (uno.registro, dos.registro) == (1, 2)
    assert dos.sin_dieta is True
    assert uno.prioridad_orden == 2
    with fabrica_sesion_pruebas() as db:
        version = db.get(VersionProgramacion, uno.version_id)
        assert (version.estado, version.tardia, version.fecha) == ("definitiva", True, otro_dia)


def test_resumen_de_nutricion(fabrica_sesion_pruebas, publicada):
    with fabrica_sesion_pruebas() as db:
        bloques = {b["id"]: b for b in servicio.resumen_nutricion(db, None, hoy=FECHA)}
    assert bloques["franjas_publicadas"]["valor"] == "1 de 1"
    assert bloques["franjas_publicadas"]["tono"] == "exito"
    assert bloques["pacientes_censo"]["valor"] == "3"
    with fabrica_sesion_pruebas() as db:
        vacio = {
            b["id"]: b
            for b in servicio.resumen_nutricion(
                db,
                None,
                hoy=date(2026, 12, 21),
                ahora=datetime(2026, 12, 21, 12, 0),
            )
        }
    assert vacio["franjas_publicadas"]["valor"] == "0 de 1"
    assert vacio["proximo_corte"]["detalle"] == "Almuerzo"
    with fabrica_sesion_pruebas() as db:
        tarde = {
            b["id"]: b
            for b in servicio.resumen_nutricion(
                db,
                None,
                hoy=date(2026, 12, 21),
                ahora=datetime(2026, 12, 21, 16, 0),
            )
        }
    assert tarde["proximo_corte"]["valor"] == "—"
    assert tarde["proximo_corte"]["detalle"] == "Sin cortes pendientes"


def test_contingencia_paciente_dado_de_alta_y_periodo(fabrica_sesion_pruebas, publicada):
    from sgda.modulos.cargas.modelos import Carga, FilaCarga
    from sgda.modulos.parametros.modelos import Contrato, Periodo
    from sgda.modulos.programacion.modelos import Paciente

    otro_dia = date(2026, 12, 22)
    with fabrica_sesion_pruebas() as db, db.begin():
        contrato_id = db.scalar(select(Contrato.id))
        periodo = Periodo(
            contrato_id=contrato_id,
            nombre="Diciembre 2026",
            tipo="mensual",
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
            estado="cerrando",
        )
        egresado = Paciente(historia_clinica="8888000011", nombre="EGRESADO CONTINGENCIA")
        carga = Carga(
            tipo="dinamica_hospitalizacion",
            cargada_por=publicada["usuario"],
            cargada_en=datetime(2026, 12, 22, 10, 0),
            fecha_servicio=otro_dia,
            franja_id=publicada["almuerzo"],
            tardia=True,
            filas_leidas=1,
            filas_validas=1,
            filas_con_error=0,
            filas_novedad=0,
            estado="lista",
        )
        db.add_all([periodo, egresado, carga])
        db.flush()
        fila = FilaCarga(
            carga_id=carga.id,
            numero_fila=1,
            datos_originales={"paciente": "EGRESADO CONTINGENCIA"},
            estado="valida",
        )
        db.add(fila)
        db.flush()
        periodo_id, egresado_id, fila_id = periodo.id, egresado.id, fila.id
        seccion_id = db.scalar(select(DietaProgramada.seccion_id).limit(1))

    with fabrica_sesion_pruebas() as db, pytest.raises(Conflicto) as error:
        servicio.crear_dieta_contingencia(
            db,
            fecha=otro_dia,
            franja_id=publicada["almuerzo"],
            paciente_id=egresado_id,
            menu_dieta_id=publicada["BLANDA"],
            usuario_id=publicada["usuario"],
            seccion_id=seccion_id,
        )
    assert error.value.codigo == Codigos.TAREA_EN_CURSO

    with fabrica_sesion_pruebas() as db, db.begin():
        db.get(Periodo, periodo_id).estado = "abierto"
    with fabrica_sesion_pruebas() as db, db.begin():
        creada_id = servicio.crear_dieta_contingencia(
            db,
            fecha=otro_dia,
            franja_id=publicada["almuerzo"],
            paciente_id=egresado_id,
            menu_dieta_id=publicada["BLANDA"],
            usuario_id=publicada["usuario"],
            seccion_id=seccion_id,
            fila_carga_id=fila_id,
        )
    creada = _dieta(fabrica_sesion_pruebas, creada_id)
    assert creada.seccion_id == seccion_id
    assert creada.fila_carga_id == fila_id


@pytest.fixture
def semillas(monkeypatch, fabrica_sesion_pruebas, esquema_creable):
    monkeypatch.setattr("sgda.modulos.auditoria.servicio.FabricaSesion", fabrica_sesion_pruebas)
    return fabrica_sesion_pruebas


def _sembrar(fabrica, entorno: str = "desarrollo") -> int:
    from sgda.core.seguridad import hash_contrasena

    with fabrica() as db:
        ctx = Contexto(db=db, entorno=entorno, clave_hash=hash_contrasena("clave-de-prueba"))
        aplicar(ctx, ["core", "acceso", "parametros"])
        ctx.creados = 0
        cerrar_lectura(db)
        with db.begin():
            semillas_programacion.sembrar(ctx)
        return ctx.creados


def _contar(fabrica, modelo, *condiciones) -> int:
    with fabrica() as db:
        return db.scalar(select(func.count()).select_from(modelo).where(*condiciones))


def test_semillas_de_programacion_idempotentes(semillas):
    _sembrar(semillas)
    assert _contar(semillas, Area) == 2
    assert _contar(semillas, CriterioPrioridad) == 5
    for tipo, texto in (
        ("franja", "ALMUERZO"),
        ("franja", "CENA"),
        ("derivacion", "TODO COCIDO"),
        ("dieta", "NORMAL"),
        ("dieta", "NADA VIA ORAL"),
    ):
        assert (
            _contar(
                semillas,
                EquivalenciaTexto,
                EquivalenciaTexto.tipo == tipo,
                EquivalenciaTexto.texto_normalizado == texto,
            )
            == 1
        ), (tipo, texto)
    dietas = _contar(semillas, DietaProgramada)
    assert dietas == 5
    assert _sembrar(semillas) == 0
    assert _contar(semillas, DietaProgramada) == dietas


def test_en_produccion_no_hay_datos_de_ejemplo(semillas):
    _sembrar(semillas, "produccion")
    assert _contar(semillas, CriterioPrioridad) == 5
    assert _contar(semillas, DietaProgramada) == 0


def test_comando_propio_de_las_semillas(semillas, monkeypatch):
    monkeypatch.setattr(semillas_programacion, "FabricaSesion", semillas)
    assert semillas_programacion.principal() == 2
    _sembrar(semillas)
    assert semillas_programacion.principal() == 0
    assert _contar(semillas, CriterioPrioridad) == 5


def test_el_comando_general_siembra_programacion(semillas, monkeypatch):
    from sgda.core.seguridad import hash_contrasena
    from sgda.semillas import ErrorSemilla
    from sgda.semillas import __main__ as comando

    with semillas() as db, pytest.raises(ErrorSemilla, match="depende de 'parametros'"):
        aplicar(Contexto(db=db, entorno="desarrollo", clave_hash=""), ["programacion"])
    with semillas() as db:
        aplicar(
            Contexto(db=db, entorno="desarrollo", clave_hash=hash_contrasena("clave-de-prueba")),
            ["core", "acceso", "parametros"],
        )
    monkeypatch.setattr(comando, "FabricaSesion", semillas)
    assert comando.principal(["--grupo", "programacion"]) == 0
    assert _contar(semillas, CriterioPrioridad) == 5
    assert _contar(semillas, DietaProgramada) == 5
    assert comando.principal(["--grupo", "programacion"]) == 0
    assert _contar(semillas, DietaProgramada) == 5

"""Prueba end-to-end del ciclo completo de P9 integrado con P3, P5, P7, P8, B1 y B2.

Recorre un periodo real de principio a fin contra MySQL 8:
1. Periodo abierto con dieta (P3) y comida de médico sin marcación (P7).
2. Eventos operativos (`LIMITE_ENVIO_PASADO` y `ENTREGA_MARCADA`) crean novedades.
3. Cierre manual (`POST /periodos/{id}/cerrar` -> 202) + trabajo `cruzar_periodo`
   con P7 real, lotes/punto de control y transición a `en_revision`.
4. Aprobación bloqueada (`409 novedades_abiertas`).
5. Contingencia tardía PC-02 + `revisar_periodo` cierra sola `envio_sin_confirmar` (CL-10)
   dejando seguimiento y bitácora.
6. Seguimiento por rol destino y resolución de las novedades restantes (incl. ciclo FK
   `novedad.ajuste_id <-> ajuste.novedad_id` CL-05).
7. Ajuste real sobre dieta (P3) con previsualización, paginación y visibilidad en la
   Trazabilidad de P8 (`repositorio_registros`).
8. Aprobación final (`POST /periodos/{id}/aprobar` -> 200 `aprobado`) y bloqueo de
   escrituras posteriores (`409 periodo_aprobado`).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import select

from pruebas.modulos.cierre.test_lector_contingencia_t1 import _medico, _menu_medicos, _periodo
from pruebas.modulos.programacion.test_consultas_t5 import publicada
from pruebas.modulos.programacion.test_versiones_t4 import FECHA, base
from sgda.core import trabajos
from sgda.core.modelos import EventoPendiente, Trabajo
from sgda.core.seguridad import UsuarioActual
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.cierre import operativas, repositorio_registros, revision, servicio
from sgda.modulos.cierre.esquemas import (
    AjusteEntrada,
    AjustePrevisualizarEntrada,
    FiltrosAjustes,
    ResolverNovedadEntrada,
)
from sgda.modulos.cierre.modelos import Ajuste, Novedad, SeguimientoNovedad
from sgda.modulos.consumos_medicos.modelos import ComidaMedico
from sgda.modulos.envios import servicio as envios
from sgda.modulos.programacion.modelos import DietaProgramada

assert base
assert publicada


def _usuario(uid: int, rol: str, rol_base: str, permisos: set[str]) -> UsuarioActual:
    return UsuarioActual(
        id=uid,
        usuario=f"e2e_{rol}",
        nombre=f"Usuario {rol}",
        rol=rol,
        rol_base=rol_base,
        es_lider=rol.endswith("_lider"),
        permisos=frozenset(permisos),
        sesion_id=1,
    )


def test_ciclo_completo_cierre_novedades_ajustes_y_aprobacion(
    fabrica_sesion_pruebas, publicada, monkeypatch
):
    monkeypatch.setattr(trabajos, "FabricaSesion", fabrica_sesion_pruebas, raising=False)

    # 1. Periodo abierto (diciembre 2026) con dieta (P3) y comida sin marcación (P7).
    periodo_id = _periodo(fabrica_sesion_pruebas, date(2026, 12, 1), date(2026, 12, 31), "abierto")
    lider = _usuario(
        publicada["usuario"],
        "hoteleria_lider",
        "hoteleria",
        {"periodos.cerrar", "novedades.resolver", "ajustes.registrar", "periodos.aprobar"},
    )

    with fabrica_sesion_pruebas() as db:
        dieta = db.get(DietaProgramada, publicada["dietas"][publicada["ana"]])
        dieta_id = dieta.id
        seccion_id = dieta.seccion_id

    medico_id = _medico(fabrica_sesion_pruebas, "0099112233", "MEDICO E2E")
    menu_med = _menu_medicos(fabrica_sesion_pruebas, publicada)
    with fabrica_sesion_pruebas() as db, db.begin():
        db.add(
            ComidaMedico(
                medico_id=medico_id,
                fecha=FECHA,
                franja_id=publicada["almuerzo"],
                menu_dieta_id=menu_med,
                menu_de_convenio=True,
                origen="sistema",
                estado_convenio="dentro",
                marcacion_id=None,
                registrada_por=publicada["usuario"],
                registrada_en=datetime(2026, 12, 20, 17, 0),
            )
        )

    # 2. Eventos operativos (P5 -> P9): envio_sin_confirmar + no_entregada.
    with fabrica_sesion_pruebas() as db, db.begin():
        operativas.al_limite_envio_pasado(
            db,
            {
                "fecha": FECHA.isoformat(),
                "franja_id": publicada["almuerzo"],
                "seccion_id": seccion_id,
            },
        )
        operativas.al_entrega_marcada(
            db,
            {
                "dieta_id": dieta_id,
                "fecha": FECHA.isoformat(),
                "franja_id": publicada["almuerzo"],
                "seccion_id": seccion_id,
                "no_elaborada": False,
            },
        )

    # 3. Cierre manual -> pasa a cerrando, encola cruzar_periodo y deja bitácora.
    with fabrica_sesion_pruebas() as db:
        cierre = servicio.cerrar_periodo(db, lider, periodo_id, "Cierre E2E de diciembre.")
        trabajo_id = cierre["trabajo"].id

    with fabrica_sesion_pruebas() as db:
        res_cruce = servicio.cruzar_periodo(
            db,
            SimpleNamespace(id=trabajo_id, datos={"periodo_id": periodo_id}, punto_control=None),
            "w1",
        )
    assert res_cruce["novedades_creadas"] == 1  # diferencia_biometrico desde P7 real

    with fabrica_sesion_pruebas() as db:
        fila_trabajo = db.get(Trabajo, trabajo_id)
        assert fila_trabajo.punto_control == {"procesadas": 1}
        detalle = servicio.obtener_periodo(db, lider, periodo_id)
        assert detalle["estado"] == "en_revision"
        assert detalle["novedades_abiertas"]["total"] == 3
        assert detalle["listo_para_aprobar"] is False

    # 4. Intentar aprobar con novedades abiertas -> 409 novedades_abiertas.
    import pytest

    from sgda.core.errores import Codigos, Conflicto

    with fabrica_sesion_pruebas() as db, pytest.raises(Conflicto) as exc:
        servicio.aprobar_periodo(db, lider, periodo_id)
    assert exc.value.codigo == Codigos.NOVEDADES_ABIERTAS

    # 5. Contingencia tardía PC-02 + revisar_periodo cierra sola envio_sin_confirmar (CL-10).
    with fabrica_sesion_pruebas() as db, db.begin():
        envios.crear_envio_contingencia(
            db,
            fecha=FECHA,
            franja_id=publicada["almuerzo"],
            seccion_id=seccion_id,
            paciente_id=None,
            enviado_en=datetime(2026, 12, 20, 17, 45),
            usuario_id=publicada["usuario"],
            fila_carga_id=None,
        )
    with fabrica_sesion_pruebas() as db:
        res_rev = revision.revisar_periodo(
            db, SimpleNamespace(datos={"periodo_id": periodo_id, "carga_id": None}), "w1"
        )
    assert res_rev["cerradas"] == 1

    # 6. Seguimiento por rol destino y resolución de las 2 novedades restantes.
    with fabrica_sesion_pruebas() as db:
        abiertas = db.scalars(
            select(Novedad).where(Novedad.periodo_id == periodo_id, Novedad.estado == "abierta")
        ).all()
        por_tipo = {n.tipo: n.id for n in abiertas}
        assert set(por_tipo) == {"no_entregada", "diferencia_biometrico"}
        envio_nov = db.scalars(
            select(Novedad).where(
                Novedad.periodo_id == periodo_id, Novedad.tipo == "envio_sin_confirmar"
            )
        ).one()
        assert envio_nov.estado == "cerrada"
        assert db.scalars(
            select(SeguimientoNovedad).where(SeguimientoNovedad.novedad_id == envio_nov.id)
        ).all()
        assert db.scalars(
            select(Bitacora).where(
                Bitacora.tabla == "novedad",
                Bitacora.registro_id == envio_nov.id,
                Bitacora.accion == "cerrar",
            )
        ).all()

    with fabrica_sesion_pruebas() as db:
        servicio.agregar_seguimiento(
            db, lider, por_tipo["no_entregada"], "Verificado por Hotelería."
        )
    with fabrica_sesion_pruebas() as db:
        servicio.resolver_novedad(
            db,
            lider,
            por_tipo["no_entregada"],
            ResolverNovedadEntrada(resultado="no_se_paga", observacion="No se entregó."),
        )
    with fabrica_sesion_pruebas() as db:
        res_bio = servicio.resolver_novedad(
            db,
            lider,
            por_tipo["diferencia_biometrico"],
            ResolverNovedadEntrada(
                resultado="se_paga",
                observacion="Confirmada con planilla.",
                ajuste={
                    "accion": "valor",
                    "observacion": "Menú médico confirmado.",
                    "concepto": "menu_medico",
                    "valor": "7300.00000",
                },
            ),
        )
        assert res_bio["ajuste_id"] is not None

    # 7. Ajuste real sobre dieta (P3): previsualización == ajuste, paginación y Trazabilidad P8.
    cuerpo_ajuste = {
        "periodo_id": periodo_id,
        "accion": "modificar",
        "observacion": "Cambio de menú por soporte clínico.",
        "registros": [
            {"clase": "dieta", "id": dieta_id, "datos": {"menu_dieta_id": publicada["HIPOGLUCIDA"]}}
        ],
    }
    with fabrica_sesion_pruebas() as db:
        previa = servicio.previsualizar_ajuste(
            db, lider, AjustePrevisualizarEntrada(**cuerpo_ajuste)
        )
    with fabrica_sesion_pruebas() as db:
        ajuste_dieta = servicio.registrar_ajuste(db, lider, AjusteEntrada(**cuerpo_ajuste))
    with fabrica_sesion_pruebas() as db:
        aj = db.get(Ajuste, ajuste_dieta["id"])
        assert aj.valor == Decimal(previa["valor"]) == Decimal("700")
        assert repositorio_registros.ajustes_del_registro(db, "dieta_programada", dieta_id)
        pag = servicio.listar_ajustes(db, lider, periodo_id, FiltrosAjustes(pagina=1, tamano=1))
        assert (pag["total"], pag["pagina"], pag["tamano"], len(pag["elementos"])) == (2, 1, 1, 1)

    # 8. Listo para aprobar -> aprobar -> bloquea ajustes posteriores.
    with fabrica_sesion_pruebas() as db:
        detalle_listo = servicio.obtener_periodo(db, lider, periodo_id)
        assert detalle_listo["listo_para_aprobar"] is True
    with fabrica_sesion_pruebas() as db:
        aprob = servicio.aprobar_periodo(db, lider, periodo_id)
        assert aprob["estado"] == "aprobado"

    with fabrica_sesion_pruebas() as db:
        tipos_eventos = set(db.scalars(select(EventoPendiente.nombre)).all())
        assert {"periodo_cerrado", "novedad_resuelta", "ajuste_registrado", "periodo_aprobado"} <= (
            tipos_eventos
        )

    with fabrica_sesion_pruebas() as db, pytest.raises(Conflicto) as exc_aprob:
        servicio.registrar_ajuste(
            db,
            lider,
            AjusteEntrada(
                periodo_id=periodo_id,
                accion="valor",
                observacion="Tarde.",
                concepto="otro",
                valor=Decimal("100"),
            ),
        )
    assert exc_aprob.value.codigo == Codigos.PERIODO_APROBADO

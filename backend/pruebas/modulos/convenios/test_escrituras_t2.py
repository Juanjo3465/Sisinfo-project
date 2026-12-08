"""Pruebas de integración contra MySQL 8 para T2 de P6 (`POST/PATCH /convenios`,
`POST /convenios/{id}/terminar`, `POST /festivos`, `POST /festivos/{fecha}/deshabilitar`)
[guía P6 T2], [API 10], [API 17], [D2, D3]."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select

from sgda.core.modelos import EventoPendiente
from sgda.modulos.auditoria.modelos import Bitacora
from sgda.modulos.convenios.modelos import Convenio, Festivo
from sgda.modulos.parametros.modelos import Contrato, Periodo


def _hdr(clave: str) -> dict[str, str]:
    return {"Idempotency-Key": f"p6-idemp-{clave}"}


def test_permisos_escritura_solo_lider_docencia(
    app_convenios,
    cliente_docencia,
    cliente_docencia_lider,
    cliente_hoteleria,
):
    _, ids = app_convenios
    franja_alm = ids["franjas"]["Almuerzo"]
    payload_conv = {
        "documento": "0010222333",
        "nombre_completo": "Pedro Pérez",
        "mes": "2026-06",
        "tipo_menu": "normal",
        "cupos": [{"franja_id": franja_alm, "cantidad": 20}],
        "motivo": "Ingreso inicial",
    }

    # Sin Idempotency-Key -> 400
    assert cliente_docencia_lider.post("/api/v1/convenios", json=payload_conv).status_code == 400
    assert (
        cliente_docencia_lider.post(
            "/api/v1/festivos",
            json={"fecha": "2026-06-08", "nombre": "Corpus Christi", "motivo": "Calendario 2026"},
        ).status_code
        == 400
    )

    # Docencia general y Hotelería -> 403 en todas las escrituras
    for cliente in (cliente_docencia, cliente_hoteleria):
        assert (
            cliente.post("/api/v1/convenios", json=payload_conv, headers=_hdr("k-c1")).status_code
            == 403
        )
        assert (
            cliente.patch(
                "/api/v1/convenios/1", json={"version": 1, "motivo": "Intento"}
            ).status_code
            == 403
        )
        assert (
            cliente.post(
                "/api/v1/convenios/1/terminar",
                json={"motivo": "Intento"},
                headers=_hdr("k-t1"),
            ).status_code
            == 403
        )
        assert (
            cliente.post(
                "/api/v1/festivos",
                json={
                    "fecha": "2026-06-08",
                    "nombre": "Corpus Christi",
                    "motivo": "Intento",
                },
                headers=_hdr("k-f1"),
            ).status_code
            == 403
        )
        assert (
            cliente.post(
                "/api/v1/festivos/2026-06-08/deshabilitar",
                json={"motivo": "Intento"},
                headers=_hdr("k-fd1"),
            ).status_code
            == 403
        )


def test_crear_convenio_duplicado_idempotencia_y_evento_sin_pii(
    app_convenios,
    fabrica_sesion_pruebas,
    cliente_docencia_lider,
):
    _, ids = app_convenios
    franja_des = ids["franjas"]["Desayuno"]
    franja_alm = ids["franjas"]["Almuerzo"]

    payload = {
        "documento": "0010555666",
        "nombre_completo": "  maría  fernanda  castro ",
        "mes": "2026-06",
        "servicio_medico": "Endocrinología",
        "tipo_menu": "vegetariano",
        "cupos": [
            {"franja_id": franja_des, "cantidad": 18},
            {"franja_id": franja_alm, "cantidad": 20},
        ],
        "fechas_especiales": [
            {"fecha": "2026-06-06"},  # sábado sin franja_id -> Almuerzo por S-02
        ],
        "observaciones": "Rotación junio",
        "motivo": "Alta por formulario",
    }

    r1 = cliente_docencia_lider.post("/api/v1/convenios", json=payload, headers=_hdr("k-crear-1"))
    assert r1.status_code == 201
    creado = r1.json()
    assert creado["medico"]["documento"] == "0010555666"
    assert creado["medico"]["nombre_completo"] == "MARÍA FERNANDA CASTRO"
    assert creado["servicio_medico"]["nombre"] == "Endocrinología"
    assert creado["tipo_menu"] == "vegetariano"
    assert creado["estado"] == "vigente"
    assert len(creado["fechas_especiales"]) == 1
    assert creado["fechas_especiales"][0]["franja_id"] == franja_alm
    assert len(creado["cambios"]) == 1
    assert creado["cambios"][0]["cambio"] == "creado"
    assert creado["cambios"][0]["origen"] == "formulario"

    # Misma Idempotency-Key -> misma respuesta sin duplicar
    r_idem = cliente_docencia_lider.post(
        "/api/v1/convenios", json=payload, headers=_hdr("k-crear-1")
    )
    assert r_idem.status_code == 201
    assert r_idem.json()["id"] == creado["id"]

    # Otra Idempotency-Key para el mismo médico + mes -> 409 ya_existe
    r_dup = cliente_docencia_lider.post(
        "/api/v1/convenios", json=payload, headers=_hdr("k-crear-2")
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["error"]["codigo"] == "ya_existe"

    # Verificar evento convenio_actualizado en evento_pendiente SIN datos personales y bitácora
    with fabrica_sesion_pruebas() as db:
        eventos = db.scalars(
            select(EventoPendiente).where(EventoPendiente.nombre == "convenio_actualizado")
        ).all()
        assert len(eventos) == 1
        datos_ev = eventos[0].datos
        assert datos_ev == {
            "convenio_id": creado["id"],
            "medico_id": creado["medico"]["id"],
            "mes": "2026-06",
            "fecha": "2026-06-01",
        }
        assert "0010555666" not in str(datos_ev)
        assert "CASTRO" not in str(datos_ev)

        regs_bit = db.scalars(select(Bitacora).where(Bitacora.tabla == "convenio")).all()
        assert len(regs_bit) == 1
        assert regs_bit[0].accion == "crear"


def test_editar_convenio_concurrencia_version_y_terminar(
    app_convenios,
    fabrica_sesion_pruebas,
    cliente_docencia_lider,
):
    _, ids = app_convenios
    franja_alm = ids["franjas"]["Almuerzo"]
    franja_cen = ids["franjas"]["Cena"]

    r_crear = cliente_docencia_lider.post(
        "/api/v1/convenios",
        json={
            "documento": "1098765432",
            "nombre_completo": "Julián Morales",
            "mes": "2026-06",
            "tipo_menu": "normal",
            "cupos": [{"franja_id": franja_alm, "cantidad": 20}],
            "fechas_especiales": [{"fecha": "2026-06-06", "franja_id": franja_alm}],
            "motivo": "Alta inicial",
        },
        headers=_hdr("k-ed-crear"),
    )
    assert r_crear.status_code == 201
    conv = r_crear.json()
    cid = conv["id"]
    assert conv["version"] == 1

    # Editar cupos y tipo_menu con versión vigente
    r_patch = cliente_docencia_lider.patch(
        f"/api/v1/convenios/{cid}",
        json={
            "version": 1,
            "tipo_menu": "vegetariano",
            "cupos": [
                {"franja_id": franja_alm, "cantidad": 21},
                {"franja_id": franja_cen, "cantidad": 10},
            ],
            "fechas_especiales": [{"fecha": "2026-06-07", "franja_id": franja_alm}],
            "observaciones": "Ajuste de turno",
            "motivo": "Solicitud del residente",
        },
    )
    assert r_patch.status_code == 200
    editado = r_patch.json()
    assert editado["version"] == 2
    assert editado["tipo_menu"] == "vegetariano"
    assert editado["observaciones"] == "Ajuste de turno"
    assert [fe["fecha"] for fe in editado["fechas_especiales"]] == ["2026-06-07"]
    tipos_cambios = {c["cambio"] for c in editado["cambios"]}
    assert {"creado", "tipo_menu", "cupos", "fechas_especiales", "observaciones"} <= tipos_cambios

    # Editar con versión vieja -> 409 cambio_concurrente
    r_stale = cliente_docencia_lider.patch(
        f"/api/v1/convenios/{cid}",
        json={"version": 1, "observaciones": "Pisar", "motivo": "Versión vieja"},
    )
    assert r_stale.status_code == 409
    assert r_stale.json()["error"]["codigo"] == "cambio_concurrente"

    # Terminar convenio (sin DELETE)
    r_term = cliente_docencia_lider.post(
        f"/api/v1/convenios/{cid}/terminar",
        json={"motivo": "Retiro de rotación"},
        headers=_hdr("k-ed-term"),
    )
    assert r_term.status_code == 200
    assert r_term.json()["estado"] == "terminado"

    # Sigue existiendo en BD (nunca DELETE) y bitácora de edición tiene antes/despues reales
    with fabrica_sesion_pruebas() as db:
        fila = db.get(Convenio, cid)
        assert fila is not None
        assert fila.estado == "terminado"
        bit_ed = db.scalars(
            select(Bitacora).where(Bitacora.tabla == "convenio", Bitacora.accion == "editar")
        ).first()
        assert bit_ed is not None
        assert bit_ed.antes is not None and "tipo_menu" in bit_ed.antes
        assert bit_ed.despues is not None and "tipo_menu" in bit_ed.despues

    # No se puede editar ni volver a terminar
    assert (
        cliente_docencia_lider.patch(
            f"/api/v1/convenios/{cid}",
            json={
                "version": r_term.json()["version"],
                "observaciones": "Otro",
                "motivo": "Intento",
            },
        ).status_code
        == 409
    )
    assert (
        cliente_docencia_lider.post(
            f"/api/v1/convenios/{cid}/terminar",
            json={"motivo": "Doble término"},
            headers=_hdr("k-ed-term-2"),
        ).status_code
        == 409
    )


def test_festivos_crear_renombrar_deshabilitar_reactivar_y_eventos(
    app_convenios,
    fabrica_sesion_pruebas,
    cliente_docencia_lider,
):
    # Crear festivo
    r1 = cliente_docencia_lider.post(
        "/api/v1/festivos",
        json={
            "fecha": "2026-06-08",
            "nombre": "Corpus",
            "motivo": "Calendario oficial",
        },
        headers=_hdr("k-fest-1"),
    )
    assert r1.status_code == 201
    assert r1.json()["activo"] is True
    assert r1.json()["nombre"] == "Corpus"

    # Corregir nombre en misma fecha (fecha inmutable, D3)
    r2 = cliente_docencia_lider.post(
        "/api/v1/festivos",
        json={
            "fecha": "2026-06-08",
            "nombre": "Corpus Christi",
            "motivo": "Corregir nombre oficial",
        },
        headers=_hdr("k-fest-2"),
    )
    assert r2.status_code == 201
    assert r2.json()["nombre"] == "Corpus Christi"

    # Deshabilitar sin DELETE (D3)
    r_des = cliente_docencia_lider.post(
        "/api/v1/festivos/2026-06-08/deshabilitar",
        json={"motivo": "Fecha ingresada por error"},
        headers=_hdr("k-fest-des"),
    )
    assert r_des.status_code == 200
    assert r_des.json()["activo"] is False

    # Desaparece del listado activo por defecto, pero sigue en BD y aparece con incluir_inactivos
    assert cliente_docencia_lider.get("/api/v1/festivos?anio=2026").json()["elementos"] == []
    r_inc = cliente_docencia_lider.get("/api/v1/festivos?anio=2026&incluir_inactivos=true")
    assert len(r_inc.json()["elementos"]) == 1
    assert r_inc.json()["elementos"][0]["activo"] is False

    # Reactivar con POST /festivos en la misma fecha
    r_reac = cliente_docencia_lider.post(
        "/api/v1/festivos",
        json={
            "fecha": "2026-06-08",
            "nombre": "Corpus Christi",
            "motivo": "Confirmado en calendario",
        },
        headers=_hdr("k-fest-reac"),
    )
    assert r_reac.status_code == 201
    assert r_reac.json()["activo"] is True

    with fabrica_sesion_pruebas() as db:
        assert db.get(Festivo, date(2026, 6, 8)) is not None
        evs = db.scalars(
            select(EventoPendiente).where(EventoPendiente.nombre == "convenio_actualizado")
        ).all()
        assert len(evs) == 4
        assert all(
            e.datos == {"mes": "2026-06", "fecha": "2026-06-08", "es_festivo": True} for e in evs
        )


def test_d2_bloqueo_periodo_aprobado_en_convenios_y_festivos(
    app_convenios,
    fabrica_sesion_pruebas,
    cliente_docencia_lider,
):
    _, ids = app_convenios
    franja_alm = ids["franjas"]["Almuerzo"]
    with fabrica_sesion_pruebas() as db:
        contrato = db.scalars(select(Contrato)).first()
        assert contrato is not None
        db.add(
            Periodo(
                contrato_id=contrato.id,
                nombre="Mayo 2026",
                tipo="mensual",
                desde=date(2026, 5, 1),
                hasta=date(2026, 5, 31),
                estado="aprobado",
            )
        )
        db.add(
            Festivo(
                fecha=date(2026, 5, 1),
                nombre="Día del Trabajo",
                activo=True,
                registrado_por=ids["docencia_lider"],
                registrado_en=datetime(2026, 1, 2, 12, 0, 0),
            )
        )
        db.commit()

    # Convenio en periodo aprobado -> 409 periodo_aprobado
    r_conv = cliente_docencia_lider.post(
        "/api/v1/convenios",
        json={
            "documento": "1011223344",
            "nombre_completo": "Andrés Silva",
            "mes": "2026-05",
            "tipo_menu": "normal",
            "cupos": [{"franja_id": franja_alm, "cantidad": 20}],
            "motivo": "Intento tardío",
        },
        headers=_hdr("k-d2-conv"),
    )
    assert r_conv.status_code == 409
    assert r_conv.json()["error"]["codigo"] == "periodo_aprobado"

    # Crear festivo en periodo aprobado -> 409 periodo_aprobado
    r_fest = cliente_docencia_lider.post(
        "/api/v1/festivos",
        json={
            "fecha": "2026-05-18",
            "nombre": "Ascensión",
            "motivo": "Intento en mes cerrado",
        },
        headers=_hdr("k-d2-fest"),
    )
    assert r_fest.status_code == 409
    assert r_fest.json()["error"]["codigo"] == "periodo_aprobado"

    # Deshabilitar festivo en periodo aprobado -> 409 periodo_aprobado
    r_des = cliente_docencia_lider.post(
        "/api/v1/festivos/2026-05-01/deshabilitar",
        json={"motivo": "Intento en mes cerrado"},
        headers=_hdr("k-d2-des"),
    )
    assert r_des.status_code == 409
    assert r_des.json()["error"]["codigo"] == "periodo_aprobado"

    # El mismo día en el año siguiente (2027-05-01, fuera de periodo aprobado) SÍ se puede crear
    r_2027 = cliente_docencia_lider.post(
        "/api/v1/festivos",
        json={
            "fecha": "2027-05-01",
            "nombre": "Día del Trabajo",
            "motivo": "Calendario 2027",
        },
        headers=_hdr("k-d2-2027"),
    )
    assert r_2027.status_code == 201


def test_endurecimiento_d2_quincena_festivo_en_uso_noop_y_cambio_nombre_medico(
    app_convenios,
    fabrica_sesion_pruebas,
    cliente_docencia_lider,
):
    _, ids = app_convenios
    franja_alm = ids["franjas"]["Almuerzo"]

    # 1) D2 sobre rango completo del mes: periodo aprobado solo en segunda quincena de abril
    with fabrica_sesion_pruebas() as db:
        contrato = db.scalars(select(Contrato)).first()
        assert contrato is not None
        db.add(
            Periodo(
                contrato_id=contrato.id,
                nombre="Abril 2026 Q2",
                tipo="quincenal",
                desde=date(2026, 4, 16),
                hasta=date(2026, 4, 30),
                estado="aprobado",
            )
        )
        db.commit()

    r_q2 = cliente_docencia_lider.post(
        "/api/v1/convenios",
        json={
            "documento": "1044556677",
            "nombre_completo": "Camila Rojas",
            "mes": "2026-04",
            "tipo_menu": "normal",
            "cupos": [{"franja_id": franja_alm, "cantidad": 10}],
            "motivo": "Prueba D2 segunda quincena",
        },
        headers=_hdr("k-q2-abr"),
    )
    assert r_q2.status_code == 409
    assert r_q2.json()["error"]["codigo"] == "periodo_aprobado"

    # 2) guardar_festivo sin cambios efectivos no duplica bitácora ni evento
    r_f1 = cliente_docencia_lider.post(
        "/api/v1/festivos",
        json={"fecha": "2026-06-08", "nombre": "Corpus Christi", "motivo": "Alta inicial"},
        headers=_hdr("k-noop-1"),
    )
    assert r_f1.status_code == 201
    r_f2 = cliente_docencia_lider.post(
        "/api/v1/festivos",
        json={"fecha": "2026-06-08", "nombre": "Corpus Christi", "motivo": "Sin cambios"},
        headers=_hdr("k-noop-2"),
    )
    assert r_f2.status_code == 201
    with fabrica_sesion_pruebas() as db:
        assert len(db.scalars(select(Bitacora).where(Bitacora.tabla == "festivo")).all()) == 1
        assert (
            len(
                db.scalars(
                    select(EventoPendiente).where(EventoPendiente.nombre == "convenio_actualizado")
                ).all()
            )
            == 1
        )

    # 3) Deshabilitar festivo usado en fecha_especial de un convenio vigente -> 409
    r_c1 = cliente_docencia_lider.post(
        "/api/v1/convenios",
        json={
            "documento": "0010777888",
            "nombre_completo": "Nombre Inicial",
            "mes": "2026-06",
            "tipo_menu": "normal",
            "cupos": [{"franja_id": franja_alm, "cantidad": 15}],
            "fechas_especiales": [{"fecha": "2026-06-08", "franja_id": franja_alm}],
            "motivo": "Convenio con festivo",
        },
        headers=_hdr("k-fest-uso"),
    )
    assert r_c1.status_code == 201

    r_des_uso = cliente_docencia_lider.post(
        "/api/v1/festivos/2026-06-08/deshabilitar",
        json={"motivo": "Intento deshabilitar en uso"},
        headers=_hdr("k-fest-des-uso"),
    )
    assert r_des_uso.status_code == 409
    assert r_des_uso.json()["error"]["codigo"] == "operacion_no_permitida"

    # 4) Cambio de nombre de médico existente al crear convenio de otro mes -> bitácora en medico
    r_c2 = cliente_docencia_lider.post(
        "/api/v1/convenios",
        json={
            "documento": "0010777888",
            "nombre_completo": "Nombre Actualizado",
            "mes": "2026-07",
            "tipo_menu": "normal",
            "cupos": [{"franja_id": franja_alm, "cantidad": 15}],
            "motivo": "Corrección de nombre",
        },
        headers=_hdr("k-med-nom"),
    )
    assert r_c2.status_code == 201
    with fabrica_sesion_pruebas() as db:
        bit_med = db.scalars(select(Bitacora).where(Bitacora.tabla == "medico")).first()
        assert bit_med is not None
        assert bit_med.antes == {"nombre_completo": "NOMBRE INICIAL"}
        assert bit_med.despues["nombre_completo"] == "NOMBRE ACTUALIZADO"


def test_franjas_historicas_y_vigencia_mitad_de_mes_sin_dia_unico(
    app_convenios,
    fabrica_sesion_pruebas,
    cliente_docencia_lider,
):
    """Verifica el contrato de rango de P2 (`obtener_franjas_activas_en_rango` y
    `obtener_franjas_por_ids`): una franja cuya vigencia inicia a mitad de mes es válida
    al crear el convenio, y una franja desactivada conserva su `franja_nombre` al leer."""
    from datetime import time

    from sgda.modulos.parametros.modelos import Franja, HorarioFranja

    _, ids = app_convenios
    with fabrica_sesion_pruebas() as db:
        contrato = db.scalars(select(Contrato)).first()
        assert contrato is not None
        f_media = Franja(
            contrato_id=contrato.id,
            nombre="Refrigerio Nocturno",
            tipo="normal",
            aplica_a="medicos",
            orden=9,
            activa=True,
        )
        db.add(f_media)
        db.flush()
        db.add(
            HorarioFranja(
                franja_id=f_media.id,
                desde=time(22, 0),
                hasta=time(23, 0),
                vigente_desde=date(2026, 6, 15),  # inicia a mitad de junio
                motivo="Vigencia mitad de mes",
                registrado_por=ids["docencia_lider"],
                registrado_en=datetime(2026, 6, 1, 12, 0, 0),
            )
        )
        db.commit()
        f_media_id = f_media.id

    r_crear = cliente_docencia_lider.post(
        "/api/v1/convenios",
        json={
            "documento": "0010888999",
            "nombre_completo": "Médico Turno Nocturno",
            "mes": "2026-06",
            "tipo_menu": "normal",
            "cupos": [{"franja_id": f_media_id, "cantidad": 5}],
            "motivo": "Prueba vigencia mitad de mes",
        },
        headers=_hdr("k-franja-mitad"),
    )
    assert r_crear.status_code == 201
    conv_id = r_crear.json()["id"]

    # Desactivar la franja después: `GET /convenios/{id}` debe seguir resolviendo su nombre
    with fabrica_sesion_pruebas() as db:
        f_db = db.get(Franja, f_media_id)
        assert f_db is not None
        f_db.activa = False
        db.commit()

    r_get = cliente_docencia_lider.get(f"/api/v1/convenios/{conv_id}")
    assert r_get.status_code == 200
    assert r_get.json()["cupos"][0]["franja_nombre"] == "Refrigerio Nocturno"

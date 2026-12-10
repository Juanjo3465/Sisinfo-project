from __future__ import annotations

import io
from datetime import date, datetime, time

import openpyxl
import pytest
from sqlalchemy import select

from sgda.core.errores import DatosInvalidos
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
from sgda.modulos.programacion.lector import LECTORES_DINAMICA, LectorDinamica
from sgda.modulos.programacion.modelos import EquivalenciaTexto, Paciente

HOY = date(2026, 12, 4)
AHORA = datetime(2026, 12, 4, 12, 0)


def _censo(db, usuario_id: int, generado: str, pacientes: list[tuple[str, str, str, str]]):
    carga = Carga(
        tipo="censo_hospitalizacion",
        cargada_por=usuario_id,
        cargada_en=AHORA,
        tardia=False,
        filas_leidas=len(pacientes),
        filas_validas=len(pacientes),
        filas_con_error=0,
        filas_novedad=0,
        estado="lista",
    )
    db.add(carga)
    db.flush()
    for numero, (seccion, cama, historia, nombre) in enumerate(pacientes, start=1):
        datos = {
            "seccion_codigo": seccion,
            "seccion_nombre": "QUINTO CENTRAL",
            "cama": cama,
            "numero_ingreso": "1",
            "historia_clinica": historia,
            "nombre": nombre,
            "edad": "40",
            "fecha_ingreso": "",
            "especialidad": "",
            "generado_en": generado,
        }
        fila = FilaCarga(
            carga_id=carga.id, numero_fila=numero, datos_originales=datos, estado="valida"
        )
        db.add(fila)
        db.flush()
        servicio.registrar_fila_censo(db, "hospitalizacion", datos, fila.id)


@pytest.fixture
def base(fabrica_sesion_pruebas, esquema_creable):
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
            nombre_completo="nutri",
            documento="9201",
            correo="nutri@example.test",
            rol_id=rol.id,
            estado="activo",
            acceso_desde=date(2020, 1, 1),
            contrasena_hash="-",
            contrasena_cambiada_en=AHORA,
            debe_cambiar_contrasena=False,
            creado_en=AHORA,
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

        def franja(nombre, orden, desde, hasta, antelacion):
            fila = Franja(
                contrato_id=contrato.id,
                tipo="normal",
                nombre=nombre,
                orden=orden,
                aplica_a="ambos",
                activa=True,
            )
            db.add(fila)
            db.flush()
            db.add_all(
                [
                    HorarioFranja(
                        franja_id=fila.id,
                        desde=desde,
                        hasta=hasta,
                        vigente_desde=date(2026, 1, 1),
                        motivo="semilla",
                        registrado_por=usuario.id,
                        registrado_en=AHORA,
                    ),
                    ReglaFranja(
                        franja_id=fila.id,
                        antelacion_corte_min=antelacion,
                        ventana_dietas_min=60,
                        vigente_desde=date(2026, 1, 1),
                        motivo="semilla",
                        registrado_por=usuario.id,
                        registrado_en=AHORA,
                    ),
                ]
            )
            return fila

        desayuno = franja("Desayuno", 1, time(6, 0), time(8, 0), 600)
        almuerzo = franja("Almuerzo", 3, time(12, 0), time(14, 0), 180)

        def item(nombre, sin_servicio=False):
            fila = MenuDieta(
                contrato_id=contrato.id,
                categoria="dieta",
                nombre=nombre,
                sin_servicio=sin_servicio,
                disponible_desde=date(2026, 1, 1),
                motivo="semilla",
            )
            db.add(fila)
            db.flush()
            return fila

        blanda, hipo, hiposodica, nvo = (
            item("BLANDA"),
            item("DIABETICA II O HIPOCALORICA"),
            item("HIPOSODICA"),
            item("NADA VIA ORAL", sin_servicio=True),
        )
        for menu, valor, franja_fila in (
            (blanda, 12800, almuerzo),
            (hipo, 13500, almuerzo),
            (hiposodica, 13000, almuerzo),
            (blanda, 9000, desayuno),
        ):
            db.add(
                Costo(
                    menu_dieta_id=menu.id,
                    franja_id=franja_fila.id,
                    valor=valor,
                    vigente_desde=date(2026, 1, 1),
                    motivo="semilla",
                    registrado_por=usuario.id,
                    registrado_en=AHORA,
                )
            )
        for texto, tipo, menu in (
            ("BLANDA", "dieta", blanda),
            ("HIPOGLUCIDA O HIPOCALORICA", "dieta", hipo),
            ("DIABETICA II O HIPOCALORICA", "dieta", hipo),
            ("HIPOSODICA", "dieta", hiposodica),
            ("NADA VIA ORAL", "dieta", nvo),
            ("TODO COCIDO", "derivacion", None),
        ):
            db.add(
                EquivalenciaTexto(
                    tipo=tipo,
                    texto_normalizado=texto,
                    texto_ejemplo=texto,
                    menu_dieta_id=menu.id if menu else None,
                    activa=True,
                    creada_por=usuario.id,
                    creada_en=AHORA,
                )
            )
        db.flush()
        _censo(
            db,
            usuario.id,
            "2026-12-04T05:30",
            [
                ("05C", "50501", "1000000001", "ANA PRUEBA UNO"),
                ("05C", "50502", "1000000002", "LUIS PRUEBA DOS"),
            ],
        )
        _censo(
            db,
            usuario.id,
            "2026-12-04T10:00",
            [
                ("05C", "50509", "1000000001", "ANA PRUEBA UNO"),
                ("05C", "50502", "1000000002", "LUIS PRUEBA DOS"),
            ],
        )
        ids = {
            "usuario": usuario.id,
            "desayuno": desayuno.id,
            "almuerzo": almuerzo.id,
            "blanda": blanda.id,
            "hipo": hipo.id,
            "hiposodica": hiposodica.id,
            "nvo": nvo.id,
        }
    with fabrica_sesion_pruebas() as db:
        pacientes = {p.historia_clinica: p.id for p in db.scalars(select(Paciente))}
    ids["ana"] = pacientes["1000000001"]
    ids["luis"] = pacientes["1000000002"]
    return ids


_numero_carga = iter(range(1000, 100000))


def _contexto(base: dict, franja: str = "almuerzo") -> cargas.ContextoCarga:
    return cargas.ContextoCarga(
        carga_id=next(_numero_carga),
        tipo="dinamica_hospitalizacion",
        subtipo=None,
        cargada_por=base["usuario"],
        fecha_servicio=HOY,
        franja_id=base[franja],
    )


def _fila(dieta: str, cama: str = "50501", paciente: str = "ANA PRUEBA UNO") -> cargas.FilaLeida:
    return cargas.FilaLeida(
        numero_fila=9,
        datos={
            "numero_fila": 9,
            "seccion_codigo": "05C",
            "seccion_nombre": "QUINTO CENTRAL",
            "cama": cama,
            "paciente": paciente,
            "area_servicio": "ESTANCIA GENERAL",
            "registro": 1,
            "ordenada_en": None,
            "ordenada_texto": "",
            "dieta_texto": dieta,
            "observaciones_texto": "",
            "restricciones": "",
        },
        seccion="05C QUINTO CENTRAL",
    )


def _lector() -> LectorDinamica:
    return LECTORES_DINAMICA[0]


def _validar(fabrica_sesion_pruebas, contexto, fila) -> cargas.ResultadoFila:
    with fabrica_sesion_pruebas() as db:
        return _lector().validar(db, contexto, fila)


def test_los_lectores_de_listas_quedan_conectados_a_cargas():
    assert cargas.obtener_lector("dinamica_hospitalizacion") is LECTORES_DINAMICA[0]
    assert cargas.obtener_lector("dinamica_urgencias") is LECTORES_DINAMICA[1]
    for lector in LECTORES_DINAMICA:
        assert isinstance(lector, cargas.LectorConCorreccion)
        assert lector.campos_requeridos == ("fecha_servicio", "franja_id")
        assert lector.permiso_cargar(None) == "programacion.cargar"


def test_la_franja_debe_ser_de_pacientes(fabrica_sesion_pruebas, base):
    with fabrica_sesion_pruebas() as db:
        lector = _lector()
        assert (
            lector.validar_campos(db, {"fecha_servicio": HOY, "franja_id": base["almuerzo"]}) == {}
        )
        errores = lector.validar_campos(db, {"fecha_servicio": HOY, "franja_id": 99999})
        assert set(errores) == {"franja_id"}


def test_leer_entrega_una_fila_por_registro():
    libro = openpyxl.Workbook()
    hoja = libro.active
    for fila in (
        ["TRIANGULO: 05C QUINTO CENTRAL"],
        ["Cama", "50501", "Paciente", "ANA PRUEBA UNO"],
        ["Fecha", "4 de diciembre de 2026 07:10"],
        ["Dieta", "Observaciones", "Restricciones"],
        ["BLANDA", "", ""],
    ):
        hoja.append(fila)
    contenido = io.BytesIO()
    libro.save(contenido)
    contenido.seek(0)
    lectura = _lector().leer(contenido, "xlsx")
    filas = list(lectura.filas)
    assert [(f.numero_fila, f.seccion) for f in filas] == [(5, "05C QUINTO CENTRAL")]
    assert filas[0].datos["dieta_texto"] == "BLANDA"
    assert lectura.generado_en is None


def test_archivo_sin_triangulo_es_ilegible():
    with pytest.raises(cargas.ArchivoIlegible):
        _lector().leer(io.BytesIO(b"nada,que,ver\n1,2,3\n"), "csv")


def test_s31_combinacion_cobra_la_mas_cara_y_cruza_con_el_censo(fabrica_sesion_pruebas, base):
    resultado = _validar(
        fabrica_sesion_pruebas,
        _contexto(base),
        _fila("BLANDA / HIPOGLUCIDA O HIPOCALORICA / HIPOSODICA TODO COCIDO"),
    )
    assert resultado.estado_fila == "valida"
    assert resultado.observaciones == []
    assert resultado.vinculos["menu_dieta_id"] == base["hipo"]
    assert resultado.vinculos["paciente_id"] == base["ana"]
    assert resultado.vinculos["fecha"] == HOY
    assert resultado.vinculos["franja_id"] == base["almuerzo"]
    assert {"seccion_id", "cama_id"} <= set(resultado.vinculos)


def test_s29_usa_el_censo_anterior_al_corte(fabrica_sesion_pruebas, base):
    almuerzo = _validar(fabrica_sesion_pruebas, _contexto(base), _fila("BLANDA", cama="50501"))
    assert almuerzo.observaciones == []
    tarde = _validar(fabrica_sesion_pruebas, _contexto(base), _fila("BLANDA", cama="50509"))
    assert [o.tipo for o in tarde.observaciones] == ["diferencia_censo"]


def test_desayuno_con_corte_la_noche_anterior_no_tiene_censo(fabrica_sesion_pruebas, base):
    resultado = _validar(fabrica_sesion_pruebas, _contexto(base, "desayuno"), _fila("BLANDA"))
    assert [(o.tipo, o.campo) for o in resultado.observaciones] == [("diferencia_censo", "cama")]
    assert "No hay un censo" in resultado.observaciones[0].que_corregir
    assert resultado.vinculos["menu_dieta_id"] == base["blanda"]


def test_s29_cama_que_no_esta_en_el_censo(fabrica_sesion_pruebas, base):
    resultado = _validar(fabrica_sesion_pruebas, _contexto(base), _fila("BLANDA", cama="99999"))
    assert resultado.estado_fila == "con_error"
    observacion = resultado.observaciones[0]
    assert (observacion.tipo, observacion.campo, observacion.valor_archivo) == (
        "diferencia_censo",
        "cama",
        "99999",
    )
    assert "paciente_id" not in resultado.vinculos


def test_s29_nombre_distinto_al_del_censo(fabrica_sesion_pruebas, base):
    resultado = _validar(
        fabrica_sesion_pruebas, _contexto(base), _fila("BLANDA", paciente="OTRA PERSONA")
    )
    observacion = resultado.observaciones[0]
    assert (observacion.tipo, observacion.campo) == ("diferencia_censo", "paciente")
    assert observacion.sugerencia == "ANA PRUEBA UNO"
    assert resultado.vinculos["paciente_id"] == base["ana"]


def test_el_nombre_se_compara_sin_tildes_ni_mayusculas(fabrica_sesion_pruebas, base):
    resultado = _validar(
        fabrica_sesion_pruebas, _contexto(base), _fila("BLANDA", paciente="Ána  prueba uno")
    )
    assert resultado.observaciones == []


def test_dieta_no_reconocida_trae_sugerencia(fabrica_sesion_pruebas, base):
    resultado = _validar(fabrica_sesion_pruebas, _contexto(base), _fila("BLANDA / HIPOSODIKA"))
    assert resultado.estado_fila == "con_error"
    observacion = resultado.observaciones[0]
    assert observacion.tipo == "dieta_no_reconocida"
    assert observacion.valor_archivo == "HIPOSODIKA"
    assert observacion.sugerencia == "HIPOSODICA"
    assert observacion.guardar_equivalencia is True
    assert resultado.vinculos["menu_dieta_id"] == base["blanda"]


def test_fila_sin_dieta(fabrica_sesion_pruebas, base):
    resultado = _validar(fabrica_sesion_pruebas, _contexto(base), _fila(""))
    assert [(o.tipo, o.campo) for o in resultado.observaciones] == [("error", "dieta")]


def test_s31_nada_via_oral_combinada_avisa_sin_bloquear(fabrica_sesion_pruebas, base):
    resultado = _validar(fabrica_sesion_pruebas, _contexto(base), _fila("NADA VIA ORAL / BLANDA"))
    assert resultado.estado_fila == "valida"
    assert [o.tipo for o in resultado.observaciones] == ["aviso_nada_via_oral"]
    assert resultado.vinculos["menu_dieta_id"] == base["blanda"]


def test_s33_nada_via_oral_sola(fabrica_sesion_pruebas, base):
    resultado = _validar(fabrica_sesion_pruebas, _contexto(base), _fila("NADA VIA ORAL"))
    assert resultado.observaciones == []
    assert resultado.vinculos["menu_dieta_id"] == base["nvo"]


def test_en_desayuno_solo_cuenta_la_dieta_con_precio_en_esa_franja(fabrica_sesion_pruebas, base):
    resultado = _validar(
        fabrica_sesion_pruebas,
        _contexto(base, "desayuno"),
        _fila("BLANDA / HIPOGLUCIDA O HIPOCALORICA"),
    )
    assert resultado.vinculos["menu_dieta_id"] == base["blanda"]


def _corregida(base: dict, correccion: str) -> cargas.ObservacionCorregida:
    return cargas.ObservacionCorregida(
        carga_id=1,
        fila_carga_id=1,
        tipo="dieta_no_reconocida",
        campo="dieta",
        valor_archivo="HIPOSODIKA",
        correccion=correccion,
        guardar_equivalencia=True,
        corregida_por=base["usuario"],
    )


def test_guardar_equivalencia_al_corregir_la_aprende(fabrica_sesion_pruebas, base):
    with fabrica_sesion_pruebas() as db, db.begin():
        _lector().al_corregir_observacion(db, _corregida(base, "hiposódica"))
    resultado = _validar(fabrica_sesion_pruebas, _contexto(base), _fila("HIPOSODIKA"))
    assert resultado.observaciones == []
    assert resultado.vinculos["menu_dieta_id"] == base["hiposodica"]


def test_guardar_equivalencia_con_el_id_del_catalogo(fabrica_sesion_pruebas, base):
    with fabrica_sesion_pruebas() as db, db.begin():
        _lector().al_corregir_observacion(db, _corregida(base, str(base["blanda"])))
    resultado = _validar(fabrica_sesion_pruebas, _contexto(base), _fila("HIPOSODIKA"))
    assert resultado.vinculos["menu_dieta_id"] == base["blanda"]


def test_guardar_equivalencia_con_una_dieta_que_no_existe(fabrica_sesion_pruebas, base):
    with fabrica_sesion_pruebas() as db, pytest.raises(DatosInvalidos):
        _lector().al_corregir_observacion(db, _corregida(base, "PIZZA"))


def test_otras_correcciones_no_tocan_el_diccionario(fabrica_sesion_pruebas, base):
    otra = cargas.ObservacionCorregida(
        carga_id=1,
        fila_carga_id=1,
        tipo="diferencia_censo",
        campo="cama",
        valor_archivo="99999",
        correccion="50501",
        guardar_equivalencia=True,
        corregida_por=base["usuario"],
    )
    with fabrica_sesion_pruebas() as db:
        _lector().al_corregir_observacion(db, otra)
        assert len(db.scalars(select(EquivalenciaTexto)).all()) == 6


def test_diccionario_incluye_catalogo_vigente_y_prioriza_equivalencias(
    fabrica_sesion_pruebas, base
):
    with fabrica_sesion_pruebas() as db, db.begin():
        contrato_id = db.scalar(select(Contrato.id))
        renal = MenuDieta(
            contrato_id=contrato_id,
            categoria="dieta",
            nombre="Renal Especial",
            codigo="RENESP",
            disponible_desde=date(2026, 1, 1),
            motivo="prueba",
        )
        suave = MenuDieta(
            contrato_id=contrato_id,
            categoria="dieta",
            nombre="Suave",
            disponible_desde=date(2026, 1, 1),
            motivo="prueba",
        )
        db.add_all([renal, suave])
        db.flush()
        renal_id = renal.id
        db.add(
            Costo(
                menu_dieta_id=renal_id,
                franja_id=base["almuerzo"],
                valor=14000,
                vigente_desde=date(2026, 1, 1),
                motivo="prueba",
                registrado_por=base["usuario"],
                registrado_en=AHORA,
            )
        )
        db.add(
            EquivalenciaTexto(
                tipo="dieta",
                texto_normalizado="SUAVE",
                texto_ejemplo="Suave",
                menu_dieta_id=base["blanda"],
                activa=True,
                creada_por=base["usuario"],
                creada_en=AHORA,
            )
        )

    por_nombre = _validar(fabrica_sesion_pruebas, _contexto(base), _fila("RENAL ESPECIAL"))
    assert por_nombre.observaciones == []
    assert por_nombre.vinculos["menu_dieta_id"] == renal_id

    por_codigo = _validar(fabrica_sesion_pruebas, _contexto(base), _fila("RENESP"))
    assert por_codigo.observaciones == []
    assert por_codigo.vinculos["menu_dieta_id"] == renal_id

    colision = _validar(fabrica_sesion_pruebas, _contexto(base), _fila("SUAVE"))
    assert colision.observaciones == []
    assert colision.vinculos["menu_dieta_id"] == base["blanda"]

    con_coma = _validar(fabrica_sesion_pruebas, _contexto(base), _fila("BLANDA, HIPOSODICA"))
    assert con_coma.observaciones == []
    assert con_coma.vinculos["menu_dieta_id"] == base["hiposodica"]


def test_censo_en_lista_se_sincroniza_al_validar_dinamica_sin_abrir_hoy(
    fabrica_sesion_pruebas, base
):
    with fabrica_sesion_pruebas() as db, db.begin():
        carga = Carga(
            tipo="censo_hospitalizacion",
            cargada_por=base["usuario"],
            cargada_en=AHORA,
            tardia=False,
            filas_leidas=1,
            filas_validas=1,
            filas_con_error=0,
            filas_novedad=0,
            estado="lista",
        )
        db.add(carga)
        db.flush()
        db.add(
            FilaCarga(
                carga_id=carga.id,
                numero_fila=1,
                datos_originales={
                    "seccion_codigo": "05C",
                    "seccion_nombre": "QUINTO CENTRAL",
                    "cama": "50588",
                    "numero_ingreso": "9",
                    "historia_clinica": "1000000088",
                    "nombre": "MARIA NUEVA CENSO",
                    "edad": "33",
                    "fecha_ingreso": "",
                    "especialidad": "",
                    "generado_en": "2026-12-04T08:30",
                },
                estado="valida",
            )
        )

    resultado = _validar(
        fabrica_sesion_pruebas,
        _contexto(base),
        _fila("BLANDA", cama="50588", paciente="MARIA NUEVA CENSO"),
    )
    assert resultado.observaciones == []
    assert resultado.vinculos["menu_dieta_id"] == base["blanda"]


def test_resumen_dinamica_reporta_camas_faltantes_del_censo(fabrica_sesion_pruebas, base):
    with fabrica_sesion_pruebas() as db, db.begin():
        carga = Carga(
            tipo="dinamica_hospitalizacion",
            cargada_por=base["usuario"],
            cargada_en=AHORA,
            fecha_servicio=HOY,
            franja_id=base["almuerzo"],
            tardia=False,
            filas_leidas=1,
            filas_validas=1,
            filas_con_error=0,
            filas_novedad=0,
            estado="lista",
        )
        db.add(carga)
        db.flush()
        db.add(
            FilaCarga(
                carga_id=carga.id,
                numero_fila=1,
                datos_originales={
                    "seccion_codigo": "05C",
                    "cama": "50501",
                    "paciente": "ANA PRUEBA UNO",
                },
                fecha=HOY,
                franja_id=base["almuerzo"],
                estado="valida",
            )
        )
        carga_id = carga.id

    with fabrica_sesion_pruebas() as db:
        resumen = _lector().resumen(db, carga_id)
        assert resumen["camas_censo_faltantes"] == 1

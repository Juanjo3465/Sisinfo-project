"""`crear_carga` y el trabajo `validar_carga` contra MySQL 8 + S3 [guía B2 T4].

Usan un `LectorFalso` sintético. Requieren `SGDA_TEST_BD_URL` y `SGDA_TEST_S3_*`."""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from sgda.core import trabajos
from sgda.core.errores import DatosInvalidos, SinPermiso
from sgda.core.modelos import Trabajo
from sgda.modulos.archivos.modelos import Archivo
from sgda.modulos.cargas import dominio, servicio
from sgda.modulos.cargas import trabajos as trabajos_cargas
from sgda.modulos.cargas.modelos import Carga, FilaCarga, ObservacionCarga

from .lector_falso import csv_de

CAMPOS = {"mes": "2026-11", "modo": "novedades"}
YO = "trabajador-de-prueba"


def _subir(fabrica, usuario, contenido, *, tipo="convenios", campos=None, nombre="datos.csv"):
    with fabrica() as db:
        return servicio.crear_carga(
            db,
            usuario,
            tipo=tipo,
            nombre_archivo=nombre,
            flujo=io.BytesIO(contenido),
            campos_crudos=CAMPOS if campos is None else campos,
        )


def _correr(ahora=None):
    assert trabajos.procesar_uno(YO, ahora)


def _carga(fabrica, carga_id) -> Carga:
    with fabrica() as db:
        return db.get(Carga, carga_id)


def _validar(fabrica, usuario, contenido, **kw):
    creada = _subir(fabrica, usuario, contenido, **kw)
    _correr()
    return creada, _carga(fabrica, creada.carga_id)


@pytest.fixture(autouse=True)
def _entorno(trabajos_en_pruebas, almacen_s3, lector):
    return None


# --- Subida ---------------------------------------------------------------------


def test_subir_crea_la_carga_validando_el_archivo_y_encola_el_trabajo(
    fabrica_sesion_pruebas, quien_carga
):
    usuario, _ = quien_carga
    creada = _subir(fabrica_sesion_pruebas, usuario, csv_de([("101", "NORMAL")]))

    carga = _carga(fabrica_sesion_pruebas, creada.carga_id)
    assert (carga.estado, carga.tipo, carga.tardia) == ("validando", "convenios", False)
    assert carga.cargada_por == usuario.id
    with fabrica_sesion_pruebas() as db:
        trabajo = db.get(Trabajo, creada.trabajo.id)
        assert trabajo.tipo == "validar_carga"
        assert trabajo.estado == "pendiente"
        assert trabajo.datos["carga_id"] == creada.carga_id
        assert trabajo.datos["campos"]["mes"] == "2026-11-01"
        assert db.scalar(select(func.count()).select_from(Archivo)) == 1


def test_sin_permiso_da_403_y_no_guarda_nada(fabrica_sesion_pruebas, quien_carga, monkeypatch):
    monkeypatch.setattr("sgda.core.seguridad.notificar_evento_seguridad", lambda *a, **k: None)
    _, sin_permiso = quien_carga
    with pytest.raises(SinPermiso):
        _subir(fabrica_sesion_pruebas, sin_permiso, csv_de([("101", "NORMAL")]))
    with fabrica_sesion_pruebas() as db:
        assert db.scalar(select(func.count()).select_from(Carga)) == 0
        assert db.scalar(select(func.count()).select_from(Archivo)) == 0


def test_tipo_sin_lector_da_400(fabrica_sesion_pruebas, quien_carga):
    with pytest.raises(servicio.LectorNoRegistrado):
        _subir(fabrica_sesion_pruebas, quien_carga[0], b"x", tipo="biometrico")


@pytest.mark.parametrize(
    "campos",
    [
        {},
        {"mes": "2026-11"},
        {"mes": "noviembre", "modo": "novedades"},
        {"mes": "2026-11", "modo": "x"},
    ],
)
def test_campos_faltantes_o_mal_formados_dan_400(fabrica_sesion_pruebas, quien_carga, campos):
    with pytest.raises(DatosInvalidos) as error:
        _subir(fabrica_sesion_pruebas, quien_carga[0], csv_de([("1", "A")]), campos=campos)
    assert error.value.campos


def test_el_lector_puede_rechazar_campos_del_formulario(
    fabrica_sesion_pruebas, quien_carga, lector
):
    lector.errores_de_campos = {"mes": "Ese mes no existe en el contrato."}
    with pytest.raises(DatosInvalidos) as error:
        _subir(fabrica_sesion_pruebas, quien_carga[0], csv_de([("1", "A")]))
    assert error.value.campos == {"mes": "Ese mes no existe en el contrato."}


def test_archivo_que_no_es_excel_ni_csv_da_400_y_no_deja_carga(fabrica_sesion_pruebas, quien_carga):
    with pytest.raises(DatosInvalidos):
        _subir(fabrica_sesion_pruebas, quien_carga[0], b"MZ\x90\x00\x03\x00\x00\x00binario")
    with fabrica_sesion_pruebas() as db:
        assert db.scalar(select(func.count()).select_from(Carga)) == 0


def _periodo(fabrica, estado):
    from datetime import date

    from sgda.modulos.parametros.modelos import Contrato, Periodo

    with fabrica() as db, db.begin():
        contrato = Contrato(
            numero="C-1",
            contratista="Contratista de prueba",
            nombre="Contrato de prueba",
            vigente_desde=date(2026, 1, 1),
            vigente_hasta=date(2026, 12, 31),
            valor_total=1,
        )
        db.add(contrato)
        db.flush()
        periodo = Periodo(
            contrato_id=contrato.id,
            nombre="Noviembre 2026",
            tipo="mensual",
            desde=date(2026, 11, 1),
            hasta=date(2026, 11, 30),
            estado=estado,
        )
        db.add(periodo)
        db.flush()
        return periodo.id


def test_periodo_aprobado_da_409(monkeypatch, fabrica_sesion_pruebas, quien_carga):
    from sgda.core.errores import Conflicto

    monkeypatch.setattr(servicio, "_verificador_periodo", None)
    servicio.registrar_verificador_periodo(lambda db, fecha: dominio.PeriodoInfo(1, "aprobado"))
    with pytest.raises(Conflicto) as error:
        _subir(fabrica_sesion_pruebas, quien_carga[0], csv_de([("1", "A")]))
    assert error.value.codigo == "periodo_aprobado"
    with fabrica_sesion_pruebas() as db:
        assert db.scalar(select(func.count()).select_from(Carga)) == 0


def test_periodo_en_revision_marca_la_carga_como_tardia(
    monkeypatch, fabrica_sesion_pruebas, quien_carga
):
    periodo_id = _periodo(fabrica_sesion_pruebas, "en_revision")
    monkeypatch.setattr(servicio, "_verificador_periodo", None)
    servicio.registrar_verificador_periodo(
        lambda db, fecha: dominio.PeriodoInfo(periodo_id, "en_revision")
    )
    creada = _subir(fabrica_sesion_pruebas, quien_carga[0], csv_de([("1", "A")]))
    carga = _carga(fabrica_sesion_pruebas, creada.carga_id)
    assert carga.tardia is True
    assert carga.periodo_id == periodo_id


# --- Validación -----------------------------------------------------------------


def test_archivo_valido_queda_lista_con_sus_contadores(fabrica_sesion_pruebas, quien_carga):
    filas = [("101", "NORMAL"), ("102", "BLANDA"), ("103", "NUEVO")]
    creada, carga = _validar(fabrica_sesion_pruebas, quien_carga[0], csv_de(filas))

    assert carga.estado == "lista"
    assert (carga.filas_leidas, carga.filas_validas, carga.filas_con_error) == (3, 2, 0)
    assert carga.filas_novedad == 1
    with fabrica_sesion_pruebas() as db:
        assert db.scalar(select(Archivo.filas)) == 3
        trabajo = db.get(Trabajo, creada.trabajo.id)
        assert trabajo.estado == "terminado"
        assert trabajo.resultado["estado"] == "lista"
        assert (trabajo.avance_hechas, trabajo.avance_total) == (3, 3)


def test_archivo_con_observaciones_queda_por_corregir(fabrica_sesion_pruebas, quien_carga):
    filas = [("101", "NORMAL"), ("102", "RARA"), ("", "NORMAL")]
    _, carga = _validar(fabrica_sesion_pruebas, quien_carga[0], csv_de(filas))

    assert carga.estado == "por_corregir"
    assert (carga.filas_validas, carga.filas_con_error) == (1, 2)
    with fabrica_sesion_pruebas() as db:
        tipos = sorted(db.scalars(select(ObservacionCarga.tipo)))
        assert tipos == ["dieta_no_reconocida", "error"]
        assert set(db.scalars(select(ObservacionCarga.estado))) == {"por_corregir"}


def test_un_aviso_que_no_bloquea_deja_la_carga_lista(fabrica_sesion_pruebas, quien_carga):
    _, carga = _validar(fabrica_sesion_pruebas, quien_carga[0], csv_de([("101", "NADA")]))
    assert carga.estado == "lista"
    assert carga.filas_validas == 1
    with fabrica_sesion_pruebas() as db:
        assert db.scalar(select(func.count()).select_from(ObservacionCarga)) == 1


def test_archivo_ilegible_queda_rechazado_con_el_mensaje_del_lector(
    fabrica_sesion_pruebas, quien_carga
):
    contenido = b"otra;columna\r\n1;2\r\n"
    _, carga = _validar(fabrica_sesion_pruebas, quien_carga[0], contenido)
    assert carga.estado == "rechazada"
    assert "falta la columna «cama»" in carga.mensaje_rechazo
    with fabrica_sesion_pruebas() as db:
        assert db.scalar(select(func.count()).select_from(FilaCarga)) == 0


def test_un_error_inesperado_al_leer_rechaza_con_mensaje_generico(
    fabrica_sesion_pruebas, quien_carga, lector
):
    def romper():
        raise ValueError("detalle interno con datos de la fila 7")

    lector.al_leer = romper
    _, carga = _validar(fabrica_sesion_pruebas, quien_carga[0], csv_de([("1", "A")]))
    assert carga.estado == "rechazada"
    assert carga.mensaje_rechazo == trabajos_cargas.MENSAJE_ILEGIBLE
    assert "fila 7" not in carga.mensaje_rechazo


def test_mas_de_5000_filas_se_rechaza(fabrica_sesion_pruebas, quien_carga):
    filas = [(str(i), "A") for i in range(1, dominio.MAX_FILAS + 2)]
    _, carga = _validar(fabrica_sesion_pruebas, quien_carga[0], csv_de(filas))
    assert carga.estado == "rechazada"
    assert carga.mensaje_rechazo == "El archivo tiene más de 5.000 filas."
    with fabrica_sesion_pruebas() as db:
        assert db.scalar(select(func.count()).select_from(FilaCarga)) == 0


def test_archivo_sin_filas_se_rechaza(fabrica_sesion_pruebas, quien_carga):
    _, carga = _validar(fabrica_sesion_pruebas, quien_carga[0], b"cama;dieta\r\n")
    assert carga.estado == "rechazada"
    assert carga.mensaje_rechazo == trabajos_cargas.MENSAJE_VACIO


def test_el_trabajo_se_reanuda_sin_duplicar_filas(
    fabrica_sesion_pruebas, quien_carga, lector, monkeypatch
):
    monkeypatch.setattr(trabajos_cargas, "LOTE", 100)
    lector.fallar_en = 252  # el lote 3 (filas 202-301) falla una vez; 1 y 2 ya están guardados
    filas = [(str(i), "A") for i in range(1, 451)]
    creada = _subir(fabrica_sesion_pruebas, quien_carga[0], csv_de(filas))

    _correr()  # falla a mitad
    with fabrica_sesion_pruebas() as db:
        assert db.scalar(select(func.count()).select_from(FilaCarga)) == 200
        trabajo = db.get(Trabajo, creada.trabajo.id)
        assert trabajo.estado == "pendiente"  # reprogramado con espera
        assert trabajo.punto_control == 201  # última fila guardada (la fila 1 es la cabecera)
    assert _carga(fabrica_sesion_pruebas, creada.carga_id).estado == "validando"

    lector.filas_validadas.clear()
    _correr(ahora=datetime.now(UTC) + timedelta(minutes=10))

    carga = _carga(fabrica_sesion_pruebas, creada.carga_id)
    assert carga.estado == "lista"
    assert carga.filas_leidas == 450
    assert min(lector.filas_validadas) == 202  # no revalidó lo ya guardado
    with fabrica_sesion_pruebas() as db:
        assert db.scalar(select(func.count()).select_from(FilaCarga)) == 450
        assert db.scalar(select(func.count(func.distinct(FilaCarga.numero_fila)))) == 450


def test_validar_dos_veces_no_cambia_una_carga_ya_resuelta(fabrica_sesion_pruebas, quien_carga):
    creada, carga = _validar(fabrica_sesion_pruebas, quien_carga[0], csv_de([("1", "A")]))
    assert carga.estado == "lista"
    with fabrica_sesion_pruebas() as db:
        tomado = trabajos.TrabajoTomado(
            id=creada.trabajo.id,
            tipo="validar_carga",
            datos={"carga_id": creada.carga_id, "campos": {}},
            punto_control=None,
            intentos=1,
            max_intentos=5,
        )
        assert trabajos_cargas.validar_carga(db, tomado, YO) == {"estado": "lista"}
    with fabrica_sesion_pruebas() as db:
        assert db.scalar(select(func.count()).select_from(FilaCarga)) == 1


def test_formula_sin_valor_cacheado_conserva_mensaje_al_rechazar(
    fabrica_sesion_pruebas, quien_carga, lector, monkeypatch
):
    from sgda.modulos.archivos import servicio as archivos_servicio

    def _fallar_formula(flujo, tipo):
        raise archivos_servicio.FormulaSinValorCacheado(fila=2, columna=3)

    monkeypatch.setattr(lector, "leer", _fallar_formula)
    _, carga = _validar(fabrica_sesion_pruebas, quien_carga[0], csv_de([("1", "A")]))
    assert carga.estado == "rechazada"
    assert "fila 2, columna 3" in carga.mensaje_rechazo
    assert "Abre el archivo en Excel, guárdalo y vuelve a subirlo" in carga.mensaje_rechazo


def test_validar_carga_al_fallar_definitivo_pasa_a_rechazada_y_deja_bitacora(
    fabrica_sesion_pruebas, quien_carga, lector, monkeypatch
):
    from sgda.modulos.auditoria.modelos import Bitacora

    def _fallar_lector(db, contexto, fila):
        raise RuntimeError("boom")

    monkeypatch.setattr(lector, "validar_fila", _fallar_lector)
    creada = _subir(fabrica_sesion_pruebas, quien_carga[0], csv_de([("1", "A")]))
    with fabrica_sesion_pruebas() as db, db.begin():
        trabajo = db.get(Trabajo, creada.trabajo.id)
        trabajo.max_intentos = 1

    assert trabajos.procesar_uno(YO, None)
    carga = _carga(fabrica_sesion_pruebas, creada.carga_id)
    assert carga.estado == "rechazada"
    assert carga.mensaje_rechazo
    with fabrica_sesion_pruebas() as db:
        acciones = list(
            db.scalars(
                select(Bitacora.accion).where(
                    Bitacora.tabla == "carga", Bitacora.registro_id == creada.carga_id
                )
            )
        )
    assert "fallo_validacion" in acciones

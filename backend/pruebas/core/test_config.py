from sgda.core.config import Ajustes


def test_valores_por_defecto():
    ajustes = Ajustes(_secrets_dir=None)
    assert ajustes.zona_horaria == "America/Bogota"
    assert ajustes.bd_usuario == "sgda_app"
    assert ajustes.bd_nombre == "sgda"
    assert ajustes.es_desarrollo is True


def test_url_bd_escapa_la_contrasena():
    ajustes = Ajustes(
        _secrets_dir=None,
        bd_usuario="sgda_app",
        bd_clave="a b/c",
        bd_host="mysql",
        bd_puerto=3309,
        bd_nombre="sgda",
    )
    assert ajustes.url_bd == "mysql+pymysql://sgda_app:a+b%2Fc@mysql:3309/sgda?charset=utf8mb4"

"""Configuración del backend [LT 7.2 ejemplo], [LT 11.7].

Lee lo NO secreto de variables de entorno / `.env` y lo secreto de los archivos
montados en `/run/secrets` (secretos de Docker Compose). Nunca se ponen secretos
en variables de entorno ni en el repositorio.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict

_DIR_SECRETOS = "/run/secrets"


class Ajustes(BaseSettings):
    # `secrets_dir` NO se fija aquí: lo pasa `_cargar_ajustes` solo si /run/secrets
    # existe (en los contenedores). Así en desarrollo y pruebas no hay aviso de
    # "directory does not exist".
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- No secreto (entorno / .env) ---
    entorno: str = "desarrollo"
    bd_host: str = "mysql"
    bd_puerto: int = 3306
    bd_nombre: str = "sgda"
    bd_usuario: str = "sgda_app"
    zona_horaria: str = "America/Bogota"
    origen_publico: str = "https://localhost"
    # Umbrales de /salud (en el entorno, no en parametro_sistema ni en el código) [T16].
    salud_latido_max_s: int = 60  # latido más viejo que esto -> no listo
    salud_pendientes_max: int = 100  # trabajos pendientes acumulados -> no listo
    # Almacenamiento de objetos S3 [LT 10], [ADR 007]. Los lee solo el módulo
    # `archivos` (B2). Los nombres coinciden con las variables que pasa
    # `infra/docker-compose.yml` (S3_ENDPOINT, S3_REGION, ...). En dev/CI las
    # credenciales son de juguete y van en infra/.env; en producción las define TI y
    # pueden montarse como secreto (`/run/secrets/s3_access_key`, `s3_secret_key`),
    # que pydantic-settings también lee. Vacías = el módulo `archivos` falla con un
    # mensaje claro al primer uso, no al importar.
    s3_endpoint: str = "http://minio:9000"
    s3_region: str = "us-east-1"
    s3_bucket: str = "sgda"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    # Correo saliente (SMTP opcional en dev; si smtp_host está vacío usa buzón local/archivo).
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_usuario: str = ""
    smtp_remitente: str = "no-responder@sgda.local"
    smtp_tls: bool = True
    smtp_buzon_archivo: str = ""

    # --- Secreto (/run/secrets) ---
    # La contraseña de la base de datos se monta como secreto con destino
    # `bd_clave` (cada servicio apunta su propio secreto a ese destino).
    bd_clave: str = ""
    # Usuario de vigilancia de transacciones (D3, ADR-008): opcional en dev/pruebas.
    bd_usuario_vigilancia: str = ""
    bd_clave_vigilancia: str = ""
    # Contraseña SMTP montada como `/run/secrets/correo_saliente` en trabajador.
    correo_saliente: str = ""

    @property
    def es_desarrollo(self) -> bool:
        return self.entorno == "desarrollo"

    @property
    def url_bd(self) -> str:
        """URL de SQLAlchemy para MySQL (PyMySQL), con la contraseña del secreto."""
        clave = quote_plus(self.bd_clave)
        return (
            f"mysql+pymysql://{self.bd_usuario}:{clave}"
            f"@{self.bd_host}:{self.bd_puerto}/{self.bd_nombre}?charset=utf8mb4"
        )

    @property
    def url_bd_vigilancia(self) -> str | None:
        """URL para `sgda_vigilancia` (D3), o `None` si no está cableado."""
        if not self.bd_usuario_vigilancia or not self.bd_clave_vigilancia:
            return None
        clave = quote_plus(self.bd_clave_vigilancia)
        return (
            f"mysql+pymysql://{self.bd_usuario_vigilancia}:{clave}"
            f"@{self.bd_host}:{self.bd_puerto}/{self.bd_nombre}?charset=utf8mb4"
        )


@lru_cache
def _cargar_ajustes() -> Ajustes:
    # Solo se lee /run/secrets si existe (en los contenedores); en desarrollo y
    # pruebas no existe y se evita el aviso de pydantic-settings.
    dir_secretos = _DIR_SECRETOS if Path(_DIR_SECRETOS).is_dir() else None
    return Ajustes(_secrets_dir=dir_secretos)


# Instancia única usada por el resto del backend: `from sgda.core.config import ajustes`.
ajustes: Ajustes = _cargar_ajustes()

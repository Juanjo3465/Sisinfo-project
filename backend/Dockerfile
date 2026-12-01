# Imagen del backend SGDA (la comparten los servicios `backend` y `trabajador`).
# Multietapa: la etapa final no trae uv ni herramientas de compilación, corre con
# un usuario sin privilegios y con la zona horaria de Bogotá [guía B1 T2].

# ---- etapa de construcción -------------------------------------------------
FROM python:3.15-slim AS construccion

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /app

# uv solo en la etapa de construcción.
RUN pip install --no-cache-dir "uv>=0.5,<1.0"

# 1) Dependencias (capa cacheable): solo lo necesario para resolver el entorno.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

# 2) Código del proyecto y su instalación.
COPY alembic.ini ./
COPY sgda ./sgda
COPY migraciones ./migraciones
COPY semillas ./semillas
RUN uv sync --frozen --no-dev

# ---- etapa final -----------------------------------------------------------
FROM python:3.15-slim AS final

# tzdata para la zona de Bogotá; sin herramientas de compilación.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

ENV TZ=America/Bogota \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Usuario sin privilegios.
RUN useradd --create-home --uid 10001 sgda

WORKDIR /app
COPY --from=construccion --chown=sgda:sgda /app /app

USER sgda
EXPOSE 8000

# El comando real lo define docker-compose (gunicorn para `backend`,
# `python -m sgda.trabajador` para `trabajador`). Este es el valor por defecto.
CMD ["gunicorn", "sgda.main:crear_app()", "-k", "uvicorn.workers.UvicornWorker", \
     "-w", "4", "-b", "0.0.0.0:8000", "--timeout", "90"]

# ADR 009 · Gestión de dependencias Python con `uv` y `uv.lock` (D6)

- **Estado:** Propuesto
- **Fecha:** 1 dic 2026
- **Decidido por:** Pendiente de aprobación (propuesto en B1)
- **Fuente:** `docs/decisiones-tecnicas.md` (D6); lineamientos técnicos, sección 13.

## Contexto

El backend necesita builds reproducibles entre desarrollo local (Windows/Linux), Docker y CI, además de poder exportar un listado exacto de dependencias para auditoría de vulnerabilidades (`pip-audit`) sin depender del estado del entorno local.

## Decisión

Adoptar **`uv`** junto con **`backend/uv.lock`** versionado como única fuente de verdad de las dependencias Python. La CI instala con `uv sync --frozen`, cachea por el hash de `uv.lock` y ejecuta `pip-audit` sobre `uv export --frozen --no-hashes --no-emit-project`.

## Opciones descartadas

- **`pip` + `requirements.txt` compilado a mano:** propenso a derivas entre desarrolladores y sin resolución determinista multiplataforma integrada.
- **Poetry:** más lento en CI y Docker que `uv` y con mayor fricción para exportar requisitos estándar sin plugins adicionales.

## Consecuencias

- Instalaciones y sincronización de entorno en segundos con versiones exactas y reproducibles.
- Todo el equipo debe instalar `uv` en su `PATH` y actualizar `uv.lock` cuando cambie `pyproject.toml`.
- Los archivos `.venv` no se comparten entre ramas ni se versionan.

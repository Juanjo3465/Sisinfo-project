# ADR 010 · Integración continua con GitHub Actions y Dependabot (D5)

- **Estado:** Propuesto
- **Fecha:** 1 dic 2026
- **Decidido por:** Pendiente de aprobación (propuesto en B1)
- **Fuente:** `docs/decisiones-tecnicas.md` (D5); lineamientos técnicos, secciones 13.4 y 15; guía B1, T21.

## Contexto

Se requiere validar automáticamente cada PR hacia `main` y `paquete/*` con linting, contratos de arquitectura, migraciones de Alembic, pruebas contra MySQL 8 real, auditoría de secretos y vulnerabilidades, manteniendo el tiempo total bajo ~10 minutos y sin abrir puertas en la cadena de suministro.

## Decisión

Usar **GitHub Actions** (`.github/workflows/ci.yml` y `auditoria-semanal.yml`) y **Dependabot** (`.github/dependabot.yml`) con:

- Acciones fijadas por **SHA** de commit y `permissions: { contents: read }` mínimo.
- Trabajos en paralelo (`backend`, `frontend`, `seguridad`) con `fail-fast`.
- Servicio real de **MySQL 8.0** con los mismos parámetros que `infra/docker-compose.yml` (`sql_mode` estricto, `utf8mb4`, UTC, `innodb_lock_wait_timeout=5`) y espera por healthcheck.
- `gitleaks` sobre historial completo (`fetch-depth: 0`) usando `.gitleaks.toml`, y `pip-audit` semanal programado.
- Dependabot agrupado para `uv`, `npm`, `docker` y `github-actions` con límite de PRs abiertos.

## Opciones descartadas

- **Runner autoalojado en el hospital desde el inicio:** añade carga de mantenimiento a TI para el MVP; puede evaluarse después si hay restricciones de red.
- **Pruebas de CI contra SQLite:** oculta diferencias de `FOR UPDATE SKIP LOCKED`, deadlocks y tipos de MySQL 8 ([LT §13.2](../../docs/guias/lineamientos-tecnicos.md)).

## Consecuencias

- Cada PR se valida en condiciones equivalentes a producción en pocos minutos.
- Dependabot genera PRs periódicos que requieren revisión y aprobación del equipo.
- La protección de `main` (PR obligatorio, CI verde, 1 revisión) depende de la configuración del repositorio en GitHub.

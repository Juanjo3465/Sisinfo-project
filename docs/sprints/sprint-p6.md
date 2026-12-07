# Sprint P6 — Paquete P6 (Convenios de médicos)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.
Requisitos trazados: `RF-09`, `RNF-07`, `RNF-11`.

## Objetivo

Construir el módulo `convenios` (nivel 3) del backend (consultas, escrituras por formulario, calendario de festivos, lector de los dos Excel de Docencia registrado en B2, servicios públicos para P7, resumen de Inicio y semillas de festivos/convenios) y las pantallas de Docencia + consulta de Hotelería en el frontend (`frontend/src/features/convenios/`), siguiendo `docs/guias/paquetes/p6-convenios.md`.

## Decisiones acordadas (D1–D4)

- **D1 (uso de comidas en `GET /convenios` sin romper niveles):** `convenios.servicio` expone el gancho en lote `registrar_proveedor_uso_comidas(fn)` (`fn(db, mes, medico_ids) -> dict[medico_id, dict[franja_id, int]]`). P7 lo registra al arrancar; mientras P7 no exista, devuelve `0` por franja sin violar `import-linter`. **Aprobado / Implementado**.
- **D2 + D3 (festivos con `activo`, fecha inmutable y bloqueo por periodo aprobado):**
  - Los convenios bloquean con `409 periodo_aprobado` si el mes cae en un periodo aprobado. **Aprobado / Pendiente (T2)**.
  - `festivo` agrega la columna `activo` (`BOOLEAN NOT NULL DEFAULT TRUE`, migración `e5f8c4d6a032`) para poder deshabilitar un festivo creado por error sin usar `DELETE` ([LT 9.1]), manteniendo `fecha` inmutable (`POST /festivos` crea/reactiva/actualiza nombre; `POST /festivos/{fecha}/deshabilitar` marca `activo = False`), y bloquea con `409 periodo_aprobado` solo cuando la `fecha` (`AAAA-MM-DD`) pertenece a un periodo ya aprobado. Documentado en [modelo-datos.md](../modelo/modelo-datos.md) y [mapa-api.md](../api/mapa-api.md). **Aprobado / Implementado (esquema, migración y lectura T1; escrituras en T2)**.
- **D4 (rama base):** `paquete/p6` sale de `main` con B2 y P2 ya integrados. **Aprobado / Implementado**.

## Entregables por tarea

| Tarea | Entregable | Estado |
|---|---|---|
| T0 | Orientación, lectura de contratos B2/P2, definición de D1–D4 y creación de rama `paquete/p6` | Implementado |
| T1 | Columna `festivo.activo` + migración `e5f8c4d6a032`, `convenios/dominio.py` (`test_s01`, `test_s02`, `test_s04`), `repositorio.py`, `esquemas.py`, `servicio.py` (con gancho D1), `api.py` (`GET /convenios`, `GET /convenios/{id}`, `GET /convenios/cambios`, `GET /servicios-medicos`, `GET /festivos`) y pruebas contra MySQL 8 + `EXPLAIN` | Implementado |
| T2 | Escrituras por formulario (`POST/PATCH /convenios`, `POST /convenios/{id}/terminar`) y calendario de festivos (`POST /festivos`, `POST /festivos/{fecha}/deshabilitar`) con evento `convenio_actualizado` | Pendiente |
| T3 | Lector de los dos Excel de Docencia (`convenios/lector.py`) registrado en B2 | Pendiente |
| T4 | Servicios públicos para P7, resumen Inicio Docencia y semillas (`sgda/semillas/convenios.py`) | Pendiente |
| T5 | Frontend: `ListaConvenios` compartida (Docencia/Hotelería) y `DetalleEditarConvenioPage` | Pendiente |
| T6 | Frontend: `CargarExcelConveniosPage`, `CalendarioFestivosPage`, `HistorialConveniosPage` y rutas | Pendiente |

## Verificación acumulada

- **T1:** 37 pruebas en verde contra MySQL 8 (`test_dominio.py`, `test_consultas_t1.py` con `EXPLAIN` de `mes_estado`, `fecha` y `convenio_en`, `test_esquema_convenios.py`, `test_migracion.py` incluyendo `alembic upgrade head` y `alembic check`, y `test_main.py`). `ruff check`, `ruff format --check`, `lint-imports` (14 contratos KEPT, 0 rotos) y `alembic heads` (1 cabeza: `e5f8c4d6a032`) en verde.

## Siguiente acción recomendada

Iniciar **T2 · Escrituras por formulario y calendario de festivos** desde rama `p6/t2-escrituras-festivos` sacada de `paquete/p6`.

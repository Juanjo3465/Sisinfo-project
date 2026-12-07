# Sprint P6 — Paquete P6 (Convenios de médicos)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.
Requisitos trazados: `RF-09`, `RNF-07`, `RNF-11`.

## Objetivo

Construir el módulo `convenios` (nivel 3) del backend (consultas, escrituras por formulario, calendario de festivos, lector de los dos Excel de Docencia registrado en B2, servicios públicos para P7, resumen de Inicio y semillas de festivos/convenios) y las pantallas de Docencia + consulta de Hotelería en el frontend (`frontend/src/features/convenios/`), siguiendo `docs/guias/paquetes/p6-convenios.md`.

## Decisiones acordadas (D1–D4)

- **D1 (uso de comidas en `GET /convenios` sin romper niveles):** `convenios.servicio` expone el gancho en lote `registrar_proveedor_uso_comidas(fn)` (`fn(db, mes, medico_ids) -> dict[medico_id, dict[franja_id, int]]`). P7 lo registra al arrancar; mientras P7 no exista, devuelve `0` por franja sin violar `import-linter`. **Aprobado / Implementado**.
- **D2 + D3 (festivos con `activo`, fecha inmutable y bloqueo por periodo aprobado):**
  - Los convenios bloquean con `409 periodo_aprobado` si el mes cae en un periodo aprobado. **Aprobado / Implementado**.
  - `festivo` agrega la columna `activo` (`BOOLEAN NOT NULL DEFAULT TRUE`, migración `e5f8c4d6a032`) para poder deshabilitar un festivo creado por error sin usar `DELETE` ([LT 9.1]), manteniendo `fecha` inmutable (`POST /festivos` crea/reactiva/actualiza nombre; `POST /festivos/{fecha}/deshabilitar` marca `activo = False`), y bloquea con `409 periodo_aprobado` solo cuando la `fecha` (`AAAA-MM-DD`) pertenece a un periodo ya aprobado. Documentado en [modelo-datos.md](../modelo/modelo-datos.md) y [mapa-api.md](../api/mapa-api.md). **Aprobado / Implementado**.
- **D4 (rama base):** `paquete/p6` sale de `main` con B2 y P2 ya integrados. **Aprobado / Implementado**.

## Entregables por tarea

| Tarea | Entregable | Estado |
|---|---|---|
| T0 | Orientación, lectura de contratos B2/P2, definición de D1–D4 y creación de rama `paquete/p6` | Implementado |
| T1 | Columna `festivo.activo` + migración `e5f8c4d6a032`, `convenios/dominio.py` (`test_s01`, `test_s02`, `test_s04`), `repositorio.py`, `esquemas.py`, `servicio.py` (con gancho D1), `api.py` (`GET /convenios`, `GET /convenios/{id}`, `GET /convenios/cambios`, `GET /servicios-medicos`, `GET /festivos`) y pruebas contra MySQL 8 + `EXPLAIN` | Implementado |
| T2 | Escrituras por formulario (`POST/PATCH /convenios`, `POST /convenios/{id}/terminar`) y calendario de festivos (`POST /festivos`, `POST /festivos/{fecha}/deshabilitar`), excepción pivote `fecha_especial` en `post-migracion-permisos.sql`, bitácora y evento `convenio_actualizado` sin PII | Implementado |
| T3 | Lector de los dos Excel de Docencia (`convenios/lector.py`) registrado en B2 (`tipo = "convenios"`): filas 1–3 combinadas, encabezados normalizados, documento como texto, fechas especiales por número de día (`test_s02`, `test_s03`), modo `novedades` (`test_s05`) y modo `reemplazar` | Implementado |
| T4 | Servicios públicos para P7 (`obtener_convenio_mes`, `es_dia_habil`, `buscar_medico_por_documento`, `registrar_proveedor_uso_comidas`), resumen Inicio Docencia (`convenios/resumen.py`) y semillas idempotentes (`sgda/semillas/convenios.py`: 36 festivos Colombia 2026–2027 `test_s07`, 6 especialidades `test_s12`, 5 convenios sintéticos `2026-12`) | Implementado |
| T5 | Frontend: hooks TanStack Query (`api.js`), estilos solo con tokens (`Convenios.module.css`), `ListaConvenios` compartida (`ConveniosMesPage` en Docencia y `MedicosConveniosPage` en Hotelería), `DetalleEditarConvenioPage` (nuevo/editar con `version`, `motivo`, `SalirSinGuardar` y terminar con `DialogoConfirmacion`), rutas en `RutasSgda.jsx`/`vistas.js`, y pruebas Vitest + MSW + `axe` | Implementado |
| T6 | Frontend: `CargarExcelConveniosPage` (sobre `FormularioCarga`/`PanelRevisarCarga` de B2 con sugerencia automática de mes S-04 `deducirMesDesdeNombreArchivo` y alerta `a_terminar` en modo `reemplazar`), `CalendarioFestivosPage` (crear/editar nombre/deshabilitar/reactivar con `motivo` sin `DELETE`, solo `festivos.editar`), `HistorialConveniosPage`, rutas en `vistas.js`/`RutasSgda.jsx` y pruebas Vitest + MSW + `axe` | Implementado |

## Verificación acumulada

- **T1:** 37 pruebas en verde contra MySQL 8 (`test_dominio.py`, `test_consultas_t1.py` con `EXPLAIN` de `mes_estado`, `fecha` y `convenio_en`, `test_esquema_convenios.py`, `test_migracion.py` incluyendo `alembic upgrade head` y `alembic check`, y `test_main.py`).
- **T2:** 16 pruebas en verde contra MySQL 8 (`test_escrituras_t2.py`: permisos 403, idempotencia 400/reintento, `409 ya_existe`, `409 cambio_concurrente`, `409 periodo_aprobado` en convenios y festivos, deshabilitar/reactivar festivo sin `DELETE`, `evento_pendiente` sin PII; más `test_main.py`).
- **T3:** 15 pruebas en verde contra MySQL 8 (`test_lector_t3.py`: registro en `cargas.servicio`, archivos `.xlsx` sintéticos «Listado del mes» y «Novedad del mes», `test_s02`, `test_s03`, `test_s05`, modo `reemplazar` con `a_terminar` y terminación de ausentes, documento preservando ceros; más `test_main.py`).
- **T4:** 13 pruebas en verde contra MySQL 8 (`test_servicios_semillas_t4.py`: `test_s07` semillas idempotentes y festivos 2026–2027, `test_s12` especialidades independientes, contrato P7 y `GET /panel` como `cmendez` sin PII; más `test_semillas.py`).
- **T5:** 8 pruebas Vitest + MSW + `axe` en `convenios.test.jsx` + `sin-valores-sueltos.test.js`, `npm run lint` y `npm run build` en verde.
- **T6:** 7 pruebas Vitest + MSW + `axe` en `convenios-t6.test.jsx` (incl. `test_s04_deducir_mes_desde_nombre_archivo`, carga en modo `reemplazar` e invalidación `alAplicada`, lectura de festivos por Docencia general y edición/deshabilitación por líder con error 409 en diálogo, e historial) + `FormularioCarga.test.jsx` + `sin-valores-sueltos.test.js`, `npm run lint` y `npm run build` en verde.
- **Endurecimiento T1–T2 y contrato P2/eventos:** 39 pruebas de `convenios` + `test_eventos.py` en verde contra MySQL 8 (filtro `q` [API 1.5] numérico exacto / texto prefijo / vacío ignorado, `obtener_franjas_por_ids` y `obtener_franjas_activas_en_rango` en `parametros.servicio` sin día único de referencia, `"mes"` en `_CLAVES_FECHA` de `core/eventos.py` y en `CONVENIO_ACTUALIZADO`, D2 sobre rango completo del mes incl. segunda quincena, `409 operacion_no_permitida` al deshabilitar festivo usado en `fecha_especial`, `guardar_festivo` sin cambios como no-op, bitácora en cambio de nombre de médico y `antes`/`despues` reales en `editar_convenio`, `deducir_mes_desde_texto` con `MM-AAAA` sin confundir fechas completas `AAAA-MM-DD`, y guías `p6-convenios.md` / `p2-parametros-y-periodos.md` actualizadas).
- **Endurecimiento T3–T4 y cierre T0–T4:** 41 pruebas de `convenios` en verde contra MySQL 8 (alias obligatorio `"Cena"` ↔ `"Comida"` en `lector.py` y `semillas/convenios.py` con rango mensual, eliminación del estado en RAM en `modo="reemplazar"`, `FOR UPDATE` + `bitacora.registrar` + respeto a `CELDA_VACIA_EN_COLUMNA_PRESENTE_LIMPIA_VALOR` en `aplicar`, caché de validación aislada en `db.info` con `docs_vistos: dict[str, int]` por `numero_fila` para no marcar falsos duplicados al re-validar filas corregidas en B2, conteo real mensual en `resumen_docencia`, `es_festivo_activo` por PK en `es_dia_habil`, incremento de `ctx.creados` en `CupoComida`/`FechaEspecial`/`CambioConvenio` en semillas, y guía `p6-convenios.md` actualizada).
- **Endurecimiento T5–T6 y pulido final:** 22 pruebas Vitest + MSW + `axe` (`convenios.test.jsx` 8, `convenios-t6.test.jsx` 7, `rutas.test.jsx` 7) + `accesibilidad.test.jsx`, `eslint` y `vite build` en verde (ruta `/docencia/historiales/convenios` en `resumen.py`, `err.message`/`err.campos` y `claveIdempotencia` persistida con `useRef` [API 1.6], `errorDialogo` dentro de `<DialogoConfirmacion>`, navegación vía `useEffect` tras guardar convenio nuevo sin bloqueo de `SalirSinGuardar`, invalidación de `['convenios']` y `['servicios-medicos']` en `alAplicada` y `409 cambio_concurrente`, `mesActualIso()` en `America/Bogota`, `useFranjasMedicos` al último día del mes, años dinámicos en festivos, acceso de solo lectura a `/docencia/festivos` para Docencia general, `mapearAMovil` + `formatearFechaLarga` + etiquetas legibles `cambio`/`origen`, `<datalist>` de especialidades, respaldo de `mesActualIso()` al vaciar el filtro `mes` en `ListaConvenios`, y handlers MSW por defecto en `manejadores.js`).
- **Linters y arquitectura:** `ruff check`, `ruff format --check`, `gitleaks`, `lint-imports` (14 contratos KEPT, 0 rotos), `alembic heads` (1 cabeza: `e5f8c4d6a032`) y `eslint` en verde.

## Siguiente acción recomendada

Paquete **P6** completo en la rama `paquete/p6`. Revisar y confirmar con supervisión la fusión de `paquete/p6` → `main` para desbloquear P7 (`consumos_medicos`).

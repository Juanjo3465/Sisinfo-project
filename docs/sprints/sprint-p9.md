# Sprint P9 — Cierre del periodo, novedades y ajustes

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.

## Objetivo

Construir en el módulo `cierre` (nivel 6) el flujo de cierre y aprobación del periodo, las 8 novedades con su ciclo completo, los ajustes con previsualización, la revisión de datos tardíos y los avisos en Inicio; más las pantallas de Hotelería y de la bandeja de novedades compartida por los 5 roles. Convive con P8 sin tocar `cierre/lector.py` ni `cierre/registros.py`.

## Decisiones acordadas (D1–D4)

- **D1 (puertos P3/P4/P5/P7):** `cierre/puertos.py` define protocolos pequeños (`PuertoMedicos`, `PuertoPacientes`) con registro inyectable; en producción se conectará el servicio real y en pruebas se inyecta un doble. P9 pasa `lint-imports` y toda su suite sin que esos paquetes estén integrados. **Aprobado / Implementado**.
- **D2 (ajuste obligatorio al resolver):** `se_paga` de `envio_sin_confirmar` y `diferencia_biometrico` exige `ajuste` (400 si falta); los demás tipos no. **Aprobado / Implementado**.
- **D3 (cargas tardías en el detalle):** `GET /periodos/{id}` agrupa conteos de novedades por `cerrada_por_carga_id` y `detectada_por_carga_id`. El nombre de archivo de cada carga lo aportará P8. **Aprobado / Implementado**.
- **D4 (hora del cierre automático):** la tarea `cerrar_periodos` compara `fecha_local(ahora) > periodo.hasta` (hora de Bogotá). **Aprobado / Implementado**.

## Entregables por tarea

| Tarea | Entregable | Estado |
|---|---|---|
| T1 | `cierre/dominio.py` (mapas de destinos/resultados por tipo, claves deterministas), `puertos.py`, `GET /periodos/{id}`, `POST /periodos/{id}/cerrar` (202), trabajo `cruzar_periodo` idempotente y tarea `cerrar_periodos` | Implementado |
| T2 | `GET /novedades` (bandeja filtrada por rol, CL-11), `GET /novedades/{id}`, `POST /novedades/{id}/seguimientos`, manejadores `PETICION_CANCELADA` (autocierre) y `DATOS_TARDIOS_INCLUIDOS` (encola revisión) | Implementado |
| T3 | `POST /novedades/{id}/cerrar` (muchas_peticiones), `POST /novedades/{id}/resolver` (matriz CL-03, ciclo FK novedad↔ajuste CL-05), trabajo `revisar_periodo` (no pisa resoluciones del líder, CL-09) | Implementado |
| T4 | `POST /ajustes/previsualizar`, `POST /ajustes` (S-26), `GET /periodos/{id}/ajustes`, `GET /ajustes/{id}`, `POST /periodos/{id}/aprobar` (CL-08), `cierre/resumen.py` (avisos) y `sgda/semillas/cierre.py` | Implementado |
| T5 | Frontend: `DetallePeriodoPage` (cierre, datos tardíos, estado en revisión) y `AprobacionCierrePage` | Implementado |
| T6 | Frontend: `BandejaNovedadesPage` (5 roles) y `DetalleResolverNovedadPage` (seguimientos, cerrar muchas_peticiones, resolver con ajuste) | Implementado |

## Ajustes de integración detectados

- **`parametros.servicio`:** se añadieron dos getters públicos aditivos (`obtener_periodo`, `periodos_en_estado`) para que `cierre` no importe `parametros.modelos` (regla de acoplamiento LT 5.3). **Implementado**.
- **CLI de semillas:** se registró el grupo `cierre` (`depende_de=("parametros",)`) en `semillas/__init__.py` y `__main__.py`; de paso se corrigió una inconsistencia heredada (faltaba `consumos_medicos` en los `choices`/`grupos` del CLI). **Implementado**.
- **`test_main.py`:** `/api/v1/ajustes/previsualizar` se registró en `_POST_SIN_EFECTOS` (no lleva idempotencia por diseño). **Implementado**.
- **Rutas P9 en `RutasSgda.jsx`:** rutas explícitas de detalle de periodo, aprobación y bandeja/detalle de novedades para los 5 roles.

## Verificación

- Backend: 73 pruebas verdes (`pruebas/modulos/cierre` + `test_main`), contra MySQL 8; `ruff` e `import-linter` (14 contratos KEPT, 0 rotos) limpios.
- Frontend: `npm run build`, `eslint` y `prettier` en verde; Vitest de `cierre` en verde (4 casos con MSW y auditoría `axe`): bandeja por rol, resolver visible solo con permiso, aislamiento de rol, detalle de periodo y aprobación.

## Completado también

- **Pantallas de ajustes:** `HistorialAjustesPage`, `DetalleAjustePage` y `NuevoAjustePage` (las 4 acciones `anadir`/`anular`/`modificar`/`valor` con previsualización), con sus rutas.
- **Concurrencia:** `test_dos_aprobaciones_concurrentes_una_sola_gana` (`dos_peticiones_a_la_vez`): una aprobación 200, la otra 409.

## Pendiente (dependencia externa, no de P9)

- **Conexión real de los puertos a P3/P4/P5:** esos módulos aún son esqueletos en `main` (solo `modelos.py`). P9 ya los consume por `cierre/puertos.py` con dobles; al integrarse cada paquete se registra su adaptador real sin tocar P9. P7 (médicos) ya está disponible.
- Las acciones de ajuste sobre registros (`anadir`/`anular`/`modificar`) aplican el cambio fino en los módulos dueños vía puertos; hoy registran el ajuste y su observación, y la previsualización estima con el costo que traiga el registro.

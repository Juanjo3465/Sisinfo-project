# Sprint P10 — Paquete P10 (Liquidación)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.

## Objetivo

Construir el motor de liquidación del contrato (precisión `Decimal`, redondeo único del total a pesos, foto provisional bajo demanda y foto final inmutable al aprobar), los manejadores de eventos que alimentan `servicio_prestado` de forma idempotente, las exportaciones `factura` y `matriz` como trabajo 202, el resumen de Inicio de Hotelería, las semillas y las pantallas de Hotelería (`TarjetaLiquidacionPeriodo`, `PeriodosLiquidacionPage` y `DetalleLiquidacionPage`). Sin cambios en modelos, migraciones ni en el comportamiento de B1/B2/P2 y paquetes anteriores.

## Entregables por tarea

| Tarea | Entregable | Estado |
|---|---|---|
| T1 | `liquidacion/dominio.py`: `calcular_linea`, `calcular_totales` (CL-01, `ROUND_HALF_UP` solo en `total`), `validar_rango_y_agrupacion` (366 días y máximo 2 dimensiones de la lista blanca), generadores de `clave_origen` y reglas de supuestos (S-19, S-23, S-26, S-30, S-31, S-33) parametrizadas | Implementado |
| T2 | `GET /liquidacion` (rango, hasta 2 dimensiones, `incluir_no_liquidable`, ajustes de solo valor y `pendientes`), `GET /periodos/{id}/liquidacion` (foto provisional/final) y `GET /servicios-prestados` (lista blanca de filtros, paginación y orden estable) | Implementado |
| T3 | `liquidacion/manejadores.py`: eventos de envío, entrega, novedad, comida, carga, convenio y ajuste con `upsert` por `clave_origen`; `PERIODO_APROBADO` crea la foto `final` y su resumen sin duplicar | Implementado |
| T4 | Exportaciones `factura` y `matriz` (202, `core.exportacion`, `archivos.servicio` con `clase="exportacion"`, `archivo_id` en el resultado), prueba de aceptación RNF-08 con la factura de octubre sintética, `liquidacion/resumen.py` para Inicio y `sgda/semillas/liquidacion.py` | Implementado |
| T5 | `frontend/src/features/liquidacion/`: `api.js`, `PeriodosLiquidacionPage`, `DetalleLiquidacionPage` (periodo y rango), `TarjetaLiquidacionPeriodo`, estilos, `index.js` y datos MSW; rutas de Hotelería registradas | Implementado |

## Decisiones

- **D1 (eventos pendientes):** se agregó `core.eventos.hay_pendientes(db, nombres)` para que `liquidacion` no importe `modelos.EventoPendiente`; `GET /liquidacion` y `GET /periodos/{id}/liquidacion` devuelven `pendientes`. **Aprobado / Implementado**.
- **D2 (nivel de `reportes`):** `liquidacion` y `reportes` siguen en el nivel 7 y `.importlinter` no exige contrato entre ambos porque nadie los importa todavía. La forma de acceso de P11 a los totales de P10 queda **Pendiente** para su paquete (ADR corto o leer solo el servicio público).
- **D3 (exportaciones en P10):** P10 implementa el generador de libros `factura` y `matriz` y los endpoints 202; P11 solo reutilizaría el botón si lo necesita. **Aprobado / Implementado**.
- **D4 (datos de la prueba RNF-08):** el fixture `pruebas/modulos/liquidacion/muestras/factura_octubre_sintetica.json` solo tiene cantidades agregadas, códigos, precios unitarios e impuestos; sin nombres ni datos personales. **Aprobado / Implementado**.

## Ajustes y correcciones de integración

| Hallazgo | Corrección | Estado |
|---|---|---|
| `GET /liquidacion` comparaba montos con `float` en las pruebas y el formato de importes no conservaba los 5 decimales de las columnas | `_dinero()` serializa con 5 decimales y `_total()` con 2; los cálculos del dominio siguen en `Decimal` | Implementado |
| El filtro `liquidable` de `GET /servicios-prestados` exigía enviarlo siempre | `liquidable: bool = True` por defecto en `FiltrosServiciosPrestados` | Implementado |
| Las pruebas de manejadores no creaban los padres de las FKs y dos filas chocaban en una clave única | Fixtures con catálogos, usuario y padres FK; `paciente=2` donde la clave se repetía | Implementado |
| `GET /periodos/{id}/liquidacion` escribe la foto provisional | La ruta envuelve el servicio en `@caso_de_uso` en lugar de leer fuera de transacción | Implementado |
| Los ajustes `accion='valor'` no tienen producto ni franja (CL-03) | No crean fila en `servicio_prestado`; se suman en `valor_ajustes` y en el total | Implementado |

## Frontend (T5)

- **`api.js`:** hooks con claves `['liquidacion', ...]` para `/liquidacion`, `/periodos/{id}/liquidacion`, `/servicios-prestados`, `/periodos` y `usePeriodoActual`; listas blancas de filtros y dimensiones; fechas por defecto de 15 días; exportación 202 seguida con `useTrabajo` y descarga con `apiDescargar('/archivos/{id}')`.
- **`PeriodosLiquidacionPage`:** lista `GET /periodos` con filtro por estado, paginación, enlaces a «Liquidación» y «Datos», y `NuevoPeriodoDialogo` de P2 solo con `parametros.editar`. No crea una ruta `/hoteleria/inicio`.
- **`DetalleLiquidacionPage`:** comparte tarjetas de `subtotal`, `impuestos`, `ajustes` y `total` (`formatearPesos`), aviso de `pendientes`, badge `Provisional`/`Final`, selector de hasta 2 dimensiones, toggle `incluir_no_liquidable` persistido en `preferencias.js`, tabla paginada de `servicios-prestados` y descarga de `factura`/`matriz` con progreso y descarga final.
- **`TarjetaLiquidacionPeriodo`:** resumen reutilizable (total, estado y número de registros) con enlace al detalle; queda listo para montarse dentro de `/hoteleria/periodo` (pantalla de P9), que en esta rama aún no tiene vista propia.
- **Rutas:** solo líneas nuevas en `src/rutas/vistas.js` y `src/rutas/rutasPorRol.js` para `/hoteleria/periodos`, `/hoteleria/periodos/:id/liquidacion` y `/hoteleria/liquidacion`.

## Verificación

- **Backend:** `pytest pruebas/modulos/liquidacion` contra MySQL 8 (`sgda_test`) en verde. Cubre dominio y precisión, consultas con 0/1/2 dimensiones, `incluir_no_liquidable`, foto provisional/final, manejadores idempotentes y fuera de orden, exportaciones con fórmulas y anti-inyección, RNF-08 al peso exacto, resumen de Inicio y semillas idempotentes.
- **Frontend:** 9 pruebas nuevas con Vitest + MSW + `renderizarConRouter` (provisional, final, `pendientes: true`, rango con dos dimensiones, toggle persistido, exportación 202 → descarga, permisos de P2 y tarjeta del periodo), con `axe` a 1440 y 390 px. Suite completa: 35 archivos / 286 pruebas en verde. `npm run lint`, `npm run format:check` y `npm run build` limpios.

## Integración con `main` (P9 y P11 · dic 2026)

| Cambio | Estado |
|---|---|
| **Eventos de P9 suscritos (`liquidacion/manejadores.py`):** `NOVEDAD_RESUELTA` (CL-04) y `AJUSTE_REGISTRADO` (CL-05) reflejan cambios en `servicio_prestado` | Implementado |
| **Puertos de P9 conectados por defecto (`liquidacion/puertos.py`):** `ajustes_de_valor` y `resolucion_de_registro` llaman a `cierre.servicio` en producción (sin dejar de aceptar dobles en pruebas) | Implementado (`test_integracion_p9_p11_bd.py`) |
| **Contrato P10 → P11 (`reportes/adaptadores.py`):** `valores_servidos_para_reporte` y `liquidaciones_de_periodos_para_reporte` conectados en `AdaptadorLiquidacion`; `Consumo` y `Presupuesto` de P11 quedan con **0 fuentes pendientes** | Implementado |
| **Bitácora de exportación:** `solicitar_exportacion_periodo` y `solicitar_exportacion_rango` registran `accion="exportar"` en `bitacora` [API 1.11 / LT 11.4] | Implementado |
| **Frontend:** `TarjetaLiquidacionPeriodo` montada dentro de `DetallePeriodoPage` (`/hoteleria/periodo` de P9); `test_rutas_exportar.py` actualizado para las 2 rutas de exportación de P10 | Implementado |

## Pendientes

- **Datos reales:** la prueba de aceptación RNF-08 quedó con un fixture sintético; si llega la factura real de octubre, se reemplazan solo los valores del fixture, no la prueba.

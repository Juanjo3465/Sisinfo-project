# Sprint P8 — Paquete P8 (Contingencia y datos del periodo)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.

## Objetivo

Construir el lector de formatos de contingencia (`PC-01`, `PC-02`, `PC-03`) registrado en B2, los endpoints de Datos del periodo y Trazabilidad del registro, y las pantallas de Hotelería: Datos del periodo (5 pestañas), Trazabilidad del registro y Cargar formato de contingencia (`PC-01`/`PC-03`). Nada de B1/B2/P3/P7 cambia de comportamiento.

## Decisiones (propuestas por defecto de la guía, sección 3)

- **D1 (columnas de las plantillas sintéticas):** encabezados normalizados (sin tildes ni puntuación) con alias por columna en `cierre/lector.py`; `PC-01` exige Historia clínica y Dieta, `PC-02` Sección y Hora de entrega, `PC-03` Documento. **Aprobado / Implementado**.
- **D2 (aplicar `PC-01`):** `programacion.servicio.crear_dieta_contingencia` por fila dentro de `LectorContingencia.aplicar`, en un `SAVEPOINT` por fila. **Aprobado / Implementado**.
- **7.1 (ruta de Datos del periodo):** se usan `GET /periodos/{id}/registros?fuente=` y `GET /periodos/{id}/registros/{fuente}/{registro_id}`; la pantalla se llama «Trazabilidad del registro» y no hay soportes PDF. **Implementado**.
- **7.2 (`PC-02`):** lo sube el contratista; la pantalla de Hotelería solo ofrece `PC-01` y `PC-03`. **Implementado**.

## Ajustes de integración detectados

- **Periodos mezclados (CL-02):** una carga no se puede rechazar entera desde `validar`; las filas de otro periodo, de uno `cerrando` o `aprobado`, o sin periodo, quedan con la observación `fuera_del_periodo` («Sube por separado…»). **Implementado**.
- **`PC-02` sin P5:** `envios.servicio` aún no existe; el lector lo usa a través de `cierre/contingencia_envios.py` y se activa solo cuando P5 exponga `envio_registrado` y `crear_envio_contingencia`. Mientras tanto las filas de `PC-02` quedan con error «El registro de envíos aún no está disponible». **Implementado**.
- **`cierre/api.py` mínimo:** P9 tiene su propio `cierre/api.py` y su `cierre/puertos.py`; P8 deja un `api.py` que solo agrega las rutas de `cierre/registros.py` con `router.routes.extend(...)` (con `include_router` las rutas no entran en las revisiones de `test_main.py`). Al juntar con P9 se conserva el `api.py` de P9 con esas dos líneas. **Implementado**.
- **Periodo por id:** `main` no tiene una consulta pública de un periodo por id; `cierre/registros.py` lo busca con `parametros.servicio.listar_periodos`. **Implementado**.
- **Origen de un registro (B2):** se agregó `cargas.servicio.cargas_de_origen` (solo lectura, líneas nuevas) para que la Trazabilidad muestre la carga, el archivo y la fila de origen (autorizado). **Implementado**.
- **Trazabilidad de una dieta (P3):** se agregó `programacion.servicio.trazabilidad_dieta` (fila de carga, cargas de la versión, versión y marca). **Implementado**.
- **Marcaciones (P7):** P7 no tiene detalle de una marcación; se ubica con `comidas_del_periodo_para_cruce` y `listar_marcaciones`. **Implementado**.
- **Peticiones y envíos:** P4 (en su rama) y P5 aún no están en `main`; sus pestañas usan `GET /periodos/{id}/registros` y muestran «aún no disponible» mientras el módulo no exista. Se activan solas cuando P4 exponga `listar`/`detalle` y P5 `listar`/`detalle` en su `servicio.py`. **Implementado**.
- **`ConsultaDietas` (P3):** acepta `rango` (fechas limitadas al periodo) y `rutaDetalle` (enlace a la Trazabilidad). **Implementado**.
- **Cargar formato de contingencia:** la ruta `/hoteleria/archivos/contingencia` monta `CargarContingenciaHoteleriaPage` (P8) sobre `FormularioCarga` y `PanelRevisarCarga` de B2; a `FormularioCarga` se le agregó la prop opcional `alCambiarCampo` para calcular el subtítulo del periodo desde la fecha de servicio y avisar la carga tardía (`en_revision`) antes de subir (autorizado). **Implementado**.
- **Rutas del frontend:** solo líneas de P8 en `src/rutas/rutasPorRol.js` y `src/rutas/vistas.js` (autorizado). **Implementado**.
- **Índice de `features/cierre`:** P8 crea `features/cierre/index.js` con sus tres pantallas; P9 tiene el suyo en su rama. Al juntar se conservan las exportaciones de ambos. **Pendiente (al integrar P9)**.

## Entregables por tarea

| Tarea | Entregable | Estado |
|---|---|---|
| T1 | `LectorContingencia` (`pc01`, `pc02`, `pc03`): lectura xlsx/xls/csv, encabezados por alias, `fuera_del_periodo`, `seccion_ya_enviada`, `ya_registrado`, aplicación por fila con los servicios de P3, P5 y P7 | Implementado |
| T2 | `GET /periodos/{id}/registros?fuente=` (5 fuentes, lista blanca de filtros, sin textos clínicos) y `GET /periodos/{id}/registros/{fuente}/{registro_id}` (carga y archivo de origen, versión, marca, envío, marcación, novedades y ajustes) | Implementado |
| T3 | Datos del periodo (`/hoteleria/periodo/datos`, `/hoteleria/periodos/:id/datos`), Trazabilidad del registro (`/hoteleria/periodos/:id/registros/:fuente/:registroId`) y Cargar formato de contingencia de Hotelería | Implementado |

## Pendiente fuera de P8

- **P5:** exponer en `envios/servicio.py` `envio_registrado`, `crear_envio_contingencia`, `listar` y `detalle`.
- **P9:** agregar las rutas de `cierre/registros.py` a su `cierre/api.py` y juntar `features/cierre/index.js`; enlazar Datos del periodo desde `DetallePeriodoPage`.
- **`npm run format:check`:** en `main` ya hay archivos de otros paquetes sin el formato de Prettier; los de P8 y P3 quedan formateados.

## Verificación

- Backend contra MySQL 8: suite completa en verde; `ruff` e `import-linter` (14 contratos, 0 rotos) limpios.
- Frontend: `features/cierre/datosPeriodo/__tests__` con Vitest + MSW + `axe` a 1440 y 390 px (5 pestañas, trazabilidad de registro del sistema y de contingencia, carga `PC-01`/`PC-03` sin `PC-02` ni PDF); `npm run lint`, `npm test` y `npm run build` limpios.

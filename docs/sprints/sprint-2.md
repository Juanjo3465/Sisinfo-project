# Sprint 2 — Paquete B2 (archivos y cargas)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.

## Objetivo

Construir `archivos` y `cargas` (backend y pantallas): guardar y descargar archivos, el contrato
`Lector` que implementan las fuentes (Dinámica, censo, convenios, biométrico, contingencia),
y el flujo completo de una carga (subir, validar, revisar, descartar, aplicar). Desbloquea
a P3, P6, P7 y P8. Backend T1 a T7 y frontend T8 y T9. Guía: [b2-archivos-y-cargas](guias/paquetes/b2-archivos-y-cargas.md).

## Qué se documentó y dónde (documento dueño)

- Reglas de revisión, aplicar, alcance de lectura y operación → [API 5](api/mapa-api.md). **Implementado**.
- Columna `carga.campos` → [modelo de datos, `carga`](modelo/modelo-datos.md). **Implementado**.
- Almacén de objetos detrás de un protocolo → [ADR 014](adr/014-almacen-detras-de-un-protocolo.md). **Aprobado**.
- Decisiones B2-D6 a B2-D8 → [decisiones técnicas](decisiones-tecnicas.md). **Aprobado**.
- Piezas que B2 publica a otros paquetes → [backend/README §2](../backend/README.md). **Implementado**.
- Deuda técnica nueva TP-05 a TP-12 y avance de TP-04 → [tareas-pendientes](tareas-pendientes.md). **Pendiente**.
- Módulo de frontend `cargas` y cómo otros paquetes cambian su vista por ruta → [frontend/src/features/cargas/README](../frontend/src/features/cargas/README.md) y [frontend/src/rutas/README](../frontend/src/rutas/README.md). **Implementado**.

## Cambios técnicos relevantes (por tarea)

| Tarea | Entregable | Estado |
|---|---|---|
| T1 | `archivos`: validación de contenido (tipo real por firma, 20 MB, nombre saneado), `guardar_archivo` con hash SHA-256 y objeto S3 direccionado por contenido, `abrir_archivo` | Implementado |
| T2 | `GET /archivos/{id}` en streaming con permiso por clase (`registrar_verificador_acceso`), bitácora de la descarga, depuración de exportaciones vencidas (7 días; se borra el objeto, no la fila) | Implementado |
| T3 | Contrato `Lector`/`LectorConCorreccion`, máquina de estados por tipo, registro de lectores y ganchos de periodo y corte (D1) | Implementado |
| T4 | `POST /cargas` (multipart, 202, idempotente) y trabajo reanudable `validar_carga` con punto de control por lote. Almacén desacoplado de `boto3` mediante protocolo (ADR 014) | Implementado |
| T5 | `GET /cargas`, `GET /cargas/{id}`, `GET /cargas/{id}/observaciones`: alcance por permiso del tipo, filtros con lista blanca, rango por defecto de 15 días, resolutores de periodo, franja y sección | Implementado |
| T6 | `PATCH …/observaciones/{id}`, `POST …/sugerencias`, `POST …/descartar`: bloqueo `FOR UPDATE`, corte vía gancho, equivalencia de dietas vía `al_corregir_observacion` (D2) | Implementado |
| T7 | `POST /cargas/{id}/aplicar`, trabajo `aplicar_carga` por lotes, eventos `carga_aplicada` y `datos_tardios_incluidos`, `marcar_publicadas`, `hay_cargas_aplicando`, `listar_filas_validas`; migración de `carga.campos` | Implementado |
| T8 | Frontend `features/cargas`: cliente de API (`useCargas`, `useCarga` con sondeo mientras valida o aplica, subir, corregir, aceptar sugerencias, descartar, aplicar, descargar), `FormularioCarga`, `PanelRevisarCarga`, `PanelCorregirFila` y `Selector` interno | Implementado |
| T9 | Seis vistas (Cargar archivos, Revisar carga, Archivos cargados, Historial de cargas, Cargar biométrico, Cargar contingencia); registro `rutas/vistas.js` para cambiar `PaginaProvisional` por la vista real; rutas nuevas con `permiso` y `rutaMenu` en `rutasPorRol.js` | Implementado |

## Pruebas

Ejecutadas por el responsable del paquete en su entorno (MySQL 8 y MinIO en Docker, Node LTS) el 6 de diciembre de 2026; **todas pasan**.

- Backend: suite completa con `pytest`, incluida la integración contra MySQL y S3 de pruebas (`pruebas/modulos/archivos`, `pruebas/modulos/cargas`: dominio, validación, consultas, revisión, aplicar con concurrencia de dos hilos y migración). Cubre todas las tareas del paquete. **Implementado**.
- Backend: `lint-imports` y `alembic check` / `pytest pruebas/test_migracion.py` con la migración `carga.campos`. **Implementado**.
- Frontend: `vitest` (`features/cargas/__tests__/cargas.test.jsx` y `paginas.test.jsx`, además de la suite completa con axe), `npm run format:check`, `npm run lint` y `npm run build`. **Implementado**.
- Ajustes que salieron de correr las pruebas, ya incorporados: observación `error` provocada con cama vacía en `test_revision`; periodo real en `test_aplicar` (la FK de `carga.periodo_id` se revalida al actualizar); sesión propia del gancho de depuración en `test_tareas`; rol `alertdialog` de la confirmación y aviso repetido en `cargas.test.jsx`.
- Rendimiento (30 s para 5.000 filas) y EXPLAIN de las consultas de T5: **Pendiente** (TP-09).

## Requisitos tocados (trazabilidad)

RNF-07 (ninguna tabla del negocio pierde filas: se descarta por estado, se borra solo el objeto vencido), RNF-10, RNF-11, RNF-17. Sin métricas nuevas; el umbral de 30 s de [API 5](api/mapa-api.md) no está medido.

## Riesgos, decisiones y deuda documental

- Cambios aditivos de contrato para otros paquetes: `FilaParaAplicar.correcciones`; permisos nuevos `cargas.consultar` y `cargas.consultar_todas` (semillas de `acceso`, afectan a B1). **Pendiente** de avisar y aprobar.
- Sin lectores registrados las cargas no son visibles (el alcance sale de los lectores): P3, P6, P7 y P8 deben registrar el suyo. **Pendiente**.
- Carga atascada en `validando` o `aplicando` si el trabajo agota reintentos (TP-06). **Pendiente**.
- CI sin MinIO: las pruebas de integración se omiten allí (TP-05). **Pendiente**.
- Dependencia nueva `python-multipart>=0.0.9,<1.0` (formularios con archivo): ya está en `pyproject.toml` y `uv.lock`. **Implementado**.
- Filtro `q` (archivo o persona) del historial: lo lista [API 5](api/mapa-api.md) pero el backend de T5 no lo implementa y lo rechazaría con 400; la pantalla no lo ofrece (TP-10). **Pendiente**.
- Botón «Publicar» de Revisar carga: va deshabilitado con una nota hasta que P3 pase `slotPublicar` con su acción (TP-11). **Pendiente**.
- Subida de convenios (Docencia, P6) y de contingencia de envíos (contratista, P5): reutilizan `FormularioCarga` con `tipo` y `subtipos`; sus pantallas son de esos paquetes. **Pendiente**.
- Componentes y textos: `Selector` es interno porque el sistema de diseño no tiene un Select base (propiedad de F1); los textos de filtros, estados vacíos y notas que no están en las fichas son del paquete y deben compararse con Figma (TP-12). **Pendiente**.
- Los parches de B2 superan las 400 líneas sugeridas por tarea. **Aprobado** (asumido).

## Siguiente acción recomendada

Con `paquete/b2` completo y probado, fusionarlo a `main` **solo con la aprobación de quien
supervisa**, avisando antes los cambios aditivos de contrato (permisos nuevos de `acceso` y
`FilaParaAplicar.correcciones`). Después, P3, P6, P7 y P8 registran sus lectores y reemplazan
sus vistas en `rutas/vistas.js`.

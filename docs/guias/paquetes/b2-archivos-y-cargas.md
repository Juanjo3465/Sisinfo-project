# Guía de implementación · B2 · Archivos y cargas

Ubicación en el repositorio: `docs/guias/paquetes/b2-archivos-y-cargas.md`. Versión 1.0 · 1 dic 2026.
Paquete B2 del plan de construcción del MVP (5 puntos, fase 1 · desde el día 3, persona B). Requisitos: RNF-17, RNF-07, RNF-10, RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, con qué restricciones y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar».
2. Trabaja **una tarea a la vez** (sección 4), en el orden dado. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas) con sus pruebas.
3. Antes de cada tarea, vuelve a leer las secciones citadas en ella y, para tareas de frontend, mira la ficha en `docs/prototipo/b2/` y el nodo de Figma correspondiente. Si un detalle no está en esta guía, **la fuente manda**; si la fuente tampoco lo dice, no inventes una regla de negocio: detente y pregunta (sección 3).
4. Cuando dos documentos se contradigan, aplica la sección 7 («Inconsistencias conocidas»). Si encuentras una contradicción nueva, anótala en la descripción del pull request.
5. Nombres del dominio en español, iguales al modelo y al glosario (`archivo`, `carga`, `fila_carga`, `observacion_carga`); palabras técnicas de la librería pueden ir en inglés [LT 13.1].
6. Al terminar cada tarea, entrega en la descripción del pull request: qué hiciste, cómo probarlo (comandos), capturas en 1440 y 390 px si toca frontend, qué quedó pendiente y qué decisiones tomaste (con la fuente).

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15] más los criterios de aceptación de la tarea.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita.
- B2 es dueño de los módulos `archivos` y `cargas` y de la interfaz `Lector` (`registrar_lector`). Cualquier cambio en la firma de `Lector` o en los servicios públicos de la sección 6 se acuerda con P3, P6, P7, P8 y P11 antes de fusionar.
- No aceptes código en `cargas` que conozca detalles de un formato específico (Dinámica, censo, convenios, biométrico o contingencia): eso vive en el `lector.py` del paquete dueño [LT 5.1], [LT 5.4].

### 0.3 Documentos fuente

Abreviaturas usadas en las citas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API v2.6.1; **[MD n]** modelo de datos v1.6.1; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[ADR NNN]** decisiones de arquitectura; **[PROTO]** kit del prototipo; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | Leer antes de empezar |
|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | 4, 5.1–5.4, 6, 7, 8, 9.4, 10, 11.3–11.6, 12, 13, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | 1 completa, 5 completa, 12.1 (cargas tardías), 16, 17 |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | 1, 2.1, 2.9, 5 completa (`archivo`, `carga`, `carga_archivo`, `carga_alcance`, `fila_carga`, `observacion_carga`) |
| ADR | Almacenamiento de objetos | `docs/adr/003-archivos-en-minio.md`, `docs/adr/007-almacenamiento-objetos.md` | Completos |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | «Archivos y almacenamiento», «Eventos y trabajos», «Seguridad» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | S-04, S-17, S-28 |
| PROTO | Fichas de pantalla B2 | `docs/prototipo/b2/` | `README.md` y cada ficha antes de su tarea de frontend |
| CF/CM/FC | Diseño | `docs/prototipo/convenciones-figma.md`, `convenciones-movil.md`, `figma-cambios-29nov.md` | Reglas de ZonaCarga, RielPasos, Tabla, PanelDeslizante |
| PLAN | Plan de construcción | `docs/plan-construccion-mvp.md` | Fila B2; «Trabajo repetido entre roles»; «Reglas para trabajar en paralelo» |

Orden de autoridad: respuestas del cliente y supuestos (DT, SUP) → MD → API → Figma con FC → CF y CM → LT → PLAN.

---

## 1. Qué entrega B2 y qué no

### 1.1 Entrega

| Pieza | Detalle | Fuente |
|---|---|---|
| Módulo `archivos` (nivel 1) | Cliente S3 único con `boto3`, validación de contenido real (`xls`, `xlsx`, `csv`, ≤ 20 MB), almacenamiento inmutable por SHA-256, `GET /archivos/{id}` con verificación de permiso y bitácora (`descargar`) | [LT 5.1], [LT 10], [ADR 007], [API 5], [MD 5] |
| Gancho de depuración de exportaciones | Registra `registrar_gancho_exportaciones` en `core.tareas` para borrar objetos y filas de exportaciones vencidas (> 7 días) | `docs/tareas-pendientes.md` (TP-04), [MD 5 `archivo`] |
| Módulo `cargas` (nivel 2) | Flujo genérico de cargas: `Lector` (`Protocol`) + `registrar_lector`, estados (`validando`, `rechazada`, `por_corregir`, `lista`, `aplicando`, `incluida`, `publicada`, `descartada`), periodo de cada fila y manejo de cargas tardías en periodo en revisión (`fuera_del_periodo`, `ya_registrado`) | [LT 5.1], [LT 5.4], [API 5], [API 12.1], [MD 5] |
| Endpoints de cargas | `POST /cargas` (202), `GET /cargas`, `GET /cargas/{id}`, `GET /cargas/{id}/observaciones`, `PATCH /cargas/{id}/observaciones/{observacion_id}`, `POST /cargas/{id}/sugerencias`, `POST /cargas/{id}/descartar`, `POST /cargas/{id}/aplicar` (202) | [API 5] |
| Trabajos en segundo plano | Manejadores `validar_carga` y `aplicar_carga` en el trabajador con avance visible y punto de control; publicación de `carga_aplicada` y `datos_tardios_incluidos` | [LT 8], [API 5], [API 17] |
| Servicios públicos de `cargas` | Interfaz de registro de lectores, consulta de filas/cargas para otros módulos (`programacion`, `cierre`), transición a `publicada` para P3 y verificación de cargas en `aplicando` para bloqueo de cierre | [LT 5.4], [API 5] |
| Pantallas y flujo compartido de cargas (frontend) | `frontend/src/features/cargas/`: flujo común de subida (202 con progreso), revisión de carga, corrección de observaciones, aceptar sugerencias, aplicar/descartar, `Archivos cargados`, `Historial de cargas`, y vistas base de `cargar-archivos`, `cargar-biometrico`, `cargar-contingencia` | [PROTO `b2/`], [API 5], [API 16] |
| Pruebas | Suite backend contra MySQL 8 + MinIO/S3 en Docker (con `LectorFalso`), concurrencia en `/aplicar` y `/descartar`, y pruebas frontend con Vitest + MSW | [LT 13.2] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Lectores de listas de Dinámica y censo (`dinamica_*`, `censo_*`) y tabla `equivalencia_texto` | P3 (`programacion/lector.py`) | [LT 5.1], [API 5] |
| Lector de los dos Excel de Docencia (`convenios`) | P6 (`convenios/lector.py`) | [LT 5.1], [API 5] |
| Lector del reporte del biométrico (`biometrico`) | P7 (`consumos_medicos/lector.py`) | [LT 5.1], [API 5] |
| Lectores de contingencia (`pc01`, `pc02`, `pc03`) | P8 (`cierre/lector.py`) | [LT 5.1], [API 5] |
| Exportación de listas (`…/exportar`) y botón de exportar | P11 (usa `archivos.guardar` de B2) | [API 1.8], [LT 5.1] |
| Modelos iniciales de las 6 tablas de `archivos` y `cargas` | Ya creados por B1 en T7 (`backend/sgda/modulos/{archivos,cargas}/modelos.py`); B2 pasa a ser su dueño | [MD 5], guía B1 T7 |

### 1.3 Quién depende de B2

- **P3, P6, P7 y P8** necesitan `cargas.registrar_lector` y el flujo de validación/revisión/aplicación para conectar sus lectores de archivos.
- **P11** necesita `archivos.guardar` y `GET /archivos/{id}` para entregar exportaciones pesadas generadas en segundo plano.
- **P9 (`cierre`)** necesita verificar que no haya cargas en estado `aplicando` antes de cerrar un periodo y escucha `carga_aplicada` y `datos_tardios_incluidos`.

Por eso las tareas **T1 a T7** (módulo `archivos` + contrato `Lector` + flujo backend de `cargas`) van primero para desbloquear al resto del equipo.

---

## 2. Restricciones que no se negocian

**Arquitectura**

1. `archivos` es **nivel 1** (solo importa `core`); `cargas` es **nivel 2** (solo importa `core`, `auditoria`, `acceso`, `archivos`). Ninguno importa módulos de nivel ≥ 3 (`programacion`, `convenios`, `consumos_medicos`, `cierre`) [LT 5.1], [LT 5.3].
2. **`boto3` solo se importa dentro de `sgda/modulos/archivos/`** (verificado por el contrato `boto3-solo-archivos` en `backend/.importlinter`) [ADR 007].
3. `cargas` **no conoce ningún formato de archivo ni reglas de negocio de otros módulos**: toda lógica específica entra mediante `Lector` registrado con `registrar_lector` [LT 5.4].
4. Los modelos ya existen en `archivos/modelos.py` y `cargas/modelos.py`. Si B2 requiere una migración adicional, la revisa el responsable de B1 [LT 9.2].

**Archivos y seguridad**

5. Los objetos en S3/MinIO se nombran por su hash **SHA-256** y **nunca se modifican**; las descargas entregan el archivo exacto que se subió, con `Content-Disposition: attachment` y el `tipo_mime` real [LT 10], [API 5].
6. **Validación por contenido real, nunca por extensión**: verificar firma/encabezado binario (`xls` Excel 97-2003 con `xlrd`, `xlsx` ZIP/OOXML con `openpyxl`, `csv` UTF-8/Latin-1 válido), tamaño máximo **20 MB** y tope de **5.000 filas** [API 5], [LT 10], [LT 11.4].
7. MinIO/S3 **nunca se expone al navegador** ni se emiten URLs prefirmadas: toda subida y descarga pasa por el backend [LT 10], [ADR 003], [ADR 007].
8. Toda descarga en `GET /archivos/{id}` verifica permiso sobre la carga o exportación propietaria y queda en `bitacora` con acción `descargar` [LT 10], [API 1.11].
9. **Nunca datos personales** en nombres de claves S3, logs, eventos ni `payload` de `trabajo` [LT 11.5], [LT 11.6].

**Transacciones, trabajos y API**

10. Una transacción por caso de uso (`@caso_de_uso`); el trabajador procesa por lotes y guarda el punto de control dentro de la misma transacción del lote [LT 7.2], [LT 8.3].
11. `POST /cargas`, `POST /cargas/{id}/aplicar`, `POST /cargas/{id}/descartar` y `POST /cargas/{id}/sugerencias` exigen `Idempotency-Key` [API 1.6].
12. `POST /cargas` y `POST /cargas/{id}/aplicar` responden **202** con `{trabajo, recurso}` [API 1.7], [API 5].
13. Cambios de estado de `carga` (`aplicar`, `descartar`, `marcar_publicadas`) usan bloqueo pesimista `FOR UPDATE` y validan estado dentro del bloqueo [LT 7.4].
14. Ediciones sobre observaciones y listas aplican lista blanca de filtros (`400 filtro_no_permitido`) y paginación estándar [API 1.5], [LT 9.4].
15. **Celdas con fórmula:** leer siempre el valor cacheado (`data_only=True` en `openpyxl`); si una celda con fórmula no tiene valor guardado, generar error de fila con el texto exacto de [API 5]: «Abre el archivo en Excel, guárdalo y vuelve a subirlo» [LT 11.4].

**Interfaz (frontend)**

16. Todo vive en `frontend/src/features/cargas/`, usando exclusivamente los componentes de `src/components/ui/`, `src/components/layout/` y `src/api/cliente.js` de F1 [LT 4.1–4.3].
17. Escritorio 1440 px y móvil 390 px, WCAG 2.2 AA, estados cargando (con progreso de trabajo 202 vía `useTrabajo`), vacío, error, sin permiso y carga tardía [LT 4.2].

**Forma de trabajo**

18. Rama del paquete `paquete/b2`; ramas de tarea `b2/<slug>` sacadas siempre de `paquete/b2`. Commits `tipo(modulo): descripción` en español [CLAUDE.md].

---

## 3. Decisiones que el agente no toma solo

Llévalas a quien supervisa. Cada una trae una propuesta por defecto para agilizar la respuesta.

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | `cargas` (nivel 2) necesita verificar si el corte de una franja ya pasó al descartar (`POST /cargas/{id}/descartar`) y si un periodo está `en_revision` o `aprobado` al subir/aplicar, pero `parametros` también es nivel 2 y `programacion` es nivel 3 [LT 5.1] | Registrar un gancho en `cargas` (`registrar_verificador_periodo` desde `parametros` y `registrar_verificador_corte` desde `programacion`), igual que `registrar_lector`, para respetar `import-linter` sin romper los niveles | T4 |
| D2 | Al corregir una `observacion_carga` de tipo `dieta_no_reconocida` con `guardar_equivalencia: true` [API 5], `equivalencia_texto` vive en `programacion` (nivel 3) | `cargas` guarda `guardar_equivalencia = true` y la corrección, e invoca un gancho opcional del lector (`lector.al_corregir_observacion(db, obs)`) que P3 implementa para persistir en `equivalencia_texto` en la misma transacción | T6 |
| D3 | ¿Qué permiso protege cada tipo de carga en `POST /cargas` y `GET /cargas`? (en B1 §5 existen `programacion.cargar`, `convenios.cargar`, `cargas.biometrico`, `cargas.contingencia_envios`, `cargas.contingencia_hoteleria`) | Mapear cada `(tipo, subtipo)` al permiso exacto del catálogo B1 §5; `hoteleria` tiene lectura global en `GET /cargas` y `GET /cargas/{id}` según [API 5] | T4 |
| D4 | Permiso de descarga en `GET /archivos/{id}` para archivos de clase `exportacion` (P11 aún no existe) | `archivos` expone `registrar_verificador_acceso(clase, fn)`: `cargas` registra el de `carga` en B2 y P11 registra el de `exportacion` (por defecto, solo `subido_por` si no hay verificador) | T2 |
| D5 | ¿Dónde se guarda la biblioteca `xlrd` para leer `.xls` (Excel 97-2003)? [API 5] | Agregar `xlrd` a `backend/pyproject.toml` y `uv.lock` justificando la dependencia en el PR de T1 [LT 11.8] | T1 |

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

**Hacer**
- Leer las secciones de la tabla 0.3 y `backend/README.md` + `frontend/README.md`.
- Revisar los modelos existentes en `backend/sgda/modulos/archivos/modelos.py` y `backend/sgda/modulos/cargas/modelos.py`.
- Confirmar las decisiones D1–D5 de la sección 3 con quien supervisa.

**Aceptación**
- Rama `paquete/b2` creada a partir de la base integrada (`main` o `paquete/f1` según indique quien supervisa) y D1–D5 acordadas.

---

### T1 · Módulo `archivos`: cliente S3, validación de archivos y repositorio

**Hacer** [LT 10], [ADR 007], [MD 5 `archivo`], [API 5]:
- Crear `backend/sgda/modulos/archivos/s3.py` (único archivo que importa `boto3`) con `subir_objeto(sha256_hex, flujo, tamano, content_type)`, `obtener_objeto(sha256_hex)` y `eliminar_objeto(sha256_hex)` usando la configuración `S3_*` de `core.config`.
- Crear `backend/sgda/modulos/archivos/validacion.py`: validar tamaño ≤ 20 MB, detectar tipo real por firma binaria (`xls` OLE2, `xlsx` ZIP+OOXML validado con `openpyxl`, `csv` texto delimitado válido sin nulos binarios en todo el flujo ni cabeceras HTML/XML), calcular SHA-256 en streaming sin cargar archivos enormes sin límite (`SpooledTemporaryFile` con umbral de 4 MB).
- Crear `backend/sgda/modulos/archivos/repositorio.py`, `modelos.py` (con índices `ix_archivo_sha256` sobre `(sha256)` e `ix_archivo_clase_expira` sobre `(clase, expira_en)`) y `servicio.py`: `guardar_archivo(db, *, nombre_original, clase, flujo, subido_por, expira_en=None)` y `obtener_para_descarga(db, archivo_id, usuario)`.
- Agregar `xlrd` a `pyproject.toml`/`uv.lock` si D5 fue aprobado, y utilidades de lectura segura de celdas (valor cacheado en fórmulas; error claro si falta valor).

**Aceptación**
- `lint-imports` en verde (`boto3-solo-archivos` respetado).
- Pruebas contra MySQL + MinIO en Docker: subir `.xlsx`, `.xls`, `.csv`; rechazar `.exe` renombrado a `.xlsx` (400) y archivo > 20 MB (400); descargar devuelve exactamente los mismos bytes.

---

### T2 · Endpoint `GET /archivos/{id}` y gancho de depuración de exportaciones

**Hacer** [API 5], [LT 10], `docs/tareas-pendientes.md` (TP-04):
- Crear `backend/sgda/modulos/archivos/api.py`: `GET /archivos/{id}` verifica existencia/vigencia/permiso mediante `registrar_verificador_acceso` (D4) con `verificar_descarga`, abre primero el stream en S3 (`flujo_para_descarga`) para devolver 503 si falta el objeto sin dejar traza falsa, y recién entonces registra `auditoria.registrar(..., accion="descargar")` en bitácora (`registrar_descarga`, cerrando el iterador si falla la BD); entrega `StreamingResponse` con `Content-Disposition: attachment; filename="..."` saneado y `media_type = archivo.tipo_mime`.
- Implementar y registrar `registrar_gancho_exportaciones` en `core.tareas` para depurar archivos de `clase = 'exportacion'` con `expira_en < ahora_utc()` (borra en S3 y marca/depura tabla según regla de `core.tareas`).

**Aceptación**
- Descarga autorizada devuelve 200 y deja registro en `bitacora`; sin permiso devuelve 403 y registra evento de seguridad; archivo inexistente devuelve 404.
- Prueba de depuración de exportaciones vencidas elimina el objeto en MinIO y no toca archivos de `clase = 'carga'`.

---

### T3 · Contrato `Lector` y registro de lectores en `cargas`

**Hacer** [LT 5.4], [MD 5]:
- Crear `backend/sgda/modulos/cargas/dominio.py` con:
  - `Protocol` `Lector` (`tipo`, `subtipos`, `campos_requeridos`, `permiso_cargar`, `leer`, `validar`, `aplicar`, `al_corregir_observacion` opcional, `resumen`).
  - Tipos de datos de salida (`FilaLeida`, `ObservacionDetectada`, `ResultadoAplicacion`) y máquina de estados de `carga` (`validando` → `rechazada` | `por_corregir` ⇄ `lista` → `aplicando` → `incluida` | `publicada` | `descartada`).
- Crear `backend/sgda/modulos/cargas/servicio.py` con `registrar_lector(lector)`, `obtener_lector(tipo)` y los ganchos de D1 (`registrar_verificador_periodo`, `registrar_verificador_corte`).
- Garantizar que `sgda/main.py` y `sgda/trabajador.py` carguen `cargas` sin romper cuando todavía no hay lectores reales registrados.

**Aceptación**
- Pruebas unitarias puras de la máquina de estados y de `registrar_lector` (incluye error si se registra un tipo duplicado).
- `lint-imports` en verde.

---

### T4 · Subida `POST /cargas` y trabajo `validar_carga`

**Hacer** [API 5], [MD 5], [LT 8]:
- Crear `backend/sgda/modulos/cargas/repositorio.py`, `esquemas.py` y `api.py`:
  - `POST /cargas` (`multipart/form-data`, `Idempotency-Key` con huella determinista sobre campos ordenados y SHA-256/nombre/tamaño de cada `UploadFile`): valida permiso según `(tipo, subtipo)` (D3), campos requeridos del tipo (`fecha_servicio`, `franja_id`, `mes`, `modo`, `motivo`), estado del periodo vía gancho D1 (marca `tardia = true` si `en_revision`, rechaza 409 `periodo_aprobado` si `aprobado`), sube el archivo a S3 fuera de la transacción de escritura, crea `carga` (`estado = 'validando'`) + `carga_archivo`, registra en bitácora y encola trabajo `validar_carga`. Responde **202** con `{trabajo, recurso}`.
- Crear `backend/sgda/modulos/cargas/trabajos.py` con `@manejador("validar_carga", ..., al_fallar=...)`:
  - Abre el archivo desde `archivos` fuera de la transacción de BD, invoca `lector.leer(...)` (tope 5.000 filas), inserta `fila_carga` y `observacion_carga` por lotes con `guardar_punto_control` y `avanzar`, registra `carga_alcance` (secciones), calcula `filas_leidas`, `filas_validas`, `filas_con_error`, `filas_novedad` y deja `estado` en `rechazada`, `por_corregir` o `lista`.
  - Si falla estructura del archivo, faltan columnas o falta valor cacheado en fórmula, deja `rechazada` con `mensaje_rechazo` claro [API 5]. Si el trabajo agota reintentos (`fallido`), el callback `al_fallar` pasa `validando` → `rechazada` y registra en `bitacora` (en `aplicar_carga`, pasa `aplicando` → `lista` + `bitacora`).

**Aceptación**
- Pruebas contra MySQL + MinIO con un `LectorFalso` en pruebas: archivo válido → `lista`; archivo con observaciones → `por_corregir`; archivo roto o > 5.000 filas → `rechazada`; idempotencia con misma `Idempotency-Key` no duplica carga; usuario sin permiso → 403.

---

### T5 · Consultas de cargas: `GET /cargas`, `GET /cargas/{id}` y `GET /cargas/{id}/observaciones`

**Hacer** [API 5], [API 1.5], [API 16], [LT 9.4]:
- `GET /cargas`: paginado con lista blanca de filtros (`tipo`, `tipos` separado por comas para `ArchivosCargadosPage` en «Todas», `estado`, `periodo_id`, `fecha_servicio`, `franja_id`, `tardia`, `desde`, `hasta`, `q`), rango de fechas con tope, alcance por rol (`hoteleria` ve todas; `nutricion`, `docencia`, `contratista` solo las de sus tipos).
- `GET /cargas/{id}`: devuelve la estructura de [API 5] (archivo, secciones de `carga_alcance`, usuario, periodo, contadores y `resumen` del lector).
- `GET /cargas/{id}/observaciones`: filtros `tipo`, `estado`, paginado; solo rol del tipo o `hoteleria`.
- Verificar con `EXPLAIN` las consultas sobre los índices `(tipo, cargada_en)`, `ix_carga_cargada_en_id` `(cargada_en, id)`, `(fecha_servicio, franja_id, estado)`, `(periodo_id, estado)` y `(carga_id, estado, id)`.

**Aceptación**
- Pruebas de filtros válidos, filtro desconocido → 400 `filtro_no_permitido`, aislamiento por rol → 403/404, y salida `EXPLAIN` documentada en el PR.

---

### T6 · Revisión de carga: corregir observaciones, aceptar sugerencias y descartar

**Hacer** [API 5], [MD 5]:
- `PATCH /cargas/{id}/observaciones/{observacion_id}`: valida permiso del rol de la carga y que la carga esté en `por_corregir` o `lista` (409 si ya fue `aplicada`/`publicada`/`descartada`); guarda `correccion`, `nota`, `guardar_equivalencia`, `corregida_por`, `corregida_en`, estado `corregida` o `aceptada`; si `guardar_equivalencia=True`, invoca el gancho del lector (D2); actualiza `fila_carga.estado` (`descartada` si tiene observación aceptada sin corrección o de `TIPOS_SOLO_ACEPTAR`, `corregida` en caso contrario) y contadores de `carga` (`filas_validas` solo suma `valida + corregida`), pasando la carga a `lista` cuando ya no quedan observaciones `por_corregir` bloqueantes.
- `POST /cargas/{id}/sugerencias` (`Idempotency-Key`): acepta todas las observaciones pendientes que tengan `sugerencia` no vacía (excluyendo `TIPOS_SOLO_ACEPTAR`) en una sola transacción y recalcula contadores/estado.
- `POST /cargas/{id}/descartar` (`Idempotency-Key`): solo `nutricion` sobre `dinamica_*` o `censo_*` que no estén `publicada`; verifica corte vía gancho D1 (409 `corte_pasado`), bloquea `carga` con `FOR UPDATE`, deja `descartada` con `descartada_por` y `descartada_en`, y registra en bitácora.

**Aceptación**
- Pruebas: corregir última observación pasa carga a `lista`; aceptar sugerencias resuelve solo las que tienen sugerencia; descartar después del corte → 409 `corte_pasado`; descartar carga ya publicada → 409.

---

### T7 · Aplicar carga (`POST /cargas/{id}/aplicar`), eventos y pruebas de concurrencia

**Hacer** [API 5], [API 17], [LT 7.4], [LT 8]:
- `POST /cargas/{id}/aplicar` (`Idempotency-Key`): aplica a `convenios`, `biometrico`, `contingencia`. Bloquea `carga` con `FOR UPDATE`; devuelve 409 diferenciado según estado: `tarea_en_curso` si `aplicando`, `observaciones_abiertas` si `por_corregir`, `cambio_concurrente` si está en otro estado (`incluida`, `rechazada`, `descartada`, `validando`), y `periodo_aprobado` si el periodo ya fue aprobado. Pasa a `aplicando`, encola trabajo `aplicar_carga` y responde **202**.
- En `trabajos.py`, `@manejador("aplicar_carga")`: recorre `fila_carga` válidas/corregidas por lotes con punto de control llamando a `lector.aplicar(db, fila_carga)`, marca filas como `incluida` y al final pasa `carga.estado` a `incluida`, publicando `carga_aplicada` (y `datos_tardios_incluidos` si `carga.tardia` y el periodo sigue `en_revision` según su resolutor/verificador) en la misma transacción.
- Exponer en `cargas/servicio.py` las funciones públicas de la sección 6 (`marcar_publicadas`, `hay_cargas_aplicando`, `listar_filas_validas`).
- Pruebas de concurrencia (dos procesos/hilos lanzando `POST /cargas/{id}/aplicar` a la vez: uno responde 202 y el otro 409).

**Aceptación**
- Pruebas de extremo a extremo con `LectorFalso`, eventos verificados en `evento_pendiente` (sin datos personales), prueba de concurrencia en verde.

---

### T8 · Frontend: cliente API de cargas y componentes compartidos de subida/revisión

**Hacer** en `frontend/src/features/cargas/` [LT 4.1–4.3], [PROTO `b2/`]:
- Hooks de TanStack Query en `api.js`: `useCargas`, `useCarga`, `useObservacionesCarga`, `useSubirCarga`, `useCorregirObservacion`, `useAceptarSugerencias`, `useDescartarCarga`, `useAplicarCarga`, `descargarArchivo`.
- Componentes reutilizables para todos los roles que cargan archivos:
  - `FormularioCarga`: `ZonaCarga` (validación cliente de extensión y 20 MB), campos dinámicos según `tipo` (reiniciando estado al cambiar `tipo`), `RielPasos`, seguimiento del trabajo 202 con `useTrabajo` (mostrando `ultimo_error` si falla).
  - `PanelRevisarCarga`: resumen de contadores, pestañas/filtros de observaciones, `PanelDeslizante` «Corregir fila» (incluye checkbox «Guardar equivalencia» cuando `tipo === 'dieta_no_reconocida'`), diálogo «Aceptar sugerencias», «Descartar carga» y «Aplicar carga» con `DialogoConfirmacion` (con `Idempotency-Key` fija por decisión, conteo `filas_validas + filas_novedad` y aviso/notificación de error si `aplicar_carga` termina en `fallido`).

**Aceptación**
- Pruebas con Vitest + Testing Library + MSW cubriendo subida 202 → progreso → `por_corregir`, corrección de fila → `lista`, aplicar 202 → `incluida`, archivo inválido y error 409.

---

### T9 · Frontend: pantallas de B2 (Cargar archivos, Revisar carga, Archivos cargados e Historial)

**Hacer** siguiendo cada ficha de `docs/prototipo/b2/` y sus nodos de Figma:
- `CargarArchivosPage` (`cargar-archivos.md`), `RevisarCargaPage` (`revisar-carga.md`), `ArchivosCargadosPage` (`archivos-cargados.md`), `HistorialCargasPage` (`historial-cargas.md`).
- Envoltorios de ruta para `cargar-biometrico.md` y `cargar-contingencia.md` usando `FormularioCarga` (listos para que P7 y P8 solo conecten sus lectores en backend).
- Registrar las rutas en `src/rutas/rutasPorRol.js` con `permiso` explícito por ruta:
  - `programacion.cargar`: `/nutricion/cargas/nueva`
  - `cargas.biometrico`: `/hoteleria/archivos/biometrico`
  - `cargas.contingencia_hoteleria`: `/hoteleria/archivos/contingencia`
  - `cargas.consultar`: `/nutricion/historiales/cargas`, `/nutricion/cargas/:id`, `/hoteleria/archivos`, `/hoteleria/cargas/:id`, `/hoteleria/historiales/cargas`, `/docencia/historiales/cargas` y `/docencia/cargas/:id`

**Aceptación**
- Pantallas probadas en escritorio (1440 px) y móvil (390 px), sin errores de `axe`, estados cargando/vacío/error/sin permiso/carga tardía cubiertos, `npm run lint`, `npm test` y `npm run build` en verde.

---

## 5. Permisos que usa o aporta B2

Revisar contra el catálogo sembrado en B1 §5 (`sgda/semillas/acceso.py`). Si falta alguno, agregarlo por PR con revisión de P1/B1:

| Permiso | Roles | Reservado al líder | Uso en B2 |
|---|---|---|---|
| `programacion.cargar` | `nutricion` | No | `POST /cargas` (`dinamica_*`, `censo_*`), revisar, descartar |
| `convenios.cargar` | `docencia` | No | `POST /cargas` (`convenios`), revisar, aplicar |
| `cargas.biometrico` | `hoteleria` | No | `POST /cargas` (`biometrico`), revisar, aplicar |
| `cargas.contingencia_envios` | `contratista` | No | `POST /cargas` (`contingencia` `pc02`), revisar, aplicar |
| `cargas.contingencia_hoteleria` | `hoteleria` | No | `POST /cargas` (`contingencia` `pc01`, `pc03`), revisar, aplicar |
| `cargas.consultar` | `nutricion`, `docencia`, `hoteleria`, `contratista` | No | Lectura de `GET /cargas`, `GET /cargas/{id}` y `GET /archivos/{id}` acotada al alcance del rol |
| `cargas.consultar_todas` | `hoteleria` | No | Lectura global de cargas de todos los tipos y descarga de sus archivos (`clase="carga"`) |

---

## 6. Lo que B2 publica para los demás (contrato interno)

Cambiar cualquiera de estas firmas es un cambio de contrato: se avisa al equipo y se documenta en `backend/README.md` / `frontend/README.md` [LT 5.3 regla 2].

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `archivos.servicio` | `guardar_archivo`, `abrir_archivo`, `registrar_verificador_acceso` | Subir/leer objetos S3 desde `cargas` y `reportes` (P11) |
| `cargas.dominio` | `Lector`, `FilaLeida`, `ObservacionDetectada` | Interfaz que implementan P3, P6, P7 y P8 |
| `cargas.servicio` | `registrar_lector`, `registrar_verificador_periodo`, `registrar_verificador_corte`, `registrar_resolutor` | Registro desacoplado de lectores, reglas de periodo/corte y resolutores de nombres (`periodo`, `franja`, `seccion`) |
| `cargas.servicio` | `marcar_publicadas`, `hay_cargas_aplicando`, `listar_filas_validas` | Integración con P3 (`programacion`) y P9 (`cierre`) |
| `frontend/src/features/cargas/` | `FormularioCarga`, `PanelRevisarCarga`, hooks de `api.js` | Reutilización en vistas de carga de P3, P6, P7 y P8 |

---

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | Las fichas `docs/prototipo/b2/cargar-biometrico.md` y `cargar-contingencia.md` mencionan rutas como `POST /api/v1/cargas/biometrico` | Manda [API 5]: existe una sola ruta `POST /api/v1/cargas` con `multipart/form-data` y campo `tipo` (`biometrico`, `contingencia`, etc.) |
| 7.2 | [LT 5.1] y [MD 5] mencionan «MinIO» como SDK/servidor | Aplicar [ADR 007]: el backend usa **`boto3`** exclusivamente en `archivos` contra cualquier servidor compatible con S3 (en dev/CI, Chainguard MinIO) |
| 7.3 | [API 5] permite descartar antes del corte y validar periodo aprobado/en revisión, pero `parametros` es nivel 2 y `programacion` es nivel 3 | Usar ganchos registrados en `cargas` (D1) para no violar las capas de `import-linter` |
| 7.4 | `GET /cargas` en [API 5] lista `nutricion`, `docencia`, `hoteleria`, pero el contratista sube contingencia `pc02` | Permitir al contratista consultar únicamente sus cargas de `contingencia` (`subtipo = pc02`) para revisar y aplicar su carga |

---

## 8. Definición de terminado de B2

- [ ] `boto3` vive exclusivamente en `archivos`; `lint-imports` y `pytest` (contra MySQL + S3 en Docker) en verde.
- [ ] `POST /cargas` valida tipo real (`xls`, `xlsx`, `csv`), tamaño ≤ 20 MB, tope 5.000 filas y fórmulas sin valor guardado.
- [ ] `GET /archivos/{id}` revisa permisos, entrega los bytes exactos con `Content-Disposition: attachment` y registra en `bitacora`.
- [ ] Gancho de depuración de exportaciones vencidas (TP-04) registrado y probado.
- [ ] Flujo completo `validando` → `por_corregir` ⇄ `lista` → `aplicando` → `incluida` (y `descartada`) probado con `LectorFalso`, incluida concurrencia en `/aplicar`.
- [ ] Eventos `carga_aplicada` y `datos_tardios_incluidos` publicados en `evento_pendiente` sin datos personales.
- [ ] Pantallas de `docs/prototipo/b2/` implementadas en 1440 y 390 px, con pruebas Vitest + MSW y accesibilidad (`axe`) en verde.
- [ ] `docs/sprints/` actualizado con el skill `documentacion` y `TP-04` actualizado en `docs/tareas-pendientes.md`.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete B2 (módulos `archivos` y `cargas` en backend, y el flujo compartido de cargas en frontend) del SGDA siguiendo `docs/guias/paquetes/b2-archivos-y-cargas.md`. Lee primero la guía completa y las secciones marcadas «Leer antes de empezar» en su tabla 0.3. Recuerda que `cargas` no conoce ningún formato concreto: toda lógica de archivo entra por `Lector`, y `boto3` solo puede importarse en `archivos`. Trabaja una tarea a la vez, en orden, empezando por T0. Cada tarea termina en un pull request pequeño con pruebas y, si toca frontend, capturas en 1440 y 390 px. Ahora haz T0 y dime qué decisiones de la sección 3 necesitas que te responda.

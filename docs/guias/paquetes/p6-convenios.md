# Guía de implementación · P6 · Convenios de médicos

Ubicación en el repositorio: `docs/guias/paquetes/p6-convenios.md`. Versión 1.0 · 1 dic 2026.
Paquete P6 del plan de construcción del MVP (3 puntos, fase 1 · desde el día 3; persona E en equipo de 6 / persona A en equipo de 5). Requisitos: RF-09, RNF-07, RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, con qué restricciones y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar».
2. Trabaja **una tarea a la vez** (sección 4), en el orden dado. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas) con sus pruebas.
3. Antes de cada tarea, vuelve a leer las secciones citadas en ella y, para frontend, la ficha en `docs/prototipo/p6/` y su nodo en Figma. Si un detalle no está en esta guía, **la fuente manda**; si la fuente tampoco lo dice, no inventes una regla de negocio: detente y pregunta (sección 3).
4. **Regla clave del modelo actual:** un convenio es **médico + mes**. No existen tipos de convenio (residente, interno…), ni rangos de vigencia multi-mes, ni avisos de vencimiento (confirmado por el cliente el 29 nov).
5. Cuando dos documentos se contradigan, aplica la sección 7 («Inconsistencias conocidas»). Si encuentras una contradicción nueva, anótala en el pull request.
6. Al terminar cada tarea, entrega en el pull request: qué hiciste, cómo probarlo, capturas en 1440 y 390 px si toca frontend, qué quedó pendiente y qué decisiones tomaste (con la fuente).

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15] más los criterios de aceptación de la tarea.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita.
- P6 es dueño del módulo `convenios` (nivel 3) y desbloquea directamente a **P7** (`consumos_medicos`, nivel 4). Prioriza T1–T4 (endpoints, lector de Excel y semillas) para que P7 pueda calcular estados frente al convenio sin esperar a las pantallas de Docencia.

### 0.3 Documentos fuente

Abreviaturas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API v2.6.1; **[MD n]** modelo de datos v1.6.1; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[PROTO]** kit del prototipo; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | Leer antes de empezar |
|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | 4, 5.1–5.4, 6, 7.2–7.4, 9.4, 11.3–11.6, 12, 13, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | 1 completa, 5 (reglas de `convenios`), 10 completa, 16, 17 |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | 1, 2.1, 10 y 10.1 completas (`medico`, `servicio_medico`, `convenio`, `cupo_comida`, `fecha_especial`, `festivo`, `cambio_convenio`) |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | «Convenios y médicos», «Roles y líderes» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | S-01 a S-07, S-12, y fila «Convenios» en Confirmados |
| PROTO | Fichas de pantalla P6 | `docs/prototipo/p6/` | `README.md` y cada ficha antes de su tarea de frontend |
| CF/CM/FC | Diseño | `docs/prototipo/convenciones-figma.md`, `convenciones-movil.md`, `figma-cambios-29nov.md` | «Docencia», «Médicos y convenios» |
| PLAN | Plan de construcción | `docs/plan-construccion-mvp.md` | Fila P6; «Trabajo repetido entre roles»; «Reglas para trabajar en paralelo» |

Orden de autoridad: respuestas del cliente y supuestos (DT, SUP) → MD → API → Figma con FC → CF y CM → LT → PLAN.

---

## 1. Qué entrega P6 y qué no

### 1.1 Entrega

| Pieza | Detalle | Fuente |
|---|---|---|
| Convenios por formulario y consultas (backend) | `GET /convenios?mes=`, `GET /convenios/{id}`, `POST /convenios`, `PATCH /convenios/{id}`, `POST /convenios/{id}/terminar`, `GET /convenios/cambios`, `GET /servicios-medicos` | [API 10], [MD 10] |
| Calendario de festivos (backend) | `GET /festivos?anio=` (activos por defecto; `incluir_inactivos=true`), `POST /festivos` (crea, reactiva o corrige nombre en fecha fija) y `POST /festivos/{fecha}/deshabilitar` (marca `activo = false` sin `DELETE`; 409 si hay convenios vigentes con esa fecha especial; líder de Docencia; al modificar un festivo publica `convenio_actualizado`) | [API 10], [MD 10], [SUP S-07] |
| Lector de los dos Excel de Docencia (`convenios/lector.py`) | Registrado en B2 (`cargas.registrar_lector`, `tipo = "convenios"`): lee «Listado del mes» y «Novedad del mes» (filas 1–3 combinadas, columnas por texto normalizado, fechas especiales con «SI»), modos `novedades` y `reemplazar`, y clasifica filas en `nuevo`, `modificado`, `sin_cambios`, `terminado` o error | [API 5], [API 10], [MD 10.1], [LT 5.4], [SUP S-01–S-05] |
| Eventos y servicios públicos | Publicación de `convenio_actualizado` (en formulario, Excel y cambio de festivo); servicio público de consulta de convenios, médicos y días hábiles para P7 (`consumos_medicos`); resumen de `inicio` para Docencia | [API 17], [LT 5.1], [LT 5.4] |
| Semillas de convenios y festivos | `backend/sgda/semillas/convenios.py`: festivos oficiales de Colombia (2026–2027, S-07), especialidades médicas (`servicio_medico`) y convenios sintéticos del mes del prototipo (incl. uno terminado y uno con cupo bajo para pruebas de P7) | [LT 13.6], [SUP S-07], [PLAN «Qué necesita cada paquete»] |
| Pantallas de Docencia y consulta de Hotelería (frontend) | `frontend/src/features/convenios/`: componente compartido `ListaConvenios` montado en **Convenios del mes** (Docencia) y **Médicos y convenios** (Hotelería), **Detalle y edición de convenio** (nuevo/editar/terminar solo líder), **Cargar Excel de convenios** (sobre B2 con sugerencia de mes S-04 y modo `novedades`/`reemplazar`), **Calendario de festivos** e **Historial de convenios** | [PROTO `p6/`], [PLAN «Trabajo repetido»] |
| Pruebas | Suite backend contra MySQL 8 (incluidas `test_s01_…` a `test_s07_…`, `test_s12_…`, ambos formatos Excel en ambos modos y concurrencia `version`) y suite frontend Vitest + MSW + `axe` | [LT 13.2] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Flujo genérico de subida/revisión de archivos (`POST /cargas`, `GET /cargas*`, `POST /cargas/{id}/aplicar`) | **B2** (`cargas`; P6 solo registra su lector) | [LT 5.1], [API 5] |
| Marcaciones biométricas y comidas de médicos (`MARCACION`, `COMIDA_MEDICO`, `CAMBIO_COMIDA`) | **P7** (`consumos_medicos`, nivel 4) | [LT 5.1], [API 11] |
| Exportación `GET /convenios/exportar` y `GET /convenios/cambios/exportar` | **P11** | [PLAN «Reglas» 1], [API 1.8] |
| Catálogo de especialidades de pacientes (`especialidad`) | **P3** (`programacion`; `servicio_medico` es un catálogo independiente según S-12) | [SUP S-12], [MD 10] |
| Tipos de convenio, vigencias multi-mes o avisos de vencimiento | Descartados por el cliente el 29 nov | [API 10], [SUP Confirmados] |

### 1.3 Quién depende de P6

- **P7 (`consumos_medicos`, nivel 4)** consulta `convenios.servicio` para validar cada comida de médico frente a su convenio del mes (cupo de días hábiles, fechas especiales y tipo de menú) y escucha el evento `convenio_actualizado`.
- **P10 (`liquidacion`)** escucha `convenio_actualizado` para recalcular servicios prestados en periodos no aprobados.

---

## 2. Restricciones que no se negocian

**Arquitectura**

1. `convenios` es **nivel 3**: solo importa `core`, `auditoria`, `acceso`, `archivos`, `inicio`, `cargas` y `parametros` (siempre por su `servicio` público). Nunca importa `programacion` (mismo nivel 3) ni `consumos_medicos`, `cierre` o `liquidacion` (niveles 4–7) [LT 5.1], [LT 5.3].
2. Las especialidades médicas (`servicio_medico`) son un catálogo separado de `especialidad` de pacientes (S-12): nunca cruzar ni importar `programacion` para esto [SUP S-12].

**Reglas de negocio y base de datos**

3. **Un convenio por médico y mes:** `mes` se guarda siempre como el primer día del mes (`YYYY-MM-01`); duplicado responde **409 `ya_existe`** [MD 10], [API 10].
4. **Separación de permisos (fuente confiable vs escritura manual):**
   - Cargar Excel (`POST /cargas` con `tipo = convenios`) lo hace **cualquier usuario de Docencia** (`convenios.cargar`).
   - Crear, editar y terminar convenios por formulario exige **`convenios.editar`** (solo **líder de Docencia**) y `motivo` obligatorio.
   - Agregar o editar festivos exige **`festivos.editar`** (solo **líder de Docencia**) y `motivo` obligatorio [API 10], [DT «Roles y líderes»].
5. **Sumatoria de cupos y fechas especiales (S-01, S-02, S-03):**
   - `cupo_comida` son los cupos en **días hábiles** (lunes a viernes no festivos según `festivo`).
   - `fecha_especial` son sábados, domingos y festivos con almuerzo (S-02), **adicionales** al cupo de días hábiles (S-01).
   - El lector identifica cada columna de fecha solo por el **número del día** en la fila 3 dentro del mes elegido (S-03).
6. **Modo `novedades` vs `reemplazar` (S-05):**
   - `novedades`: una columna ausente en el archivo (como `Servicio` en el formato de novedades) conserva su valor anterior; una celda vacía en una columna presente deja el valor en 0 o vacío.
   - `reemplazar`: los convenios `vigente` del mes que no aparecen en el archivo pasan a `terminado` al aplicar la carga.
7. **Documento del médico como texto:** nunca convertir el número de documento a entero/flotante al leer Excel (evitar notación científica o pérdida de ceros) [MD 10.1], [API 10].
8. **Todo cambio queda registrado:** cada creación, edición, terminación (por formulario o por Excel) inserta en `cambio_convenio` (con `origen`, `antes`, `despues`, `motivo`/`fila_carga_id`), en `bitacora` (con valores `antes`/`despues` reales), y publica el evento `convenio_actualizado` (solo identificadores, `mes` y `fecha` ISO: `convenio_id`, `medico_id`, `mes`=`YYYY-MM`, `fecha`=`YYYY-MM-01` en convenios; `mes`=`YYYY-MM`, `fecha`=`YYYY-MM-DD`, `es_festivo: true` en festivos; nunca nombre ni documento) [MD 10], [API 17], [LT 11.5].
9. **Nunca `DELETE` en entidades de negocio:** terminar un convenio solo cambia `estado = 'terminado'`, deshabilitar un festivo marca `activo = false`, y `cupo_comida` pone `cantidad = 0`. Excepción de tabla pivote (mismo criterio que `usuario_permiso` en P1): `fecha_especial` permite `DELETE` en `sgda_app` con trazabilidad completa en `cambio_convenio` y `bitacora` [LT 9.1].
10. `POST /convenios`, `POST /convenios/{id}/terminar` y `POST /festivos` exigen `Idempotency-Key`; `PATCH /convenios/{id}` exige `version` (409 `cambio_concurrente`) [API 1.6].
11. Supuestos S-01 a S-07 y S-12 implementados configurables en `dominio.py`/`lector.py` con su prueba numerada `test_sNN_…` [LT 13.7].

**Interfaz (frontend)**

12. Todo vive en `frontend/src/features/convenios/`, usando exclusivamente los componentes de F1 y los componentes compartidos de cargas de B2.
13. La lista de convenios se construye una sola vez (`ListaConvenios`) configurable por rol: Docencia ve acciones de carga y (si es líder) nuevo/editar/terminar; Hotelería solo consulta en **Médicos y convenios** [PLAN «Trabajo repetido entre roles»].

**Forma de trabajo**

14. Rama del paquete `paquete/p6`; ramas de tarea `p6/<slug>` sacadas siempre de `paquete/p6`. Commits `tipo(convenios): descripción` en español [CLAUDE.md].

---

## 3. Decisiones que el agente no toma solo

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | `GET /convenios?mes=` y `GET /convenios/{id}` muestran «comidas usadas por comida» [API 10], pero `comida_medico` pertenece a `consumos_medicos` (P7, nivel 4), superior a `convenios` (nivel 3) | Exponer en `convenios.servicio` un gancho `registrar_proveedor_uso_comidas(fn)` que P7 registrará al importarse; mientras P7 no exista, devolver `0` por franja sin romper `import-linter` | T1 |
| D2 | Al cambiar un festivo (`POST /festivos`, `/deshabilitar`) o editar un convenio de un mes que traslape un periodo `aprobado`, ¿se bloquea con 409 `periodo_aprobado`? | **Acordado:** validar con `parametros.servicio.validar_fecha_no_en_periodo_aprobado` el rango completo del mes (inicio, mitad y fin de mes para cubrir periodos mensuales/quincenales) en convenios y la `fecha` exacta (`AAAA-MM-DD`) en festivos → **409 `periodo_aprobado`** [API 1.10] | T2 |
| D3 | En `POST /festivos`, ¿se permite eliminar un festivo si fue ingresado por error? | **Acordado:** columna `activo` (`BOOLEAN NOT NULL DEFAULT TRUE`, migración `e5f8c4d6a032`) con `fecha` inmutable y sin `DELETE` [LT 9.1]: `POST /festivos` crea, reactiva o corrige nombre (no-op sin duplicar bitácora/evento si no cambia); `POST /festivos/{fecha}/deshabilitar` marca `activo = false` y rechaza con **409 `operacion_no_permitida`** si existen convenios vigentes usando esa fecha especial | T2 |

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

**Hacer**
- Leer las secciones de la tabla 0.3, `backend/README.md`, `frontend/README.md` y `backend/sgda/modulos/convenios/modelos.py`.
- Revisar los contratos publicados por B2 (`cargas.servicio`) y P2 (`parametros.servicio`).
- Confirmar las decisiones D1–D3 de la sección 3 con quien supervisa.

**Aceptación**
- Rama `paquete/p6` creada a partir de la base integrada y D1–D3 acordadas.

---

### T1 · Dominio de convenios, consultas y catálogos (`GET /convenios*`, `/servicios-medicos`, `/festivos`)

**Hacer** [API 10], [MD 10]:
- Crear `backend/sgda/modulos/convenios/dominio.py`:
  - Normalización de `mes` (`AAAA-MM` → `DATE` día 1), normalización de `nombre_completo` (mayúsculas sin espacios sobrantes) y `servicio_medico` (sin tildes para `nombre_normalizado`).
  - `es_dia_habil(fecha, festivos_del_anio)` (lunes a viernes que no está en `festivos`).
  - Validación de `fecha_especial` (debe pertenecer al `mes` del convenio y ser sábado, domingo o festivo, o advertir/validar según S-01–S-03).
  - Deducción del mes sugerido desde el nombre de archivo o de hoja («JUNIO 2026», «Marzo 2026», S-04).
- Crear `repositorio.py`, `esquemas.py`, `servicio.py` y `api.py` con:
  - `GET /convenios?mes=` (`docencia`, `hoteleria`; `mes` obligatorio, lista blanca de filtros `estado`, `servicio_medico_id`, `tipo_menu`, `q`, paginado; enriquece uso de comidas vía gancho D1; resuelve `franja_nombre` por `franja_id` vía `parametros.servicio.obtener_franjas_por_ids` y franjas válidas por rango del mes vía `parametros.servicio.obtener_franjas_activas_en_rango`).
  - `GET /convenios/{id}` (`docencia`, `hoteleria`; incluye cupos, uso, fechas especiales e historial `cambio_convenio`).
  - `GET /convenios/cambios` (`docencia`; filtros `desde`, `hasta`, `mes`, `cambio`, `origen`, `q`, paginado).
  - `GET /servicios-medicos` y `GET /festivos?anio=` (`docencia`, `hoteleria`).
  - Verificar con `EXPLAIN` las consultas sobre `convenio (mes, estado)`, `fecha_especial (fecha)` y `cambio_convenio (convenio_id, en)`.

**Aceptación**
- Pruebas unitarias de `dominio.py` (`test_s01_…`, `test_s02_…`, `test_s04_…`) y pruebas contra MySQL 8 (filtros válidos, filtro desconocido → 400, sin permiso → 403, `EXPLAIN` en el PR).

---

### T2 · Escrituras por formulario y calendario de festivos (`POST/PATCH /convenios`, `/terminar`, `POST /festivos`)

**Hacer** [API 10], [API 17], [MD 10]:
- `POST /convenios` (`convenios.editar`, `Idempotency-Key`, `motivo`): valida periodo no aprobado (D2), busca o crea `medico` (documento como texto) y `servicio_medico`, valida unicidad `(medico_id, mes)` → 409 `ya_existe`, inserta `convenio`, `cupo_comida` (validando franjas de médicos contra `parametros`), `fecha_especial`, `cambio_convenio` (`origen = 'formulario'`, `cambio = 'creado'`), bitácora y publica evento `convenio_actualizado`.
- `PATCH /convenios/{id}` (`convenios.editar`, `version` → 409 `cambio_concurrente`, `motivo`): actualiza cupos, fechas especiales, `tipo_menu`, `servicio_medico_id` u `observaciones`, registra `cambio_convenio` con `antes`/`despues` y publica `convenio_actualizado`.
- `POST /convenios/{id}/terminar` (`convenios.editar`, `Idempotency-Key`, `motivo`): bloquea con `FOR UPDATE`, pasa `estado = 'terminado'`, registra `cambio_convenio` (`terminado`), bitácora y publica `convenio_actualizado`.
- `POST /festivos` (`festivos.editar`, `Idempotency-Key`, `motivo`): valida D2, crea/reactiva o corrige nombre del festivo en fecha fija (D3; no-op si ya está activo con el mismo nombre), registra bitácora y publica `convenio_actualizado`.
- `POST /festivos/{fecha}/deshabilitar` (`festivos.editar`, `Idempotency-Key`, `motivo`): valida D2 y que no haya convenios vigentes con esa `fecha_especial` (409 `operacion_no_permitida`), marca `activo = false` sin `DELETE`, registra bitácora y publica `convenio_actualizado`.

**Aceptación**
- Pruebas contra MySQL 8: usuario `docencia` general intentando crear/editar/terminar/agregar festivo → 403; líder de Docencia sí puede; duplicado médico+mes → 409 `ya_existe`; concurrencia `version` → 409 `cambio_concurrente`; evento `convenio_actualizado` en `evento_pendiente` sin datos personales.

---

### T3 · Lector de los dos Excel de Docencia (`convenios/lector.py`)

**Hacer** [API 5], [API 10], [MD 10.1], [LT 5.4], [SUP S-02–S-05]:
- Crear `backend/sgda/modulos/convenios/lector.py` con `LectorConvenios` (`tipo = "convenios"`) registrado en `cargas.registrar_lector`:
  - Leer filas 1–3 con celdas combinadas y mapear columnas por encabezado normalizado (sin tildes ni espacios sobrantes, incluyendo «Típo de Menú»); ignorar «No.»; leer documento siempre como texto; mapear el alias obligatorio **«Cena» (Excel) ↔ «Comida» (franja médica en P2)** para no perder cupos de cena.
  - Detectar columnas de «Fechas Sábados y Domingos Turnos Diurnos» por número de día en fila 3 (S-03); «SI» → `fecha_especial` para la franja `Almuerzo` de médicos (S-02).
  - Validar cada fila (documento vacío, documento duplicado en el mismo archivo, cantidad no numérica/negativa, día inexistente en el mes, tipo de menú distinto de Normal/Vegetariano) y clasificar `resultado` en `nuevo`, `modificado`, `sin_cambios` o error.
  - En `resumen(...)`, reportar conteos (`nuevos`, `modificados`, `sin_cambios`, `a_terminar` si `modo == 'reemplazar'`).
  - En `aplicar(db, fila_carga)` (y cierre de carga en modo `reemplazar`): bloquear el convenio existente con `FOR UPDATE`, respetar S-05 (columna ausente conserva valor anterior; celda vacía en columna presente limpia/deja 0 según `CELDA_VACIA_EN_COLUMNA_PRESENTE_LIMPIA_VALOR`), reconstruir los médicos vistos desde BD sin mantener estado en memoria RAM entre lotes (trabajo reanudable/multi-worker) para terminar convenios ausentes en modo `reemplazar`, escribir `cambio_convenio` (`origen = 'excel'`, `fila_carga_id`), registrar en `bitacora` y publicar `convenio_actualizado`.

**Aceptación**
- Pruebas con archivos `.xlsx` sintéticos de ambos formatos («Listado del mes» y «Novedad del mes») integrados con el flujo de B2: `test_s02_…`, `test_s03_…`, `test_s05_…`, modo `novedades` conserva `Servicio`, modo `reemplazar` termina convenios ausentes, documento leído como texto sin perder ceros.

---

### T4 · Servicios internos para P7, resumen de Inicio Docencia y semillas

**Hacer** [LT 5.1], [LT 13.6], [API 4], [SUP S-07]:
- Exponer en `convenios/servicio.py` las funciones públicas de la sección 6 para P7 (`obtener_convenio_mes`, `es_dia_habil`, `buscar_medico_por_documento`, `registrar_proveedor_uso_comidas`).
- Crear `backend/sgda/modulos/convenios/resumen.py` registrando el resumen de `docencia` en `inicio.registrar_resumen`.
- Crear `backend/sgda/semillas/convenios.py` (idempotente, integrado en `python -m sgda.semillas --grupo convenios|todo`):
  - Festivos oficiales de Colombia 2026 y 2027 (S-07).
  - Especialidades médicas (`servicio_medico`) y convenios sintéticos del mes del prototipo (incluyendo uno vigente normal, uno vegetariano, uno con fechas especiales y uno `terminado` para desbloquear pruebas de P7).

**Aceptación**
- `python -m sgda.semillas --grupo convenios` corrido dos veces no duplica nada; `GET /festivos?anio=2026` devuelve los festivos oficiales; `GET /panel` como `cmendez` devuelve el resumen de Docencia.

---

### T5 · Frontend: Convenios del mes, Médicos y convenios, y Detalle/Edición

**Hacer** en `frontend/src/features/convenios/` siguiendo `convenios-mes.md`, `medicos-y-convenios.md` y `detalle-editar-convenio.md`:
- Hooks de TanStack Query en `api.js` para todo [API 10].
- `ListaConvenios` (componente compartido): selector de mes, filtros (`estado`, `servicio_medico_id`, `tipo_menu`, `q`), columnas de cupos/uso y fechas especiales. Montado en `/docencia/convenios` (con botón «Cargar Excel» para `convenios.cargar` y «Nuevo convenio» para `convenios.editar`) y en `/hoteleria/medicos-convenios` (solo lectura).
- `DetalleEditarConvenioPage`: muestra cupos, uso, fechas especiales e historial; para el líder de Docencia permite crear, editar (con `version`, `motivo` y `SalirSinGuardar`) y «Terminar convenio» (`DialogoConfirmacion` con `motivo`).

**Aceptación**
- Pruebas Vitest + MSW para Docencia general, Docencia líder y Hotelería (verificando que solo el líder ve crear/editar/terminar); `axe` en verde en 1440 y 390 px.

---

### T6 · Frontend: Cargar Excel de convenios, Calendario de festivos e Historial

**Hacer** siguiendo `cargar-excel-convenios.md`, `calendario-festivos.md` y `historial-convenios.md`:
- `CargarExcelConveniosPage`: reutiliza `FormularioCarga` y `PanelRevisarCarga` de B2 con selector de `mes` (prellenado automáticamente al seleccionar el archivo con el nombre de archivo/hoja, S-04) y selector de `modo` (`novedades` por defecto / `reemplazar`, mostrando en el diálogo de confirmación cuántos convenios vigentes del mes pasarán a `terminado`). En el callback `alAplicada` de `PanelRevisarCarga`, debe invalidar `['convenios']` y `['servicios-medicos']` en TanStack Query antes de navegar a `/docencia/convenios`.
- `CalendarioFestivosPage`: lista por año de `GET /festivos?anio=`; botón «Agregar festivo» / editar nombre visible solo para líder de Docencia (`festivos.editar`) con `motivo`.
- `HistorialConveniosPage`: tabla filtrable de `GET /convenios/cambios`.
- Registrar rutas en `src/rutas/` con `<ConPermiso>`.

**Aceptación**
- Pruebas Vitest + MSW cubriendo sugerencia automática de mes (S-04), carga en modo `novedades` y `reemplazar`, festivos e historial; `npm run lint`, `npm test`, `npm run build` y `axe` en verde en 1440 y 390 px.

---

## 5. Permisos que usa P6

| Permiso | Roles | Reservado al líder | Uso en P6 |
|---|---|---|---|
| `convenios.cargar` | `docencia` | No | Subir/revisar/aplicar `POST /cargas` (`tipo = convenios`), consultar `GET /convenios*` y `GET /festivos` |
| `convenios.editar` | `docencia_lider` | Sí | `POST /convenios`, `PATCH /convenios/{id}`, `POST /convenios/{id}/terminar` |
| `festivos.editar` | `docencia_lider` | Sí | `POST /festivos` |

*(Hotelería accede en solo lectura a `GET /convenios*`, `GET /servicios-medicos` y `GET /festivos` según [API 10].)*

---

## 6. Lo que P6 publica para los demás (contrato interno)

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `convenios.servicio` | `obtener_convenio_mes`, `es_dia_habil`, `buscar_medico_por_documento` | Evaluación de estado frente al convenio en P7 (`consumos_medicos`) |
| `convenios.servicio` | `registrar_proveedor_uso_comidas` | Permite a P7 inyectar el conteo de comidas usadas en `GET /convenios` sin violar niveles (D1) |
| `frontend/src/features/convenios/` | `ListaConvenios`, hooks de `api.js` | Reutilización en **Médicos y convenios** de Hotelería y selectores de P7 |

---

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | La ficha `docs/prototipo/p6/cargar-excel-convenios.md` cita `POST /api/v1/convenios/cargar (API 8)` | Manda [API 5] y [API 10]: la subida usa `POST /api/v1/cargas` con `tipo = convenios`, `mes` y `modo` |
| 7.2 | [PLAN «Detalle de cada paquete», fila P6] menciona tablas antiguas `TIPO_CONVENIO`, `DERECHO_COMIDA` y ruta `/tipos-convenio` | Superado por decisión del cliente (29 nov) y [MD 10] / [API 10]: las tablas vigentes son `medico`, `servicio_medico`, `convenio`, `cupo_comida`, `fecha_especial`, `festivo` y `cambio_convenio`, y las rutas son `/servicios-medicos` y `/festivos` |
| 7.3 | [CF] describe convenios con tipo, servicio y vigencia multi-mes | Superado por [DT «Convenios y médicos»] y [FC «Docencia»]: convenio = médico + mes |

---

## 8. Definición de terminado de P6

- [ ] Todos los endpoints de [API 10] implementados y probados contra MySQL 8 (incluidos 400, 403, 409 `ya_existe`, `cambio_concurrente`, `periodo_aprobado`).
- [ ] Lector de Excel registrado en B2 soporta «Listado del mes» y «Novedad del mes» en modos `novedades` y `reemplazar`, con pruebas `test_s01_…` a `test_s07_…` y `test_s12_…`.
- [ ] Evento `convenio_actualizado` publicado en formulario, Excel y cambio de festivo, sin datos personales.
- [ ] Semillas de festivos de Colombia (2026–2027) y convenios sintéticos idempotentes listas para desbloquear a P7.
- [ ] Las 6 fichas de `docs/prototipo/p6/` implementadas en frontend (con `ListaConvenios` compartida entre Docencia y Hotelería) en 1440 y 390 px, con Vitest + MSW + `axe` en verde.
- [ ] `lint-imports`, `pytest`, `ruff`, `npm run lint`, `npm test` y `npm run build` en verde; `docs/sprints/` actualizado.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete P6 (módulo `convenios` en backend, lector de los dos Excel de Docencia sobre B2, semillas de festivos/convenios y pantallas de Docencia + consulta de Hotelería en frontend) del SGDA siguiendo `docs/guias/paquetes/p6-convenios.md`. Lee primero la guía completa, las secciones marcadas «Leer antes de empezar» en su tabla 0.3 y `backend/sgda/modulos/convenios/modelos.py`. Recuerda: convenio = médico + mes (no hay tipos de convenio ni vigencias multi-mes), el documento del médico se lee siempre como texto, y toda escritura por formulario o festivo es exclusiva del líder de Docencia con `motivo`. Trabaja una tarea a la vez, en orden, empezando por T0. Ahora haz T0 y dime qué decisiones de la sección 3 necesitas que te responda.

# Guía de implementación · P3 · Programación de dietas

Ubicación en el repositorio: `docs/guias/paquetes/p3-programacion-de-dietas.md`. Versión 1.0 · 1 dic 2026.
Paquete P3 del plan de construcción del MVP (8 puntos, fase 1 · desde el día 3, persona C). Requisitos: RF-01, RF-02 (publicar), RF-03, RNF-07, RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, con qué restricciones y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar».
2. Trabaja **una tarea a la vez** (sección 4), en el orden dado. P3 es el paquete más grande del MVP (8 puntos): divide cada tarea en pull requests pequeños (idealmente menos de 400 líneas) con sus pruebas.
3. Antes de cada tarea, vuelve a leer las secciones citadas en ella y, para tareas de frontend, la ficha en `docs/prototipo/p3/` (más `docs/prototipo/p2/configuracion-prioridad.md`) y su nodo en Figma. Si un detalle no está en esta guía, **la fuente manda**; si la fuente tampoco lo dice, no inventes una regla de negocio: detente y pregunta (sección 3).
4. **Cuidado estricto con datos de salud (Ley 1581):** nunca guardar diagnósticos (`COD DIAG`, `DIAGNOSTICO`), nunca exponer `dieta_texto`, `observaciones_texto` ni `restricciones` al rol `hoteleria`, y usar únicamente datos sintéticos en pruebas, semillas y ejemplos.
5. Cuando dos documentos se contradigan, aplica la sección 7 («Inconsistencias conocidas»). Si encuentras una contradicción nueva, anótala en el pull request.
6. Al terminar cada tarea, entrega en el pull request: qué hiciste, cómo probarlo, capturas en 1440 y 390 px si toca frontend, qué quedó pendiente y qué decisiones tomaste (con la fuente).

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15] más los criterios de aceptación de la tarea.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita.
- P3 es dueño de `programacion` (nivel 3) y desbloquea directamente a **P4** (`peticiones`), **P5** (`envios`), **P8** (contingencia `pc01`) y **P9** (`cierre`). Prioriza las tareas de backend, lectores y semillas (T1–T6) para publicar pronto los servicios internos de la sección 6.

### 0.3 Documentos fuente

Abreviaturas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API v2.6.1; **[MD n]** modelo de datos v1.6.1; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[PROTO]** kit del prototipo; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | Leer antes de empezar |
|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | 4, 5.1–5.4, 6, 7.2–7.4, 8, 9.4, 11.3–11.6, 12, 13, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | 1 completa, 5 (reglas de censo y listas de Dinámica), 7 completa, 12.1 (versiones tardías), 16, 17 |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | 1, 2.3, 2.3.1, 2.4, 2.4.1, 2.9, 7 completa (las 15 tablas de `programacion`) |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | «Censo y alcance», «Programación y cortes», «Prioridad», «Datos de salud» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | S-09, S-10, S-11, S-12, S-13, S-18, S-19, S-21, S-28 a S-37 |
| PROTO | Fichas de pantalla P3 | `docs/prototipo/p3/` y `docs/prototipo/p2/configuracion-prioridad.md` | `README.md` y cada ficha antes de su tarea de frontend |
| CF/CM/FC | Diseño | `docs/prototipo/convenciones-figma.md`, `convenciones-movil.md`, `figma-cambios-29nov.md` | «Nutrición», «Prioridad», «Equivalencias», «Ficha del paciente» |
| PLAN | Plan de construcción | `docs/plan-construccion-mvp.md` | Fila P3; «Trabajo repetido entre roles»; «Reglas para trabajar en paralelo» |

Orden de autoridad: respuestas del cliente y supuestos (DT, SUP) → MD → API → Figma con FC → CF y CM → LT → PLAN.

---

## 1. Qué entrega P3 y qué no

### 1.1 Entrega

| Pieza | Detalle | Fuente |
|---|---|---|
| Catálogos, prioridad y equivalencias (backend) | `GET /servicios`, `GET/POST/PATCH /criterios-prioridad`, `POST /criterios-prioridad/orden`, `PATCH /secciones/{id}` (líder de Nutrición, `cambio_prioridad`), `GET/POST/PATCH /equivalencias` | [API 7], [MD 7] |
| Lectores registrados en B2 (`programacion/lector.py`) | Lectores de **censo** (`censo_hospitalizacion`, `censo_urgencias`) con totales de control y descarte de columnas clínicas sensibles, y de **listas de Dinámica** (`dinamica_hospitalizacion`, `dinamica_urgencias`) con combinaciones, mayor costo vigente, equivalencias, adicionales en observaciones y cruce con censo | [API 5], [MD 2.3.1], [MD 2.4.1], [LT 5.4], [SUP S-09–S-11, S-28–S-37] |
| Versiones, publicación, retiro y corte (backend) | `GET /programacion/hoy`, `GET /versiones-programacion/borrador`, `POST /versiones-programacion/{id}/publicar`, `POST /versiones-programacion/{id}/retirar`, `GET /versiones-programacion`, `GET /versiones-programacion/{id}`, `POST /versiones-programacion/{id}/vista`, tarea programada `marcar_versiones_definitivas` (TP-04) y soporte de versiones tardías (`en_revision`) | [API 7], [API 12.1], [API 17], [MD 7], `docs/tareas-pendientes.md` |
| Consulta de dietas, cancelación y pacientes (backend) | `GET /programacion`, `GET /dietas-programadas`, `GET /dietas-programadas/{id}` (filtrando datos clínicos para `hoteleria`), `POST /dietas-programadas/{id}/cancelar` (permiso `dietas.cancelar` por usuario), `GET /pacientes`, `GET /pacientes/{id}`, `GET /pacientes/{id}/consumos` | [API 7], [MD 7], [SUP S-13] |
| Servicios públicos de `programacion` | Contrato interno para P4 (`peticiones`: reemplazar dieta/cancelar observaciones), P5 (`envios`: marcar enviadas/no elaborada/no entregada), P8 (`pc01`: crear dietas de contingencia), B2 (`registrar_verificador_corte`) y `inicio` (resumen de Nutrición) | [LT 5.1], [LT 6], [API 4] |
| Semillas de programación | `backend/sgda/semillas/programacion.py`: áreas (`hospitalizacion`, `urgencias`), 5 criterios de prioridad, equivalencias iniciales (prefijos de franja y dietas/derivaciones del contrato) y una versión/censo semilla sintético para P4 y P5 | [LT 13.6], [MD 7], [PLAN «Reglas» 4] |
| Pantallas de Nutrición y consultas compartidas (frontend) | `frontend/src/features/programacion/`: Inicio · Programación de hoy, Revisar y publicar (Inconsistencias y Comparación con censo integrando B2), Versiones publicadas y Versión publicada, Equivalencias de textos, **Configuración · Prioridad** (líder), y los componentes compartidos `ConsultaDietas` (3 roles), `DetalleDieta` (con hueco para acciones de P4/P5) y `FichaPaciente` (Nutrición y Enfermería) | [PROTO `p3/`], [PROTO `p2/configuracion-prioridad.md`], [PLAN «Trabajo repetido»] |
| Pruebas | Suite backend contra MySQL 8 (incluidas pruebas numeradas `test_s09_…` a `test_s37_…`, concurrencia en publicar/retirar/cancelar y filtro de privacidad para `hoteleria`) y suite frontend Vitest + MSW + `axe` | [LT 13.2] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Flujo genérico de subida/revisión de archivos (`POST /cargas`, `GET /cargas*`, `PATCH /observaciones`) | **B2** (`cargas`; P3 solo registra sus lectores) | [LT 5.1], [API 5] |
| Parámetros del contrato, catálogo de dietas/costos, franjas y reglas de corte | **P2** (`parametros`; P3 los consulta por su servicio) | [LT 5.1], [API 6] |
| Peticiones extra (crear/editar/cancelar peticiones desde Detalle de la dieta) | **P4** (`peticiones`; P3 expone el componente `DetalleDieta` y el servicio para reemplazar una dieta) | [PLAN «Trabajo repetido»], [API 8] |
| Confirmar envíos y marcar no elaborada / no entregada | **P5** (`envios`; P3 expone las funciones en `programacion.servicio` para que P5 actualice en la misma transacción) | [LT 6], [API 9] |
| Exportación PDF/Excel `GET /programacion/exportar` y `GET /dietas-programadas/exportar` | **P11** (P3 deja lista la consulta ordenada por servicio, sección y prioridad) | [PLAN «Reglas» 1], [API 1.8] |
| Rótulos de dietas para imprimir (SH-01) y columna «Espacio Servicio de Alimentos» (S-35) | Fuera del MVP | [SUP SH-01, S-35] |

### 1.3 Quién depende de P3

- **P4 (`peticiones`)** necesita pacientes, ubicación actual, versiones vigentes y el servicio para reemplazar una dieta cuando llega una petición de cambio de dieta.
- **P5 (`envios`)** necesita la versión definitiva al corte, la consulta agrupada por sección/prioridad y el servicio para marcar dietas y observaciones como enviadas o no elaboradas/entregadas en la misma transacción.
- **P8 (`cierre` / contingencia `pc01`)** necesita crear dietas de contingencia a través del servicio de `programacion`.
- **P9 (`cierre`)** y **P10 (`liquidacion`)** consumen `dieta_programada` y `observacion_dieta`.

---

## 2. Restricciones que no se negocian

**Arquitectura**

1. `programacion` es **nivel 3**: solo importa `core`, `auditoria`, `acceso`, `archivos`, `inicio`, `cargas` y `parametros` (siempre por su `servicio` público). Nunca importa `convenios` (mismo nivel 3) ni `peticiones`, `envios`, `cierre`, `liquidacion` o `reportes` (niveles 4–7) [LT 5.1], [LT 5.3].
2. Las funciones públicas que llamarán P4, P5 y P8 (`reemplazar_por_peticion`, `marcar_enviadas`, `marcar_entrega`, `crear_dieta_contingencia`) **no abren transacción propia**: corren dentro de la transacción del módulo que las llama [LT 7.2], [LT 14].

**Privacidad y datos de salud (Ley 1581)**

3. **Nunca guardar diagnósticos ni columnas militares/clínicas prohibidas:** al leer el censo, descartar `CAT`, `GRAD`, `FUERZA`, `DIAS`, `COD DIAG` y `DIAGNOSTICO` antes de escribir en `fila_carga.datos_originales` y en `registro_censo` [MD 5 `fila_carga`], [API 5].
4. **Hotelería no ve texto clínico:** `GET /dietas-programadas` y `GET /dietas-programadas/{id}` omiten `dieta_texto`, `observaciones_texto` y `restricciones` cuando el usuario es `hoteleria` [API 7], `docs/contexto-sgda.md`.
5. **Nunca datos personales** (nombre, historia clínica, cama) en URLs, logs, `evento_pendiente` ni `payload` de `trabajo` [LT 11.5], [LT 11.6].

**Reglas de negocio y concurrencia**

6. **Una sola versión `vigente` o `definitiva` por `(fecha, franja_id)`** [MD 7]. Publicar, retirar y marcar definitiva bloquean con `FOR UPDATE` (orden fijo: periodo → versión → registros) y validan corte/estado dentro del bloqueo [LT 7.4].
7. **Combinaciones de dietas (S-31, S-19):** reconocer nombres más largos primero (catálogo, códigos y `equivalencia_texto` de tipo `dieta`/`derivacion`); cobrar siempre la dieta de **mayor costo vigente** en esa franja (`parametros.obtener_costo_vigente`; si empatan, la primera). Guardar `dieta_texto` original y `dietas_reconocidas`.
8. **Nada vía oral (S-33):** `menu_dieta.sin_servicio = True` no se confirma ni se cobra; sus adicionales en `observacion_dieta` sí se envían y cobran.
9. **Cancelar dieta (S-13):** exige el permiso otorgable por usuario `dietas.cancelar` (nunca asignado a un rol); solo antes del corte (`409 edicion_vencida`) y si no está enviada ni marcada (`409 ya_enviado`); cancela sus `observacion_dieta`, **no** cancela las `peticion_extra` del paciente.
10. **Censo (S-11):** si las cantidades por sección o el total final de «CANTIDAD PACIENTES» no cuadran con lo leído, la carga queda **`rechazada`** completa con el conteo esperado vs leído.
11. **Prioridad:** los cambios en `criterio_prioridad` y `seccion` solo afectan lo que se crea desde ese momento (nunca recalculan dietas ya creadas); las edades de los criterios semilla (`ninos`, `adultos_mayores`) no son editables; todo cambio queda en `cambio_prioridad` con `motivo` y en `bitacora` [API 7], [MD 7].
12. Todos los `POST` de acciones (`/publicar`, `/retirar`, `/cancelar`, `/vista`, `/equivalencias`, `/criterios-prioridad`, `/criterios-prioridad/orden`) exigen `Idempotency-Key`; los `PATCH` exigen `version` (409 `cambio_concurrente`) [API 1.6].
13. Cada supuesto (S-09 a S-13, S-18, S-19, S-21, S-28 a S-37) se implementa fácil de cambiar en `dominio.py` o `lector.py` con su prueba numerada `test_sNN_…` [LT 13.7].

**Interfaz (frontend)**

14. Todo vive en `frontend/src/features/programacion/`, usando exclusivamente los componentes y tokens de F1 y los componentes compartidos de cargas de B2.
15. Las pantallas compartidas (`ConsultaDietas`, `DetalleDieta`, `FichaPaciente`) se construyen una sola vez configurables por rol (alcance, columnas y acciones) [PLAN «Trabajo repetido entre roles»].

**Forma de trabajo**

16. Rama del paquete `paquete/p3`; ramas de tarea `p3/<slug>` sacadas siempre de `paquete/p3`. Commits `tipo(programacion): descripción` en español [CLAUDE.md].

---

## 3. Decisiones que el agente no toma solo

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | `GET /programacion` y `GET /dietas-programadas/{id}` muestran peticiones y estado de envío de cada dieta, pero `peticiones` (nivel 4) y `envios` (nivel 5) son de niveles superiores a `programacion` (nivel 3) | Exponer un gancho de lectura opcional en `programacion` (`registrar_enriquecedor_peticiones`, `registrar_enriquecedor_envios`) o devolver `peticiones: []` y `envio: {id: dieta.envio_id}` hasta que P4/P5 registren su proveedor, respetando `import-linter` sin importar niveles superiores | T6 |
| D2 | En `GET /pacientes/{id}/consumos`, el historial incluye dietas y peticiones del paciente (y `peticiones` es nivel 4) | Mismo patrón que D1: `programacion` devuelve las dietas y observaciones, y permite a P4 registrar un proveedor de peticiones del paciente (`registrar_proveedor_consumos_peticiones`) | T6 |
| D3 | En la lista de Dinámica (S-28), aún no tenemos un archivo `.xlsx` real exportado de Dinámica, solo fotos de la lista impresa | Implementar el lector en `lector.py` para la estructura de bloques documentada en [MD 2.3.1] y [API 5] con archivos de muestra sintéticos en `backend/pruebas/programacion/muestras/`, dejando el parseo de bloques aislado para ajustarlo en minutos cuando llegue el archivo real | T3 |
| D4 | ¿Qué ocurre con `POST /versiones-programacion/{id}/publicar` si la versión tardía (`periodo.estado == 'en_revision'`) incluye una sección que ya tiene envíos confirmados? [API 12.1] | Verificar mediante gancho de `envios`/columna `envio_id` en dietas vigentes de esa fecha+franja+sección; si la sección ya tiene envíos, rechazar o marcar observación `seccion_ya_enviada` en la carga y no sobreescribir las secciones enviadas | T4 |

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

**Hacer**
- Leer las secciones de la tabla 0.3, `backend/README.md`, `frontend/README.md` y `backend/sgda/modulos/programacion/modelos.py`.
- Revisar los contratos publicados por B2 (`cargas.servicio`) y P2 (`parametros.servicio`).
- Confirmar las decisiones D1–D4 de la sección 3 con quien supervisa.

**Aceptación**
- Rama `paquete/p3` creada a partir de la base integrada y D1–D4 acordadas.

---

### T1 · Catálogos de ubicación, prioridad y equivalencias (`GET /servicios`, `/criterios-prioridad*`, `PATCH /secciones/{id}`, `/equivalencias*`)

**Hacer** [API 7], [MD 7]:
- Crear `backend/sgda/modulos/programacion/dominio.py` (normalización de texto sin tildes/espacios, deducción de piso desde código de sección S-10, asignación automática de criterio por patrón de nombre, cálculo de criterio de prioridad activo de menor orden por edad o sección).
- Crear `repositorio.py`, `esquemas.py`, `servicio.py` y `api.py` con:
  - `GET /servicios` (todos los autenticados: áreas, servicios/pisos y secciones con su prioridad).
  - `GET /criterios-prioridad` (todos), `POST /criterios-prioridad`, `PATCH /criterios-prioridad/{id}` (no permite editar edades de criterios tipo `edad`), `POST /criterios-prioridad/orden` y `PATCH /secciones/{id}` (todos con `prioridad.configurar` — líder de Nutrición, `motivo`, `version` en PATCH, registro en `cambio_prioridad` y `bitacora`).
  - `GET /equivalencias` (`nutricion`, filtros `tipo`, `activa`, `q`), `POST /equivalencias` y `PATCH /equivalencias/{id}` (`equivalencias.editar` — líder de Nutrición, `motivo`, `version`), validando vía `parametros.servicio` que `menu_dieta_id` exista, esté vigente y tenga `categoria == tipo` (`dieta` o `adicional`), y que `franja_id` corresponda a una franja activa aplicable a pacientes (`aplica_a in ("pacientes", "ambos")`).
  - Exponer `guardar_equivalencia_desde_carga(db, texto, menu_dieta_id, usuario_id)` para el gancho de B2 (`dieta_no_reconocida`): valida `menu_dieta_id` activo de categoría `dieta`, y si la equivalencia ya existe con `activa=False` o distinto `menu_dieta_id`, la bloquea con `FOR UPDATE`, la reactiva, actualiza `menu_dieta_id` y registra en bitácora.

**Aceptación**
- Pruebas unitarias de `dominio.py` (prioridad por edad vs sección, `asignada_a_mano`, S-10, S-34) y pruebas contra MySQL 8 (permisos líder vs general → 403, `version` → 409, `cambio_prioridad` registrado).

---

### T2 · Lector de censos (`censo_hospitalizacion`, `censo_urgencias`)

**Hacer** [API 5], [MD 2.4.1], [MD 7 `paciente`, `registro_censo`], [SUP S-09–S-12, S-18]:
- En `backend/sgda/modulos/programacion/lector.py`, implementar `LectorCenso` y registrarlo en `cargas.registrar_lector` para `censo_hospitalizacion` y `censo_urgencias`:
  - Leer encabezado (extraer `generado_en`), ubicar columnas por texto en celdas combinadas.
  - Reconocer secciones por código + nombre (`02C UCI POS QUIRURGICA`), crear/actualizar `servicio`, `seccion` (con patrón de prioridad si es nueva) y `cama`.
  - Validar «CANTIDAD PACIENTES» por sección y total final: si no cuadran → rechazar la carga completa con mensaje exacto (S-11).
  - Descartar `CAT`, `GRAD`, `FUERZA`, `DIAS`, `COD DIAG` y `DIAGNOSTICO` (nunca llegan a BD ni a `datos_originales`).
  - Leer `cama`, `numero_ingreso` e `historia_clinica` como texto (S-18), crear/actualizar `paciente`, `especialidad` y `registro_censo`, calculando `evento` (`ingreso`, `alta`, `traslado`, `sin_cambios`) frente al censo anterior de la misma área.

**Aceptación**
- Pruebas con archivos `.xls`/`.xlsx` sintéticos: censo válido carga secciones y eventos (`test_s09_…`, `test_s10_…`, `test_s18_…`), total descuadrado rechaza carga (`test_s11_…`), verificación explícita de que `DIAGNOSTICO` nunca aparece en `fila_carga.datos_originales`.

---

### T3 · Lector de listas de Dinámica (`dinamica_hospitalizacion`, `dinamica_urgencias`)

**Hacer** [API 5], [MD 2.3.1], [SUP S-19, S-21, S-28–S-37]:
- En `dominio.py`, implementar el reconocedor puro de:
  - Combinaciones de dietas (separadas por `/`, renglones, espacios o puntuación común `,`, `.`, `;`, `()`; nombres más largos primero; derivaciones no se cobran; selección de la dieta de **mayor costo vigente** vía `parametros.obtener_costo_vigente`; detección de `dieta_no_reconocida` con sugerencia por similitud; `aviso_nada_via_oral` si NVO viene combinada).
  - Partición de observaciones por prefijos de franja (`equivalencia_texto` tipo `franja`), conservación de la franja actual + generales, y detección de adicionales (`observacion_dieta`, cantidades, `sin_dieta` en onces S-36).
- En `lector.py`, implementar `LectorDinamica` (D3) y registrarlo para `dinamica_hospitalizacion` y `dinamica_urgencias`:
  - Reconocer bloques `TRIANGULO: <codigo> <nombre>`, múltiples bloques «Fecha / Dieta» por paciente (`registro` 1, 2… S-30), ignorar «Espacio Servicio de Alimentos» (S-35), guardar `area_servicio` (S-34).
  - Cruzar contra el censo más reciente del área generado antes del corte de la franja (S-29), sincronizando previamente los censos del área en estado `lista`/`publicada` desde `censo_de_referencia`: cama inexistente o nombre distinto → `diferencia_censo`; paciente del censo ausente en la lista → `diferencia_censo` (y conteo `camas_censo_faltantes` en `resumen`).
  - Conectar `al_corregir_observacion` (B2 D2) para que `guardar_equivalencia: true` inserte en `equivalencia_texto`.

**Aceptación**
- Pruebas unitarias puras + integración con B2 cubriendo `test_s19_…`, `test_s28_…` a `test_s37_…` (combinación cobra la más cara, NVO con adicional, varios registros del mismo paciente, onces por observación `sin_dieta`, `guardar_equivalencia`).

---

### T4 · Borrador, publicación, retiro y tarea programada de corte

**Hacer** [API 7], [API 12.1], [API 17], [MD 7 `version_programacion`, `version_carga`, `dieta_programada`, `observacion_dieta`]:
- `GET /programacion/hoy` (`nutricion`): estado por franja normal de hoy (cargas, inconsistencias, censo usado, borrador, versión vigente/definitiva, hora de corte).
- `GET /versiones-programacion/borrador?fecha=&franja_id=` (`nutricion`): arma el resumen del borrador desde cargas en `lista` y muestra diff (ingresos, altas, cambios de dieta) frente a la versión vigente.
- `POST /versiones-programacion/{id}/publicar` (`programacion.publicar`, `Idempotency-Key`):
  - Bloquea `periodo` (`FOR SHARE`, rechazando `cerrando` con `409 tarea_en_curso` y `aprobado` con `409 periodo_aprobado`) y luego las versiones involucradas en orden ascendente de `id` con `FOR UPDATE` [LT 7.4].
  - Valida que no haya observaciones abiertas en las cargas (`409 observaciones_abiertas`), que no haya pasado el corte (`409 corte_pasado`, salvo `periodo.estado == 'en_revision'` donde nace `definitiva` y `tardia` respetando D4), y concurrencia (`409 version_no_vigente`).
  - Copia dietas de secciones sin cambios desde la versión anterior, inserta las de las secciones nuevas con `prioridad_orden`, `criterio_prioridad_id`, `cambio` y `observacion_dieta`; marca la anterior `reemplazada` y las cargas `publicada` vía `cargas.servicio.marcar_publicadas`; publica `version_publicada` (y `datos_tardios_incluidos` si tardía).
- `POST /versiones-programacion/{id}/retirar` (`programacion.publicar`, `Idempotency-Key`, `motivo`): exige periodo abierto (`409 tarea_en_curso` si `cerrando`, `409 periodo_en_revision` si `en_revision`, `409 periodo_aprobado` si `aprobado`), bloquea versión y versión anterior en orden ascendente de `id`; solo versión vigente antes del corte; restaura la anterior a `vigente`; publica `version_retirada`.
- `GET /versiones-programacion`, `GET /versiones-programacion/{id}`, `POST /versiones-programacion/{id}/vista` (`contratista`).
- Registrar en `core.tareas` la tarea programada `marcar_versiones_definitivas` (TP-04) y en `cargas` el gancho `registrar_verificador_corte` (B2 D1).

**Aceptación**
- Pruebas contra MySQL 8: publicar parcial reemplaza solo las secciones de la carga; retirar restaura anterior; publicar tras el corte → 409 `corte_pasado`; tarea `marcar_versiones_definitivas` pasa a `definitiva` y publica `version_definitiva`; prueba de concurrencia con dos publicaciones simultáneas (una gana, otra 409 `version_no_vigente`).

---

### T5 · Consultas de programación/dietas, cancelación de dieta y ficha del paciente

**Hacer** [API 7], [API 16], [SUP S-13]:
- `GET /programacion?fecha=&franja_id=&servicio_id=&seccion_id=` (`contratista`, `enfermeria`, `nutricion`, `hoteleria`; filtros `prioritaria`, `con_cambios`, `con_extras`): programación vigente o definitiva agrupada por servicio y sección, ordenada por `prioridad_orden`. Para `contratista`, incluir `definitiva` y desde cuándo puede enviar.
- `GET /dietas-programadas` (paginado, lista blanca de filtros de [API 7], `EXPLAIN` verificado en índices de `dieta_programada`).
- `GET /dietas-programadas/{id}`: respuesta completa de [API 7], omitiendo `dieta_texto`, `observaciones_texto` y `restricciones` cuando el usuario es `hoteleria`.
- `POST /dietas-programadas/{id}/cancelar` (`exigir_permiso("dietas.cancelar")`, `Idempotency-Key`, `motivo`): exige periodo abierto (`409 tarea_en_curso` si `cerrando`, `409 periodo_en_revision` si `en_revision`, `409 periodo_aprobado` si `aprobado`) y bloquea versión y dieta en orden de `ORDEN_BLOQUEO` con `FOR UPDATE`; valida versión no definitiva (`409 edicion_vencida`) y dieta no enviada/marcada (`409 ya_enviado`); marca dieta y sus `observacion_dieta` como `cancelada` (deja intactas las peticiones, S-13), registra bitácora y publica `dieta_cancelada`.
- `GET /pacientes?q=`, `GET /pacientes/{id}`, `GET /pacientes/{id}/consumos` (`nutricion`, `enfermeria`; D2): si un paciente existente ya fue dado de alta (no figura en el último censo), `GET /pacientes/{id}` responde `200` con `activo_en_censo: false`, ubicación en `null` y sus `dietas_de_hoy`.

**Aceptación**
- Pruebas: `hoteleria` no recibe textos clínicos; cancelar sin `dietas.cancelar` → 403; cancelar tras corte → 409 `edicion_vencida`; cancelar ya enviada → 409 `ya_enviado`; `test_s13_…`; `EXPLAIN` documentado en el PR.

---

### T6 · Servicios internos para P4/P5/P8, resumen de Inicio y semillas de programación

**Hacer** [LT 5.1], [LT 6], [LT 13.6], [API 4]:
- Exponer en `programacion/servicio.py` las funciones públicas de la sección 6 (`reemplazar_dieta_por_peticion`, `marcar_enviadas`, `marcar_entrega`, `crear_dieta_contingencia`, `obtener_version_definitiva`) que corren dentro de la transacción del llamador.
- Crear `backend/sgda/modulos/programacion/resumen.py` registrando el resumen de `nutricion` en `inicio.registrar_resumen`.
- Crear `backend/sgda/semillas/programacion.py` (idempotente, integrado en `python -m sgda.semillas --grupo programacion|todo`): áreas, 5 criterios de prioridad, equivalencias base y datos semilla sintéticos (pisos, secciones, pacientes, censo y versión definitiva de almuerzo del prototipo para desbloquear a P4 y P5).

**Aceptación**
- `python -m sgda.semillas --grupo programacion` idempotente; `GET /panel` para `npardo` devuelve el resumen de Nutrición; pruebas unitarias de las funciones públicas para P4/P5/P8.

---

### T7 · Frontend: Nutrición (Programación de hoy, Revisar y publicar, Versiones, Equivalencias y Prioridad)

**Hacer** en `frontend/src/features/programacion/` siguiendo `docs/prototipo/p3/` y `docs/prototipo/p2/configuracion-prioridad.md`:
- Hooks de TanStack Query en `api.js` para todo [API 7].
- `ProgramacionHoyPage` (`programacion-hoy.md`), integrando `FormularioCarga` y `PanelRevisarCarga` de B2 para `inconsistencias.md` y `comparacion-censo.md`.
- Flujo «Revisar y publicar» (`versiones-publicadas.md`, `version-publicada.md`) con diálogos de Publicar y Retirar publicación (`motivo`).
- `EquivalenciasTextosPage` (`equivalencias-textos.md`) y `ConfiguracionPrioridadPage` (`docs/prototipo/p2/configuracion-prioridad.md`, reordenamiento + asignación de secciones, solo líder de Nutrición; `patron_nombre` sin comodines `%`/`_` se evalúa como subcadena).

**Aceptación**
- Pruebas Vitest + MSW para Nutrición general y Nutrición líder (verificando que solo el líder edita prioridad y equivalencias); `axe` en verde en 1440 y 390 px.

---

### T8 · Frontend: Consultas compartidas (Dietas del piso, Detalle de la dieta, Historial de dietas y Ficha del paciente)

**Hacer** siguiendo `dietas-piso.md`, `detalle-dieta.md`, `historial-dietas.md`, `ficha-paciente.md` y [PLAN «Trabajo repetido entre roles»]:
- Componentes reutilizables parametrizables por rol:
  - `ConsultaDietas`: montada en Historial de dietas (Nutrición, Enfermería, Hotelería) y lista para `Datos del periodo · Programación` (P8).
  - `DietasPisoPage`: vista por sección con prioridad y filtros (`prioritaria`, `con_cambios`, `con_extras`).
  - `DetalleDietaPage`: muestra información según rol (sin textos clínicos para Hotelería), botón «Cancelar dieta» visible solo con permiso `dietas.cancelar` y antes del corte, y slots/props de extensión para que P4 monte «Nueva petición extra» y P5 monte «No elaborada / No entregada».
  - `FichaPacientePage`: ficha y pestaña Historial de consumo para Nutrición y Enfermería.
- Registrar rutas en `src/rutas/` con `<ConPermiso>`.

**Aceptación**
- Pruebas Vitest + MSW verificando renderizado por rol (Nutrición con/sin `dietas.cancelar`, Enfermería, Hotelería sin datos clínicos), `npm run lint`, `npm test`, `npm run build` y `axe` en verde en 1440 y 390 px.

---

## 5. Permisos que usa P3

| Permiso | Roles | Reservado al líder | Otorgable por usuario | Uso en P3 |
|---|---|---|---|---|
| `dietas.consultar` | `nutricion`, `enfermeria`, `contratista`, `hoteleria` | No | No | `GET /programacion`, `GET /dietas-programadas*`, `GET /pacientes*` (solo `nutricion` y `enfermeria`) |
| `programacion.cargar` | `nutricion` | No | No | `GET /programacion/hoy`, borrador, cargas de Dinámica y censo |
| `programacion.publicar` | `nutricion` | No | No | Publicar y retirar versiones |
| `dietas.cancelar` | Ninguno por rol | No | **Sí** (`rol_base_permitido = nutricion`) | `POST /dietas-programadas/{id}/cancelar` |
| `prioridad.configurar` | `nutricion_lider` | Sí | No | `POST/PATCH /criterios-prioridad*`, `PATCH /secciones/{id}` |
| `equivalencias.editar` | `nutricion_lider` | Sí | No | `POST/PATCH /equivalencias*` |

---

## 6. Lo que P3 publica para los demás (contrato interno)

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `programacion.servicio` | `ubicacion_actual`, `prioridad_de`, `pacientes_que_coinciden`, `obtener_version_definitiva`, `obtener_dieta_para_peticion`, `reemplazar_dieta_por_peticion` | Integración síncrona con P4 (`peticiones`) en la misma transacción y filtro `q` |
| `programacion.servicio` | `marcar_enviadas`, `marcar_entrega` | Integración síncrona con P5 (`envios`) en la misma transacción |
| `programacion.servicio` | `crear_dieta_contingencia` | Integración con P8 (contingencia `pc01`): valida periodo no aprobado/cerrando, soporta pacientes dados de alta (último `RegistroCenso` histórico o `seccion_id`/`cama_id` opcionales) y guarda `fila_carga_id` opcional |
| `programacion.servicio` | `registrar_enriquecedor_peticiones`, `registrar_enriquecedor_envios`, `registrar_proveedor_consumos_peticiones` | Enriquecimiento desacoplado de consultas sin violar niveles (D1–D2) |
| `frontend/src/features/programacion/` | `ConsultaDietas`, `DetalleDieta`, `FichaPaciente`, hooks de `api.js` | Reutilización por P4, P5 y P8 |

---

**Lecturas añadidas para P5 (T2–T5, sin cambio de comportamiento):**

| Función | Para qué |
|---|---|
| `elementos_de_seccion_para_envio(db, fecha, franja_id, seccion_id)` | Dietas de una sección y sus observaciones, sin bloquear (P5, confirmar y contingencia) |
| `elementos_por_ids_para_envio(db, dieta_ids, observacion_ids)` | Dietas y observaciones por id, sin bloquear (P5, envío individual y marcas) |
| `bloquear_version_para_envio(db, version_id)` | Bloquea la versión en el orden `periodo → versión → elementos` [LT 7.4] |
| `elementos_de_envio(db, envio_id)` | Ids de las dietas y observaciones de un envío (detalle de P5) |
| `secciones_que_coinciden(db, texto)` | Filtro `q` de la lista de envíos |
| `hay_dieta_enviada(db, fecha, franja_id, paciente_id)` | Contingencia PC-02 con paciente |
| `servicio_de_seccion(db, seccion_id)`, `nombre_de_servicio(db, servicio_id)`, `resumen_de_seccion(db, seccion_id)` | Nombres para respuestas de P5 |
| `secciones_con_dietas_de_franja(db, fecha, franja_id)` | Tarea `revisar_limites_envio` y semillas de P5 |

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | La ficha `docs/prototipo/p2/configuracion-prioridad.md` está en `docs/prototipo/p2/` con ruta `GET/PATCH /api/v1/prioridad (API 6)` | **Confirmado:** pertenece a **P3** (`programacion`), con las rutas reales de [API 7]: `/criterios-prioridad*` y `PATCH /secciones/{id}` |
| 7.2 | La ficha `docs/prototipo/p3/equivalencias-textos.md` cita `/api/v1/programacion/equivalencias` | Manda [API 7]: la ruta es `/api/v1/equivalencias` (`GET`, `POST`, `PATCH /equivalencias/{id}`) |
| 7.3 | [CF «Decisiones de flujo»] y [PLAN «Trabajo repetido»] mencionan que Enfermería solo ve pacientes de su servicio | Superado por [DT «Censo y alcance»], [API 1.4] y [FC «Enfermería»]: Enfermería y Nutrición ven **todos los pacientes**; piso (`servicio_id`) y sección (`seccion_id`) son filtros de consulta |
| 7.4 | `GET /programacion/exportar` aparece en [API 7] | Según [PLAN «Reglas» 1], la exportación PDF/Excel es de **P11**; P3 deja la consulta y el ordenamiento listos |

---

## 8. Definición de terminado de P3

- [ ] Lectores de censo y de listas de Dinámica registrados en B2 y probados con muestras sintéticas (totales de control S-11, cero diagnósticos guardados, combinaciones por mayor costo S-31, NVO S-33, varios registros S-30, adicionales en observaciones S-32, onces S-36).
- [ ] Ciclo completo borrador → publicar → retirar → definitiva al corte (tarea `marcar_versiones_definitivas`) y versiones tardías probado, incluida concurrencia en publicación.
- [ ] Cancelación de dieta con permiso otorgable `dietas.cancelar` (hasta el corte, S-13) y filtro de datos clínicos para `hoteleria` verificados por pruebas.
- [ ] Prioridad configurable (`cambio_prioridad`) y equivalencias de textos probadas con separación líder vs general.
- [ ] Semillas de `programacion` idempotentes y completas para desbloquear a P4 y P5.
- [ ] Pantallas de `docs/prototipo/p3/` + `configuracion-prioridad.md` implementadas en 1440 y 390 px, con consultas compartidas reutilizables, Vitest + MSW + `axe` en verde.
- [ ] `lint-imports`, `pytest`, `ruff`, `npm run lint`, `npm test` y `npm run build` en verde; `docs/sprints/` y `TP-04` (`docs/tareas-pendientes.md`) actualizados.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete P3 (módulo `programacion` en backend, lectores de censo y Dinámica sobre B2, tarea `marcar_versiones_definitivas`, semillas y pantallas de Nutrición + consultas compartidas en frontend) del SGDA siguiendo `docs/guias/paquetes/p3-programacion-de-dietas.md`. Lee primero la guía completa, las secciones marcadas «Leer antes de empezar» en su tabla 0.3 y `backend/sgda/modulos/programacion/modelos.py`. Recuerda: cero diagnósticos en BD (Ley 1581), hotelería no recibe textos clínicos, las combinaciones cobran la dieta de mayor costo vigente (S-31) y prioridad pertenece a P3. Trabaja una tarea a la vez, en orden, empezando por T0. Ahora haz T0 y dime qué decisiones de la sección 3 necesitas que te responda.

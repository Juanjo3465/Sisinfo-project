# Guía de implementación · P5 · Despacho y envíos

Ubicación en el repositorio: `docs/guias/paquetes/p5-despacho-y-envios.md`. Versión 1.1 · 8 dic 2026 (añade H-b: 409 `ya_enviado` con quién y hora).
Paquete P5 del plan de construcción del MVP (5 puntos, fase 2 · desde el día 3, persona D). Requisitos: RF-02 (consulta), RF-05, RNF-07, RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, cómo integrarse con los paquetes ya implementados en `main` (**B1**, **F1**, **P1**, **B2**, **P2**, **P3**) y cómo desacoplarse limpiamente de **P4** si aún no entra a `main`, qué casos límite deben quedar blindados con pruebas y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar», más `backend/README.md`, `frontend/README.md` y el modelo existente en `backend/sgda/modulos/envios/modelos.py`.
2. **Desacoplamiento limpio frente a P4 (`peticiones`):** B1, F1, P1, B2, P2 y P3 ya están en `main`. Si P4 todavía no está en `main`, encapsula las 3 llamadas a `peticiones.servicio` (`peticiones_pendientes_de_envio`, `marcar_enviadas`, `marcar_entrega`, guía P4 §6) tras un puerto defensivo `envios/puertos.py` para construir y probar el 100 % de P5 sin bloquearte.
3. **Registro en `trabajador.py`:** `backend/sgda/trabajador.py` auto-importa `("manejadores", "lector", "resumen", "tareas")` (no `"trabajos"`). Por tanto, `@tareas.programada("revisar_limites_envio")` va en **`envios/tareas.py`**.
4. Trabaja **una tarea a la vez** (sección 4), en el orden dado. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas) con sus pruebas.
5. Para cada pantalla de frontend, mira las fichas en `docs/prototipo/p5/` y sus nodos en Figma, respetando las rutas exactas de `frontend/src/rutas/menus.js` (`/contratista/despacho`, `/contratista/historial`, `/contratista/contingencia`, `/hoteleria/historiales/envios`) y usando exclusivamente F1 (`api()`, `Selector`, `Pantalla`, `DialogoConfirmacion`, `useEstadoDeConsulta`, `src/formato.js`, `src/preferencias.js`, `renderizarConRouter`) y B2 (`FormularioCarga`, `PanelRevisarCarga`).
6. Al terminar cada tarea, entrega en el pull request: qué hiciste, cómo probarlo, capturas en 1440 y 390 px si toca frontend, salida `EXPLAIN` donde aplique, qué quedó pendiente y qué decisiones tomaste.

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15], los criterios de aceptación de la tarea y la matriz de casos límite de la sección 2B.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita.
- P5 es crítico para la integridad financiera (**solo se paga lo confirmado**): presta especial atención al orden de bloqueo `periodo -> version -> envio -> registros`, a la exclusión de Nada vía oral (`sin_servicio = True`) y al cálculo de `tardio` y `envio_vencido` en hora local de Bogotá (S-15).

### 0.3 Documentos fuente

Abreviaturas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API v2.6.1; **[MD n]** modelo de datos v1.6.1; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[PROTO]** kit del prototipo; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | Leer antes de empezar |
|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | 4, 5.1–5.4, 6, 7.2–7.4, 8, 9.4, 11.3–11.6, 12, 13, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | 1 completa (incl. 1.10), 4 (avisos contratista), 7 (`GET /programacion`, `/vista`), **9 completa**, 12.1 (`pc02`), 16, 17 |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | 1, **2.6**, 2.9, **9 completa** (`envio`) |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | «Envíos», «Concurrencia», «Avisos» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | **S-15, S-17, S-30, S-33** |
| PROTO | Fichas de pantalla P5 | `docs/prototipo/p5/` | `README.md` y cada ficha antes de su tarea de frontend |
| CF/CM/FC | Diseño | `docs/prototipo/convenciones-figma.md`, `convenciones-movil.md`, `figma-cambios-29nov.md` | «Contratista · Por despachar», «Envíos tardíos», «Contingencia PC-02» |
| PLAN | Plan de construcción | `docs/plan-construccion-mvp.md` | Fila P5; «Trabajo repetido entre roles»; «Qué necesita cada paquete» |
| B1/F1 | Guías de uso reales | `backend/README.md`, `frontend/README.md` | Completos |

Orden de autoridad: respuestas del cliente y supuestos (DT, SUP) → MD → API → Figma con FC → CF y CM → LT → PLAN.

---

## 1. Qué entrega P5 y qué no

### 1.1 Entrega

| Pieza | Detalle | Fuente |
|---|---|---|
| Endpoints de envíos y marcas (backend) | `POST /envios` (por `seccion` o `individual`), `GET /envios` (historial con lista blanca de filtros), `GET /envios/{id}` (detalle con elementos incluidos), `POST /marcas-entrega` (`no_elaborada` antes de enviar / `no_entregada` después, con `justificacion`) | [API 9], [MD 9] |
| Reglas puras de dominio (`envios/dominio.py`) | Cálculo de `tardio` (`ahora > fin_franja`), límite máximo de envío tardío (inicio de la siguiente franja normal; desayuno del día siguiente para la última franja del día; siguiente franja normal para peticiones en franja intermedia, S-15), validación de versión definitiva para dietas/observaciones vs libre para solo peticiones | [API 9], [MD 2.6], [SUP S-15] |
| Tarea programada `revisar_limites_envio` (`envios/tareas.py`) | Registrada con `@tareas.programada("revisar_limites_envio")` (TP-04): cuando inicia la siguiente franja normal, detecta secciones con dietas/observaciones sin enviar ni marcar y publica `Evento.LIMITE_ENVIO_PASADO` | [API 9], [API 17], `docs/tareas-pendientes.md` |
| Servicios públicos y resumen (`envios/servicio.py`, `envios/resumen.py`) | `crear_envio_contingencia` (para PC-02 de P8), `obtener_envio_para_liquidacion` (para P10), `resumen_envios_periodo` (para P9/P11), y resumen del contratista en `inicio.registrar_resumen` | [LT 5.1], [API 4] |
| Semillas de envíos | `backend/sgda/semillas/envios.py` (`depende_de=("parametros", "programacion")`): envíos sintéticos de ejemplo (uno a tiempo por sección, uno individual tardío y una marca de no elaborada) para P8, P9, P10 y P11 | [LT 13.6], [PLAN «Reglas» 4] |
| Pantallas del contratista y consulta de Hotelería (frontend) | `frontend/src/features/envios/`: `PorDespacharPage` (`/contratista/despacho`, consume `GET /programacion` ordenado por prioridad, diálogos Confirmar envío por sección/individual y No elaborada/No entregada, marca vista por cocina), `ConsultaEnvios` reutilizable (`/contratista/historial`, `/hoteleria/historiales/envios` y `Datos del periodo · Envíos` de P8), `DetalleEnvioPage` y `ContingenciaEnviosPage` (`/contratista/contingencia`, sobre `FormularioCarga`/`PanelRevisarCarga` de B2 con `tipo=contingencia`, `subtipo=pc02`) | [PROTO `p5/`], [PLAN «Trabajo repetido»], `frontend/src/rutas/menus.js` |
| Corrección H-b (409 `ya_enviado` con quién y hora) | Descriptor de envío que P5 registra en `peticiones` (P4). Las peticiones lo usan al modificar, cancelar o cancelar por novedad. El caso de dietas no es alcanzable con el orden de P3 (ver CL-11) | [API, «Cambios de estado»], [API 9]; H-b del registro del sprint de P4 |
| Pruebas | Suite backend contra MySQL 8 (incluidas `test_s15_…`, `test_s33_…`, concurrencia con `dos_peticiones_a_la_vez` en `POST /envios` y `POST /marcas-entrega`, y tarea `revisar_limites_envio`) y suite frontend Vitest + MSW + `axe` | [LT 13.2] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Modelo `Envio` en `backend/sgda/modulos/envios/modelos.py` | Ya creado por B1 en T7; P5 pasa a ser su dueño | Guía B1 T7, [MD 9] |
| Lector del archivo Excel de contingencia `PC-02` (`cierre/lector.py`) | **P8** (`cierre`; P5 expone `envios.servicio.crear_envio_contingencia` y la pantalla `/contratista/contingencia` sobre B2; ver D2) | [PLAN fila P8], [API 12.1] |
| Novedades `no_elaborada`, `no_entregada` y `envio_sin_confirmar` | **P9** (`cierre`; escucha `ENTREGA_MARCADA` y `LIMITE_ENVIO_PASADO`) | [API 12], [API 17] |
| Registro de `servicio_prestado` y liquidación | **P10** (`liquidacion`; escucha `ENVIO_CONFIRMADO` y `ENTREGA_MARCADA`) | [API 13], [API 17] |
| Exportación PDF «Descargar lista» (`GET /programacion/exportar`) y `GET /envios/exportar` | **P11** | [PLAN «Reglas» 1], [API 1.8] |
| Rótulos de dietas para imprimir (SH-01) | Fuera del MVP | [SUP SH-01] |

### 1.3 Relaciones con otros paquetes

| Relación | Paquete / Nivel | Cómo se conecta P5 | Estado actual |
|---|---|---|---|
| **Usa (infraestructura)** | **B1** (`core` n0, `auditoria` n1) | `@caso_de_uso`, `@con_idempotencia`, `bloquear`, `mensaje_conflicto`, `Codigos.*`, `Evento.ENVIO_CONFIRMADO`, `Evento.ENTREGA_MARCADA`, `Evento.LIMITE_ENVIO_PASADO`, `@tareas.programada("revisar_limites_envio")`, `paginacion.*`, `tiempo.*`, `auditoria.servicio.registrar` | **Implementado en `main`** |
| **Usa (frontend e inicio)** | **F1** (`frontend` + `inicio` n1) | `api()`, `Selector`, `Pantalla`, `DialogoConfirmacion`, `useEstadoDeConsulta`, `src/formato.js`, `src/preferencias.js`, `renderizarConRouter`; backend `inicio.registrar_resumen` | **Implementado en `main`** |
| **Usa (usuarios y cargas)** | **P1** (`acceso` n1) y **B2** (`cargas` n2) | `acceso.servicio.obtener_usuario_resumen`, `obtener_usuarios_resumen`; frontend `FormularioCarga` / `PanelRevisarCarga` de B2 para PC-02 | **Implementado en `main`** |
| **Usa (franjas y periodo)** | **P2** (`parametros` n2) | `exigir_periodo_abierto`, `obtener_franjas_del_dia` (del día y del día siguiente para S-15) | **Implementado en `main`** |
| **Usa + enriquece** | **P3** (`programacion` n3) | `obtener_version_definitiva`, `marcar_enviadas`, `marcar_entrega`; registra `registrar_enriquecedor_envios` en `envios/manejadores.py` | **Implementado en `main`** |
| **Usa (peticiones)** | **P4** (`peticiones` n4) | `peticiones_pendientes_de_envio`, `marcar_enviadas`, `marcar_entrega` (guía P4 §6) encapsuladas en `envios/puertos.py` mientras P4 entra a `main` | **Implementado en `main`** (`9d4e568`); P5 importa su `servicio` público, sin puerto |
| **Expone a** | **P8/P9** (`cierre` n6), **P10** (`liquidacion` n7), **P11** (`reportes` n7) | `crear_envio_contingencia`, `obtener_envio_para_liquidacion`, `resumen_envios_periodo` + eventos `ENVIO_CONFIRMADO`, `ENTREGA_MARCADA`, `LIMITE_ENVIO_PASADO` | Futuro |

---

## 2. Restricciones que no se negocian

1. `envios` es **nivel 5**: puede importar niveles 0 a 4 (siempre por su `servicio` público), pero **NUNCA** importa `cierre`, `liquidacion` ni `reportes` (niveles 6–7) [LT 5.1], [LT 5.3].
2. **Solo existen envíos confirmados:** no hay envíos en borrador; una fila en `envio` nace confirmada y en la **misma transacción** actualiza `envio_id` y `estado = 'enviada'` en `programacion` y `peticiones` [MD 2.6], [LT 6].
3. **Orden de bloqueo estricto `ORDEN_BLOQUEO = ("periodo", "version", "envio", "registros")`:** en `POST /envios` y `POST /marcas-entrega`, bloquear `periodo` (`exigir_periodo_abierto` → `409 periodo_aprobado`, `periodo_en_revision` o `tarea_en_curso` si `cerrando`) → bloquear `version` (cuando hay dietas/observaciones) → bloquear elementos en orden ascendente de ID [LT 7.4].
4. **Nada vía oral (`sin_servicio = True`, S-33):** nunca entra en un envío ni se marca; sus `observacion_dieta` sí.
5. **Envío tardío y vencimiento (S-15):** todo cálculo usa hora local de Bogotá (`tiempo.a_local` / `fecha_local`), nunca UTC crudo. Después del inicio de la siguiente franja normal → **`409 Codigos.ENVIO_VENCIDO`** con la hora límite en Bogotá.
6. **Sin datos personales** en logs ni en `evento_pendiente` (`envio_id`, `fecha`, `franja_id`, `seccion_id`, `clase`, `elemento_id`, `marca`).
7. **`@con_idempotencia`** en `POST /envios` y `POST /marcas-entrega`; `Annotated[FiltrosEnvios, Query()]` en `GET /envios`; cero `DELETE`.
8. Rama del paquete `paquete/p5`; ramas de tarea `p5/<slug>` sacadas siempre de `paquete/p5`. Commits `tipo(envios): descripción` en español.

---

## 2B. Matriz de casos límite (análisis obligatorio y pruebas)

| # | Escenario límite | Comportamiento esperado | Código / Regla |
|---|---|---|---|
| CL-01 | **Confirmar envío `modo = "seccion"` cuando la sección ya fue confirmada (o parcialmente confirmada)** | Incluye solo los elementos pendientes (excluyendo NVO `sin_servicio = True`, cancelados, ya enviados o ya marcados). Si **no queda ningún elemento pendiente**, responde **`409 Codigos.YA_ENVIADO`** con `mensaje_conflicto` (quién confirmó el último envío de esa sección y a qué hora Bogotá) | [API 9], [LT 7.4] |
| CL-02 | **Envío `modo = "individual"` con solo peticiones vs con dietas/observaciones** | Con dietas u observaciones: `programacion.servicio.obtener_version_definitiva` puede devolver también versiones vigentes (`"publicada"`) con el campo `"definitiva": bool`; P5 debe comprobar explícitamente **`version["definitiva"] is True`** (`409 Codigos.ANTES_DEL_CORTE` con la hora del corte si es `False`). Con **solo peticiones**: `version_id = NULL` y **se permite confirmar antes del corte** | [API 9], [MD 9] |
| CL-03 | **Límite de envío tardío en última franja del día y en franja intermedia (S-15)** | Para una franja normal intermedia del día: límite = `inicio` de la siguiente franja normal activa del mismo día. Para la **última franja normal del día**: límite = `inicio` de la primera franja normal (desayuno) del **día siguiente** (`obtener_franjas_del_dia(db, fecha + 1 día)`). Para peticiones en **franja intermedia**: límite = `inicio` de la franja normal que la sigue (`siguiente_id`). Si `ahora > fin_franja` y `<= limite` → `tardio = True`; si `ahora > limite` → **`409 Codigos.ENVIO_VENCIDO`** | [API 9], [SUP S-15] |
| CL-04 | **Carrera de dos operarios del contratista confirmando el mismo piso o el mismo elemento a la vez** | El orden fijo de bloqueo (`periodo -> version -> registros ordenados por ID`) serializa sin deadlock: el primero responde 201 y el segundo recibe **`409 Codigos.YA_ENVIADO`** con `mensaje_conflicto` | [LT 7.4], `core/concurrencia.py` |
| CL-05 | **`POST /marcas-entrega`: `no_elaborada` vs `no_entregada`** | `no_elaborada`: solo si el elemento NO está enviado ni marcado (si ya está `enviada`, cancelada o marcada, `programacion.servicio.marcar_entrega` responde **`409 Codigos.OPERACION_NO_PERMITIDA`**; alinear `peticiones.servicio.marcar_entrega` al mismo código para consistencia). `no_entregada`: solo si el elemento está en estado `enviada` (si no → `409 Codigos.OPERACION_NO_PERMITIDA`). `justificacion` obligatoria (`400` si vacía) | [API 9], `programacion/servicio.py` |
| CL-06 | **Mezcla de fechas o franjas en `modo = "individual"`** | Todos los elementos del array `elementos` deben pertenecer a `(fecha, franja_id)` (o en peticiones, a la franja indicada) y al mismo `servicio_id` (o definir `servicio_id` del primer elemento si hay varios pisos — ver D1); un elemento de otra fecha/franja responde `400 datos_invalidos` | [API 9], [MD 9] |
| CL-07 | **Envío `modo = "individual"` con un elemento ya enviado dentro de un lote de 5** | Transacción atómica (`@caso_de_uso`): **ninguno** de los 5 queda enviado; revierte todo y devuelve **`409 Codigos.YA_ENVIADO`** indicando cuál ya fue confirmado | [LT 7.2], [API 9] |
| CL-08 | **Nada vía oral (`sin_servicio = True`, S-33) y múltiples registros del mismo paciente (S-30)** | En `modo = "seccion"`, NVO se omite silenciosamente (sus `observacion_dieta` SÍ entran); en `modo = "individual"`, intentar enviar o marcar una dieta NVO responde `400 datos_invalidos`. Si un paciente tiene 2 registros (`registro = 1, 2`), ambos se confirman y cuentan como 2 elementos | [SUP S-30, S-33] |
| CL-09 | **Periodo `cerrando`, `en_revision` o `aprobado`** | `POST /envios` y `POST /marcas-entrega` responden `409 Codigos.PERIODO_APROBADO`, `409 Codigos.PERIODO_EN_REVISION` o `409 Codigos.TAREA_EN_CURSO` (si `cerrando`). En revisión, los envíos atrasados solo entran por contingencia `PC-02` o ajuste | [API 1.10], [API 12.1] |
| CL-10 | **Idempotencia de la tarea programada `revisar_limites_envio`** | Si la tarea corre dos veces sobre la misma franja vencida, no debe disparar tormenta de eventos repetidos (aunque `cierre` deduplica por `(periodo_id, clave)`, limitar la ventana de revisión a las franjas vencidas desde la última ejecución o marcar/filtrar en ventana acotada) | [LT 8], [API 9] |
| CL-11 | **409 `ya_enviado` fuera de la confirmación (H-b), peticiones:** modificar, cancelar o cancelar por novedad una petición enviada responde `ya_enviado` con `mensaje_conflicto` (quién la confirmó o marcó y a qué hora, Bogotá). Mismo código, sin cambio de estado. **Dietas:** no es alcanzable. P3 valida primero el corte (`edicion_vencida`) y después el estado (`ya_enviado`), como fijan la guía de P3 (T5), S-13 y la API; una dieta enviada siempre está en versión definitiva, así que responde `edicion_vencida`. Se fija en `test_hb_dieta_enviada_…` | [API, «Cambios de estado»], [API 9], [LT 5.3], [guía P3 T5], [SUP S-13] |

---

## 3. Decisiones que el agente no toma solo

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | En `POST /envios` con `modo = "individual"`, `envio.servicio_id` es NOT NULL (`modelos.py`). ¿Qué hacer si envían en un mismo `POST` elementos de dos pisos (`servicio_id`) distintos? | Exigir que todos los elementos de un envío individual pertenezcan al mismo `servicio_id` (`400 datos_invalidos` si mezclan pisos); si todos son de la misma sección, guardar también `seccion_id` (si son de varias secciones del mismo piso, `seccion_id = None`) | T2 |
| D2 | El lector de contingencia `PC-02` (envíos) pertenece a P8 según [PLAN fila P8], pero la pantalla `/contratista/contingencia` es de P5 [PROTO `p5/contingencia-envios.md`] | P5 implementa `envios.servicio.crear_envio_contingencia` y la pantalla `/contratista/contingencia` montando `FormularioCarga`/`PanelRevisarCarga` de B2 con `tipo=contingencia`, `subtipo=pc02`; el lector `cierre/lector.py` queda en P8 (sin duplicar código entre P5 y P8) | T0 |
| D3 | En `Por despachar` (`/contratista/despacho`), ¿cuándo se dispara `POST /versiones-programacion/{id}/vista` (P3) y `POST /peticiones-extra/{id}/vista` (P4)? | Al cargar la versión vigente/definitiva en `Por despachar` si `vista_por_cocina_en === null`, disparo automático único protegido con `useRef` (igual que en P4 T8); para peticiones, al abrir `/contratista/peticiones/:id` | T4 |

### Decisiones tomadas (9 dic 2026)

- **D1 · Aprobado (a):** un envío individual con elementos de dos pisos responde `400 datos_invalidos`.
- **D2 · Aprobado (a):** P8 tiene el lector PC-02 (`cierre/lector.py`); P5 pone `crear_envio_contingencia` y la pantalla del contratista.
- **D3 · Aprobado (a):** `vista_por_cocina_en` se dispara una vez al cargar «Por despachar», con `useRef`.
- **N1 · Aprobado (a):** H-b se cierra con un hook: P4 y P3 registran un descriptor de envío que implementa P5 (T5).
- **N2 · Aprobado:** P4 ya está en `main` (`9d4e568`). P5 importa su `servicio` público; no hace falta el puerto con dobles.
- **N3 · Aprobado (a):** P5 entra a `main` antes que P8. Las funciones de la sección 6 activan las pestañas de P8 sin cambios en P8.

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

**Hacer**
- Leer las secciones de la tabla 0.3, `backend/README.md`, `frontend/README.md`, `backend/sgda/modulos/envios/modelos.py` y los servicios públicos reales de `parametros` (P2) y `programacion` (P3).
- Confirmar las decisiones D1–D3 de la sección 3 con quien supervisa.

**Aceptación**
- Rama `paquete/p5` creada a partir de `main` y D1–D3 acordadas.

---

### T1 · Dominio de despacho (`envios/dominio.py`)

**Hacer** [API 9], [MD 2.6], [SUP S-15]:
- Crear `backend/sgda/modulos/envios/dominio.py` (sin SQLAlchemy ni FastAPI), con tipo `FranjaEnvio` propio (P5 no importa `peticiones.dominio`):
  - `limite_envio(franja, normales_del_dia, primera_normal_del_dia_siguiente) -> FranjaEnvio` cubriendo CL-03 y S-15 (normal no última → normal siguiente; última normal del día → desayuno del día siguiente; intermedia → su `siguiente_id`, o el desayuno si no tiene).
  - `evaluar_oportunidad_envio(ahora, franja, limite) -> bool` devuelve `tardio`, o lanza `Conflicto(codigo=ENVIO_VENCIDO)` con la hora límite en Bogotá.
  - `exigir_version_definitiva(version, nombre_franja, corte)` cubriendo CL-02 (solo cuando el envío trae dietas u observaciones).
  - `validar_marca_entrega(marca, estado_actual, justificacion)` cubriendo CL-05.
- No se crea `envios/puertos.py`: P4 ya está en `main` (`9d4e568`) y P5 importa su `servicio` público (`peticiones_pendientes_de_envio`, `marcar_enviadas`, `marcar_entrega`) en T2.

**Aceptación**
- Pruebas puras (`pruebas/modulos/envios/test_dominio.py`, 27 casos) cubriendo `test_s15_…`, la frontera de medianoche en Bogotá y los casos CL-02, CL-03 y CL-05. Los casos de S-33 (Nada vía oral) van en T2, porque dependen de datos de la base.
- Estado: **Implementado** en `paquete/p5` (`ce7a247`, rama `p5/t1-dominio`). Sin `envios/puertos.py`: P4 ya está en `main` (`9d4e568`) y P5 importa su `servicio` público.

---

### T2 · Confirmar envío (`POST /envios`) y marcar entrega (`POST /marcas-entrega`)

**Hacer** [API 9], [MD 9], [LT 7.4]:
- Crear `esquemas.py` (`extra="forbid"`, discriminación `modo = "seccion" | "individual"`, `FiltrosEnvios(FiltrosBase, RangoFechas)`), `repositorio.py`, `servicio.py` y `api.py`:
  - `POST /envios` (`envios.confirmar`, `@con_idempotencia`):
    1. `parametros.exigir_periodo_abierto(db, datos.fecha)` (CL-09).
    2. Validar franja y oportunidad (`evaluar_oportunidad_envio`, CL-03).
    3. Resolver y bloquear versión definitiva (si aplica, CL-02) y elementos pendientes ordenados por ID (excluyendo NVO S-33, CL-01, CL-06, D1).
    4. Crear `Envio(origen="sistema", tardio=..., elementos=total)` y llamar en la **misma transacción** a `programacion.marcar_enviadas(...)` y `puerto_peticiones.marcar_enviadas(...)`.
    5. Registrar en `auditoria.servicio.registrar` y publicar `Evento.ENVIO_CONFIRMADO` (`{"envio_id": envio.id, "fecha": ..., "franja_id": ..., "tardio": ...}`, sin datos personales).
  - `POST /marcas-entrega` (`entregas.marcar`, `@con_idempotencia`):
    - Bloquea periodo → elemento, valida `justificacion` obligatoria y CL-05, delega en `programacion.marcar_entrega` o `puerto_peticiones.marcar_entrega`, registra bitácora y publica `Evento.ENTREGA_MARCADA`.

**Aceptación**
- Pruebas contra MySQL 8: envío por sección (excluye NVO, incluye múltiples registros S-30), envío individual de solo peticiones antes del corte (CL-02), envío tardío vs vencido (`test_s15_…`), lote atómico con 1 elemento ya enviado (CL-07), `no_elaborada` y `no_entregada` (CL-05), y concurrencia con `dos_peticiones_a_la_vez` (CL-04).
- Estado: **Implementado** en `paquete/p5`. T2a `POST /envios` (`c844544`, rama `p5/t2a-confirmar-envio`) y T2b `POST /marcas-entrega` (`a1aed52`, rama `p5/t2b-marcas-entrega`). 56 pruebas de envíos en verde contra MySQL 8, incluidas CL-04 (concurrencia) y D1 (dos pisos).
- **Lecturas públicas añadidas a P3 y P4** (solo agregan funciones): `programacion.elementos_de_seccion_para_envio`, `elementos_por_ids_para_envio`, `bloquear_version_para_envio`, `nombre_de_servicio`, `resumen_de_seccion`; `peticiones.estado_para_envio`.
- **Desviaciones respecto del texto de arriba:**
  1. `puertos.py` no se creó (P4 ya está en `main`); se importa el `servicio` público de P4.
  2. Se bloquea la versión con `programacion.bloquear_version_para_envio` antes de leer elementos, para cumplir el orden periodo → versión → elementos.
  3. El evento `entrega_marcada` usa `dieta_id`, `observacion_id` o `peticion_id`, más `no_elaborada` (bandera). El catálogo de eventos no admite `clase` ni `marca` como texto.
  4. `POST /marcas-entrega` responde 200 (cambia el estado de un elemento, no crea uno nuevo). El router de `envios` no lleva prefijo común; las rutas van completas.

---

### T3 · Consultas (`GET /envios`, `GET /envios/{id}`), tarea `revisar_limites_envio`, servicios públicos y semillas

**Hacer** [API 9], [API 16], [LT 9.4], `docs/tareas-pendientes.md` (TP-04):
- `GET /envios` (`Annotated[FiltrosEnvios, Query()]`, contratista y hotelería): filtros `desde`, `hasta`, `franja_id`, `servicio_id`, `seccion_id`, `modo`, `origen`, `tardio`, `q`, paginado; resolver nombres de usuarios en lote con `acceso.servicio.obtener_usuarios_resumen`; revisar `EXPLAIN` sobre `(fecha, servicio_id)`, `(fecha, franja_id)` y `(seccion_id, fecha)`.
- `GET /envios/{id}` (contratista y hotelería): detalle con dietas, observaciones y peticiones asociadas al `envio_id`.
- Crear `backend/sgda/modulos/envios/tareas.py` con `@tareas.programada("revisar_limites_envio")` (auto-importado por `trabajador.py`!): busca secciones con elementos sin enviar ni marcar cuya franja venció al iniciar la siguiente franja normal y publica `Evento.LIMITE_ENVIO_PASADO` (CL-10).
- En `envios/manejadores.py`: registrar el enriquecedor de envíos en `programacion.servicio.registrar_enriquecedor_envios`.
- En `envios/resumen.py`: registrar resumen del contratista en `inicio.registrar_resumen`.
- Exponer en `envios/servicio.py` las funciones de la sección 6 que P8 ya espera (`envio_registrado`, `crear_envio_contingencia`, `listar`, `detalle`) con sus firmas exactas, más `obtener_envio_para_liquidacion` y `resumen_envios_periodo`, y crear `sgda/semillas/envios.py` (`depende_de=("parametros", "programacion")`). P8 se activa solo al existir estas funciones (ver registro de P8).

**Aceptación**
- Pruebas contra MySQL 8: filtros válidos, filtro desconocido → 400 `filtro_no_permitido`, `EXPLAIN` en el PR, `revisar_limites_envio` publica `LIMITE_ENVIO_PASADO` sin datos personales, `GET /panel` para `jrios.ext` devuelve resumen del contratista, semillas idempotentes y `lint-imports` en verde.

- Estado: **Implementado** en `paquete/p5`. T3a consultas y contrato con P8 (`0315236`, rama `p5/t3a-consultas`): `GET /envios`, `GET /envios/{id}`, `listar`, `detalle`, `envio_registrado`, `crear_envio_contingencia`. T3b (`30ea0a2`, rama `p5/t3b-tarea-registros`): tarea `revisar_limites_envio`, enriquecedor de P3, bloque «Envíos de hoy» de Inicio, `obtener_envio_para_liquidacion`, `resumen_envios_periodo` y semillas. Pruebas de envíos, semillas, arranque, importación, inicio y trabajador en verde (107).
- **Desviaciones respecto del texto de arriba:**
  1. Permiso nuevo `envios.consultar` (contratista y hotelería) en las semillas de acceso (P1). La lista de permisos no tenía ninguno para consultar envíos.
  2. `envio_registrado` con paciente comprueba si una dieta suya está enviada en la franja; sin paciente, si hay un envío de la sección. Las peticiones de un paciente no entran en esa comprobación.
  3. `crear_envio_contingencia` no exige periodo abierto (PC-02 también se sube con el periodo en revisión) y marca como enviado lo pendiente de la sección o del paciente.
  4. Las semillas de envíos siembran un envío a tiempo de la primera sección con dietas de almuerzo, un envío tardío de la segunda sección y una dieta marcada «no elaborada». La guía pedía un envío a tiempo por sección y un individual tardío: es una desviación deliberada para que P8 a P11 tengan un caso de cada tipo. Esos paquetes deben tomar de esta semilla solo ese caso, no un conjunto completo.
  5. La tarea mira la ventana de 2 h tras el límite de cada franja (SUP S-45). Esa ventana es un supuesto nuevo, sin confirmar con el cliente.

- **Orden real (G-2):** `GET /envios` y `GET /envios/{id}` se implementaron en T3a (`0315236`), después de T2. La guía los ubica en T3 y no se adelantaron a T2.

- **Vista de cocina (M-P5-4):** se pide **una vez por versión**. Si la lista cambia a otra versión en la misma pantalla, se pide la vista de la nueva; si la misma versión llega otra vez, no. La marca vive en la caché de consultas (sin `sessionStorage`) y lo cubren `vista una sola vez`, `remontar la página` y `cambio de versión` en `por-despachar-t4b.test.jsx`.

---

### T4 · Frontend: Por despachar, Historial de envíos, Detalle y Contingencia PC-02

**Hacer** en `frontend/src/features/envios/` siguiendo `docs/prototipo/p5/` (`por-despachar.md`, `historial-envios.md`, `contingencia-envios.md`) y `frontend/src/rutas/menus.js`:
- `api.js`: hooks TanStack Query con claves `['envios', ...]` invalidando `['programacion']`, `['peticiones']`, `['inicio']`.
- `PorDespacharPage` (`/contratista/despacho`): consume `GET /programacion` agrupado por servicio/sección en orden de prioridad; muestra badge «NVO» no seleccionable para `sin_servicio = true`, aviso si versión aún no es definitiva (bloqueando confirmar dietas), botón «Confirmar sección» y selección individual (`DialogoConfirmacion`), diálogos «No elaborada» / «No entregada» con `justificacion` obligatoria, y disparo automático único (`useRef`) de `POST /versiones-programacion/{id}/vista` (D3).
- `ConsultaEnvios` (componente compartido, [PLAN «Trabajo repetido»]): con `Selector`, `CampoTexto`, `src/formato.js`, `src/preferencias.js`, `useEstadoDeConsulta`; montada en `/contratista/historial`, `/hoteleria/historiales/envios` y lista para `Datos del periodo · Envíos` (P8).
- `DetalleEnvioPage` (`/contratista/envios/:id` y `/hoteleria/envios/:id`).
- `ContingenciaEnviosPage` (`/contratista/contingencia`): monta `FormularioCarga` y `PanelRevisarCarga` de B2 con `tipo = "contingencia"` y `subtipo = "pc02"`, incluyendo aviso de carga tardía.
- Registrar rutas en `src/rutas/` alineadas con `menus.js`.

**Aceptación**
- Pruebas Vitest + MSW con `renderizarConRouter` para Contratista y Hotelería (verificando que Hotelería solo consulta en `/hoteleria/historiales/envios`), `npm run lint`, `npm run format:check`, `npm test`, `npm run build` y `axe` en verde en 1440 y 390 px.

- Estado: **Implementado en lo principal** en `paquete/p5`. T4a historial y detalle (`0238f6c`, rama `p5/t4a-consulta-detalle`): `ConsultaEnvios`, `HistorialEnviosPage` y `DetalleEnvioPage`, con sus rutas. T4b «Por despachar» (`b710049`, rama `p5/t4b-por-despachar`): confirmación por sección y por elementos, marcas con justificación y vista de cocina una sola vez. T4c contingencia PC-02 (`73de06c`, rama `p5/t4c-contingencia`): reutiliza `CargaConResultado` de B2.
- **Pendiente de T4 (resuelto en T4d):** las pruebas de accesibilidad se hicieron a una sola anchura (no a 1440 y 390 px); las marcas de «Por despachar» no tienen prueba propia; y el envío de peticiones dentro de una dieta usa la misma lista de P3, sin pantalla de detalle propia.
- **Desviaciones respecto del texto de arriba:**
  1. La lista de «Por despachar» llama a `GET /programacion` con su propio contrato; no importa el módulo de programación (las reglas de importación de `frontend/src/features` lo prohíben).
  2. `CargaConResultado` de B2 acepta una prop `subtipos` (por defecto, los de Hotelería) y exporta `SUBTIPOS_CONTINGENCIA`.
  3. Se corrigió el arnés de la prueba de accesibilidad del esqueleto de roles: ahora monta los mismos proveedores de diálogos y avisos que la app.

- Estado: **Implementado** en `paquete/p5`. Frontend: las pruebas de accesibilidad de historial, detalle, Por despachar y contingencia pasan a 1440 y 390 px, y «Por despachar» tiene pruebas propias de marcas (`a9d31e9`, rama `p5/t4d-pruebas`). Quedan fuera de la prueba automática el arrastre y la vista de peticiones con datos reales de la base.

---

### T5 · Corrección H-b: 409 `ya_enviado` con quién y hora

**Hacer** [API, «Cambios de estado»], [API 9], [LT 5.3], [LT 7.4]. Contexto: P4 y P3 responden 409 `ya_enviado` sin quién ni hora porque esos datos viven en `envio`, que es de P5 (nivel superior, no pueden importarlo). El hueco se cierra con un hook, sin importar `envios` desde niveles inferiores:
- En `envios/servicio.py`: `describir_envio(db, tipo, elemento_id) -> str | None` (`tipo` = `"peticion"` o `"dieta"`). Devuelve el `mensaje_conflicto` con quién confirmó o marcó el elemento y la hora local de Bogotá (`tiempo.a_local`), o `None` si no hay registro. Solo lee `envio` y las marcas de entrega; no escribe.
- En `envios/manejadores.py`: registra la función en `peticiones` (`registrar_descriptor_envio`, en `peticiones/puertos.py`) y en `programacion.servicio` (mismo patrón que `registrar_enriquecedor_envios`).
- P4 (`peticiones/servicio.py`): al modificar, cancelar o cancelar por novedad una petición `enviada`, llena `EstadoPeticion.mensaje_envio` con el descriptor (el campo ya existe en `peticiones/dominio.py`). Se mantiene el orden estado antes que versión.
- P3 (`programacion/servicio.py`): no se cambia. `cancelar_dieta` valida el corte antes que el estado (orden de la guía de P3, T5 y S-13), así que una dieta enviada responde `edicion_vencida`. El caso queda documentado y probado, no implementado. La rama de dietas de `describir_envio` queda sin uso; se mantiene por si P3 cambia el orden.

**Aceptación**
- Pruebas `test_hb_…` contra MySQL 8: cancelar una dieta enviada responde `edicion_vencida` (no `ya_enviado`, ver CL-11);
- `lint-imports` en verde: ningún módulo de nivel inferior a 5 importa `envios`.

- Estado: **Implementado** en `paquete/p5` (`a9d31e9`, rama `p5/t5-h-b`). Dos pruebas `test_hb_…` en `pruebas/modulos/envios/test_h_b_t5.py`: cancelar una petición enviada responde 409 `ya_enviado` con quién y la hora de Bogotá.
- **Desviaciones respecto del texto de arriba:**
  1. El gancho no vive en `peticiones/puertos.py`, sino en `peticiones/servicio.py` (`registrar_descriptor_envio`). Así P5 lo registra por su `servicio` público, como exige la regla de importación.
  2. El 409 de cancelar una dieta (P3) no se cambió. `cancelar_dieta` comprueba el corte antes que el estado, y una dieta enviada siempre está en una versión definitiva, así que el caso «dieta ya enviada» no es alcanzable con las reglas actuales.

---

## 5. Permisos que usa P5

| Permiso | Roles | Reservado al líder | Uso en P5 |
|---|---|---|---|
| `envios.confirmar` | `contratista` | No | `POST /envios`, `GET /envios*` (contratista) |
| `entregas.marcar` | `contratista` | No | `POST /marcas-entrega` |
| `cargas.contingencia_envios` | `contratista` | No | Subir/revisar/aplicar `PC-02` en `/contratista/contingencia` |
| Familia `hoteleria` | `hoteleria`, `hoteleria_lider` | No | Lectura en `GET /envios` y `GET /envios/{id}` |
| `envios.consultar` | `contratista`, `hoteleria` | No | Lectura en `GET /envios` y `GET /envios/{id}`. Vive en las semillas de acceso (P1) desde T3a; el dueño de P1 debe confirmarla (M-P5-1) |

---

## 6. Lo que P5 publica para los demás (contrato interno)

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `envios.servicio` | `envio_registrado(db, *, fecha, franja_id, seccion_id, paciente_id) -> bool` | P8 (`cierre/contingencia_envios.py`, `cierre/lector.py`) marca `ya_registrado` en PC-02. Firma exacta: la usa P8 tal cual |
| `envios.servicio` | `crear_envio_contingencia(db, *, fecha, franja_id, seccion_id, paciente_id, enviado_en, usuario_id, fila_carga_id) -> int` | P8 (`cierre`, PC-02) crea envíos de contingencia (`origen='contingencia'`, `tardio=True`). Firma exacta: la usa P8 tal cual |
| `envios.servicio` | `listar(db, usuario, dueno)` → `{"elementos", "total", "pagina", "tamano"}` | P8 (`cierre/registros.py`, fuente `envios`) en «Datos del periodo · Envíos». Lista blanca de filtros de T3 |
| `envios.servicio` | `detalle(db, usuario, registro_id)` → dict con `id`, `fecha`, `fila_carga_id` y `confirmado_por` (id o `{"id": …}`) | P8 (`cierre/registros.py`, `origen_envios`) para la Trazabilidad del registro |
| `envios.servicio` | `obtener_envio_para_liquidacion(db, envio_id)` | P10 (`liquidacion`) arma `servicio_prestado` al escuchar `ENVIO_CONFIRMADO` |
| `envios.servicio` | `resumen_envios_periodo(db, desde, hasta)` | P9 y P11 consultan métricas de cumplimiento y tardanza de envíos |
| `frontend/src/features/envios/` | `ConsultaEnvios`, `DetalleEnvioPage`, hooks de `api.js` | Reutilización en `/hoteleria/historiales/envios` y `Datos del periodo · Envíos` (P8) |
| `peticiones.puertos` y `programacion.servicio` | `registrar_descriptor_envio` (función `describir_envio` de P5) | P4 y P3 muestran quién y cuándo en sus 409 `ya_enviado` sin importar `envios` (H-b, T5) |

---

**Contrato de `ENTREGA_MARCADA` (H-P5-5).** Lo emite `POST /marcas-entrega` con `dieta_id`, `observacion_id` o `peticion_id` (según la clase), más `fecha`, `franja_id`, `seccion_id` y la bandera `no_elaborada` (`true` para no elaborada, `false` para no entregada). No usa texto en `clase` ni `marca`, porque el catálogo de eventos no admite cadenas libres. Está **propuesto a P9** en la guía de P9 (§1.4) y queda pendiente su aprobación.

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | [CF] dice que el envío se confirma por piso completo sin parciales y que la contingencia de envíos la carga Hotelería | Superado por [DT «Envíos»] y [API 9]: envío por sección o individual, y la contingencia `PC-02` la sube el **contratista** |
| 7.2 | En `docs/prototipo/p5/`, el detalle de envío y el botón «Descargar lista» (PDF) no tienen ficha aparte | `DetalleEnvioPage` se monta en `/contratista/envios/:id` y `/hoteleria/envios/:id`; la exportación PDF «Descargar lista» es de **P11** |

---

## 8. Definición de terminado de P5

- [ ] `POST /envios`, `GET /envios`, `GET /envios/{id}` y `POST /marcas-entrega` probados contra MySQL 8 (incluidos 400, 403, 409 `antes_del_corte`, `envio_vencido`, `ya_enviado`, `operacion_no_permitida`, `periodo_en_revision`, `periodo_aprobado`, `tarea_en_curso`).
- [ ] Todos los casos límite CL-01 a CL-11, `test_s15_…`, `test_s30_…`, `test_s33_…` y concurrencia (`dos_peticiones_a_la_vez`) en verde.
- [ ] H-b cerrado para peticiones: los 409 `ya_enviado` (CL-11) traen quién y hora, probados con `test_hb_…`. Para dietas, el caso no es alcanzable con el orden de P3 (CL-11) y se prueba que responde `edicion_vencida`.
- [ ] Tarea programada `revisar_limites_envio` en `envios/tareas.py` probada y `TP-04` actualizado.
- [ ] Pantallas `/contratista/despacho`, `/contratista/historial`, `/contratista/contingencia` y `/hoteleria/historiales/envios` implementadas en 1440 y 390 px con `renderizarConRouter`, Vitest + MSW + `axe` en verde.
- [ ] `ruff`, `lint-imports`, `pytest`, `npm run lint`, `npm run format:check`, `npm test` y `npm run build` en verde; `docs/sprints/` actualizado.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete P5 (módulo `envios` en backend, tarea `revisar_limites_envio` en `envios/tareas.py`, semillas y pantallas del contratista + historial compartido en frontend) del SGDA siguiendo `docs/guias/paquetes/p5-despacho-y-envios.md`. Lee primero la guía completa, `backend/README.md`, `frontend/README.md`, `backend/sgda/modulos/envios/modelos.py` y las secciones de la tabla 0.3. Recuerda: orden fijo de bloqueo `periodo -> version -> envio -> registros`, NVO nunca se envía ni se marca (S-33), envíos tardíos vencen al inicio de la siguiente franja normal (S-15) y el puerto `envios/puertos.py` desacopla P4 si aún no entra a `main`. Trabaja una tarea a la vez, en orden, empezando por T0. Ahora haz T0 y dime qué decisiones de la sección 3 necesitas que te responda.

# Guía de implementación · P7 · Médicos en hotelería

Ubicación en el repositorio: `docs/guias/paquetes/p7-medicos-hoteleria.md`. Versión 1.0 · 7 dic 2026.
Paquete P7 del plan de construcción del MVP (3 puntos, fase 2 · desde el día 3; persona E). Requisitos: RF-10, RF-11, RF-12, RNF-07, RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, cómo integrarse con los paquetes ya implementados (**B1**, **F1**, **P1**, **B2**, **P2**, **P6**), qué casos límite deben quedar blindados con pruebas y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar», más `backend/README.md`, `frontend/README.md` y el modelo existente en `backend/sgda/modulos/consumos_medicos/modelos.py`.
2. **P7 tiene cero dependencias faltantes:** todos sus proveedores (**B1**, **F1**, **P1**, **B2**, **P2** y **P6**) ya están construidos. Usa directamente sus servicios públicos sin crear dobles innecesarios.
3. Trabaja **una tarea a la vez** (sección 4), en el orden dado. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas) con sus pruebas.
4. Para cada pantalla de frontend, mira las fichas en `docs/prototipo/p7/` (y `docs/prototipo/b2/cargar-biometrico.md`) junto con sus nodos en Figma. Usa exclusivamente las piezas de F1 (`api()`, `Selector`, `Pantalla`, `SalirSinGuardar`, `DialogoConfirmacion`, `useEstadoDeConsulta`, `src/formato.js`, `src/preferencias.js`, `renderizarConRouter`) y `FormularioCarga` / `PanelRevisarCarga` de B2.
5. Cuando dos documentos se contradigan, aplica la sección 7 («Inconsistencias conocidas»). Si encuentras una contradicción nueva, anótala en el pull request.
6. Al terminar cada tarea, entrega en el pull request: qué hiciste, cómo probarlo, capturas en 1440 y 390 px si toca frontend, salida `EXPLAIN` donde aplique, qué quedó pendiente y qué decisiones tomaste.

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15], los criterios de aceptación de la tarea y la matriz de casos límite de la sección 2B.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita.
- P7 alimenta a **P8** (`PC-03` y pestañas de `Datos del periodo`), **P9** (`cierre`: novedades `comida_sin_convenio`, `comida_sobre_limite`, `diferencia_biometrico`) y **P10** (`liquidacion`: eventos `comida_registrada` y `comida_modificada`). Verifica que el contrato de la sección 6 quede limpio desde T4.

### 0.3 Documentos fuente

Abreviaturas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API v2.6.1; **[MD n]** modelo de datos v1.6.1; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[PROTO]** kit del prototipo; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | Leer antes de empezar |
|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | 4, 5.1–5.4, 6, 7.2–7.4, 9.4, 11.3–11.6, 12, 13, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | 1 completa (incl. 1.10), 5 (cargas de `biometrico`), 10 (reglas de convenios), **11 completa**, 12.1 (cargas tardías), 16, 17 |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | 1, 2.7, 2.9, 2.10, 10 (reglas de cupo y fechas especiales), **11 completa** (`marcacion`, `comida_medico`, `cambio_comida`) |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | «Convenios y médicos», «Archivos y almacenamiento», «Concurrencia» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | **S-01, S-02, S-03, S-06, S-07, S-08, S-17** |
| PROTO | Fichas de pantalla P7 | `docs/prototipo/p7/` y `docs/prototipo/b2/cargar-biometrico.md` | `README.md` y cada ficha antes de su tarea de frontend |
| CF/CM/FC | Diseño | `docs/prototipo/convenciones-figma.md`, `convenciones-movil.md`, `figma-cambios-29nov.md` | «Hotelería · Comidas de médicos», «Biométrico» |
| PLAN | Plan de construcción | `docs/plan-construccion-mvp.md` | Fila P7; «Trabajo repetido entre roles»; «Qué necesita cada paquete» |
| B1/F1 | Guías de uso reales | `backend/README.md`, `frontend/README.md` | Completos |

Orden de autoridad: respuestas del cliente y supuestos (DT, SUP) → MD → API → Figma con FC → CF y CM → LT → PLAN.

---

## 1. Qué entrega P7 y qué no

### 1.1 Entrega

| Pieza | Detalle | Fuente |
|---|---|---|
| Endpoints de médicos, comidas y marcaciones (backend) | `GET /medicos?q=`, `GET /comidas-medicos`, `POST /comidas-medicos`, `GET /comidas-medicos/{id}`, `PATCH /comidas-medicos/{id}`, `GET /medicos/{id}/comidas`, `GET /marcaciones` | [API 11], [MD 11] |
| Reglas puras de dominio (`consumos_medicos/dominio.py`) | Evaluación de `estado_convenio` (`dentro`, `sobre_limite`, `fuera_de_fecha`, `sin_convenio`) según día hábil vs fin de semana/festivo (S-01–S-03, S-07), resolución del menú digitado vs menú del convenio (`menu_de_convenio`, S-06), asignación de franja de médicos a la hora de marcación (S-08) y recálculo ordenado del mes | [API 11], [MD 10], [MD 11], [SUP S-01–S-08] |
| Lector del biométrico (`consumos_medicos/lector.py`) | Registrado en B2 (`cargas.servicio.registrar_lector`, `tipo = "biometrico"`): lee el reporte biométrico (S-17), crea `marcacion` (única por médico y hora), marca duplicados como `ya_registrado` en cargas tardías y cruza/enlaza `comida_medico.marcacion_id` | [LT 5.4], [API 5], [API 11], [API 12.1], [SUP S-17] |
| Manejador de eventos (`consumos_medicos/manejadores.py`) | `@eventos.al(Evento.CONVENIO_ACTUALIZADO)`: recalcula `estado_convenio` y `convenio_id` de las comidas del mes en periodos **no aprobados**, publicando `Evento.COMIDA_MODIFICADA` para las que cambien | [API 10], [API 17], [LT 6] |
| Enriquecimiento en P6 y servicios públicos para P8/P9/P10 | Registra el proveedor de uso de comidas en `convenios.servicio.registrar_proveedor_uso_comidas` (P6 D1); expone funciones públicas para P8 (`crear_comida_contingencia`, consultas de pestañas), P9 (cruce de cierre y ajustes) y P10 (lectura para `servicio_prestado`) | [LT 5.1], guía P6 §6 |
| Semillas de consumos médicos | `backend/sgda/semillas/consumos_medicos.py` (`depende_de=("parametros", "convenios")`): marcaciones y comidas sintéticas del mes del prototipo (una liquidable, una sin marcación, una sin convenio y una sobre límite) para pruebas de P8, P9 y P10 | [LT 13.6], [PLAN «Reglas» 4] |
| Pantallas de Hotelería y consulta de Docencia (frontend) | `frontend/src/features/consumos_medicos/`: `ConsultaComidasMedicos` (reutilizable en Comidas de médicos y `Datos del periodo · Comidas` de P8), `RegistrarComidaMedicoPage` (con aviso previo del estado frente al convenio al elegir médico y aviso 409 en periodo en revisión/aprobado), `DetalleEditarComidaMedicoPage` (con `version`, `motivo` y tabla `cambio_comida`), `ComidasDelMedicoPage` (Hotelería y Docencia), `ConsultaMarcaciones` (para `Datos del periodo · Marcaciones` de P8) y conexión de `CargarBiometrico` sobre B2 | [PROTO `p7/`], [PROTO `b2/cargar-biometrico.md`], [PLAN «Trabajo repetido»] |
| Pruebas | Suite backend contra MySQL 8 (incluidas `test_s01_…` a `test_s08_…`, `test_s17_…`, cruce biométrico en ambos órdenes, recálculo por `convenio_actualizado` y concurrencia) y suite frontend Vitest + MSW + `axe` | [LT 13.2] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Modelos `Marcacion`, `ComidaMedico`, `CambioComida` | Ya creados por B1 en T7 (`backend/sgda/modulos/consumos_medicos/modelos.py`); P7 pasa a ser su dueño | Guía B1 T7, [MD 11] |
| CRUD de médicos/convenios, festivos y lector Excel de Docencia | **P6** (`convenios`, nivel 3; ya implementado) | [LT 5.1], [API 10] |
| Flujo genérico de subida/revisión/aplicación de cargas (`POST /cargas`) | **B2** (`cargas`, nivel 2; ya implementado en `main`) | [LT 5.1], [API 5] |
| Lector de contingencia de comidas de médicos (`pc03`) y contenedor `Datos del periodo` | **P8** (`cierre`; llama a `consumos_medicos.servicio.crear_comida_contingencia` y monta `ConsultaComidasMedicos` y `ConsultaMarcaciones` de P7) | [PLAN fila P8], [API 12] |
| Novedades de cierre (`comida_sin_convenio`, `comida_sobre_limite`, `diferencia_biometrico`) | **P9** (`cierre`, nivel 6) | [API 12] |
| Exportación `GET /medicos/{id}/comidas/exportar` | **P11** | [PLAN «Reglas» 1], [API 1.8] |

### 1.3 Relaciones con otros paquetes

| Relación | Paquete / Nivel | Cómo se conecta P7 | Estado actual |
|---|---|---|---|
| **Usa (infraestructura)** | **B1** (`core` n0, `auditoria` n1) | `@caso_de_uso`, `@con_idempotencia`, `bloquear`, `mensaje_conflicto`, `Codigos.*`, `Evento.COMIDA_REGISTRADA`, `Evento.COMIDA_MODIFICADA`, `@eventos.al(Evento.CONVENIO_ACTUALIZADO)`, `paginacion.*`, `tiempo.*`, `auditoria.servicio.registrar` | **Implementado en `main`** |
| **Usa (frontend)** | **F1** (`frontend`) | `api()`, `erroresDeCampo`, `Selector`, `Pantalla`, `SalirSinGuardar`, `DialogoConfirmacion`, `useEstadoDeConsulta`, `src/formato.js`, `src/preferencias.js`, `renderizarConRouter` | **Implementado en `main`** |
| **Usa (usuarios)** | **P1** (`acceso` n1) | `acceso.servicio.obtener_usuario_resumen`, `obtener_usuarios_resumen`, permisos `comidas_medicos.registrar`, `cargas.biometrico` | **Implementado en `main`** |
| **Usa (cargas)** | **B2** (`cargas` n2) | `cargas.servicio.registrar_lector` (`Lector` de `cargas.dominio`) para `tipo = "biometrico"` | **Implementado en `main`** |
| **Usa (franjas, ítems, periodo)** | **P2** (`parametros` n2) | `exigir_periodo_abierto`, `validar_fecha_no_en_periodo_aprobado`, `periodo_de_fecha`, `obtener_franjas_del_dia`, `obtener_item` | **Implementado en `main`** |
| **Usa + registra gancho** | **P6** (`convenios` n3) | `obtener_convenio_mes`, `es_dia_habil`, `buscar_medico_por_documento`, y registra proveedor en `registrar_proveedor_uso_comidas` | **Implementado en `main`** |
| **Expone a** | **P8, P9** (`cierre` n6) y **P10** (`liquidacion` n7) | `crear_comida_contingencia`, `comidas_del_periodo_para_cruce`, `aplicar_ajuste_comida`, `obtener_comida_para_liquidacion` + eventos `COMIDA_REGISTRADA` y `COMIDA_MODIFICADA` | Futuro |

---

## 2. Restricciones que no se negocian

1. `consumos_medicos` es **nivel 4**: solo importa `core`, `auditoria`, `acceso`, `cargas`, `parametros` y `convenios` (siempre por su `servicio` público). **Nunca** importa `peticiones` (mismo nivel 4) ni `envios`, `cierre`, `liquidacion` o `reportes` (niveles 5–7) [LT 5.1], [LT 5.3].
2. **Las comidas de médicos NO pasan por programación, cortes ni envíos** [API 10], [SUP Confirmados]: nunca consultar `programacion`, `peticiones` ni `envios`.
3. **Columna `liquidable` generada en MySQL:** `ComidaMedico.liquidable` es `Computed("estado_convenio = 'dentro' and marcacion_id is not null", persisted=True)` (`modelos.py`). Nunca asignarla en Python; siempre hacer `db.flush()` y `db.refresh(comida)` si se necesita leerla tras insertar/actualizar.
4. **No se rechaza registrar una comida por falta de convenio o exceso de cupo:** siempre se guarda con su `estado_convenio` real (`dentro`, `sin_convenio`, `sobre_limite`, `fuera_de_fecha`), y `GET /medicos?q=` informa al usuario antes de guardar [API 11].
5. **Unicidades respaldadas por BD:** `medico_fecha_franja` (`ComidaMedico`) → `409 Codigos.YA_EXISTE` con quién la registró (via `with db.begin_nested():` y `acceso.servicio.obtener_usuario_resumen`); `uq_comida_medico_marcacion` (`ComidaMedico.marcacion_id`, migración `f6a9d5e7b143`) respalda la relación 1-a-1 (`S-41`/`CL-12`); `medico_marcada` (`Marcacion`) → deduplicación idempotente en el biométrico.
6. **Bloqueos en `ORDEN_BLOQUEO` (`periodo -> registros`), `version` en `PATCH` (`409 cambio_concurrente`), `@con_idempotencia` en `POST /comidas-medicos`, `Annotated[Filtros, Query()]` en listas y cero `DELETE`** [LT 7.3–7.4], [LT 9.1].
7. **Nunca datos personales** (nombre ni documento del médico) en logs ni en `evento_pendiente` (`Evento.COMIDA_REGISTRADA` / `COMIDA_MODIFICADA` solo llevan `comida_medico_id`, `medico_id`, `fecha`, `franja_id`, `liquidable`).
8. **Todo cambio en `PATCH /comidas-medicos/{id}` exige `motivo`** y escribe una fila en `cambio_comida` por cada campo modificado más `auditoria.servicio.registrar` en la misma transacción.
9. Rama del paquete `paquete/p7`; ramas de tarea `p7/<slug>` sacadas siempre de `paquete/p7`. Commits `tipo(consumos_medicos): descripción` en español.

---

## 2B. Matriz de casos límite (análisis obligatorio y pruebas)

| # | Escenario límite | Comportamiento esperado | Código / Regla |
|---|---|---|---|
| CL-01 | **Día hábil vs sábado/domingo/festivo (S-01, S-02, S-03, S-07)** | En día hábil: cuenta contra `cupo_comida.cantidad` del mes para esa franja (`< cupo` → `dentro`, `>= cupo` → `sobre_limite`). En sábado, domingo o festivo: `dentro` SOLO si existe `fecha_especial(convenio_id, fecha, franja_id)`; si no, `fuera_de_fecha`. **Una comida en fin de semana/festivo NUNCA consume el cupo de días hábiles** | [MD 10], [SUP S-01–S-03, S-07] |
| CL-02 | **Cruce comida ↔ marcación en ambos órdenes** | Si llega primero la comida y luego el biométrico → el lector enlaza `comida_medico.marcacion_id` y publica `COMIDA_MODIFICADA`. Si llega primero el biométrico y luego `POST /comidas-medicos` → el registro busca automáticamente la `Marcacion` libre de `(medico_id, fecha, franja_id)` y la enlaza en la misma transacción | [API 11], [MD 11] |
| CL-03 | **Múltiples marcaciones del mismo médico en la misma franja el mismo día** | `Marcacion` permite distintas horas (`medico_marcada`), pero `ComidaMedico` enlaza la primera marcación disponible de esa franja; las adicionales del mismo médico en la misma franja quedan sin comida asociada y no duplican comida ni liquidación | [MD 11] |
| CL-04 | **Marcación biométrica fuera del horario de cualquier franja de médicos** | Se guarda `Marcacion` con `franja_id = NULL` (no falla la carga), visible en `GET /marcaciones?con_comida=false` para auditoría de hotelería. Nota: las franjas de médicos vigentes del contrato (`06:00–21:00`) no cruzan la medianoche; si un contrato futuro definiera una franja nocturna con `hasta < desde`, habrá que extender `franja_de_marcacion` para rangos que crucen medianoche | [MD 11 `marcacion`], [SUP S-41] |
| CL-05 | **Recálculo por evento `convenio_actualizado` (o cambio de festivo)** | El manejador es **idempotente**: recalcula en orden determinista (`fecha ASC, id ASC`) las comidas del mes afectado que pertenezcan a periodos **editables** (`abierto` o `en_revision`, excluyendo `aprobado` y `cerrando`), respetando `ORDEN_BLOQUEO` y preservando el consumo de cupo de las comidas en periodos `aprobado`/`cerrando` del mismo mes (`usadas_iniciales`). **Nunca modifica comidas en un periodo `aprobado` ni `cerrando`.** Si el cupo bajó de 20 a 15, las primeras 15 de días hábiles quedan `dentro` y de la 16 en adelante pasan a `sobre_limite` | [API 10], [MD 2.9] |
| CL-06 | **Menú omitido (`menu_de_convenio = True`) vs digitado (`False`) y menú vegetariano (S-06)** | Si no se envía `menu_dieta_id`, se selecciona el ítem `menu_medico` activo (`activo = True`, `sin_servicio = False`) de esa franja correspondiente al `tipo_menu` del convenio (`normal` o `vegetariano`). Si el médico no tiene convenio vigente y no se envió `menu_dieta_id`, aplicar D1 (`S-40`: exigir `menu_dieta_id`, 400). Validar siempre que `menu_dieta.categoria == 'menu_medico'`, `activo = True` y `sin_servicio = False` (400 si envían dieta de paciente, adicional o menú inactivo) | [API 11], [SUP S-06, S-40] |
| CL-07 | **Franjas de médicos y refrigerio de médicos (S-08)** | Solo aceptar franjas normales **activas** (`tipo == 'normal'`, `activa = True`) con `aplica_a in ('medicos', 'ambos')`, incluido el refrigerio de médicos (20:00–21:00); si envían una franja inactiva, exclusiva de pacientes o intermedia → `400 datos_invalidos` | [SUP S-08], [MD 6] |
| CL-08 | **Periodo `cerrando`, `en_revision` o `aprobado` en formulario vs biométrico** | `POST /comidas-medicos` y `PATCH /comidas-medicos/{id}` → `409 Codigos.PERIODO_APROBADO` si `aprobado`, `409 Codigos.PERIODO_EN_REVISION` si `en_revision`, y **`409 Codigos.TAREA_EN_CURSO`** si `cerrando` (el frontend muestra el aviso correspondiente). El **lector del biométrico** SÍ se admite en `en_revision` (`tardia = true`), marcando marcaciones repetidas como observación `ya_registrado` y enlazando comidas pendientes; además **revalida** el estado del periodo en `aplicar()` (omitiendo si pasó a `aprobado` o `cerrando`) y marca `fuera_del_periodo` si no existe periodo para la fecha | [API 1.10], [API 12.1] |
| CL-09 | **`PATCH /comidas-medicos/{id}` cambiando `fecha` o `franja_id`** | Patrón sin invertir `ORDEN_BLOQUEO`: leer `fecha` sin lock → bloquear periodo(s) en orden determinista → bloquear `ComidaMedico` → revalidar `fecha`. Recalcular `convenio_id`, `estado_convenio` y reenlazar `marcacion_id` (soltando la anterior y buscando una en la nueva franja); si cambia de mes, recalcular el cupo de ambos meses. Si `menu_dieta_id` no se envía al cambiar de franja: cuando `menu_de_convenio = True`, se resuelve del nuevo convenio/franja; cuando `menu_de_convenio = False` y el menú anterior ya no aplica a la nueva franja, se exige `menu_dieta_id` (`400 datos_invalidos`). Registrar cada campo en `cambio_comida` | [API 11], [LT 7.4] |
| CL-10 | **Documento del médico en biométrico inexistente en `medico`** | En el lector del biométrico, si el documento no existe aún en `medico`, generar observación `inconsistencia` / `error` (o crear médico según D2) sin tumbar las demás filas de la carga | [API 5], [SUP S-17] |

---

## 3. Decisiones que el agente no toma solo

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | Si hotelería registra una comida de un médico **sin convenio** (`sin_convenio`) y no digita `menu_dieta_id`, ¿se rechaza o se asigna el menú `normal` de la franja? | **Acordado (`S-40`):** exigir `menu_dieta_id` explícitamente (`400 datos_invalidos` si se omite), parametrizado en `dominio.EXIGIR_MENU_SIN_CONVENIO = True` para ajustarlo fácilmente si el cliente pide menú por defecto | T1 |
| D2 | En el lector del biométrico (S-17, aún sin archivo real), ¿qué columnas mínimas esperar y qué hacer si un documento no existe en `medico`? | Ubicar columnas por encabezado normalizado (`Documento`, `Fecha` / `Fecha y hora`, `Nombre` opcional) leyendo `Documento` como texto; si el documento no existe en `medico`, marcar observación de fila para revisión (no crear médicos fantasma desde el biométrico) y dejar el parseo aislado en `lector.py` para ajustarlo con el archivo real (S-17) | T3 |
| D3 | ¿Qué tolerancia en minutos aplica para asociar `marcada_en` a una franja de médicos cuando un médico marca 10–15 min antes de abrir la franja? | **Acordado (`S-41`):** coincidencia exacta dentro de `[desde, hasta]` (`TOLERANCIA_MARCACION_MIN = 0` en `dominio.py`), asumiendo franjas dentro del mismo día calendario (sin cruce de medianoche); las marcaciones fuera de horario se guardan con `franja_id = NULL` sin rechazarse ni enlazarse automáticamente, pasando la comida sin marcación a novedad `diferencia_biometrico` en P9 (`CL-12`) | T1 |
| D4 | ¿`GET /medicos?q=` busca únicamente en la tabla `medico` de P6 (sin crear un segundo catálogo)? | Sí: delega la búsqueda en `convenios.servicio` (si P6 no tiene `buscar_medicos(db, q)`, agregar esa función pública por PR pequeño a P6) y enriquece cada médico con su convenio del mes y comidas usadas del mes actual | T2 |

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

**Hacer**
- Leer las secciones de la tabla 0.3, `backend/README.md`, `frontend/README.md`, `backend/sgda/modulos/consumos_medicos/modelos.py` y los servicios públicos reales de `cargas` (B2), `parametros` (P2) y `convenios` (P6).
- Confirmar las decisiones D1–D4 de la sección 3 con quien supervisa.

**Aceptación**
- Rama `paquete/p7` creada a partir de `main` y D1–D4 acordadas.

---

### T1 · Reglas puras de dominio (`consumos_medicos/dominio.py`) y pruebas unitarias

**Hacer** [API 11], [MD 10], [MD 11], [SUP S-01–S-08]:
- Crear `backend/sgda/modulos/consumos_medicos/dominio.py` (sin SQLAlchemy ni FastAPI):
  - `evaluar_estado_convenio(fecha, franja_id, convenio, es_habil, usadas_habiles_mes)` → `(estado_convenio, convenio_id)` cubriendo CL-01 (`dentro`, `sobre_limite`, `fuera_de_fecha`, `sin_convenio`).
  - `resolver_menu_comida(menu_enviado, franja, convenio, catalogo_medicos_franja)` → `(menu_dieta_id, menu_de_convenio)` cubriendo CL-06 y D1.
  - `franja_de_marcacion(instante_local, franjas_medicos)` → `franja_id | None` (CL-04, CL-07, D3).
  - `recalcular_estados_mes(comidas_ordenadas, convenio, festivos)` (orden determinista `fecha ASC, id ASC`, CL-05).

**Aceptación**
- Pruebas unitarias puras (`test_dominio.py`) cubriendo `test_s01_…`, `test_s02_…`, `test_s06_…`, `test_s07_…`, `test_s08_…` y todos los casos de CL-01, CL-04, CL-05, CL-06, CL-07.

---

### T2 · Registro, edición y consultas de comidas (`POST/GET/PATCH /comidas-medicos`, `GET /medicos*`)

**Hacer** [API 11], [MD 11]:
- Crear `esquemas.py` (`extra="forbid"`, `FiltrosComidas(FiltrosBase, RangoFechas)`, `FiltrosMarcaciones(FiltrosBase, RangoFechas)`), `repositorio.py`, `servicio.py` y `api.py`:
  - `POST /comidas-medicos` (`comidas_medicos.registrar`, `@con_idempotencia`):
    1. `parametros.exigir_periodo_abierto(db, datos.fecha)` (bloqueo de periodo primero; `409 periodo_aprobado`, `409 periodo_en_revision` o `409 tarea_en_curso` si está `cerrando`).
    2. Validar franja de médicos (CL-07) y resolver menú (CL-06).
    3. Evaluar `estado_convenio` vía `convenios.servicio` (`obtener_convenio_mes`, `es_dia_habil`) y contar usadas hábiles del mes.
    4. Buscar `Marcacion` libre del `(medico_id, fecha, franja_id)` para enlazar `marcacion_id` automáticamente (CL-02).
    5. Insertar `ComidaMedico` con `with db.begin_nested():` (capturando `medico_fecha_franja` → `409 Codigos.YA_EXISTE` con nombre del registrador vía `acceso.servicio.obtener_usuario_resumen`), refrescar `liquidable`, registrar en `auditoria.servicio.registrar` y publicar `Evento.COMIDA_REGISTRADA`.
  - `PATCH /comidas-medicos/{id}` (`comidas_medicos.registrar`):
    - Patrón de bloqueo sin invertir `ORDEN_BLOQUEO` (leer `fecha` sin lock → bloquear periodo(s) → `bloquear(db, ComidaMedico, id)` → revalidar `fecha`), exige `version` (`409 cambio_concurrente`) y `motivo`.
    - Recalcula convenio/marcación si cambió fecha/franja/médico (CL-09), guarda una fila por campo en `cambio_comida`, registra bitácora y publica `Evento.COMIDA_MODIFICADA`.
  - `GET /comidas-medicos`, `GET /comidas-medicos/{id}`, `GET /medicos?q=` (D4), `GET /medicos/{id}/comidas` (`hoteleria` y `docencia`), `GET /marcaciones` (`hoteleria`). Resolver usuarios en lote con `acceso.servicio.obtener_usuarios_resumen` y revisar `EXPLAIN` sobre `(fecha, franja_id)`, `(medico_id, fecha)` y `(fecha, medico_id)`.

**Aceptación**
- Pruebas contra MySQL 8: todos los `estado_convenio`, `liquidable` generado correctamente al enlazar marcación, `409 ya_existe`, `409 cambio_concurrente`, `409 periodo_en_revision`, `cambio_comida` por campo, filtros desconocidos → `400 filtro_no_permitido`, `EXPLAIN` en el PR.

---

### T3 · Lector del biométrico (`consumos_medicos/lector.py`) y manejador `convenio_actualizado`

**Hacer** [API 5], [API 11], [API 12.1], [API 17], [LT 5.4], [SUP S-17]:
- Crear `backend/sgda/modulos/consumos_medicos/lector.py` implementando `cargas.dominio.Lector` (`tipo = "biometrico"`) y registrándolo con `cargas.servicio.registrar_lector(...)`:
  - Leer archivo Excel/CSV del biométrico (D2, S-17), validar fecha/hora y documento como texto, detectar franja de médicos (`franja_de_marcacion`, CL-04), validar periodo de cada fila (admitiendo `abierto` y `en_revision` sin mezclarlos; en `aprobado` → `fuera_del_periodo`; marcación ya existente → `ya_registrado`).
  - Al `aplicar(db, fila_carga)`: insertar `Marcacion` (idempotente), buscar `ComidaMedico` sin `marcacion_id` para `(medico_id, fecha, franja_id)` y enlazarla (CL-02), publicando `Evento.COMIDA_MODIFICADA` cuando cambie `liquidable`.
- Crear `backend/sgda/modulos/consumos_medicos/manejadores.py` con `@eventos.al(Evento.CONVENIO_ACTUALIZADO)`:
  - Recalcular `estado_convenio` y `convenio_id` de las comidas del mes en periodos **no aprobados** (CL-05), publicando `Evento.COMIDA_MODIFICADA` solo para las filas que cambiaron.

**Aceptación**
- Pruebas integradas con B2 usando un Excel biométrico sintético (`test_s17_…`): carga en periodo abierto, carga tardía en periodo `en_revision` con duplicado `ya_registrado`, enlace retroactivo de comidas previas (CL-02), y recálculo idempotente al recibir `CONVENIO_ACTUALIZADO` sin tocar periodos aprobados (CL-05).

---

### T4 · Integración con P6, servicios públicos para P8/P9/P10 y semillas

**Hacer** [LT 5.1], [LT 13.6], guía P6 §6:
- En `backend/sgda/modulos/consumos_medicos/manejadores.py` (submódulo auto-importado por `main.py` y `trabajador.py`), registrar el proveedor de uso de comidas con `convenios.servicio.registrar_proveedor_uso_comidas(fn)` respetando la firma exacta `(db, mes, medico_ids) -> dict[int, dict[int, int]]` (mapa `medico_id -> {franja_id: comidas_usadas_en_dias_habiles}`), para que `GET /convenios?mes=` muestre conteos reales.
- Exponer en `consumos_medicos/servicio.py` las funciones públicas de la sección 6 (sin `@caso_de_uso`, corren en la transacción del llamador): `crear_comida_contingencia`, `comidas_del_periodo_para_cruce`, `aplicar_ajuste_comida`, `obtener_comida_para_liquidacion`.
- Crear `backend/sgda/semillas/consumos_medicos.py` con `registrar_grupo("consumos_medicos", sembrar, depende_de=("parametros", "convenios"), ya_aplicado=_ya_aplicado)`.
- Pruebas de concurrencia con `dos_peticiones_a_la_vez` (dos `POST /comidas-medicos` simultáneos para el mismo médico/fecha/franja → uno 201, otro 409 `ya_existe`; dos `PATCH` con misma `version` → uno 200, otro 409 `cambio_concurrente`).

**Aceptación**
- `GET /convenios?mes=` muestra conteos reales de comidas usadas; semillas idempotentes; pruebas de concurrencia y `lint-imports` en verde.

---

### T5 · Frontend: Comidas de médicos, Registrar/Editar comida, Comidas del médico y Marcaciones

**Hacer** en `frontend/src/features/consumos_medicos/` siguiendo `docs/prototipo/p7/` (`comidas-medicos.md`, `registrar-comida-medico.md`, `detalle-editar-comida-medico.md`) y `docs/prototipo/b2/cargar-biometrico.md`:
- `api.js`: hooks TanStack Query con claves `['consumos_medicos', ...]` invalidando también `['convenios']`.
- `ConsultaComidasMedicos` (componente compartido para Comidas de médicos y `Datos del periodo · Comidas` de P8) con `Selector`, `CampoTexto`, `Tabla`/`FilaLista`, `src/formato.js`, `src/preferencias.js` y `useEstadoDeConsulta`.
- `RegistrarComidaMedicoPage`: buscador de médico (`GET /medicos?q=`) y consulta de festivos (`GET /festivos?anio=`, P6) mostrando **antes de guardar** su convenio del mes, cupo usado/restante y aviso si quedará `sin_convenio`, `sobre_limite` o `fuera_de_fecha` (incluyendo festivos entre semana, S-07); regenera la `Idempotency-Key` ante cambios del formulario; manejo explícito de `409 periodo_en_revision` / `periodo_aprobado` / `tarea_en_curso` (remitiendo a contingencia PC-03 o ajuste); `erroresDeCampo` y `SalirSinGuardar`.
- `DetalleEditarComidaMedicoPage`: detalle con estado de marcación, tabla de `cambio_comida` y edición con `version` y `motivo`.
- `ComidasDelMedicoPage` (montada en Hotelería y Docencia) y `ConsultaMarcaciones` (reutilizable en `Datos del periodo · Marcaciones` de P8).
- Registrar rutas en `src/rutas/` alineadas con `frontend/src/rutas/menus.js`: Hotelería (`/hoteleria/medicos/comidas`, `/hoteleria/medicos/comidas/nueva`, `/hoteleria/medicos/comidas/:id`, `/hoteleria/medicos/:id/comidas`) y Docencia (`/docencia/medicos/:id/comidas`).

**Aceptación**
- Pruebas Vitest + MSW con `renderizarConRouter` para Hotelería y Docencia (verificando que Docencia solo ve lectura en `/docencia/medicos/:id/comidas`), `npm run lint`, `npm run format:check`, `npm test`, `npm run build` y `axe` en verde en 1440 y 390 px.

---

## 5. Permisos que usa P7

| Permiso | Roles | Reservado al líder | Uso en P7 |
|---|---|---|---|
| `comidas_medicos.registrar` | `hoteleria` | No | `POST /comidas-medicos`, `PATCH /comidas-medicos/{id}`, `GET /comidas-medicos*`, `GET /marcaciones` |
| `cargas.biometrico` | `hoteleria` | No | `POST /cargas` (`tipo = biometrico`) |
| `convenios.cargar` *(lectura compartida)* | `docencia` | No | Lectura de `GET /medicos?q=` y `GET /medicos/{id}/comidas` |

---

## 6. Lo que P7 publica para los demás (contrato interno)

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `consumos_medicos.servicio` | `crear_comida_contingencia(db, ...)` | P8 (`cierre`, PC-03) crea comidas de médicos en contingencia |
| `consumos_medicos.servicio` | `comidas_del_periodo_para_cruce(db, desde, hasta)` | P9 (`cierre`) detecta `comida_sin_convenio`, `comida_sobre_limite` y `diferencia_biometrico` (excluye comidas con `anulada = True`) |
| `consumos_medicos.servicio` | `aplicar_ajuste_comida(db, ...)` | P9 (`cierre`) anula (`anulada = True`, excluida de cupos, `CONVENIO_ACTUALIZADO`, biométrico y cruce P9; conserva la clave única `(medico_id, fecha, franja_id)` sin `DELETE`, por lo que para corregir en el mismo turno se usa `accion="modificar"`), modifica (incl. `desvincular_marcacion=True`) o añade comidas desde `POST /ajustes` en la misma transacción |
| `consumos_medicos.servicio` | `obtener_comida_para_liquidacion(db, comida_medico_id)` | P10 (`liquidacion`) arma la fila de `servicio_prestado` al escuchar `COMIDA_REGISTRADA`/`COMIDA_MODIFICADA` |
| `frontend/src/features/consumos_medicos/` | `ConsultaComidasMedicos`, `ConsultaMarcaciones`, `ComidasDelMedicoPage` | Montaje en `Datos del periodo` (P8) y consulta desde Docencia (P6) |

---

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | `docs/prototipo/p7/README.md` lista solo 2 pantallas y omite `detalle-editar-comida-medico.md` (que sí existe) y `Comidas del médico` | Implementar las 3 fichas de `docs/prototipo/p7/` más `ComidasDelMedicoPage` y `ConsultaMarcaciones` exigidos por [API 11] y [PLAN fila P7] |
| 7.2 | `GET /medicos/{id}/comidas/exportar` aparece en [API 11] | Según [PLAN «Reglas» 1], la exportación común es de **P11**; P7 deja lista la consulta filtrada |
| 7.3 | [PLAN «Antes de empezar»] menciona que falta diseñar en Figma la pantalla de comida de médico en periodo aprobado o en revisión | Mostrar un Aviso estándar de F1 (sin permiso / periodo cerrado) y manejar `409 periodo_en_revision` / `periodo_aprobado` guiando a contingencia PC-03 o ajuste |

---

## 8. Definición de terminado de P7

- [ ] Todos los endpoints de [API 11] implementados y probados contra MySQL 8 (incluidos 400, 403, 409 `ya_existe`, `cambio_concurrente`, `periodo_en_revision`, `periodo_aprobado`).
- [ ] Todos los casos límite CL-01 a CL-10 y `test_s01_…`, `test_s02_…`, `test_s06_…`, `test_s07_…`, `test_s08_…`, `test_s17_…` en verde.
- [ ] Lector del biométrico registrado en B2 y probado tanto en periodo abierto como en carga tardía (`en_revision`).
- [ ] Manejador `CONVENIO_ACTUALIZADO` idempotente y verificado (nunca toca periodos aprobados).
- [ ] Proveedor de uso de comidas conectado con P6 (`GET /convenios?mes=` refleja uso real).
- [ ] Pantallas de `docs/prototipo/p7/` + `ComidasDelMedicoPage` + `ConsultaMarcaciones` implementadas en 1440 y 390 px con `renderizarConRouter`, Vitest + MSW + `axe` en verde.
- [ ] `ruff`, `lint-imports`, `pytest`, `npm run lint`, `npm run format:check`, `npm test` y `npm run build` en verde; `docs/sprints/` actualizado.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete P7 (módulo `consumos_medicos` en backend, lector del biométrico sobre B2, manejador `convenio_actualizado`, semillas y pantallas de comidas de médicos en frontend) del SGDA siguiendo `docs/guias/paquetes/p7-medicos-hoteleria.md`. Lee primero la guía completa, `backend/README.md`, `frontend/README.md`, `backend/sgda/modulos/consumos_medicos/modelos.py` y las secciones de la tabla 0.3. Recuerda: `liquidable` es columna generada en MySQL, no se rechaza registrar comidas sin convenio (solo se clasifica `estado_convenio`), las comidas de médicos nunca pasan por programación/envíos y `CONVENIO_ACTUALIZADO` nunca toca periodos aprobados. Trabaja una tarea a la vez, en orden, empezando por T0. Ahora haz T0 y dime qué decisiones de la sección 3 necesitas que te responda.

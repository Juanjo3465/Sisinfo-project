# Guía de implementación · P9 · Cierre del periodo, novedades y ajustes

Ubicación en el repositorio: `docs/guias/paquetes/p9-cierre-novedades-ajustes.md`. Versión 1.0 · 7 dic 2026.
Paquete P9 del plan de construcción del MVP (6 puntos, fase 3 · desde el día 3; persona F en equipo de 6 / persona E en equipo de 5). Requisitos: RF-24 (cerrar y aprobar), RF-25, RF-29, RNF-07, RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, cómo convivir limpiamente con **P8** dentro del mismo módulo `cierre`, cómo trabajar en paralelo sobre semillas sin bloquearse por P4/P5, qué casos límite deben quedar blindados con pruebas y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar», más `backend/README.md`, `frontend/README.md` y el modelo existente en `backend/sgda/modulos/cierre/modelos.py`.
2. **Convivencia con P8 dentro de `sgda/modulos/cierre/`:** P8 y P9 comparten el módulo `cierre` (nivel 6). P9 construye el flujo de cierre, novedades, ajustes, aprobación y revisión de datos tardíos, dejando reservados `cierre/lector.py` y `cierre/registros.py` (y `datos-del-periodo.md` en frontend) para P8 sin mezclarse.
3. **Trabajo en paralelo sobre semillas:** si P3, P4, P5 o P7 aún no están todos en `main`, P9 se construye y prueba completo contra el contrato público de esos módulos (puertos/dobles en pruebas) y un periodo semilla `en_revision` con una novedad de cada tipo [PLAN «Qué necesita cada paquete»].
4. Trabaja **una tarea a la vez** (sección 4), en el orden dado. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas) con sus pruebas.
5. Para cada pantalla de frontend, mira las fichas en `docs/prototipo/p9/` (excepto `datos-del-periodo.md`, que es de P8) y sus nodos en Figma, usando exclusivamente las piezas de F1 (`api()`, `Selector`, `Pantalla`, `SalirSinGuardar`, `DialogoConfirmacion`, `useTrabajo`, `useEstadoDeConsulta`, `src/formato.js`, `src/preferencias.js`, `renderizarConRouter`).
6. Al terminar cada tarea, entrega en el pull request: qué hiciste, cómo probarlo, capturas en 1440 y 390 px si toca frontend, salida `EXPLAIN` donde aplique, qué quedó pendiente y qué decisiones tomaste.

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15], los criterios de aceptación de la tarea y la matriz de casos límite de la sección 2B.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita.
- Presta especial atención a la **idempotencia** del cruce (`UniqueConstraint(periodo_id, clave)`), al **orden de bloqueo** (`periodo -> registros`) y al **ciclo de FK** entre `novedad.ajuste_id` y `ajuste.novedad_id`.

### 0.3 Documentos fuente

Abreviaturas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API v2.6.1; **[MD n]** modelo de datos v1.6.1; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[PROTO]** kit del prototipo; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | Leer antes de empezar |
|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | 4, 5.1–5.4, 6, 7.2–7.6, 8, 9.4, 11.3–11.6, 12, 13, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | 1 completa (incl. 1.7, 1.10), 4 (avisos), **12 y 12.1 completas**, 16, 17 |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | 1, **2.7, 2.8, 2.9**, **12 completa** (`novedad`, `novedad_destino`, `seguimiento_novedad`, `ajuste`, `ajuste_detalle`) |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | «Cierre y novedades», «Ajustes», «Datos tardíos», «Eventos y trabajos» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | **S-14, S-26** |
| PROTO | Fichas de pantalla P9 | `docs/prototipo/p9/` (salvo `datos-del-periodo.md`) | `README.md` y cada ficha antes de su tarea de frontend |
| CF/CM/FC | Diseño | `docs/prototipo/convenciones-figma.md`, `convenciones-movil.md`, `figma-cambios-29nov.md` | «Hotelería · Cierre y novedades», «Datos tardíos» |
| PLAN | Plan de construcción | `docs/plan-construccion-mvp.md` | Fila P9; «Trabajo repetido entre roles»; «Qué necesita cada paquete» |
| B1/F1 | Guías de uso reales | `backend/README.md`, `frontend/README.md` | Completos |

Orden de autoridad: respuestas del cliente y supuestos (DT, SUP) → MD → API → Figma con FC → CF y CM → LT → PLAN.

---

## 1. Qué entrega P9 y qué no

### 1.1 Entrega

| Pieza | Detalle | Fuente |
|---|---|---|
| Detalle, cierre y aprobación de periodo (backend) | `GET /periodos/{id}`, `POST /periodos/{id}/cerrar` (202, manual con `justificacion`), `POST /periodos/{id}/aprobar`, tarea programada `cerrar_periodos` (00:05 Bogotá, TP-04), trabajo `cruzar_periodo` y trabajo `revisar_periodo` (datos tardíos) | [API 12], [API 12.1], [MD 2.8–2.9], `docs/tareas-pendientes.md` |
| Las 8 novedades y su ciclo completo (backend) | `GET /novedades` (bandeja filtrada por `novedad_destino` del rol), `GET /novedades/{id}`, `POST /novedades/{id}/seguimientos`, `POST /novedades/{id}/cerrar` (`nutricion`/`enfermeria` solo `muchas_peticiones`), `POST /novedades/{id}/resolver` (líder de hotelería, con ajuste opcional en la misma tx) | [API 12], [MD 2.7], [MD 12] |
| Manejadores de eventos (`cierre/manejadores.py`) | Escucha `PETICION_REGISTRADA`, `PETICION_CANCELADA`, `ENTREGA_MARCADA`, `LIMITE_ENVIO_PASADO` y `DATOS_TARDIOS_INCLUIDOS` (encola `revisar_periodo`) | [LT 6], [API 17] |
| Ajustes y previsualización (backend) | `POST /ajustes/previsualizar`, `POST /ajustes` (`anadir`, `anular`, `modificar` vía servicios de los módulos dueños, y `valor` solo monto S-26), `GET /periodos/{id}/ajustes`, `GET /ajustes/{id}` | [API 12], [MD 12], [SUP S-26] |
| Avisos de novedades en `inicio` (`cierre/resumen.py`) | Registra en `inicio.registrar_avisos` las novedades abiertas destinadas a cada rol (`nutricion`, `enfermeria`, `contratista`, `docencia`, `hoteleria`) y el resumen de cierre para Hotelería | [API 4], [LT 5.4] |
| Semillas de cierre | `backend/sgda/semillas/cierre.py` (`depende_de=("parametros",)`): un periodo semilla en `en_revision` con una novedad de cada tipo y un ajuste de ejemplo para pruebas y para P10/P11 | [LT 13.6], [PLAN «Qué necesita cada paquete»] |
| Pantallas de cierre, bandeja de novedades y ajustes (frontend) | `frontend/src/features/cierre/`: `DetallePeriodoPage` (`periodo-actual.md`, incluye sección «Datos tardíos» y estado «Revisando el periodo…»), `BandejaNovedadesPage` (compartida para los 5 roles!), `DetalleResolverNovedadPage` (seguimientos, cerrar `muchas_peticiones` para Nutrición/Enfermería, resolver con ajuste para líder de hotelería), `NuevoAjusteDialogo`/`Page` (con previsualización de valor), `HistorialAjustesPage`, `DetalleAjustePage` y `AprobacionCierrePage` | [PROTO `p9/`], [API 12.1], [PLAN «Trabajo repetido»] |
| Pruebas | Suite backend contra MySQL 8 (cierre automático/manual, idempotencia del cruce, los 8 tipos y sus matrices de resolución, datos tardíos que cierran/crean novedades sin pisar resueltas, ajustes con `Decimal`, aprobación bloqueada por novedades o tareas en curso, concurrencia) y suite frontend Vitest + MSW + `axe` | [LT 13.2] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Modelos `Novedad`, `NovedadDestino`, `SeguimientoNovedad`, `Ajuste`, `AjusteDetalle` | Ya creados por B1 en T7 (`backend/sgda/modulos/cierre/modelos.py`, incl. `use_alter=True` en `novedad.ajuste_id`) | Guía B1 T7, [MD 12] |
| Lectores de contingencia (`PC-01`, `PC-02`, `PC-03`), `GET /periodos/{id}/registros*` y pantalla `Datos del periodo` | **P8** (`cierre/lector.py` y `cierre/registros.py`) | [PLAN fila P8], [API 12] |
| `GET /periodos` y `POST /periodos` (abrir periodo) | **P2** (`parametros`; P9 cambia el estado llamando a `parametros.servicio.cambiar_estado_periodo`) | [LT 5.1], [API 6] |
| Cálculo de `servicio_prestado` y fotos de liquidación | **P10** (`liquidacion`, nivel 7; escucha `NOVEDAD_RESUELTA`, `AJUSTE_REGISTRADO` y `PERIODO_APROBADO`) | [LT 5.1], [API 13] |
| Soportes PDF firmados o flujos de autorizador aparte | Descartados: la responsabilidad es del líder de hotelería con `observacion` obligatoria | [API 12], [FC «Hotelería»] |

### 1.3 Relaciones con otros paquetes

| Relación | Paquete / Nivel | Cómo se conecta P9 | Estado actual |
|---|---|---|---|
| **Usa (infraestructura)** | **B1** (`core` n0, `auditoria` n1) | `@caso_de_uso`, `@con_idempotencia`, `bloquear`, `mensaje_conflicto`, `Codigos.*`, `trabajos.encolar/manejador/avanzar/guardar_punto_control/respuesta_aceptada`, `@tareas.programada("cerrar_periodos")`, `eventos.publicar`, `@eventos.al(...)`, `auditoria.servicio.registrar` | **Implementado en `main`** |
| **Usa (frontend e inicio)** | **F1** (`frontend` + `inicio` n1) | `api()`, `useTrabajo`, `Selector`, `Pantalla`, `SalirSinGuardar`, `DialogoConfirmacion`, `useEstadoDeConsulta`, `src/formato.js`, `src/preferencias.js`, `renderizarConRouter`; backend `inicio.registrar_avisos` | **Implementado en `main`** |
| **Usa (usuarios y cargas)** | **P1** (`acceso` n1) y **B2** (`cargas` n2) | `acceso.servicio.obtener_usuarios_resumen`; `cargas.servicio.hay_cargas_aplicando(db, periodo_id)` (bloquea cierre y aprobación si hay carga aplicando) | **Implementado en `main`** |
| **Usa (periodos y costos)** | **P2** (`parametros` n2) | `cambiar_estado_periodo` (ya hace `FOR UPDATE` internamente), `periodo_de_fecha`, `obtener_costo_vigente`, `obtener_impuesto_vigente` (para `valor_en_juego` y `/ajustes/previsualizar`) | **Implementado en `main`** |
| **Usa (cruce y ajustes)** | **P3** (`programacion`), **P4** (`peticiones`), **P5** (`envios`), **P7** (`consumos_medicos`) | Servicios públicos para cruce (`consumos_medicos.comidas_del_periodo_para_cruce`, `peticiones.supera_umbral_muchas_peticiones`) y ajustes (`programacion.aplicar_ajuste_programacion`, `peticiones.aplicar_ajuste_peticion`, `envios.aplicar_ajuste_envio`, `consumos_medicos.aplicar_ajuste_comida`) | **Implementado en `main` (integrado)** |
| **Expone eventos y consulta a** | **P10** (`liquidacion` n7) y **P11** (`reportes` n7) | Eventos `PERIODO_CERRADO`, `NOVEDAD_RESUELTA`, `AJUSTE_REGISTRADO`, `PERIODO_APROBADO` + función pública `obtener_ajuste_para_liquidacion` / `obtener_resolucion_novedad` | Futuro |

---

### 1.4 Contrato de `ENTREGA_MARCADA` (aprobado por P9 sin cambios, 9 dic 2026)

| Clave del evento | Tipo | Qué significa |
|---|---|---|
| `dieta_id` o `observacion_id` o `peticion_id` | `int` | Elemento marcado (exactamente una de las tres) |
| `fecha` | texto ISO | Fecha de servicio del elemento |
| `franja_id` | `int` | Franja del elemento |
| `seccion_id` | `int` | Sección del elemento |
| `no_elaborada` | `bool` | `true` si la marca es «no elaborada»; `false` si es «no entregada» |

P5 lo emite desde `POST /marcas-entrega`. Contrato **aprobado sin cambios** e implementado en `cierre/operativas.py` (`no_elaborada` y `no_entregada`).

### 1.5 Reglas cerradas de integración (dic 2026)

- **Ajustes sobre registros en módulos dueños (`cierre/ajustes.py`):** P3 `programacion.aplicar_ajuste_programacion` (`dieta_programada`, `observacion_dieta`), P4 `peticiones.aplicar_ajuste_peticion` (`peticion_extra`), P5 `envios.aplicar_ajuste_envio` (`envio`, sin `DELETE`: libera elementos y deja `elementos = 0`) y P7 `consumos_medicos.aplicar_ajuste_comida` (`comida_medico`). `ajuste_detalle.tabla` guarda siempre el nombre de tabla del modelo.
- **Novedades por tipo de carga tardía (`cierre/revision.py`):** biométrico, `PC-03` y Excel de convenios revisan novedades de médicos (`comida_sin_convenio`, `comida_sobre_limite`, `diferencia_biometrico`); `PC-02` revisa `envio_sin_confirmar` (CL-10/CL-09); `PC-01` y listas de programación no cierran novedades de cierre por sí solas.
- **`valor_en_juego` en novedades operativas (`cierre/operativas.py`):** costo vigente del menú en la fecha de servicio (`parametros.obtener_costo_vigente`, con franja para dietas y sin franja para observaciones/adicionales) multiplicado por `cantidad`.
- **Rutas frontend:** todas las rutas de P9 se registran mediante la convención `RUTAS_POR_ROL` (`frontend/src/rutas/rutasPorRol.js`) + `VISTAS_POR_RUTA` (`frontend/src/rutas/vistas.js`), nunca manualmente en `RutasSgda.jsx`.

## 2. Restricciones que no se negocian

1. `cierre` es **nivel 6**: puede importar módulos de niveles 0 a 5 (siempre solo su `servicio` público), pero **NUNCA** importa `liquidacion` ni `reportes` (nivel 7) [LT 5.1], [LT 5.3].
2. **El cierre y la revisión son trabajos en segundo plano, nunca en la petición HTTP:** `POST /periodos/{id}/cerrar` solo valida, pasa a `cerrando` con bloqueo lógico y encola `cruzar_periodo` respondiendo **202**; `DATOS_TARDIOS_INCLUIDOS` encola `revisar_periodo` [LT 7.6], [LT 8].
3. **Cruce y revisión 100 % idempotentes y reiniciables:** toda novedad usa una `clave` determinista única por periodo (`UniqueConstraint(periodo_id, clave)`); re-ejecutar `cruzar_periodo` o `revisar_periodo` nunca duplica novedades ni duplica `novedad_destino` [API 12], [LT 8.3].
4. **Inmutabilidad de resoluciones humanas ante cargas tardías:** `revisar_periodo` cierra solas únicamente novedades en estado **`abierta`** (`cerrada_por_carga_id`); **jamás** modifica una novedad ya `resuelta_se_paga` o `resuelta_no_se_paga`. Si la carga tardía la contradice, crea una novedad nueva [MD 2.9], [API 12.1].
5. **Dinero en `Decimal`:** `Ajuste.valor` es `DECIMAL(16,5)` y `Novedad.valor_en_juego` es `DECIMAL(12,2)`. Prohibido `float`.
6. **Validación estricta de permisos:**
   - Cerrar manual: `periodos.cerrar` (solo `hoteleria_lider`).
   - Resolver novedades: `novedades.resolver` (solo `hoteleria_lider`).
   - Previsualizar y registrar ajustes: `ajustes.registrar` (solo `hoteleria_lider`).
   - Aprobar periodo: `periodos.aprobar` (solo `hoteleria_lider`).
   - Cerrar `muchas_peticiones`: `novedades.cerrar_muchas_peticiones` (`nutricion`, `enfermeria`).
   - Ver bandeja y agregar seguimiento: solo usuarios cuyo `rol_base` está en `novedad_destino` (y nunca `admin_ti`).
7. **Orden de bloqueo `ORDEN_BLOQUEO` (`periodo -> version -> envio -> registros`):** en `resolver`, `ajustes` y `aprobar`, bloquear el `periodo` primero y luego la `novedad` / registros.
8. **Nunca `DELETE`**, nunca datos personales en logs/eventos (`novedad_id`, `ajuste_id`, `periodo_id`, `carga_id`), `@con_idempotencia` en todos los `POST` (salvo `/ajustes/previsualizar`), `version` en ediciones concurrentes de `Novedad`, y `Annotated[Filtros, Query()]` en listas.
9. Rama del paquete `paquete/p9`; ramas de tarea `p9/<slug>` sacadas siempre de `paquete/p9`. Commits `tipo(cierre): descripción` en español.

---

## 2B. Matriz de casos límite (análisis obligatorio y pruebas)

| # | Escenario límite | Comportamiento esperado | Código / Regla |
|---|---|---|---|
| CL-01 | **Cerrar periodo con carga en estado `aplicando`** | `POST /periodos/{id}/cerrar` (y `cerrar_periodos` automático) consulta `cargas.servicio.hay_cargas_aplicando(db, periodo_id)`. Si es `True`, rechaza con **`409 Codigos.TAREA_EN_CURSO`** (en automático, omite ese periodo y reintenta en la siguiente corrida) | [API 12], B2 `cargas.servicio` |
| CL-02 | **Doble cierre simultáneo o trabajador caído a mitad de `cruzar_periodo`** | `POST /cerrar` exige `estado == 'abierto'` dentro de `FOR UPDATE` (el segundo recibe `409 tarea_en_curso` / `operacion_no_permitida`). Si el trabajador cae en `cerrando`, al vencer el préstamo retoma `cruzar_periodo` de forma idempotente gracias a `(periodo_id, clave)` y termina en `en_revision` | [LT 7.6], [LT 8.2] |
| CL-03 | **Resolver novedad con `resultado` inválido para su `tipo`** | Validar contra la matriz de [API 12]: ej. `no_elaborada`, `comida_sin_convenio` y `comida_sobre_limite` SOLO aceptan `informativa`; `cambio_dieta_enviada` y `no_entregada` solo `se_paga` o `no_se_paga`; `diferencia_biometrico` y `envio_sin_confirmar` solo `se_paga` (con ajuste) o `no_se_paga` → cualquier otra combinación responde **`400 datos_invalidos`** | [API 12] |
| CL-04 | **Dos líderes resuelven la misma novedad al mismo tiempo (o ya resuelta)** | Bloquear `Novedad` con `FOR UPDATE`; si `estado != 'abierta'` → **`409 Codigos.YA_ENVIADO`** con `mensaje_conflicto` (quién y hora Bogotá) [API 12] | [API 12], [LT 7.4] |
| CL-05 | **Ciclo FK `novedad.ajuste_id` ↔ `ajuste.novedad_id` al resolver con ajuste** | En la misma transacción `@caso_de_uso`: 1) crear `Ajuste(novedad_id=novedad.id, ...)` y `AjusteDetalle`, 2) `db.flush()` para obtener `ajuste.id`, 3) asignar `novedad.ajuste_id = ajuste.id` y cambiar `novedad.estado`, 4) publicar ambos eventos `NOVEDAD_RESUELTA` y `AJUSTE_REGISTRADO` | `cierre/modelos.py` (`use_alter=True`) |
| CL-06 | **Ajuste de solo valor (`accion = 'valor'`, S-26) positivo o negativo** | No lleva `registros` (`registros = 0`, `ajuste_detalle` vacío); exige `concepto` en `{'dieta','adicional','menu_medico','otro'}`, `valor != 0` (Decimal 5 decimales, positivo o negativo) y `observacion` obligatoria. Si `accion != 'valor'` y `registros` está vacío → `400` | [API 12], [SUP S-26] |
| CL-07 | **Ajuste sobre periodo `cerrando` o `aprobado`** | En `aprobado` → **`409 Codigos.PERIODO_APROBADO`**. En `cerrando` → **`409 Codigos.TAREA_EN_CURSO`**. Solo se permite en `abierto` o `en_revision` | [API 12] |
| CL-08 | **Aprobar con novedades abiertas, carga `aplicando` o `revisar_periodo` en curso** | Dentro de `FOR UPDATE` sobre `periodo`: si `estado != 'en_revision'` → `409`; si hay carga `aplicando` o trabajo `revisar_periodo` en `pendiente`/`en_proceso` → **`409 Codigos.TAREA_EN_CURSO`**; si `novedades_abiertas > 0` → **`409 Codigos.NOVEDADES_ABIERTAS`** con el conteo exacto | [API 12], [API 12.1] |
| CL-09 | **Carga tardía contradice novedad ya resuelta por el líder** | `revisar_periodo` NO toca la novedad ya resuelta; crea una nueva novedad con clave distinguible (ej. `f"{clave_base}:tardia:{carga_id}"`) y `detectada_por_carga_id = carga_id` para que el líder decida | [MD 2.9], [API 12.1] |
| CL-10 | **Autocierre de `muchas_peticiones` y `envio_sin_confirmar`** | `muchas_peticiones`: si al escuchar `PETICION_CANCELADA` el paciente ya no tiene peticiones activas en esa `(fecha, franja_id)`, cerrar la novedad abierta (`estado = 'cerrada'`, `resuelta_por = None`). `envio_sin_confirmar`: en `revisar_periodo` tras carga `pc02`, si todas las dietas/peticiones de la sección ya tienen envío, cerrar con `cerrada_por_carga_id = carga_id` | [API 12], [MD 2.7] |
| CL-11 | **Seguimiento o consulta de novedad por un rol que NO es destino** | `GET /novedades/{id}` y `POST /novedades/{id}/seguimientos` comprueban que `usuario.rol_base` esté en `novedad_destino`; si no, **`403 Codigos.SIN_PERMISO`**. `admin_ti` nunca ve novedades (`403`) | [API 12] |
| CL-12 | **Resolución de `diferencia_biometrico` con marcaciones fuera de franja (S-41)** | En cierre se crea una novedad `diferencia_biometrico` por cada `comida_medico` sin `marcacion_id`. Al resolver como `se_paga`: si existen marcaciones libres del mismo `(medico_id, fecha)` (incluidas las de `franja_id = NULL`), el líder selecciona explícitamente un `marcacion_id` y P9 llama a `consumos_medicos.servicio.aplicar_ajuste_comida(..., marcacion_id=...)`, que exige relación **1-a-1** (409 si esa marcación ya está enlazada a otra comida). Si no existe marcación, se resuelve con `ajuste` de `accion = 'valor'` (`concepto = 'menu_medico'`) sin crear marcaciones ficticias | [SUP S-41], guía P7 §6 |

---

## 3. Decisiones que el agente no toma solo

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | Mientras P3, P4, P5 o P7 no estén todos integrados en `main`, ¿cómo evita P9 romperse al importar sus servicios en `cruzar_periodo` y `ajustes`? | Definir en `cierre/puertos.py` protocolos pequeños (`PuertoPacientes`, `PuertoMedicos`) que resuelven los servicios reales con importación perezosa cuando existan y aceptan inyección de dobles en pruebas; así P9 pasa 100 % de sus pruebas y `lint-imports` hoy y se conecta en minutos al integrarse cada paquete | T0 |
| D2 | En `POST /novedades/{id}/resolver` para `envio_sin_confirmar` o `diferencia_biometrico` con `resultado = "se_paga"`, ¿es obligatorio que venga el campo `ajuste`? | **Sí** (`400 datos_invalidos` si falta `ajuste`), porque [API 12] indica «se paga (con ajuste)» y «se confirma con ajuste»; para `no_entregada` o `cambio_dieta_enviada` el ajuste es opcional (P10 liquida según el evento `novedad_resuelta`) | T3 |
| D3 | En `GET /periodos/{id}`, ¿de dónde salen `cargas_tardias` con `novedades_cerradas` y `novedades_nuevas`? | Consultar en `novedad` los conteos agrupados por `cerrada_por_carga_id` y `detectada_por_carga_id` para ese `periodo_id`, enriquecidos con `cargas.servicio` (nombre de archivo, tipo, subtipo, `incluida_en`) sin duplicar tablas | T1 |
| D4 | ¿Qué hora exacta usa la tarea programada `cerrar_periodos` para decidir si «la última fecha del periodo ya pasó»? | `fecha_local(ahora_utc()) > periodo.hasta` (hora local de Bogotá, nunca fecha UTC); la semilla de `tarea_programada` ya existe en B1 T20 | T1 |

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

**Hacer**
- Leer las secciones de la tabla 0.3, `backend/README.md`, `frontend/README.md`, `backend/sgda/modulos/cierre/modelos.py`, `backend/sgda/core/trabajos.py` y `backend/sgda/core/tareas.py`.
- Confirmar las decisiones D1–D4 de la sección 3 con quien supervisa.

**Aceptación**
- Rama `paquete/p9` creada a partir de `main` y D1–D4 acordadas.

---

### T1 · Dominio de cierre y novedades (`cierre/dominio.py`), `GET /periodos/{id}` y cierre manual/automático

**Hacer** [API 12], [MD 2.7–2.8], `docs/tareas-pendientes.md` (TP-04):
- Crear `backend/sgda/modulos/cierre/dominio.py` (reglas puras):
  - Mapa canónico `DESTINOS_POR_TIPO` (los 8 tipos → conjunto de `rol_codigo` de [API 12]).
  - Mapa canónico `RESULTADOS_PERMITIDOS_POR_TIPO` (validación CL-03 y D2).
  - Generadores de `clave` determinista por tipo de novedad (CL-02, CL-09).
- Crear `repositorio.py`, `esquemas.py`, `servicio.py`, `api.py`, `trabajos.py` y `tareas.py`:
  - **Registro en el trabajador (importante):** `backend/sgda/trabajador.py` solo auto-importa `("manejadores", "lector", "resumen", "tareas")` — **no** auto-importa `trabajos.py`. Por tanto, `@tareas.programada("cerrar_periodos")` va en `cierre/tareas.py`, y los `@manejador(...)` definidos en `cierre/trabajos.py` deben importarse desde `cierre/manejadores.py` (o, alternativamente, agregar `"trabajos"` a `_SUBMODULOS` de `trabajador.py` en un PR coordinado con B1).
  - `GET /periodos/{id}` (`hoteleria`): detalle completo de [API 12] (`estado`, `cierre_forma`, `revision_en_curso`, `cargas_tardias` D3, `novedades_abiertas` por tipo, `listo_para_aprobar`).
  - `POST /periodos/{id}/cerrar` (`periodos.cerrar`, `@con_idempotencia`, `justificacion` obligatoria): `parametros.servicio.cambiar_estado_periodo(...)` **ya bloquea el periodo con `FOR UPDATE` internamente**; verificar `abierto` (si está `cerrando` → `409 Codigos.TAREA_EN_CURSO`) y `not cargas.servicio.hay_cargas_aplicando(db, periodo_id)` (CL-01 → `409 Codigos.TAREA_EN_CURSO`), pasar a `cerrando`, encolar `cruzar_periodo` y responder **202** (`trabajos.respuesta_aceptada`).
  - En `cierre/trabajos.py` (importado desde `cierre/manejadores.py`), `@manejador("cruzar_periodo")`: ejecuta el cruce reiniciable por lotes con `guardar_punto_control` y `avanzar`, crea novedades de cierre (`comida_sin_convenio`, `comida_sobre_limite`, `diferencia_biometrico`) de forma idempotente por `(periodo_id, clave)`, pasa el periodo a `en_revision` y publica `Evento.PERIODO_CERRADO`.
  - En `cierre/tareas.py`, `@tareas.programada("cerrar_periodos")`: cierra automáticamente periodos cuya `hasta < fecha_local(ahora)` (D4) que no tengan cargas `aplicando`.

**Aceptación**
- Pruebas unitarias de `dominio.py` (matriz de destinos y resultados de los 8 tipos) y pruebas contra MySQL 8: cierre manual 202, cierre con carga `aplicando` → 409 `tarea_en_curso`, cruce idempotente corrido dos veces no duplica novedades, tarea `cerrar_periodos` solo cierra periodos vencidos en fecha Bogotá.

---

### T2 · Bandeja de novedades, detalle, seguimientos y manejadores de eventos operativos

**Hacer** [API 12], [API 17], [LT 6]:
- `GET /novedades` (`Annotated[FiltrosNovedades, Query()]`, excluyendo `admin_ti`): filtra estrictamente por `novedad_destino.rol_codigo == usuario.rol_base`, lista blanca de filtros (`periodo_id`, `tipo`, `momento`, `estado`, `desde`, `hasta`, `servicio_id`, `pagina`, `tamano`), `EXPLAIN` sobre `(periodo_id, estado, tipo)` y `(fecha_servicio, estado)`.
- `GET /novedades/{id}` y `POST /novedades/{id}/seguimientos` (`@con_idempotencia`): validan que `usuario.rol_base` esté en `novedad_destino` (CL-11 → 403), resuelven usuarios en lote con `acceso.servicio.obtener_usuarios_resumen`.
- Crear `backend/sgda/modulos/cierre/manejadores.py` (idempotentes):
  - `@eventos.al(Evento.PETICION_REGISTRADA)` → crea `muchas_peticiones` (si `>= umbral`, S-14) o `cambio_dieta_enviada` (si `cambio_dieta_enviada=True`).
  - `@eventos.al(Evento.PETICION_CANCELADA)` → cierra sola `muchas_peticiones` abierta si ya no quedan peticiones (CL-10).
  - `@eventos.al(Evento.ENTREGA_MARCADA)` → crea `no_elaborada` o `no_entregada`.
  - `@eventos.al(Evento.LIMITE_ENVIO_PASADO)` → crea `envio_sin_confirmar`.
  - `@eventos.al(Evento.DATOS_TARDIOS_INCLUIDOS)` → encola trabajo `revisar_periodo`.

**Aceptación**
- Pruebas contra MySQL 8: aislamiento por rol en bandeja y detalle (`admin_ti` → 403, Docencia no ve `no_elaborada` → 403), cada manejador ejecutado dos veces no duplica novedades, autocierre de `muchas_peticiones`, `EXPLAIN` en el PR.

---

### T3 · Cerrar `muchas_peticiones`, resolver novedades y trabajo `revisar_periodo` (datos tardíos)

**Hacer** [API 12], [API 12.1], [MD 2.9]:
- `POST /novedades/{id}/cerrar` (`novedades.cerrar_muchas_peticiones`, `@con_idempotencia`): solo `tipo == 'muchas_peticiones'` y `estado == 'abierta'`, `observacion` obligatoria → `estado = 'cerrada'`, `SeguimientoNovedad`, bitácora.
- `POST /novedades/{id}/resolver` (`novedades.resolver`, `@con_idempotencia`):
  - Orden de bloqueo: `periodo` primero → `bloquear(db, Novedad, id)`.
  - Valida `periodo.estado in ('abierto', 'en_revision')`, `novedad.estado == 'abierta'` (si no → `409 Codigos.YA_ENVIADO` con `mensaje_conflicto`), `resultado` permitido para `novedad.tipo` (CL-03, D2) y `observacion` obligatoria.
  - Si incluye `ajuste`, ejecuta la creación del ajuste en la misma transacción manejando el ciclo FK (CL-05).
  - Publica `Evento.NOVEDAD_RESUELTA` (y `Evento.AJUSTE_REGISTRADO` si hubo ajuste).
- En `trabajos.py`, `@manejador("revisar_periodo")`: implementa los 5 pasos de [MD 2.9] sobre las fechas de la carga tardía (crea novedades con `detectada_por_carga_id`, cierra solas las abiertas que ya no aplican con `cerrada_por_carga_id`, no toca las ya resueltas y crea novedad nueva si las contradice, CL-09 y CL-10).

**Aceptación**
- Pruebas contra MySQL 8: matriz completa de `resultado` válido/inválido para los 8 tipos, doble resolución concurrente con `dos_peticiones_a_la_vez` (uno 200, otro 409 `ya_enviado`), resolución con ajuste integrado, y `revisar_periodo` verificando que nunca pisa novedades resueltas por el líder.

---

### T4 · Ajustes (`POST /ajustes/previsualizar`, `POST /ajustes`, `GET /periodos/{id}/ajustes`, `GET /ajustes/{id}`) y aprobación (`POST /periodos/{id}/aprobar`)

**Hacer** [API 12], [MD 12], [SUP S-26]:
- `POST /ajustes/previsualizar` (`ajustes.registrar`, sin escribir): calcula en `Decimal` el impacto en liquidación usando `parametros.servicio.obtener_costo_vigente` y `obtener_impuesto_vigente`. **Registrar esta ruta en `_POST_SIN_EFECTOS` de `backend/pruebas/test_main.py`** para no romper `test_toda_ruta_post_fuera_de_auth_tiene_idempotencia`.
- `POST /ajustes` (`ajustes.registrar`, `@con_idempotencia`): valida periodo `abierto` o `en_revision` (CL-07; `cerrando` → `409 Codigos.TAREA_EN_CURSO`, `aprobado` → `409 Codigos.PERIODO_APROBADO`), `observacion` obligatoria; en `accion == 'valor'` guarda concepto y monto (CL-06, `test_s26_…`); en `anadir`/`anular`/`modificar` delega en el servicio dueño vía `puertos.py`, guarda `AjusteDetalle` (`antes`/`despues`), bitácora y publica `Evento.AJUSTE_REGISTRADO`.
- `GET /periodos/{id}/ajustes` y `GET /ajustes/{id}` (`hoteleria`).
- `POST /periodos/{id}/aprobar` (`periodos.aprobar`, `@con_idempotencia`): `parametros.servicio.cambiar_estado_periodo(...)` ya hace `FOR UPDATE` sobre `periodo` internamente; verificar `estado == 'en_revision'` (si `cerrando` → `409 Codigos.TAREA_EN_CURSO`), ninguna carga `aplicando`, ningún trabajo `revisar_periodo` en curso (`409 Codigos.TAREA_EN_CURSO`) y cero novedades abiertas (`409 Codigos.NOVEDADES_ABIERTAS` con conteo exacto, CL-08); pasar a `aprobado`, registrar bitácora y publicar `Evento.PERIODO_APROBADO`.
- Crear `cierre/resumen.py` (avisos de novedades abiertas por rol en `inicio.registrar_avisos`) y `sgda/semillas/cierre.py` (`depende_de=("parametros",)`).

**Aceptación**
- Pruebas contra MySQL 8: previsualización vs ajuste real exactos en `Decimal`, `test_s26_…`, aprobar bloqueado por novedades abiertas (409) o `revisar_periodo` activo (409), aprobar exitoso publica `PERIODO_APROBADO` y bloquea escrituras posteriores; concurrencia en aprobar con `dos_peticiones_a_la_vez`.

---

### T5 · Frontend: Detalle del periodo, Cierre, Aprobación y Datos tardíos

**Hacer** en `frontend/src/features/cierre/` siguiendo `periodo-actual.md` y `aprobacion-cierre.md` (y la tabla de interfaces de [API 12.1]):
- `api.js`: hooks TanStack Query con claves `['cierre', ...]`, usando `useTrabajo` de F1 para seguir `POST /periodos/{id}/cerrar` (202) y el estado `revision_en_curso`.
- `DetallePeriodoPage`: muestra estado del periodo, fuentes con enlace a `Datos del periodo`, botón «Cerrar periodo» (solo `periodos.cerrar`, diálogo con `justificacion`), sección «Datos tardíos» (cargas tardías con novedades cerradas/nuevas y accesos directos a cargar biométrico/contingencia en `en_revision`), estado «Revisando el periodo…» que deshabilita «Aprobar el cierre», y conteo de novedades abiertas por tipo.
- `AprobacionCierrePage`: resumen previo a aprobar, manejo de `409 novedades_abiertas` / `tarea_en_curso`, `DialogoConfirmacion` («Sí, aprobar»).

**Aceptación**
- Pruebas Vitest + MSW con `renderizarConRouter` cubriendo periodo `abierto`, `cerrando` (202), `en_revision` (con y sin `revision_en_curso`), `listo_para_aprobar` y `aprobado`; `axe` en verde en 1440 y 390 px.

---

### T6 · Frontend: Bandeja de novedades (5 roles), Resolver novedad y Ajustes

**Hacer** siguiendo `bandeja-novedades.md`, `detalle-resolver-novedad.md`, `historial-ajustes.md` y `detalle-ajuste.md`:
- `BandejaNovedadesPage` (componente compartido para los 5 roles): filtros con `Selector` (`periodo_id`, `tipo`, `momento`, `estado`), `src/formato.js`, `src/preferencias.js`, `useEstadoDeConsulta`, mostrando badge de estado incluyendo «Cerrada por una carga tardía».
- `DetalleResolverNovedadPage`: detalle + seguimientos (`POST /seguimientos`) + botón «Cerrar novedad» (`<ConPermiso codigo="novedades.cerrar_muchas_peticiones">`) + formulario «Resolver novedad» (`<ConPermiso codigo="novedades.resolver">`) con resultados válidos filtrados por `tipo` y sección de ajuste integrado con botón «Previsualizar» (`POST /ajustes/previsualizar`) y `SalirSinGuardar`.
- `HistorialAjustesPage`, `DetalleAjustePage` y `NuevoAjusteDialogo` (soportando `anadir`, `anular`, `modificar` y `valor` S-26 con previsualización).
- Registrar rutas en `src/rutas/` siguiendo la convención `RUTAS_POR_ROL` (`rutasPorRol.js`) + `VISTAS_POR_RUTA` (`vistas.js`), alineadas con `frontend/src/rutas/menus.js` y `semillas/acceso.py`:
  - **Hotelería:** `/hoteleria/periodo` (pantalla inicial real de Hotelería — «Periodo actual», donde P10 también monta su tarjeta de resumen de liquidación provisional), `/hoteleria/periodos/:id`, `/hoteleria/periodos/:id/aprobar`, `/hoteleria/historiales/ajustes` (historial de ajustes del menú), `/hoteleria/ajustes/:id`, `/hoteleria/novedades` y `/hoteleria/novedades/:id`.
  - **Nutrición, Enfermería, Contratista y Docencia:** `/<rol>/novedades` y `/<rol>/novedades/:id`, accesibles desde la campana de avisos (`Campana`) y, si el diseño de Figma del rol incluye enlace en menú, agregando el ítem correspondiente en `frontend/src/rutas/menus.js` (coordinado con F1).

**Aceptación**
- Pruebas Vitest + MSW con `renderizarConRouter` para los 5 roles (verificando que solo el líder de hotelería ve resolver/ajustes y solo Nutrición/Enfermería ven cerrar `muchas_peticiones`), `npm run lint`, `npm run format:check`, `npm test`, `npm run build` y `axe` en verde en 1440 y 390 px.

---

## 5. Permisos que usa P9

| Permiso | Roles | Reservado al líder | Uso en P9 |
|---|---|---|---|
| `periodos.cerrar` | `hoteleria_lider` | Sí | `POST /periodos/{id}/cerrar` |
| `novedades.resolver` | `hoteleria_lider` | Sí | `POST /novedades/{id}/resolver` |
| `ajustes.registrar` | `hoteleria_lider` | Sí | `POST /ajustes/previsualizar`, `POST /ajustes` |
| `periodos.aprobar` | `hoteleria_lider` | Sí | `POST /periodos/{id}/aprobar` |
| `novedades.cerrar_muchas_peticiones` | `nutricion`, `enfermeria` | No | `POST /novedades/{id}/cerrar` |

---

## 6. Lo que P9 publica para los demás (contrato interno)

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `cierre.servicio` | `obtener_ajuste_para_liquidacion(db, ajuste_id)`, `obtener_resolucion_novedad(db, novedad_id)` | P10 (`liquidacion`) consulta los detalles al escuchar `AJUSTE_REGISTRADO` y `NOVEDAD_RESUELTA` |
| `cierre.servicio` | `resumen_novedades_periodo(db, periodo_id)` | P10/P11 consultan métricas de cierre sin leer la tabla `novedad` directamente |
| `cierre.puertos` | `registrar_puerto_pacientes`, `registrar_puerto_medicos` | Conexión desacoplada con P3/P4/P5/P7 mientras terminan de integrarse |
| `frontend/src/features/cierre/` | `BandejaNovedadesPage`, `DetalleResolverNovedadPage`, `NuevoAjusteDialogo` | Bandeja compartida en los 5 roles y resolución desde el periodo |

---

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | `docs/prototipo/p9/datos-del-periodo.md` está en la carpeta `p9/`, pero [PLAN] asigna `Datos del periodo` (y `/periodos/{id}/registros*`) a **P8** | Dejar `datos-del-periodo.md` y `cierre/registros.py` para **P8**; P9 solo enlaza hacia esa ruta desde `DetallePeriodoPage` |
| 7.2 | [CF] pedía soporte PDF firmado en ajustes y resoluciones de novedades | Superado por [API 12] y [FC «Hotelería»]: no hay soportes adjuntos; solo `observacion` obligatoria del líder de hotelería |
| 7.3 | `docs/prototipo/p9/README.md` lista solo 3 pantallas y omite `detalle-resolver-novedad.md`, `detalle-ajuste.md` y `aprobacion-cierre.md` (que sí existen en la carpeta) | Implementar las **6 fichas** propias de P9 (`periodo-actual`, `bandeja-novedades`, `detalle-resolver-novedad`, `historial-ajustes`, `detalle-ajuste`, `aprobacion-cierre`) |

---

## 8. Definición de terminado de P9

- [ ] Todos los endpoints de [API 12] (salvo `/registros*` de P8) implementados y probados contra MySQL 8.
- [ ] Todos los casos límite CL-01 a CL-11, `test_s14_…`, `test_s26_…` y concurrencia (`dos_peticiones_a_la_vez` en cerrar, resolver y aprobar) en verde.
- [ ] Tarea programada `cerrar_periodos` registrada en `core.tareas` (`TP-04` actualizado) y trabajos `cruzar_periodo` / `revisar_periodo` idempotentes y reiniciables.
- [ ] Eventos `PERIODO_CERRADO`, `NOVEDAD_RESUELTA`, `AJUSTE_REGISTRADO`, `PERIODO_APROBADO` publicados sin datos personales.
- [ ] Las 6 pantallas de P9 implementadas (bandeja compartida en los 5 roles) en 1440 y 390 px con `renderizarConRouter`, Vitest + MSW + `axe` en verde.
- [ ] `ruff`, `lint-imports`, `pytest`, `npm run lint`, `npm run format:check`, `npm test` y `npm run build` en verde; `docs/sprints/` actualizado.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete P9 (cierre de periodo, las 8 novedades, ajustes, revisión de datos tardíos y aprobación en `sgda/modulos/cierre` y frontend) del SGDA siguiendo `docs/guias/paquetes/p9-cierre-novedades-ajustes.md`. Lee primero la guía completa, `backend/README.md`, `frontend/README.md`, `backend/sgda/modulos/cierre/modelos.py` y las secciones de la tabla 0.3. Recuerda: deja `lector.py` y `registros.py` libres para P8, el cruce y `revisar_periodo` deben ser 100 % idempotentes, nunca se tocan novedades ya resueltas por el líder, y dinero va siempre en `Decimal`. Trabaja una tarea a la vez, en orden, empezando por T0. Ahora haz T0 y dime qué decisiones de la sección 3 necesitas que te responda.

# Guía de implementación · P4 · Dietas del piso y peticiones extra

Ubicación en el repositorio: `docs/guias/paquetes/p4-peticiones-extra.md`. Versión 1.0 · 5 dic 2026.
Paquete P4 del plan de construcción del MVP (5 puntos, fase 2 · desde el día 3, persona D). Requisitos: RF-04, RNF-07, RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, cómo integrarse con los paquetes ya implementados (**B1**, **F1**, **P1**) y los de fase 1 (**P2**, **P3**), qué casos límite deben quedar blindados con pruebas y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar», más `backend/README.md`, `frontend/README.md` y el modelo existente en `backend/sgda/modulos/peticiones/modelos.py`.
2. **Referencia canónica en LT §14:** la sección 14 de los lineamientos técnicos (`docs/guias/lineamientos-tecnicos.md`) usa precisamente `peticiones` como módulo de muestra para adicionales. Úsala como punto de partida estructural, pero **extiéndela** con todas las reglas de [API 8], [MD 8], peticiones de dieta (`es_dieta`), confirmaciones `409 requiere_confirmacion`, edición, cancelación, `vista` y casos límite de la sección 2B de esta guía.
3. Trabaja **una tarea a la vez** (sección 4), en el orden dado. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas) con sus pruebas.
4. Para cada pantalla de frontend, mira la ficha en `docs/prototipo/p4/` (y `docs/prototipo/p3/{dietas-piso,detalle-dieta}.md` donde P4 se integra) junto con su nodo en Figma. Usa **exclusivamente** las piezas ya construidas por F1 (`api()`, `useAccionConConfirmacion`, `erroresDeCampo`, `Pantalla`, `SalirSinGuardar`, `DialogoConfirmacion`, `useEstadoDeConsulta`).
5. Cuando dos documentos se contradigan, aplica la sección 7 («Inconsistencias conocidas»). Si encuentras una contradicción nueva, anótala en el pull request.
6. Al terminar cada tarea, entrega en el pull request: qué hiciste, cómo probarlo (comandos), capturas en 1440 y 390 px si toca frontend, salida `EXPLAIN` donde aplique, qué quedó pendiente y qué decisiones tomaste (con la fuente).

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15] más los criterios de aceptación de la tarea y la matriz de casos límite de la sección 2B.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita.
- P4 es un **módulo puente** (nivel 4): consume servicios de B1, P1, P2 y P3, y expone servicios síncronos críticos para **P5 (`envios`, nivel 5)** y eventos para **P9 (`cierre`, nivel 6)** y **P10 (`liquidacion`, nivel 7)**. Verifica con `lint-imports` en cada PR que no se filtre ningún import hacia niveles ≥ 5 ni hacia las tripas de niveles inferiores.

### 0.3 Documentos fuente

Abreviaturas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API v2.6.1; **[MD n]** modelo de datos v1.6.1; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[PROTO]** kit del prototipo; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | Leer antes de empezar |
|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | 4, 5.1–5.4, 6, 7.2–7.4, 9.4, 11.3–11.6, 12, 13, **14 completa**, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | 1 completa (especialmente 1.5, 1.6, 1.9, 1.10, 1.11), 4 (avisos), **8 completa**, 16, 17 |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | 1, **2.5**, 2.6, 2.7, **8 completa** (`peticion_extra`), 15 |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | «Censo y alcance», «Peticiones extra», «Concurrencia», «Avisos» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | **S-13, S-14, S-15, S-16, S-20, S-24, S-27, S-30** |
| PROTO | Fichas de pantalla P4 | `docs/prototipo/p4/` (+ `p3/dietas-piso.md`, `p3/detalle-dieta.md`) | `README.md` y cada ficha antes de su tarea de frontend |
| CF/CM/FC | Diseño | `docs/prototipo/convenciones-figma.md`, `convenciones-movil.md`, `figma-cambios-29nov.md` | «Enfermería», «Peticiones extra», «Salir sin guardar» |
| PLAN | Plan de construcción | `docs/plan-construccion-mvp.md` | Fila P4; «Trabajo repetido entre roles»; «Qué necesita cada paquete» |
| B1/F1 | Guías de uso reales | `backend/README.md`, `frontend/README.md` | Completos (firmas reales vigentes en el repo) |

Orden de autoridad: respuestas del cliente y supuestos (DT, SUP) → MD → API → Figma con FC → CF y CM → LT → PLAN.

---

## 1. Qué entrega P4 y qué no

### 1.1 Entrega

| Pieza | Detalle | Fuente |
|---|---|---|
| Endpoints de peticiones extra (backend) | `POST /peticiones-extra` (adicionales y dietas adicionales, con flujo `409 requiere_confirmacion`), `PATCH /peticiones-extra/{id}` (con `version`), `POST /peticiones-extra/{id}/cancelar`, `GET /peticiones-extra` (lista paginada con lista blanca de filtros), `GET /peticiones-extra/{id}` (detalle con seguimiento completo), `POST /peticiones-extra/{id}/vista` (`contratista`) | [API 8], [MD 8] |
| Reglas puras de dominio (`peticiones/dominio.py`) | Cálculo de `hora_entrega` (`ahora`, `franja`, `hora`), resolución de franja normal o intermedia en hora local Bogotá, cálculo de `editable_hasta`, validación de adicionales (franja normal vs intermedia, `cantidad_maxima`), validación de dietas adicionales (corte, ventana de dietas, `cantidad == 1`), detección de umbral `muchas_peticiones` (S-14) y alcance Enfermería/Nutrición (S-20) | [LT 14], [API 8], [MD 2.5], [SUP S-14, S-16, S-20, S-24, S-27] |
| Integración transaccional con `programacion` (P3) y `parametros` (P2) | Reemplazo atómico de todos los registros de dieta y observaciones del paciente en la franja al pedir una dieta adicional; validación de periodo abierto (`FOR SHARE`), franjas y catálogo vigente; registro de enriquecedores de lectura en P3 (`registrar_enriquecedor_peticiones`, `registrar_proveedor_consumos_peticiones`) | [LT 5.1], [LT 6], [API 8] |
| Servicios públicos para P5, P8 y P9 | `marcar_enviadas`, `marcar_entrega`, `cancelar_por_novedad`, `crear_peticion_contingencia`, `peticiones_pendientes_de_envio` (todos corren dentro de la transacción del llamador) | [LT 5.1], [LT 6], [LT 14] |
| Integración con `inicio` (F1) | `peticiones/resumen.py`: registra resumen de Enfermería en `inicio.registrar_resumen` y proveedor de avisos de peticiones nuevas no vistas (`vista_por_cocina_en IS NULL`) para el contratista en `inicio.registrar_avisos` | [API 4], [LT 5.4], guía F1 §5 |
| Semillas de peticiones | `backend/sgda/semillas/peticiones.py` (idempotente): peticiones sintéticas de ejemplo del prototipo (una adicional registrada, una en franja intermedia, una vista por cocina, una cancelada) para pruebas y para desbloquear a P5 y P9 | [LT 13.6], [PLAN «Reglas» 4] |
| Pantallas y componentes compartidos (frontend) | `frontend/src/features/peticiones/`: `PeticionesExtraPage` (Enfermería y Nutrición), `NuevaPeticionExtraPage` (con selector de hora Ahora/franja/hora y flujo `useAccionConConfirmacion` para cambio de dieta), `DetallePeticionExtraPage` (seguimiento adaptado a Enfermería, Nutrición y Contratista, con edición **en línea** —no en un modal— guiada por las banderas `puede_editar` / `puede_cancelar` del servidor), `ConsultaPeticiones` reutilizable (Historial de 3 roles y `Datos del periodo · Peticiones` de P8), e integración de acción «Pedir adicional / cambiar dieta» en `DietasPiso` y `DetalleDieta` de P3 | [PROTO `p4/`], [PLAN «Trabajo repetido»], [API 8], [API 16] |
| Pruebas | Suite backend contra MySQL 8 (incluyendo pruebas numeradas `test_s13_…`, `test_s14_…`, `test_s16_…`, `test_s20_…`, `test_s24_…`, `test_s27_…`, `test_s30_…`, concurrencia con `dos_peticiones_a_la_vez` en registro/edición/cancelación y casos límite de la sección 2B) y suite frontend Vitest + MSW + `axe` | [LT 13.2], `backend/README.md` §5 |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Modelo inicial `PeticionExtra` en `backend/sgda/modulos/peticiones/modelos.py` | Ya creado por B1 en T7 (con `clave_unica`, `clave_cambio_dieta`, `version` e índices); P4 pasa a ser su dueño | Guía B1 T7, [MD 8] |
| Confirmar envío (`POST /envios`) y marcar `no_elaborada`/`no_entregada` (`POST /marcas-entrega`) | **P5** (`envios`, nivel 5; llama a `peticiones.servicio.marcar_enviadas` y `marcar_entrega`) | [LT 5.1], [API 9] |
| Crear/cerrar las novedades `muchas_peticiones` y `cambio_dieta_enviada` | **P9** (`cierre`, nivel 6; escucha `Evento.PETICION_REGISTRADA` y `Evento.PETICION_CANCELADA`) | [LT 6], [API 17] |
| Consulta de dietas programadas, ficha del paciente y `DetalleDieta` base | **P3** (`programacion`; P4 monta su acción «Nueva petición extra» en el slot de `DetalleDieta` y consume `GET /pacientes` y `GET /programacion`) | [PLAN «Trabajo repetido»], guía P3 |
| Exportación `GET /peticiones-extra/exportar` y botón Exportar | **P11** | [PLAN «Reglas» 1], [API 1.8] |
| Pedidos institucionales sin paciente (SH-03) y dieta de acompañante (SH-04) | Fuera del MVP | [SUP SH-03, SH-04] |

### 1.3 Relaciones con otros paquetes (mapa de integración)

| Relación | Paquete / Nivel | Cómo se conecta P4 | Estado actual en el repo |
|---|---|---|---|
| **Usa (infraestructura)** | **B1** (`core` n0, `auditoria` n1) | `@caso_de_uso`, `sesion_bd`, `usuario_actual`, `exigir_permiso`, `@con_idempotencia`, `bloquear`, `mensaje_conflicto`, `Codigos.*`, `Conflicto(..., efectos=...)`, `configuracion.valor(db, Parametros.*)`, `tiempo.*`, `paginacion.*`, `eventos.publicar`, `auditoria.servicio.registrar` | **Implementado en `main`** |
| **Usa (frontend e inicio)** | **F1** (`frontend` + `inicio` n1) | `api()`, `useAccionConConfirmacion`, `erroresDeCampo`, `useSesion`, `<ConPermiso>`, `Pantalla`, `SalirSinGuardar`, `DialogoConfirmacion`, `useEstadoDeConsulta`; en backend: `inicio.registrar_resumen`, `inicio.registrar_avisos` | **Implementado en `main`** |
| **Usa (permisos y usuarios)** | **P1** (`acceso` n1) | Permisos `peticiones.registrar`, `peticiones.cancelar`, `peticiones.consultar` ya sembrados; `acceso.servicio.obtener_usuario_resumen` y `acceso.servicio.obtener_usuarios_resumen` para resolver nombres en respuestas (sin N+1) y mensajes 409 | **Implementado en `paquete/p1`** |
| **Usa (catálogo, franjas, periodo)** | **P2** (`parametros` n2) | `parametros.servicio`: `exigir_periodo_abierto` / `validar_fecha_no_en_periodo_aprobado`, `obtener_franjas_del_dia`, `obtener_item` (con `categoria`, `cantidad_maxima`, `sin_servicio`; **no** trae las franjas del ítem) y `franjas_de_item` (franjas normales del ítem, `menu_franja`; vacío para adicionales y «Nada vía oral») | Por implementar (trabajar contra el contrato de guía P2 §6 + dobles/semillas hasta integrar) |
| **Usa + registra ganchos** | **P3** (`programacion` n3) | `programacion.servicio`: `ubicacion_actual`, `prioridad_de`, `pacientes_que_coinciden`, `obtener_version_definitiva`, `obtener_dieta_para_peticion`, `reemplazar_dieta_por_peticion`; P4 registra en P3 sus enriquecedores de lectura (`registrar_enriquecedor_peticiones`, `registrar_proveedor_consumos_peticiones`) | Por implementar (trabajar contra el contrato de guía P3 §6 + versión semilla hasta integrar) |
| **Expone a** | **P5** (`envios` n5) | `peticiones.servicio.marcar_enviadas`, `marcar_entrega`, `peticiones_pendientes_de_envio` (síncrono, en la tx de P5) | Futuro |
| **Expone a** | **P8** (`cierre` n6) | `crear_peticion_contingencia` y componente frontend `ConsultaPeticiones` para `Datos del periodo · Peticiones` | Futuro |
| **Expone eventos y servicio a** | **P9** (`cierre` n6) y **P10** (`liquidacion` n7) | Eventos `PETICION_REGISTRADA`, `PETICION_MODIFICADA`, `PETICION_CANCELADA` (solo IDs) y `cancelar_por_novedad` | Futuro |

---

## 2. Restricciones que no se negocian

**Arquitectura y uso estricto de B1**

1. `peticiones` es **nivel 4**: solo importa `core`, `auditoria`, `acceso`, `inicio`, `parametros` y `programacion` (siempre mediante su `servicio` público). **Nunca** importa `consumos_medicos` (mismo nivel 4) ni `envios`, `cierre`, `liquidacion` o `reportes` (niveles 5–7) [LT 5.1], [LT 5.3].
2. **Una sola transacción por caso de uso con `@caso_de_uso`** (`sgda.core.db`): ningún archivo de `peticiones` llama `commit()` ni `rollback()`. Las funciones públicas que llamarán P5, P8 y P9 **no llevan `@caso_de_uso`** porque corren dentro de la transacción del llamador [LT 7.2], `backend/README.md` §3.
3. **Parámetros siempre desde `sgda.core.configuracion.valor(db, Parametros.*)`** (sin caché y sin números mágicos en código): usar `Parametros.PETICIONES_ANTELACION_MIN` y `Parametros.MUCHAS_PETICIONES_UMBRAL` [LT 13.6], `backend/sgda/core/configuracion.py`.
4. **Códigos de error y eventos solo desde constantes de `core`:** usar `Codigos.*` de `sgda.core.errores` (nunca cadenas sueltas) y `Evento.PETICION_REGISTRADA` / `PETICION_MODIFICADA` / `PETICION_CANCELADA` de `sgda.core.eventos`.
5. **Reloj único:** usar `sgda.core.tiempo.ahora_utc()`, `fecha_local(...)`, `a_local(...)` y `a_iso_utc(...)`. Nunca `datetime.now()` sin zona ni `NOW()` de MySQL; aceptar `ahora: datetime | None = None` en funciones de dominio/servicio para pruebas deterministas (`backend/README.md` §5).
6. **Bloqueo y concurrencia:**
   - Respetar `ORDEN_BLOQUEO = ("periodo", "version", "envio", "registros")` con `sgda.core.concurrencia.bloquear(db, PeticionExtra, peticion_id)` y armar los 409 legibles con `mensaje_conflicto(...)` [LT 7.4].
   - Usar `with db.begin_nested():` al insertar/actualizar para capturar `IntegrityError` sobre `clave_unica` (→ `409 Codigos.YA_EXISTE` con quién la registró) y `clave_cambio_dieta` (→ `409 Codigos.CAMBIO_DIETA_REPETIDO`) sin tumbar la transacción [LT 14].
   - `PATCH /peticiones-extra/{id}` exige `version` (la columna ya tiene `version_id_col = version` en `PeticionExtra`; `StaleDataError` se traduce automáticamente a `409 Codigos.CAMBIO_CONCURRENTE`).
   - Los 3 `POST` (`/peticiones-extra`, `/{id}/cancelar`, `/{id}/vista`) llevan `@con_idempotencia` (`Idempotency-Key` obligatorio).
7. **Listas y rendimiento:** usar `Annotated[FiltrosPeticiones, Query()]` heredando de `FiltrosBase` + `RangoFechas` (`sgda.core.paginacion`) para que cualquier filtro desconocido devuelva `400 filtro_no_permitido` (`backend/README.md` §4), y revisar `EXPLAIN` sobre los 4 índices ya definidos en `PeticionExtra`.
8. **Privacidad (Ley 1581) y bitácora:**
   - **Nunca `DELETE`** sobre `peticion_extra`.
   - **Nunca datos personales** (nombre, historia clínica, cama, justificación libre) en logs, eventos (`Evento.*` solo lleva `peticion_id`, `paciente_id`, `franja_id`, `fecha`, `es_dieta`, `cambio_dieta_enviada`) ni en URLs [LT 11.5–11.6].
   - Toda escritura (`crear`, `modificar`, `cancelar`, `vista`) registra en `auditoria.servicio.registrar(...)` en la misma transacción.

**Interfaz y uso estricto de F1**

9. Todo vive en `frontend/src/features/peticiones/` usando **exclusivamente** `api()` (`src/api/cliente.js`), `useAccionConConfirmacion` y `erroresDeCampo` (`src/api/ayudas.js`), `<ConPermiso>` / `puede` (`src/api/sesion.jsx`) y los componentes de `src/components/ui/` y `src/components/layout/`. Prohibido `fetch` directo y prohibido preguntar por nombres de rol.
10. Escritorio 1440 px y móvil 390 px, WCAG 2.2 AA, `SalirSinGuardar` en formularios, `DialogoConfirmacion` en cancelación y confirmación de cambio de dieta, y estados cargando/vacío/error/sin permiso/409 [LT 4.2].

**Forma de trabajo**

11. Rama del paquete `paquete/p4`; ramas de tarea `p4/<slug>` sacadas siempre de `paquete/p4`. Commits `tipo(peticiones): descripción` en español [CLAUDE.md].

---

## 2B. Matriz de casos límite (análisis obligatorio y pruebas)

Cada caso de esta tabla debe estar cubierto explícitamente en `dominio.py`, `servicio.py` y en las pruebas automatizadas:

| # | Escenario límite | Comportamiento esperado | Código / Regla |
|---|---|---|---|
| CL-01 | **Frontera de medianoche Bogotá vs UTC:** petición registrada a las 20:30 hora Bogotá (ya es el día siguiente en UTC) | `fecha` se calcula SIEMPRE con `fecha_local(hora_entrega)` (Bogotá), nunca con `.date()` de UTC. Las franjas del día se consultan para esa `fecha` local | [MD 1], `core.tiempo.fecha_local` |
| CL-02 | **Petición de dieta con `entrega_tipo = 'franja'` después del inicio de la franja pero dentro de su ventana:** ej. Almuerzo 12:00–13:30, ventana 90 min (hasta 15:00), enfermería pide dieta a las 12:45 eligiendo `franja = Almuerzo` | **Permitido:** no rechazar por `franja.inicio < ahora`. Para `es_dieta = True`, la validez temporal la gobierna `[corte, fin + ventana_dietas_min]`, NO `inicio >= ahora`. En ese caso `hora_entrega` queda `max(franja.inicio, ahora)` (o `franja.inicio` con `editable_hasta = None` si `franja.inicio - antelacion <= ahora`; ver D2) | [API 8], [SUP S-24] |
| CL-03 | **Petición de adicional con `entrega_tipo = 'franja'` cuyo inicio ya pasó:** ej. pedir adicional para Desayuno (07:00) a las 08:15 | Si `franja.fin <= ahora` → `400 datos_invalidos` (`franja_id`: «La franja ya terminó»). Si la franja está en curso (`inicio < ahora < fin`), rechazar `franja` sugiriendo usar `ahora` o una hora futura, o tomar `ahora` (ver D2) | [LT 14], [API 8] |
| CL-04 | **`entrega_tipo = 'hora'` en el pasado (`hora_entrega < ahora`)** | `400 datos_invalidos` con campo `hora_entrega`: «La hora de entrega ya pasó» | [LT 14] |
| CL-05 | **Hora de entrega en el borde exacto de una franja (`instante == franja.fin` o `23:59:59`)** | Intervalo semiabierto `[inicio, fin)` cubre todo el día `[00:00, 24:00)` sin huecos; `instante == fin` pertenece a la franja siguiente (normal o intermedia) | [LT 14] |
| CL-06 | **Adicional en franja normal donde NO se ofrece vs en franja intermedia** | En franja normal no permitida por `menu_franja` → `400 datos_invalidos` en `menu_dieta_id`. En franja intermedia → **cualquier adicional vigente** es válido | [API 8], [MD 6 `menu_franja`] |
| CL-07 | **Dieta adicional en franja intermedia, o `menu_medico`, o `cantidad != 1`** | Franja intermedia con `es_dieta = True` → `400`; `categoria == 'menu_medico'` → `400`; `es_dieta = True` y `cantidad != 1` → `400` | [API 8] |
| CL-08 | **Dieta adicional antes del corte vs después de la ventana** | `ahora < corte` → `409 Codigos.ANTES_DEL_CORTE` («Antes del corte el cambio se hace en la lista»). `ahora > fin + ventana_dietas_min` → `409 Codigos.FUERA_DE_VENTANA` con la hora límite en hora Bogotá | [API 8], [SUP S-24] |
| CL-09 | **Dieta adicional sobre paciente con múltiples registros (S-30) o ya enviada** | Sin `confirmar: true` → `409 Codigos.REQUIERE_CONFIRMACION` con `efectos` unificado: `{"dietas_reemplazadas": [{id, dieta, registro}, ...], "observaciones_canceladas": [...], "peticiones_canceladas": [...], "dieta_ya_enviada": bool}` (ver §7.6 sobre plural vs singular de [API 8]). Si alguna dieta de la lista ya estaba `enviada`, `justificacion` es obligatoria (`400` si falta) y el evento marca `cambio_dieta_enviada: true` | [API 8], [SUP S-30] |
| CL-10 | **Condición de carrera entre `409 requiere_confirmacion` y `confirmar: true`** | Entre ambos POST, la cocina pudo enviar la dieta o alguien más pudo registrar un cambio de dieta. Al recibir `confirmar: true`, el servicio **vuelve a bloquear (`FOR UPDATE`) y re-valida todo** (si la dieta pasó a `enviada` y no llegó `justificacion` → `400`; si otro ganó el cambio de dieta → `409 cambio_dieta_repetido`). Además, la clave `Idempotency-Key` liberada por el primer 409 permite que `useAccionConConfirmacion` reenvíe con la misma clave | `core/idempotencia.py`, `frontend/src/api/ayudas.js` |
| CL-11 | **Paciente recién ingresado o sin dieta en la lista para esa franja** | Si pide dieta adicional post-corte y no tiene dieta previa, ni observaciones, ni otras peticiones en esa franja (`efectos` vacío), se registra sin exigir confirmación (o se confirma según D4). Si el paciente no existe en el último censo (`ubicacion_actual` → 404), rechazar con `404` / `400` | [API 8] |
| CL-12 | **Cancelar y volver a pedir el mismo producto (o dieta)** | Al cancelar (`estado = 'cancelada'`), las columnas generadas `clave_unica` y `clave_cambio_dieta` pasan automáticamente a `NULL` en MySQL → **sí se permite** registrar una nueva petición del mismo producto o dieta en esa franja | [MD 8], `modelos.py` |
| CL-13 | **Edición (`PATCH`) que cambia de franja/fecha o deja `editable_hasta <= ahora`** | Si `es_dieta = True`: **prohibir** cambiar a otra franja o fecha (`400`), porque ya reemplazó las dietas de la franja original. Si es adicional: recalcular `fecha`, `franja_id`, `editable_hasta`, validar periodo abierto en la nueva fecha, disponibilidad del producto en la nueva franja, unicidad `clave_unica` (409 `ya_existe`) y publicar `PETICION_MODIFICADA`. Si la nueva `hora_entrega > ahora` es válida pero `nueva_hora_entrega - antelacion <= ahora`, la edición **se permite** y `editable_hasta` queda `<= ahora` (la petición ya no podrá editarse ni cancelarse después de ese guardado) | [API 8] |
| CL-14 | **Edición o cancelación sobre estados terminales o en carrera con el envío** | Ambos casos de uso bloquean `periodo` y luego `PeticionExtra` con `FOR UPDATE` (patrón de T3). Si `estado == 'enviada'` → `409 Codigos.YA_ENVIADO` con `mensaje_conflicto` (quién y hora Bogotá). Si `estado` es `cancelada`, `no_elaborada` o `no_entregada` → `409 Codigos.OPERACION_NO_PERMITIDA` con mensaje indicando el estado actual | [LT 7.4], `core/concurrencia.py` |
| CL-15 | **Petición `entrega_tipo = 'ahora'` al editar o cancelar** | Nunca se modifica (`409 Codigos.EDICION_VENCIDA`); para cancelar, aplicar decisión D1 | [API 8], [MD 2.5] |
| CL-16 | **Umbral «muchas peticiones» (S-14) al editar cantidad, pedir dieta o cancelar** | Cuenta `COUNT(DISTINCT menu_dieta_id)` de peticiones **adicionales** (`es_dieta = False`, `estado != 'cancelada'`) del paciente en `(fecha, franja_id)`; `es_dieta = True` **no cuenta** en S-14 (al confirmar un cambio de dieta, cancela todas las demás peticiones de la franja y deja una sola). Editar la `cantidad` de un producto existente NO aumenta productos distintos. En `POST`, `novedad_creada` es `True` solo al cruzar exactamente el umbral (`distintos == umbral`, evitando avisos duplicados en el 4.º producto, [LT 14]); en el consumidor de `cierre` (P9), la creación de novedad verifica `>= umbral` de forma idempotente y al escuchar `PETICION_CANCELADA` cierra la novedad si ya no quedan peticiones | [SUP S-14], [LT 14], [API 8] |
| CL-17 | **Periodo `cerrando`, `en_revision` o `aprobado` [API 1.10]** | `POST`, `PATCH` y `POST /cancelar` responden `409 Codigos.TAREA_EN_CURSO` si está `cerrando`, `409 Codigos.PERIODO_EN_REVISION` si está `en_revision` y `409 Codigos.PERIODO_APROBADO` si está `aprobado` (lo resuelve `parametros.servicio.exigir_periodo_abierto`). **`POST /{id}/vista` NO exige periodo abierto (G-b):** es un acuse operativo de cocina, no una edición, y debe poder marcarse aunque el periodo esté en revisión o aprobado | [API 1.10] |
| CL-18 | **Doble clic en `POST /peticiones-extra/{id}/vista` (contratista)** | Idempotente incluso con distinta `Idempotency-Key`: si `vista_por_cocina_en` ya está poblada, conserva el instante original y devuelve 200 con ese valor | [API 8] |

---

## 3. Decisiones que el agente no toma solo

Llévalas a quien supervisa. Cada una trae una propuesta por defecto para agilizar la respuesta.

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | [API 8] dice «Una petición "Ahora" no se modifica, y ninguna se modifica ni cancela después de su `editable_hasta` o si ya se envió», y `editable_hasta` es `NULL` en «Ahora». ¿Una petición «Ahora» se puede **cancelar** mientras siga en estado `registrada` (no enviada)? | **Sí se puede cancelar** mientras `estado == 'registrada'` (no enviada ni marcada), porque aún no salió de cocina; solo se prohíbe **modificarla** (`PATCH` → 409 `edicion_vencida`). Dejar la regla en una función única `puede_cancelar(...)` en `dominio.py` para ajustarla en una línea si el hospital prefiere bloquear también la cancelación | T1 |
| D2 | En CL-02/CL-03, cuando `entrega_tipo = 'franja'` se usa estando ya dentro de la franja (o en ventana de dietas después del fin de la franja), ¿qué valor se guarda en `hora_entrega` y `editable_hasta`? | Para **dieta adicional** (`es_dieta = True`): guardar `hora_entrega = max(franja.inicio, ahora)` y `editable_hasta = None` si `hora_entrega - antelacion <= ahora` (si aún hay margen, `hora_entrega - antelacion`). Para **adicionales**: exigir `franja.inicio > ahora` (si la franja ya empezó, el usuario elige `ahora` o una `hora` futura dentro de la franja) | T1 |
| D3 | ¿Qué permiso exige `POST /peticiones-extra/{id}/vista` (solo `contratista`)? En B1 §5 el contratista tiene `envios.confirmar`, `entregas.marcar`, `peticiones.consultar` | Exigir `envios.confirmar` (permiso operativo del contratista que despacha; así ni Enfermería ni Hotelería, que también tienen `peticiones.consultar`, pueden marcar vista por cocina) | T4 |
| D4 | Si una dieta adicional (`es_dieta = True`) no tiene efectos que cancelar (paciente sin dieta previa ni peticiones en esa franja), ¿se registra directo en el primer `POST` sin `409 requiere_confirmacion`? | Sí: solo responder `409 requiere_confirmacion` cuando `efectos` tiene al menos una dieta reemplazada, observación cancelada o petición cancelada (o si `dieta_ya_enviada` exige justificación) | T2 |
| D5 | ¿Se permite pedir una dieta con `menu_dieta.sin_servicio == True` (Nada vía oral) como petición extra de dieta? | **No** (`400 datos_invalidos`: «Para suspender la dieta usa Cancelar dieta o la lista de Nutrición»): evita confusión con el permiso especial `dietas.cancelar` | T1 |
| D6 | En frontend, `useAccionConConfirmacion` (`frontend/src/api/ayudas.js`) reenvía exactamente `ultimoArgumento` al llamar `confirmar()`. Cuando `409 requiere_confirmacion` devuelve `efectos.dieta_ya_enviada === true` y el diálogo pide escribir `justificacion`, ¿cómo pasarla? | Abrir un PR pequeño a F1 (o acordar con Persona A) para que `confirmar(extra)` mezcle `{ ...ultimoArgumento, ...extra }` al reenviar, o mostrar el campo `justificacion` en el formulario principal cuando el detalle del paciente indique dieta enviada | T7 |
| D7 | En `GET /peticiones-extra/{id}`, el seguimiento incluye el hito «modificada» [API 8], pero `peticion_extra` no tiene columnas `modificada_en`/`modificada_por` y `peticiones` no puede importar `auditoria.modelos` (`internos-auditoria` en `import-linter`) | **Opción recomendada:** agregar `modificada_en` y `modificada_por` a `peticion_extra` mediante una migración pequeña revisada por B1 (sin consultar `bitacora` en caliente). **Alternativas:** (b) exponer una lectura acotada `auditoria.servicio.ultimo_cambio(db, tabla, registro_id, accion)` vía PR a B1, o (c) mostrar el hito solo con `version > 1` sin instante/usuario | T4 |

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

**Hacer**
- Leer las secciones de la tabla 0.3, `backend/README.md`, `frontend/README.md`, `backend/sgda/modulos/peticiones/modelos.py`, `backend/sgda/core/errores.py` y `frontend/src/api/ayudas.js`.
- Verificar si P2 (`parametros`) y P3 (`programacion`) ya están en `main`; si aún no lo están, acordar con el supervisor el adaptador/protocolo local temporal sobre sus contratos de servicio (guía P2 §6 y guía P3 §6) para no frenar el desarrollo ni las pruebas.
- Confirmar las decisiones D1–D7 de la sección 3 con quien supervisa.

**Aceptación**
- Rama `paquete/p4` creada a partir de `main` y D1–D7 acordadas.

---

### T1 · Reglas puras de dominio (`peticiones/dominio.py`) y pruebas unitarias de casos límite

**Hacer** [LT 14], [API 8], [MD 2.5], [SUP S-14, S-16, S-20, S-24, S-27]:
- Crear `backend/sgda/modulos/peticiones/dominio.py` (sin importar SQLAlchemy ni FastAPI) con:
  - Dataclasses inmutables de entrada (`FranjaDelDia`, `ProductoCatalogo`, `ResumenDietasFranja`, `ResultadoEfectosDieta`).
  - `resolver_entrega_y_franja(entrega_tipo, ahora_utc, franjas, franja_id, hora_pedida, es_dieta)` cubriendo CL-01 a CL-05 y D2.
  - `validar_producto_y_cantidad(producto, franja, cantidad)` cubriendo CL-06, CL-07 y D5.
  - `validar_ventana_dieta(ahora_utc, franja)` cubriendo CL-08 (`ANTES_DEL_CORTE` y `FUERA_DE_VENTANA` con hora local de Bogotá).
  - `calcular_editable_hasta(entrega_tipo, hora_entrega, antelacion_min, ahora_utc)` (CL-02, CL-15).
  - `validar_puede_modificar(peticion, ahora_utc)` y `validar_puede_cancelar(peticion, ahora_utc)` (CL-14, CL-15, D1).
  - `validar_alcance_rol(usuario, ahora_local, producto)` (S-20: hoy permite Enfermería y Nutrición sin restricción horaria, aislado para cambiar en un solo lugar).
  - `supera_umbral_muchas_peticiones(productos_distintos, umbral)` (S-14).

**Aceptación**
- Suite de pruebas unitarias puras (`backend/pruebas/modulos/peticiones/test_dominio.py`) cubriendo **todos** los casos límite de dominio (CL-01 a CL-08, CL-15, CL-16) y las pruebas numeradas `test_s14_…`, `test_s16_…`, `test_s20_…`, `test_s24_…`.

---

### T2 · Repositorio, esquemas y registro de adicionales y dietas (`POST /peticiones-extra`)

**Hacer** [LT 14], [API 8], [MD 8]:
- Crear `backend/sgda/modulos/peticiones/esquemas.py` (Pydantic v2, `extra="forbid"`, validación cruzada de `entrega_tipo` ↔ `franja_id`/`hora_entrega`, `PeticionSalida` con el JSON exacto de [API 8], `FiltrosPeticiones(FiltrosBase, RangoFechas)`).
- Crear `backend/sgda/modulos/peticiones/repositorio.py`:
  - `agregar(db, peticion)` con `with db.begin_nested():` traduciendo `clave_unica` → `Conflicto(..., codigo=Codigos.YA_EXISTE)` (resolviendo el nombre de quién registró la existente vía `acceso.servicio.obtener_usuario_resumen`) y `clave_cambio_dieta` → `Conflicto(..., codigo=Codigos.CAMBIO_DIETA_REPETIDO)`.
  - `peticiones_activas_paciente_franja(db, paciente_id, fecha, franja_id)` (con `FOR UPDATE` para cambio de dieta).
  - `productos_distintos(db, paciente_id, fecha, franja_id)` (solo adicionales `es_dieta = False` y `estado != 'cancelada'`, S-14 / CL-16).
  - `cancelar_por_cambio_dieta(db, peticiones, usuario_id, ahora)`.
- Crear `backend/sgda/modulos/peticiones/servicio.py` con `@caso_de_uso def registrar(db, usuario, datos, ahora=None)`:
  1. `exigir_permiso(usuario, "peticiones.registrar")`.
  2. `ubicacion = programacion.ubicacion_actual(db, datos.paciente_id)` (área que pide = piso/sección/cama del censo actual).
  3. Resolver `fecha = fecha_local(...)`, `franjas = parametros.obtener_franjas_del_dia(db, fecha)`, `entrega`, `franja`.
  4. `parametros.exigir_periodo_abierto(db, fecha)` (orden de bloqueo: **periodo primero**; verifica `abierto` con `FOR SHARE` y rechaza `aprobado`/`en_revision`).
  5. `producto = parametros.obtener_item(db, datos.menu_dieta_id, vigente_en=fecha)`; validar reglas de dominio (adicional o dieta).
  6. Si `es_dieta`: bloquear versión/dietas vía `programacion.obtener_dieta_para_peticion(...)`, calcular efectos con el formato unificado `{"dietas_reemplazadas": [...], "observaciones_canceladas": [...], "peticiones_canceladas": [...], "dieta_ya_enviada": bool}` (CL-09, §7.6). Si faltó `confirmar=True` y hay efectos (D4) → `raise Conflicto(..., codigo=Codigos.REQUIERE_CONFIRMACION, efectos=...)`. Si `dieta_ya_enviada` y falta `justificacion` → `raise DatosInvalidos({"justificacion": ...})`. Con `confirmar=True`, crear la petición, llamar a `programacion.reemplazar_dieta_por_peticion(...)` y cancelar las demás peticiones activas de esa franja en la **misma transacción**.
  7. Registrar en `auditoria.servicio.registrar(...)` y publicar `eventos.publicar(db, Evento.PETICION_REGISTRADA, {"peticion_id": ..., "paciente_id": ..., "fecha": ..., "franja_id": ..., "es_dieta": ..., "cambio_dieta_enviada": ...})` (sin datos personales).
  8. Calcular `novedad_creada` (`False` si `es_dieta = True`; si es adicional, `distintos == valor(db, Parametros.MUCHAS_PETICIONES_UMBRAL)`, CL-16) y devolver `PeticionSalida` (201).
- Crear `backend/sgda/modulos/peticiones/api.py` con `@router.post("", status_code=201)` + `@con_idempotencia`.

**Aceptación**
- Pruebas contra MySQL 8: registro de adicional (`ahora`, `franja`, `hora`), duplicado → 409 `ya_existe` con nombre del registrador, dieta antes del corte → 409 `antes_del_corte`, dieta fuera de ventana → 409 `fuera_de_ventana`, flujo completo `409 requiere_confirmacion` → `confirmar: true` (incluyendo paciente con 2 registros `test_s30_…`, dieta ya enviada con y sin justificación, segundo cambio de dieta → 409 `cambio_dieta_repetido`), umbral `muchas_peticiones` (`test_s14_…`, `test_s27_…`), idempotencia con `Idempotency-Key` (incluyendo liberación de la clave tras `409 requiere_confirmacion`).

---

### T3 · Edición (`PATCH /peticiones-extra/{id}`) y cancelación (`POST /peticiones-extra/{id}/cancelar`)

**Hacer** [API 8], [LT 7.3], [LT 7.4]:
- **Patrón de bloqueo sin invertir `ORDEN_BLOQUEO` (`periodo -> version -> envio -> registros`):** tanto en `PATCH` como en `cancelar`:
  1. Leer únicamente `fecha` (sin lock) de `PeticionExtra` por PK (si no existe → 404).
  2. Bloquear el `periodo` de esa fecha con `parametros.exigir_periodo_abierto(db, fecha_inicial)` (y si `PATCH` mueve la petición a otra fecha, bloquear ambos periodos en orden determinista de fecha).
  3. Bloquear la fila con `bloquear(db, PeticionExtra, peticion_id)` (`FOR UPDATE`).
  4. **Revalidar** que `peticion.fecha == fecha_inicial` (si otra transacción la movió antes del lock, validar también el periodo de la nueva `peticion.fecha` antes de continuar).
- `PATCH /peticiones-extra/{id}` (`peticiones.registrar`):
  - **Orden de validación (G-a):** primero `validar_puede_modificar` (el estado) y **luego** la `version`. Así, ante una petición ya enviada/cancelada o vencida, responde el 409 específico (`ya_enviado`/`operacion_no_permitida`/`edicion_vencida`) en vez de un `cambio_concurrente` genérico que haría recargar para nada.
  - Valida `validar_puede_modificar` (`ahora` → 409 `edicion_vencida`; `enviada` → 409 `ya_enviado` con `mensaje_conflicto`; `cancelada`/`no_elaborada`/`no_entregada` → 409 `operacion_no_permitida`; `ahora > editable_hasta` → 409 `edicion_vencida`).
  - Exige `version` (distinta → `409 cambio_concurrente`; `StaleDataError` del `version_id_col` se traduce igual).
  - Valida cambios de `cantidad` (contra `cantidad_maxima`) y de `hora_entrega`/`entrega_tipo`/`franja_id` cubriendo **CL-13** (prohibir cambio de franja en `es_dieta = True`; recalcular `fecha`, `franja_id`, `editable_hasta` con `obtener_franjas_del_dia`; permitir guardar si `nueva_hora_entrega > ahora` aunque `editable_hasta <= ahora`). Para `es_dieta = True`, si cambia la entrega, **revalida la ventana de la dieta** (`validar_ventana_dieta`, CL-08) (H-d).
  - Registra diferencias en `auditoria.servicio.registrar(...)` (`accion="modificar"`) y publica `Evento.PETICION_MODIFICADA`.
- `POST /peticiones-extra/{id}/cancelar` (`peticiones.cancelar`, `@con_idempotencia`):
  - Aplica el patrón de bloqueo anterior (`fecha` sin lock → `periodo` → `PeticionExtra` → revalidar `fecha`).
  - Valida `validar_puede_cancelar` (`enviada` → 409 `ya_enviado` con `mensaje_conflicto`; `cancelada`/`no_elaborada`/`no_entregada` → 409 `operacion_no_permitida`; vencida → 409 `edicion_vencida`; D1 para `ahora`).
  - Cambia `estado = "cancelada"`, `motivo_cancelacion = "usuario"`, `cancelada_por = usuario.id`, `cancelada_en = ahora`, registra bitácora (`accion="anular"` / `"cancelar"`) y publica `Evento.PETICION_CANCELADA`.

**Aceptación**
- Pruebas contra MySQL 8: `PATCH` con `version` vieja → 409 `cambio_concurrente`; `PATCH` de petición `ahora` → 409 `edicion_vencida`; `PATCH` cambiando de franja un adicional válido, `PATCH` que deja `editable_hasta <= ahora` (guarda y bloquea ediciones posteriores) e intento de cambiar de franja una dieta → 400; `PATCH`/cancelar sobre `cancelada`, `no_elaborada` y `no_entregada` → 409 `operacion_no_permitida`; cancelar y volver a pedir el mismo producto (CL-12); cancelar tras `editable_hasta` → 409 `edicion_vencida`; cancelar ya enviada → 409 `ya_enviado` con nombre y hora local; `test_s13_…`.

---

### T4 · Consultas (`GET /peticiones-extra`, `GET /peticiones-extra/{id}`) y `POST /peticiones-extra/{id}/vista`

**Hacer** [API 8], [API 16], [LT 9.4]:
- `GET /peticiones-extra` (`peticiones.consultar`, `Annotated[FiltrosPeticiones, Query()]`):
  - Lista blanca de filtros: `desde`, `hasta`, `franja_id`, `servicio_id`, `seccion_id`, `estado`, `es_dieta`, `entrega_tipo`, `q` (busca por cama, paciente, historia clínica vía `programacion.pacientes_que_coinciden` o nombre de producto vía `parametros`), `pagina`, `tamano`.
  - Resolver nombres de usuarios en lote con `acceso.servicio.obtener_usuarios_resumen(db, ids)` para evitar consultas N+1.
  - Verificar con `EXPLAIN` el uso de `servicio_fecha`, `fecha_franja_estado` y `paciente_fecha_franja`.
- `GET /peticiones-extra/{id}` (`peticiones.consultar`): devuelve el detalle completo con seguimiento cronológico (registrada, modificada según **D7** — sin violar `internos-auditoria` —, `vista_por_cocina_en`, enviada/cancelada/marcada), resolviendo nombres de usuarios con `acceso.servicio.obtener_usuarios_resumen`.
- `POST /peticiones-extra/{id}/vista` (`exigir_permiso("envios.confirmar")` según D3, `@con_idempotencia`): bloquea **solo la fila** (sin exigir periodo abierto, G-b), si `vista_por_cocina_en is None` la fija en `ahora_utc()` y registra en bitácora; si ya estaba fijada, devuelve 200 sin sobrescribirla (CL-18).

**Aceptación**
- Pruebas contra MySQL 8: todos los filtros, filtro desconocido → 400 `filtro_no_permitido`, acceso de los 4 roles (`enfermeria`, `nutricion`, `contratista`, `hoteleria`), `vista` solo contratista (Enfermería/Hotelería → 403) e idempotente (CL-18), salida `EXPLAIN` en el PR.

---

### T5 · Servicios públicos para P5/P8/P9, integración con `inicio` (F1), ganchos en P3 y semillas

**Hacer** [LT 5.1], [LT 5.4], [LT 6], [API 4]:
- Exponer en `peticiones/servicio.py` las funciones públicas de la sección 6 (sin `@caso_de_uso`, corren en la transacción del llamador):
  - `marcar_enviadas(db, peticion_ids, envio_id)` (verifica estado `registrada`, actualiza `estado='enviada'` y `envio_id`).
  - `marcar_entrega(db, peticion_id, estado, usuario_id, justificacion, ahora)` (`no_elaborada` solo si `registrada`; `no_entregada` solo si `enviada`).
  - `cancelar_por_novedad(db, peticion_id, usuario_id, ahora)` (`motivo_cancelacion='novedad'`).
  - `crear_peticion_contingencia(db, ...)` (guarda `fila_carga_id` para P8).
  - `peticiones_pendientes_de_envio(db, fecha, franja_id, seccion_id=None)` (para P5 Por despachar).
- Crear `backend/sgda/modulos/peticiones/resumen.py`:
  - Registrar resumen de `enfermeria` en `inicio.registrar_resumen` (peticiones de hoy registradas, enviadas, pendientes).
  - Registrar proveedor de avisos de `contratista` en `inicio.registrar_avisos` para `/notificaciones?desde=`: incluir peticiones **registradas** (`vista_por_cocina_en IS NULL`, índice `estado_vista`), **modificadas** (según D7) y **canceladas** ocurridas desde `desde`, **nunca con nombres de pacientes ni datos personales** (solo identificadores, producto/franja y enlace al detalle).
  - Si P3 expone los ganchos de lectura (`registrar_enriquecedor_peticiones`, `registrar_proveedor_consumos_peticiones`), registrarlos aquí.
- Crear `backend/sgda/semillas/peticiones.py` (idempotente, registrado con `registrar_grupo("peticiones", sembrar, depende_de=("parametros", "programacion"), ya_aplicado=_ya_aplicado)` para `python -m sgda.semillas --grupo peticiones|todo`).

**Aceptación**
- `GET /panel` para `dsuarez` (`enfermeria`) y `GET /notificaciones` para `jrios.ext` (`contratista`) devuelven datos reales de peticiones; `lint-imports` en verde; pruebas de las funciones públicas para P5/P9 y pruebas de concurrencia con `dos_peticiones_a_la_vez` (dos POST idénticos simultáneos del mismo producto → uno 201 y otro 409 `ya_existe`; dos cambios de dieta simultáneos → uno 201 y otro 409 `cambio_dieta_repetido`; `PATCH` y `marcar_enviadas` simultáneos → nunca queda modificada tras enviarse).

---

### T6 · Frontend: cliente API, `ConsultaPeticiones` compartida y `PeticionesExtraPage`

**Hacer** en `frontend/src/features/peticiones/` usando F1 (`src/api/cliente.js`, `src/components/ui/`, `src/components/layout/`, `src/formato.js`, `src/preferencias.js`):
- `api.js`: hooks TanStack Query con claves `['peticiones', ...]`: `usePeticiones`, `usePeticion`, `useRegistrarPeticion`, `useEditarPeticion`, `useCancelarPeticion`, `useMarcarPeticionVista`, invalidando claves afectadas (`['peticiones']`, `['programacion']`, `['inicio']`).
- `ConsultaPeticiones` (componente compartido, [PLAN «Trabajo repetido»]): tabla/lista responsive (`Tabla` en 1440 px, `FilaLista` en 390 px), filtros con `Selector` y `CampoTexto` (fecha, franja, piso `servicio_id`, sección, estado, tipo `es_dieta`, búsqueda `q`), persistencia de filtros sin datos personales con `src/preferencias.js` (+ botón «Restablecer filtros»), formato de fechas/horas con `src/formato.js` y manejo de estados con `useEstadoDeConsulta`. Reutilizable en:
  - `PeticionesExtraPage` (`peticiones-extra.md`, Enfermería y Nutrición, con botón «Nueva petición extra» bajo `<ConPermiso codigo="peticiones.registrar">`).
  - `HistorialPeticionesPage` (`historial-peticiones-extra.md`, Enfermería, Nutrición y Hotelería).
  - Contenedor `Datos del periodo · Peticiones` (P8).
- `simulacion.js`: manejadores MSW completos para desarrollo y pruebas.

**Aceptación**
- Pruebas Vitest + Testing Library + MSW usando `renderizarConRouter` (`src/pruebas/renderizarConRouter.jsx`) verificando renderizado en los 3 roles (Hotelería sin botones de escritura), filtros persistidos con `preferencias.js`, estado vacío y error; `axe` en verde en 1440 y 390 px.

---

### T7 · Frontend: `NuevaPeticionExtraPage` y flujo `409 requiere_confirmacion`

**Hacer** siguiendo `nueva-peticion-extra.md` y su nodo de Figma:
- Selector de paciente (consumiendo `GET /pacientes?q=`, o preseleccionado cuando viene desde `DetalleDieta` de P3), `Selector` de producto/dieta (consumiendo `GET /menus-dietas` filtrado por categoría/franja), cantidad con tope visual `cantidad_maxima`, `Selector` de entrega (`Ahora`, `Franja` con `GET /franjas`, u `Hora`), con fechas y horas formateadas mediante `src/formato.js`.
- Manejo de `400` con `erroresDeCampo(error, refsCampos)`, `SalirSinGuardar` y envío mediante **`useAccionConConfirmacion`** (`src/api/ayudas.js`):
  - Cuando el backend devuelve `409 requiere_confirmacion`, abrir `DialogoConfirmacion` mostrando el listado exacto del contrato unificado `efectos` (`dietas_reemplazadas`, `observaciones_canceladas`, `peticiones_canceladas`) y el campo `justificacion` si `efectos.dieta_ya_enviada === true` (D6, §7.6).
  - Al confirmar (`Sí, registrar`), notificar resultado con `useNotificaciones` (incluyendo aviso si `novedad_creada === true`) y regresar con resaltado de la fila creada.

**Aceptación**
- Pruebas Vitest + MSW con `renderizarConRouter` cubriendo: adicional simple (201), error de campo 400 enfocado con `erroresDeCampo`, dieta con `409 requiere_confirmacion` → diálogo con `dietas_reemplazadas` (incl. 2 registros S-30) → confirmación → 201, `409 antes_del_corte` / `fuera_de_ventana` / `ya_existe`, y aviso de `novedad_creada`.

---

### T8 · Frontend: `DetallePeticionExtraPage`, edición, cancelación e integración con rutas y P3

**Hacer** siguiendo `detalle-peticion-extra.md`:
- `DetallePeticionExtraPage`: `ParesClaveValor`, `EstadoComida`, fechas con `src/formato.js` y línea de seguimiento (registrada, modificada según D7, vista por cocina, enviada, cancelada o marcada).
  - Para Enfermería/Nutrición (`<ConPermiso codigo="peticiones.registrar">` / `peticiones.cancelar`): mostrar botones «Editar» (edición **en línea**, no modal) y «Cancelar petición» según las banderas `puede_editar` / `puede_cancelar` que manda el servidor (M-4/F-4), no con el reloj del navegador; una dieta no ofrece «Cancelar» (S-44). «Cancelar petición» usa `DialogoConfirmacion` («Sí, cancelar» / «Cancelar») y maneja los 409 `edicion_vencida` / `ya_enviado` / `operacion_no_permitida` (el estado pudo cambiar entre la carga y la acción).
  - Para Contratista (`puede('envios.confirmar')`): solo lectura + **disparo automático único** al abrir el detalle cuando `vista_por_cocina_en === null` (protegido con `useRef` para evitar doble POST en React StrictMode), actualizando el seguimiento a «Vista en cocina».
- Integrar botón «Nueva petición extra» en el slot de `DetalleDieta` (P3) y registrar explícitamente en `src/rutas/` (`rutasPorRol.js` / `RutasSgda.jsx`) las rutas y subrutas para los 4 roles:
  - **Enfermería:** `/enfermeria/peticiones`, `/enfermeria/peticiones/nueva`, `/enfermeria/peticiones/:id`, `/enfermeria/historiales/peticiones`.
  - **Nutrición:** `/nutricion/peticiones`, `/nutricion/peticiones/nueva`, `/nutricion/peticiones/:id`, `/nutricion/historiales/peticiones`.
  - **Contratista:** `/contratista/peticiones/:id` (accesible desde Por despachar y avisos).
  - **Hotelería:** `/hoteleria/historiales/peticiones`, `/hoteleria/peticiones/:id`.

**Aceptación**
- Pruebas Vitest + MSW con `renderizarConRouter` para los 4 roles (incluyendo disparo único de `POST /vista` como contratista y verificación de que Enfermería/Hotelería no disparan `/vista`), `npm run lint`, `npm run format:check`, `npm test`, `npm run build` y `axe` en verde en 1440 y 390 px.

---

## 5. Permisos que usa P4

Ya sembrados en `backend/sgda/semillas/acceso.py` (guía B1 §5):

| Permiso | Roles | Reservado al líder | Uso en P4 |
|---|---|---|---|
| `peticiones.registrar` | `nutricion`, `enfermeria` | No | `POST /peticiones-extra`, `PATCH /peticiones-extra/{id}` |
| `peticiones.cancelar` | `nutricion`, `enfermeria` | No | `POST /peticiones-extra/{id}/cancelar` |
| `peticiones.consultar` | `nutricion`, `enfermeria`, `contratista`, `hoteleria` | No | `GET /peticiones-extra`, `GET /peticiones-extra/{id}` |
| `envios.confirmar` *(D3)* | `contratista` | No | `POST /peticiones-extra/{id}/vista` |

---

## 6. Lo que P4 publica para los demás (contrato interno)

Cambiar cualquiera de estas firmas es un cambio de contrato: se avisa al equipo y se documenta en `backend/README.md` / `frontend/README.md` [LT 5.3 regla 2].

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `peticiones.servicio` | `marcar_enviadas(db, peticion_ids, envio_id)` | P5 (`envios`) marca peticiones enviadas en su misma transacción |
| `peticiones.servicio` | `marcar_entrega(db, peticion_id, estado, usuario_id, justificacion, ahora)` | P5 (`envios`) marca `no_elaborada` o `no_entregada` en su misma transacción |
| `peticiones.servicio` | `peticiones_pendientes_de_envio(db, fecha, franja_id, seccion_id=None)` | P5 (`envios`) consulta qué peticiones faltan por despachar |
| `peticiones.servicio` | `cancelar_por_novedad(db, peticion_id, usuario_id, ahora)` | P9 (`cierre`) cancela una petición al resolver una novedad |
| `peticiones.servicio` | `crear_peticion_contingencia(db, ...)` | P8 (`cierre`, PC-01) crea peticiones desde carga de contingencia |
| `peticiones.servicio` | `consumos_de_paciente(db, paciente_id, desde, hasta, franja_id)` | Lectura por rango de los consumos de **un** paciente (gancho `proveedor_consumos_peticiones` de P3) |
| `peticiones.servicio` | `peticiones_del_periodo(db, desde, hasta, *, estados=None)` | **Lectura por periodo (H-8):** todas las peticiones de un rango de fechas, de cualquier paciente, **sin usuario de sesión**; `estados` acota (p. ej. `{'enviada'}`). La usan P8/P9/P10 dentro de su propia transacción |
| `peticiones.servicio` | `peticiones_por_dieta(db, claves)` | Lectura en lote por `(paciente, fecha, franja)` para enriquecer dietas (gancho de P3) |
| `core.eventos` | `PETICION_REGISTRADA`, `PETICION_MODIFICADA`, `PETICION_CANCELADA` (solo IDs) | P9 (`cierre`) y P10 (`liquidacion`) escuchan y luego **releen** la petición por id con los servicios de arriba (una petición solo es liquidable si quedó `enviada`) |
| `frontend/src/features/peticiones/` | `ConsultaPeticiones`, `DetallePeticionExtraPage`, hooks de `api.js` | Reutilización en P3, P5 y P8 (`Datos del periodo · Peticiones`) |

**Lectura por periodo (P8/P9/P10/P11).** Un periodo se lee por su **rango de fechas** con `peticiones_del_periodo(db, desde, hasta, estados=…)`: devuelve **todas** las peticiones del rango sin paciente ni usuario de sesión (a diferencia de `consumos_de_paciente`, que exige `paciente_id`), con filtro opcional por estado. El rango va **acotado por tope** (LT 9.4): `desde ≤ hasta` y máximo `TOPE_DIAS_AGRUPADO` (366) días, o `RangoInvalido`; el filtro por fecha se apoya en el índice `fecha_franja_estado` (líder `fecha`, revisado con EXPLAIN). El llamador (P8/P9/P10) la invoca dentro de su propia transacción/caso de uso, que ya exige el permiso; por eso esta función no exige permiso por sí misma, igual que los demás ganchos. La forma devuelta no lleva datos personales (`{id, fecha, producto, cantidad, franja, hora_entrega, estado}`). P10 (`liquidacion`) y P11 (`reportes`) además escuchan los eventos `PETICION_*` (solo IDs) y releen cada petición por id; la clave de origen idempotente es `pet:<id>` (una petición solo es liquidable si quedó `enviada`). Si al integrarse P10/P11 hiciera falta exponer más campos (atribución a paciente/servicio/sección, `menu_dieta_id`, costo), se añaden aquí como cambio de contrato.

**Trazabilidad (F-2).** Las acciones que P4 origina dejan una fila en la bitácora (`auditoria.servicio.registrar`) con el actor y el antes/después: `registrar`, `modificar`, `cancelar` y `cancelar_por_novedad`. El `seguimiento` (hitos: registrada, modificada, vista por la cocina, enviada, cancelada, `no_elaborada`, `no_entregada`) del detalle refleja toda la historia, incluida la del envío. **Excepción deliberada (H-5):** las acciones del **flujo de envío** —`marcar_enviadas` y `marcar_entrega`— **no** auditan en P4; las origina y audita **P5** (su dueño) con su actor, para no duplicar el mismo rastro. `marcar_entrega` sí deja `marcada_por`/`marcada_en` en la fila (y por tanto en el `seguimiento`), pero la bitácora de esa marca la escribe P5. **Alineación con la guía de P5:** la guía de P5 (CL-05) debe registrar la bitácora de marcar entregas **una sola vez** (en P5); P4 ya no lo hace.

---

**Lecturas y ganchos añadidos para P5 (T2–T5):**

| Función | Para qué |
|---|---|
| `estado_para_envio(db, peticion_ids)` | Estado, envío y marca de cada petición, sin bloquear (P5, envío individual y marcas) |
| `peticiones_de_envio(db, envio_id)` | Ids de las peticiones de un envío (detalle de P5) |
| `hay_peticion_enviada(db, fecha, franja_id, paciente_id)` | Contingencia PC-02 con paciente |
| `registrar_descriptor_envio(funcion)` | Gancho de H-b: P5 registra `describir_envio`, que arma el 409 `ya_enviado` con quién y a qué hora. Lo usan modificar, cancelar y cancelar por novedad |

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | Las 4 fichas de `docs/prototipo/p4/` citan `GET/POST /api/v1/peticiones (API 9)` y `frontend/README.md` usa `/peticiones` en su ejemplo ilustrativo | Manda [API 8], [LT 14] y `backend/README.md`: el prefijo real de la API es **`/api/v1/peticiones-extra`** |
| 7.2 | `docs/prototipo/p4/README.md` lista solo 3 pantallas y omite `detalle-peticion-extra.md` (que sí existe en la carpeta) | Implementar las **4 fichas** de `docs/prototipo/p4/` más el slot de acción en `DetalleDieta` de P3 |
| 7.3 | [PLAN «Trabajo repetido»] y [CF] dicen que Enfermería solo ve su servicio y el área sale de su sesión | Superado por [DT «Censo y alcance»], [API 1.4], [API 8] y [LT 14]: Enfermería y Nutrición ven **todos los pacientes** y el área que pide es siempre el piso/sección actual del paciente en el censo |
| 7.4 | El contrato dice que Enfermería solo pide refrigerios reforzados (19:00–21:00), pero el hospital pidió que Enfermería registre peticiones extra igual que Nutrición | Aplicar [SUP S-20]: Enfermería tiene los mismos permisos que Nutrición en el MVP, encapsulado en `dominio.validar_alcance_rol` con `test_s20_…` |
| 7.5 | En [PLAN] fila P4 aparece «Dietas del piso por sección» y «Detalle de la dieta» como trabajo de P4, pero las fichas `dietas-piso.md` y `detalle-dieta.md` están en `docs/prototipo/p3/` | Coordinar con P3: P3 construye `DietasPiso` y `DetalleDieta` base (porque son sobre `dieta_programada`), y P4 inyecta el botón/flujo «Nueva petición extra» y la sección de peticiones del paciente |
| 7.6 | El ejemplo de `409 requiere_confirmacion` en [API 8] muestra `dieta_reemplazada` (objeto singular), pero la regla de [API 8] y [SUP S-30] establecen que un paciente puede tener múltiples registros (`registro = 1, 2…`) que se reemplazan todos | Usar **`dietas_reemplazadas`** (lista de `{id, dieta, registro}`) más `dieta_ya_enviada: bool` de forma consistente entre backend (T2) y frontend (T7), y actualizar el ejemplo en [API 8] en el mismo PR de T2 |
| 7.7 | §1.3 dice que `parametros.servicio.obtener_item` trae `categoria`, `cantidad_maxima`, `sin_servicio` y `franjas_normales`, pero devuelve el modelo ORM `MenuDieta` **sin franjas**; además P2 rechaza asignar franjas a un adicional | Adicionales: supuesto provisional **S-43** (se ofrecen en cualquier franja). Dietas: PR pequeño a P2 con `franjas_de_item(db, menu_dieta_id)` y su versión en lote (envolviendo `franjas_de_menu`/`franjas_de_menus`) antes del flujo de dieta |
| 7.8 | `programacion.reemplazar_dieta_por_peticion` (P3) calcula `dieta_ya_enviada` como «cualquier dieta activa que no esté `programada`», lo que incluye `no_elaborada` | P4 no usa ese booleano: lo calcula `peticiones.dominio` con `enviada` y `no_entregada` ([API 8]: «ya se envió»; [SUP S-30]); `no_elaborada` no se preparó ni se envió |

---

## 8. Definición de terminado de P4

- [ ] Todos los endpoints de [API 8] implementados bajo `/api/v1/peticiones-extra`, probados contra MySQL 8 con todos los 400, 403, 404 y 409 (`antes_del_corte`, `fuera_de_ventana`, `edicion_vencida`, `ya_enviado`, `ya_existe`, `cambio_dieta_repetido`, `requiere_confirmacion`, `cambio_concurrente`, `tarea_en_curso`, `periodo_en_revision`, `periodo_aprobado`).
- [ ] Todos los casos límite CL-01 a CL-18 y los supuestos `test_s13_…`, `test_s14_…`, `test_s16_…`, `test_s20_…`, `test_s24_…`, `test_s27_…`, `test_s30_…` cubiertos por pruebas verdes.
- [ ] Pruebas de concurrencia con `dos_peticiones_a_la_vez` en verde (duplicado `clave_unica`, doble cambio de dieta `clave_cambio_dieta`, carrera edición vs envío).
- [ ] Uso estricto de B1 (`@caso_de_uso`, `@con_idempotencia`, `bloquear`, `Parametros.*`, `Codigos.*`, `Evento.*`, `auditoria.servicio.registrar`, `tiempo.*`) y cero violaciones en `lint-imports`.
- [ ] Resumen de Enfermería en `/panel` y avisos de peticiones no vistas para el contratista en `/notificaciones` probados.
- [ ] Semillas de `peticiones` idempotentes y listas para P5 y P9.
- [ ] Pantallas de `docs/prototipo/p4/` implementadas usando exclusivamente F1 (`api()`, `useAccionConConfirmacion`, `erroresDeCampo`, componentes UI/layout) en 1440 y 390 px, con Vitest + MSW + `axe` en verde.
- [ ] `ruff`, `lint-imports`, `pytest`, `npm run lint`, `npm run format:check`, `npm test` y `npm run build` en verde; `docs/sprints/` actualizado.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete P4 (módulo `peticiones` en backend, integración con `inicio`, semillas y pantallas de peticiones extra en frontend) del SGDA siguiendo `docs/guias/paquetes/p4-peticiones-extra.md`. Lee primero la guía completa, `backend/README.md`, `frontend/README.md`, `backend/sgda/modulos/peticiones/modelos.py` y las secciones marcadas «Leer antes de empezar» en la tabla 0.3 (en especial [LT 14] y [API 8]). Respeta todas las piezas reales de B1 (`@caso_de_uso`, `@con_idempotencia`, `bloquear`, `Parametros.*`, `Codigos.*`, `Evento.*`) y de F1 (`api()`, `useAccionConConfirmacion`, `erroresDeCampo`), y cubre cada caso límite de la sección 2B con pruebas. Trabaja una tarea a la vez, en orden, empezando por T0. Ahora haz T0 y dime qué decisiones de la sección 3 necesitas que te responda.

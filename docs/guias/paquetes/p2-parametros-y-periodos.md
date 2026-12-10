# Guía de implementación · P2 · Parámetros del contrato y periodos

Ubicación en el repositorio: `docs/guias/paquetes/p2-parametros-y-periodos.md`. Versión 1.0 · 1 dic 2026.
Paquete P2 del plan de construcción del MVP (5 puntos, fase 1 · desde el día 3, persona C). Requisitos: RF-23, RF-24 (abrir), RNF-07, RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, con qué restricciones y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar».
2. Trabaja **una tarea a la vez** (sección 4), en el orden dado. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas) con sus pruebas.
3. Antes de cada tarea, vuelve a leer las secciones citadas en ella y, para frontend, la ficha en `docs/prototipo/p2/` y su nodo de Figma. Si un detalle no está en esta guía, **la fuente manda**; si la fuente tampoco lo dice, no inventes una regla de negocio: detente y pregunta (sección 3).
4. Cuando dos documentos se contradigan, aplica la sección 7 («Inconsistencias conocidas»). Si encuentras una contradicción nueva, anótala en la descripción del pull request.
5. Nombres del dominio en español, iguales al modelo y al glosario (`contrato`, `menu_dieta`, `franja`, `regla_franja`, `periodo`).
6. Al terminar cada tarea, entrega en el pull request: qué hiciste, cómo probarlo, capturas en 1440 y 390 px si toca frontend, qué quedó pendiente y qué decisiones tomaste (con la fuente).

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15] más los criterios de aceptación de la tarea.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita.
- P2 es dueño del módulo `parametros` (nivel 2). Casi todos los módulos superiores (P3 a P11) llaman a sus servicios públicos para consultar franjas, costos, impuestos y si una fecha cae en un periodo aprobado: prioriza T1 a T6 para desbloquear al resto del equipo.

### 0.3 Documentos fuente

Abreviaturas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API v2.6.1; **[MD n]** modelo de datos v1.6.1; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[PROTO]** kit del prototipo; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | Leer antes de empezar |
|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | 4, 5.1–5.3, 6, 7.2–7.4, 9.1, 9.4, 11.3, 12, 13, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | 1 completa (incl. 1.10), 2 (`/configuracion`), 6 completa |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | 1, 2.2, 2.8, 6 completa (`contrato`, `vigencia_presupuestal`, `menu_dieta`, `costo`, `incremento_precio`, `impuesto`, `menu_franja`, `franja`, `horario_franja`, `regla_franja`, `periodo`, `cambio_periodo`) |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | «Parámetros y contrato», «Franjas», «Roles y líderes» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | S-06, S-08, S-16, S-22, S-23, S-24, S-25, S-27 |
| PROTO | Fichas de pantalla P2 | `docs/prototipo/p2/` | `README.md` y cada ficha antes de su tarea de frontend (ver sección 7 sobre `configuracion-prioridad.md`) |
| CF/CM/FC | Diseño | `docs/prototipo/convenciones-figma.md`, `convenciones-movil.md`, `figma-cambios-29nov.md` | «Parámetros del contrato», «Reglas de franjas», formato de dinero y fechas |
| PLAN | Plan de construcción | `docs/plan-construccion-mvp.md` | Fila P2; «Reglas para trabajar en paralelo» |

Orden de autoridad: respuestas del cliente y supuestos (DT, SUP) → MD → API → Figma con FC → CF y CM → LT → PLAN.

---

## 1. Qué entrega P2 y qué no

### 1.1 Entrega

| Pieza | Detalle | Fuente |
|---|---|---|
| Contratos y vigencias presupuestales (backend) | `GET /contrato`, `GET /contratos`, `POST /contratos` (incl. `copiar_de`), `PATCH /contrato` con `vigencia_presupuestal`, sin traslapes de vigencia | [API 6], [MD 6] |
| Catálogo, costos e incrementos (backend) | `GET/POST /menus-dietas`, `PATCH /menus-dietas/{id}` (edición y `disponible_hasta`), `GET/POST /menus-dietas/{id}/costos`, `POST /incrementos-precio/previsualizar`, `POST /incrementos-precio` | [API 6], [MD 6] |
| Impuestos (backend) | `GET /impuestos`, `POST /impuestos` por concepto (`dieta`, `adicional`, `menu_medico`) con vigencia y sin traslapes | [API 6], [MD 6], [SUP S-23] |
| Franjas, horarios y reglas (backend) | `GET /franjas?fecha=`, `POST/PATCH /franjas` (recalcula intermedias), `POST /franjas/{id}/horarios`, `GET/POST /franjas/{id}/reglas` (líder de Nutrición, S-27) | [API 6], [MD 6], [SUP S-08, S-24, S-27] |
| Periodos (backend) | `GET /periodos`, `POST /periodos` (abrir periodo sin traslapes, asociado al contrato vigente) y servicio público para que `cierre` (P9) cambie su estado y para que todos validen `periodo_aprobado` | [API 6], [MD 6], [LT 5.1] |
| Semillas del contrato | `backend/sgda/semillas/parametros.py`: contrato 2026-2030 con vigencias presupuestales, franjas de pacientes y médicos (con intermedias y reglas), impuesto inicial (8 % `menu_medico`), catálogo base y periodo inicial | [LT 13.6], [API 6], [MD 6], [SUP S-06, S-08, S-22–S-25] |
| Pantallas de parámetros y reglas (frontend) | `frontend/src/features/parametros/`: Dietas y menús (incl. historial y cambio de costo), Incremento de precios (previsualizar y aplicar), Franjas (horarios), Impuestos y Contrato (incl. nuevo contrato), y Configuración · Reglas de franjas (Nutrición líder, integrando también parámetros de peticiones de `/configuracion`) | [PROTO `p2/`], [API 2], [API 6] |
| Pruebas | Suite backend contra MySQL 8 (incluyendo pruebas numeradas `test_s08_…`, `test_s23_…`, `test_s24_…`, `test_s27_…`, concurrencia `version` y traslapes) y suite frontend Vitest + MSW + `axe` | [LT 13.2] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Criterios de prioridad (`CRITERIO_PRIORIDAD`, `CAMBIO_PRIORIDAD`, `/criterios-prioridad*`) | **P3** (`programacion`, nivel 3) — ver inconsistencia 7.1 | [LT 5.1], [API 7] |
| Equivalencias de textos (`equivalencia_texto`) | **P3** (`programacion`) | [LT 5.1], [API 7] |
| Cerrar, cruzar y aprobar periodos (`/periodos/{id}/cerrar`, `/aprobar`) | **P9** (`cierre`, nivel 6 — llama al servicio de `parametros` para cambiar `periodo.estado`) | [LT 5.1], [API 12] |
| Pantalla completa de Periodos de liquidación con acciones de cierre/aprobación | **P10 / P9** (`docs/prototipo/p10/periodos-liquidacion.md`; P2 entrega `GET/POST /periodos` y el diálogo/hook reutilizable de «Nuevo periodo») | [PROTO `p10/`], [API 6] |
| Modelos iniciales de las 12 tablas de `parametros` | Ya creados por B1 en T7 (`backend/sgda/modulos/parametros/modelos.py`); P2 pasa a ser su dueño | [MD 6], guía B1 T7 |

### 1.3 Quién depende de P2

- **Todos los módulos de niveles 3 a 7 (P3–P11)** y el gancho de **B2** necesitan `parametros` para verificar si una fecha está en un periodo aprobado, consultar franjas/horarios/cortes del día y leer el catálogo con costos e impuestos vigentes.
- **F1** (componente `Pase` / «Línea del día» en la cabecera) consume `GET /franjas?fecha=`.

Por eso **T1 a T6** (backend y semillas del contrato) se entregan primero para desbloquear al resto del equipo.

---

## 2. Restricciones que no se negocian

**Arquitectura**

1. `parametros` es **nivel 2**: solo importa `core`, `auditoria`, `acceso`, `archivos`, `inicio`. Nunca importa `cargas` (mismo nivel 2) ni módulos de nivel ≥ 3 [LT 5.1], [LT 5.3].
2. Si `cargas` (B2) define un gancho `registrar_verificador_periodo`, verificar con `import-linter` que el registro no viole el nivel 2 (por ejemplo, registrando desde `main.py`/`trabajador.py` o manteniendo la abstracción en `core`).

**Reglas de negocio y base de datos**

3. **Nada se borra (`DELETE` prohibido):** «eliminar» un ítem del catálogo es `PATCH /menus-dietas/{id}` asignando `disponible_hasta` y `motivo`; lo ya servido sigue liquidándose con el costo vigente en su fecha [API 6], [LT 9.1]. *(Excepción documentada: las tablas de configuración/relación sin historial como `vigencia_presupuestal`, `menu_franja` y las franjas `intermedia` generadas por el sistema sí se actualizan/reemplazan cuando el formulario cambia su conjunto.)*
4. **Dinero y precisión:** `costo.valor` usa `DECIMAL(14,5)` (hasta 5 decimales), `contrato.valor_total` y `vigencia_presupuestal.valor` `DECIMAL(16,2)`, `incremento_precio.porcentaje` `DECIMAL(7,4)`, `impuesto.porcentaje` `DECIMAL(5,2)`. **Nunca `float`** en Python ni en BD: usar siempre `Decimal` y redondear solo al presentar totales [MD 1], [MD 6], [API 6].
5. **Inmutabilidad de periodos aprobados:** ningún cambio de costo (`vigente_desde`), incremento (`desde`), impuesto (`vigente_desde`), horario (`vigente_desde`) o regla de franja (`vigente_desde`) puede caer dentro de un periodo `aprobado` → **409 `periodo_aprobado`** [API 6], [API 1.10].
6. **Sin traslapes:**
   - Contratos sin traslapes de vigencia (**409 `ya_existe`**).
   - Periodos sin traslapes de fechas (**409 `ya_existe`**).
   - Costos sin traslapes por `(menu_dieta_id, franja_id)`.
   - Impuestos sin traslapes por `concepto`.
   - Horarios de franjas normales activas del mismo grupo (`pacientes` / `medicos`) sin traslapes (**400**) [API 6], [MD 6].
7. **Franjas intermedias automáticas:** las franjas `tipo = 'intermedia'` **nunca** se crean ni editan por API; `parametros` las genera/recalcula automáticamente al crear o activar/desactivar franjas normales de pacientes (`Madrugada`, `Entre X y Y`, `Noche`) y calcula su `desde`/`hasta` a partir de sus vecinas [API 6], [MD 6].
8. **Separación de permisos (S-27):** toda escritura de `parametros` exige `parametros.editar` (solo `hoteleria_lider`), **excepto** `POST /franjas/{id}/reglas`, que exige `franjas.reglas_editar` (solo `nutricion_lider`) y solo aplica a franjas normales de pacientes [API 6], [SUP S-27].
9. **Todo cambio de parámetro exige `motivo`** y queda en `bitacora` en la misma transacción [API 6], [API 1.11].

**Transacciones, concurrencia y API**

10. `PATCH /contrato`, `PATCH /menus-dietas/{id}` y `PATCH /franjas/{id}` exigen `version` y responden **409 `cambio_concurrente`** si cambió [LT 7.3], [API 1.6].
11. Todos los `POST` de escritura (salvo `/incrementos-precio/previsualizar` que es consulta sin efectos) exigen `Idempotency-Key` [API 1.6].
12. `GET /menus-dietas` y `GET /periodos` aplican lista blanca de filtros (`400 filtro_no_permitido`) y paginación estándar [API 1.5], [LT 9.4].

**Interfaz (frontend)**

13. Todo vive en `frontend/src/features/parametros/`, usando exclusivamente los componentes y tokens de F1 (`src/formato.js` para dinero y fechas, `SalirSinGuardar`, `DialogoConfirmacion`, `Notificacion`) [LT 4.1–4.3].
14. Escritorio 1440 px y móvil 390 px, WCAG 2.2 AA, estados cargando, vacío, error, sin permiso (acciones de edición ocultas si no es líder) y 409 [LT 4.2].

**Forma de trabajo**

15. Rama del paquete `paquete/p2`; ramas de tarea `p2/<slug>` sacadas siempre de `paquete/p2`. Commits `tipo(parametros): descripción` en español [CLAUDE.md].

---

## 3. Decisiones que el agente no toma solo

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | Al crear un contrato nuevo con `copiar_de` (`POST /contratos`), ¿copia los costos vigentes al cierre del contrato anterior o a la fecha de inicio del nuevo? | Copiar los ítems vigentes (`disponible_hasta IS NULL` o `>= inicio_nuevo`), los costos vigentes a la fecha de fin del contrato origen (iniciando en `vigente_desde = nuevo.vigente_desde`), las franjas normales activas con sus horarios y reglas vigentes (`aplica_a` en `pacientes`/`ambos`) regenerando las intermedias, y los impuestos vigentes cerrando `vigente_hasta = nuevo.vigente_desde - 1 día` en el impuesto anterior (la tabla `impuesto` es global, sin `contrato_id`, por lo que cerrar el anterior evita traslapes) | T2 |
| D2 | En `POST /incrementos-precio` (y `/previsualizar`), ¿a cuántos decimales se redondea cada costo nuevo (`DECIMAL(14,5)`)? | Redondear cada costo unitario a 5 decimales (`ROUND_HALF_UP`) según `costo.valor DECIMAL(14,5)` [MD 6] | T4 |
| D3 | ¿Cómo se valida si `POST /franjas/{id}/horarios` traslapa con otra franja cuando cambia el horario a futuro (`vigente_desde`)? | Verificar traslape contra el horario vigente de las demás franjas normales activas del mismo `aplica_a` en la fecha `vigente_desde` (y en cualquier `vigente_desde` futuro ya programado) | T5 |
| D4 | En las semillas del catálogo (`sgda/semillas/parametros.py`), ¿usamos los precios de prueba del Excel de octubre (contrato 305/2025) hasta que llegue la oferta económica 2026-2030 (S-22)? | Sí: sembrar un conjunto representativo sintético/del anexo técnico con `Nada vía oral` (`sin_servicio = True`), dietas principales, menús de médicos (incl. vegetariano S-06) y adicionales, claramente documentado como datos semilla reemplazables al cargar la oferta 2026-2030 [SUP S-22] | T6 |

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

**Hacer**
- Leer las secciones de la tabla 0.3, `backend/README.md`, `frontend/README.md` y `backend/sgda/modulos/parametros/modelos.py`.
- Confirmar las decisiones D1–D4 de la sección 3 con quien supervisa.

**Aceptación**
- Rama `paquete/p2` creada a partir de la base integrada y D1–D4 acordadas.

---

### T1 · Dominio de `parametros`, vigencias y gestión de periodos (`GET/POST /periodos`)

**Hacer** [API 6], [MD 6 `periodo`, `cambio_periodo`]:
- Crear `backend/sgda/modulos/parametros/dominio.py`:
  - Validación de no traslape de rangos de fechas (`vigente_desde`..`vigente_hasta`, `desde`..`hasta`).
  - Validación de precisión decimal (`Decimal`, nunca `float`) y regla de `periodo_aprobado`.
  - Cálculo de franjas intermedias a partir de franjas normales activas de pacientes (ordenadas por `orden`: `Madrugada` antes de la primera, `Entre A y B` entre consecutivas, `Noche` después de la última).
- Crear `backend/sgda/modulos/parametros/repositorio.py`, `esquemas.py`, `servicio.py` y `api.py` con:
  - `GET /periodos` (filtros `estado`, `desde`, `hasta`, `q`; solo `hoteleria`, `nutricion`, `docencia` — 403 a otros roles; `hoteleria` ve todos los campos de gestión; `nutricion` y `docencia` reciben `id`, `nombre`, `tipo`, `desde`, `hasta`, `estado`).
  - `POST /periodos` (`parametros.editar`, `Idempotency-Key`): exige un contrato cuya vigencia cubra el rango completo (`400 datos_invalidos` si no existe), serializa sobre la fila del contrato (`FOR UPDATE`), valida que no traslape otro periodo (`409 ya_existe`), crea `periodo` en `abierto`, registra `cambio_periodo` y `bitacora`.
  - Funciones públicas en `servicio.py`: `periodo_de_fecha(db, fecha)`, `validar_fecha_no_en_periodo_aprobado(db, fecha)` (con `FOR SHARE`), `exigir_periodo_abierto(db, fecha)` (con `FOR SHARE`: 409 `tarea_en_curso` si `cerrando`, `periodo_en_revision` si `en_revision`, `periodo_aprobado` si `aprobado`), `cambiar_estado_periodo(db, periodo_id, de_estado, a_estado, usuario_id=None, justificacion=None)` (grafo válido: `abierto→cerrando`, `cerrando→en_revision`, `cerrando→abierto`, `en_revision→aprobado`; nunca salir de `aprobado`).

**Aceptación**
- Pruebas unitarias de `dominio.py` y pruebas contra MySQL 8: abrir periodo, traslape → 409 `ya_existe`, alcance de lectura para `nutricion`/`docencia`, y `validar_fecha_no_en_periodo_aprobado` → 409 `periodo_aprobado`.

---

### T2 · Contratos y vigencias presupuestales (`GET /contrato`, `GET /contratos`, `POST /contratos`, `PATCH /contrato`)

**Hacer** [API 6], [MD 6 `contrato`, `vigencia_presupuestal`]:
- `GET /contrato` (`hoteleria`): contrato vigente a hoy (o el más reciente si no hay vigente) con sus `vigencia_presupuestal`.
- `GET /contratos` (`hoteleria`): lista ordenada de contratos (anteriores, vigente, siguiente).
- `POST /contratos` (`parametros.editar`, `Idempotency-Key`): valida no traslape de vigencias (409 `ya_existe`), crea contrato y sus `vigencia_presupuestal` (sin años duplicados); si viene `copiar_de`, copia del contrato origen según D1 en la misma transacción; registra en bitácora.
- `PATCH /contrato` (`parametros.editar`): exige `version` (409 `cambio_concurrente`) y `motivo`, edita datos del contrato vigente/reciente (validando que ningún periodo quede fuera si cambia la vigencia) y reemplaza sus `vigencia_presupuestal` (excepción documentada en §2.3; los años corresponden a la vigencia del contrato y orientan `valor_total`), registra en bitácora. *(Nota: en el MVP solo existe `PATCH /contrato`; `PATCH /contratos/{id}` para editar un contrato `siguiente` específico mientras hay otro vigente queda como extensión futura si se requiere.)*

**Aceptación**
- Pruebas: traslape de contratos → 409; `PATCH` con `version` vieja → 409; `POST /contratos` con `copiar_de` duplica catálogo, costos, franjas, horarios, reglas e impuestos con `vigente_desde = nuevo.vigente_desde`.

---

### T3 · Catálogo de dietas/menús y costos (`GET/POST/PATCH /menus-dietas`, `GET /menus-dietas/{id}`, `GET/POST /menus-dietas/{id}/costos`)

**Hacer** [API 6], [MD 6 `menu_dieta`, `costo`, `menu_franja`]:
- `GET /menus-dietas` (lectura todos los usuarios autenticados): devuelve ítems del contrato vigente con `codigo`, franjas asociadas y costo vigente por franja (o costo único si `categoria == 'adicional'`). Filtros con lista blanca: `categoria`, `franja_id`, `vigente`, `q` (prefijo insensible a mayúsculas sobre `nombre` o `codigo`), paginación estándar.
- `GET /menus-dietas/{id}` (lectura todos los usuarios autenticados): detalle de un ítem del catálogo con sus franjas y costo vigente (evita depender de la página 1 al editar).
- `POST /menus-dietas` (`parametros.editar`, `Idempotency-Key`): valida unicidad de `(contrato_id, categoria, nombre)` y `(contrato_id, codigo)` (409 `ya_existe`), franjas normales del contrato sin duplicados, `sin_servicio` (Nada vía oral), `cantidad_maxima` en adicionales, crea `menu_franja` y `costo` iniciales (validando `disponible_desde` no en periodo aprobado).
- `PATCH /menus-dietas/{id}` (`parametros.editar`): exige `version` (409 `cambio_concurrente`) y `motivo`; soporta editar metadatos, reemplazar franjas (solo ítems con servicio y no adicionales; al agregar una franja nueva, su costo queda `None` hasta registrarlo con `POST /menus-dietas/{id}/costos`) y fijar `disponible_hasta` («Eliminar», validando `disponible_hasta >= disponible_desde` → 400 y no en periodo aprobado → 409).
- `GET /menus-dietas/{id}/costos` (`hoteleria`) y `POST /menus-dietas/{id}/costos` (`parametros.editar`, `Idempotency-Key`): valida `vigente_desde` no en periodo aprobado (409 `periodo_aprobado`), coherencia `adicional` ↔ `franja_id`, cierra `vigente_hasta` del costo inmediatamente anterior sin traslapes, usa `Decimal` con hasta 5 decimales y registra `motivo` + bitácora.
- Exponer `obtener_costo_vigente(db, menu_dieta_id, franja_id, fecha)` en `servicio.py`.

**Aceptación**
- Pruebas: nombre o código duplicado → 409 `ya_existe`; costo en periodo aprobado → 409 `periodo_aprobado`; costo con 5 decimales conservado exacto; «eliminar» solo fija `disponible_hasta` (nunca `DELETE`); `test_s06_…` (menú vegetariano).

---

### T4 · Incrementos de precio e impuestos (`POST /incrementos-precio*`, `GET/POST /impuestos`)

**Hacer** [API 6], [MD 6 `incremento_precio`, `impuesto`], [SUP S-23]:
- `POST /incrementos-precio/previsualizar` (`parametros.editar`): calcula en memoria (sin escribir) la lista de ítems vigentes a `desde` y franjas con `costo.vigente_desde < desde` afectados, con costo actual y costo nuevo (`valor * (1 + porcentaje / 100)`, D2; `porcentaje > -100` para admitir aumentos y descuentos sin costos negativos); valida `desde` no en periodo aprobado (409).
- `POST /incrementos-precio` (`parametros.editar`, `Idempotency-Key`): valida `desde` no en periodo aprobado (409 `periodo_aprobado`), exige `motivo`, toma los mismos costos vigentes con `vigente_desde < desde` (los costos que ya inician en o después de `desde` no se tocan), crea `incremento_precio` y los nuevos registros en `costo` (cerrando los anteriores en `desde - 1 día`), todo en la misma transacción, y registra en bitácora.
- `GET /impuestos` (`hoteleria`: vigentes actuales y programados a futuro) y `POST /impuestos` (`parametros.editar`, `Idempotency-Key`): por `concepto` (`dieta`, `adicional`, `menu_medico`), valida `vigente_desde` no en periodo aprobado y sin traslapes, cierra el anterior con `FOR UPDATE` y registra `motivo` + bitácora.
- Exponer `obtener_impuesto_vigente(db, concepto, fecha)` en `servicio.py`.

**Aceptación**
- Pruebas: previsualización no persiste nada; aplicar incremento crea costos ligados a `incremento_id` y coincide exacto con la previsualización; `desde` en periodo aprobado → 409; `test_s23_…` (impuesto por concepto configurable).

---

### T5 · Franjas, horarios y reglas de franjas (`GET/POST/PATCH /franjas`, `/horarios`, `/reglas`)

**Hacer** [API 6], [MD 6 `franja`, `horario_franja`, `regla_franja`], [SUP S-08, S-24, S-27]:
- `GET /franjas?fecha=YYYY-MM-DD` (todos los autenticados; por defecto `fecha_local()`; parámetro opcional `incluir_inactivas=true` solo para `hoteleria`): devuelve las franjas en orden con el horario vigente a esa fecha, `orden`, `activa`, `version`, `corte` (`desde - antelacion_corte_min`), `ventana_dietas_hasta` (`hasta + ventana_dietas_min`) y las franjas intermedias activas con su `desde`/`hasta` calculados de sus vecinas (`anterior`/`siguiente` con `id` y `nombre`) [API 6 ejemplo].
- `POST /franjas` (`parametros.editar`, `Idempotency-Key`): crea franja `tipo = 'normal'` + horario inicial (valida periodo aprobado → 409 y no traslape → 400, con `orden` cronológico); si `aplica_a` incluye pacientes, actualiza las franjas intermedias por upsert (`_regenerar_intermedias`, sin `DELETE`: desactiva con `activa=False` las sobrantes para preservar FKs de P4/P5).
- `PATCH /franjas/{id}` (`parametros.editar`): solo franjas normales (400 si intentan editar una intermedia), exige `version` (409); valida traslape al reactivar o cambiar `aplica_a`; si cambia `activa`, `aplica_a`, `orden` o `nombre` (de pacientes), regenera intermedias.
- `POST /franjas/{id}/horarios` (`parametros.editar`, `Idempotency-Key`): solo normales, valida no traslape (D3 → 400), unicidad `(franja_id, vigente_desde)` (409 `ya_existe`) y `vigente_desde` no en periodo aprobado (409), exige `motivo` + bitácora.
- `GET /franjas/{id}/reglas` (`nutricion`, `hoteleria` — 403 a otros roles) y `POST /franjas/{id}/reglas` (**`franjas.reglas_editar`**, líder de Nutrición, S-27): solo franjas normales de pacientes (400 si es de médicos o intermedia), valida `vigente_desde` no en periodo aprobado (409), unicidad `(franja_id, vigente_desde)`, exige `motivo` + bitácora.
- Exponer `obtener_franjas_del_dia(db, fecha)` y `obtener_corte_franja(db, franja_id, fecha)` en `servicio.py`.

**Aceptación**
- Pruebas: `GET /franjas?fecha=` coincide con el JSON de [API 6]; traslape de horarios → 400; líder de hotelería intentando `POST /franjas/{id}/reglas` → 403 (`test_s27_…`); líder de Nutrición sí puede (`test_s27_…`); `test_s08_…` (refrigerio de médicos separado) y `test_s24_…` (cortes y ventanas por defecto).

---

### T6 · Semillas del contrato (`sgda/semillas/parametros.py`) y pruebas de concurrencia

**Hacer** [LT 13.6], [API 6], [MD 6], [SUP S-08, S-22–S-25]:
- Crear `backend/sgda/semillas/parametros.py` e integrarlo al CLI `python -m sgda.semillas --grupo parametros|todo` (idempotente por clave natural, sin pisar datos editados):
  - Contrato 2026-2030 (1 dic 2026 – 31 jul 2030) y sus 5 vigencias presupuestales (MD 6).
  - 6 franjas normales de pacientes (Desayuno 07:00–08:30, Nueves 10:00–10:30, Almuerzo 12:00–13:30, Onces 15:00–15:30, Comida 17:30–19:00, Refrigerio 19:30–20:00) + sus franjas intermedias automáticas + reglas iniciales (corte 30 min; ventanas 30, 90 y 0 min).
  - 4 franjas normales de médicos (Desayuno 06:00–08:30, Almuerzo 12:00–14:30, Comida 17:30–19:30, Refrigerio 20:00–21:00).
  - Impuesto al consumo 8 % para `menu_medico` (S-23).
  - Catálogo base del contrato (dietas incl. `Nada vía oral` con `sin_servicio = True`, menús de médicos incl. vegetariano, adicionales) con `menu_franja` (S-25) y costos iniciales (D4).
  - Un periodo inicial abierto (solo si el contrato aún no tiene periodos previos): usa el mes en curso si cae dentro de `[INICIO, FIN]` o el mes de inicio del contrato como fallback, junto con su registro inicial en `cambio_periodo`.
- Pruebas de concurrencia: dos `PATCH /menus-dietas/{id}` con misma `version` (uno gana, otro 409) y dos `POST /periodos` simultáneos con fechas traslapadas.

**Aceptación**
- Correr `python -m sgda.semillas --grupo parametros` dos veces seguidas no duplica nada; `GET /franjas` y `GET /menus-dietas` devuelven datos completos listos para P3–P11.

---

### T7 · Frontend: Parámetros del contrato (Dietas y menús + Incremento de precios)

**Hacer** en `frontend/src/features/parametros/` siguiendo `parametros-dietas-menus.md` e `incremento-precios.md` y sus nodos de Figma:
- Hooks de TanStack Query en `api.js` para todo [API 6].
- `DietasMenusPage`: tabla/lista filtrable por categoría y búsqueda `q`, crear/editar ítem, «Eliminar» (`disponible_hasta` con `DialogoConfirmacion` y motivo), ver historial de costos y diálogo «Cambiar costo» (con 5 decimales y motivo).
- `IncrementoPreciosPage`: formulario de porcentaje, categoría opcional, fecha `desde` y motivo; botón «Previsualizar» (`POST /incrementos-precio/previsualizar`) que muestra tabla antes/después; confirmación con `DialogoConfirmacion` para aplicar (`POST /incrementos-precio`) y `SalirSinGuardar`.
- Ocultar/deshabilitar acciones de edición a quienes no tengan `parametros.editar` (`<ConPermiso>`).

**Aceptación**
- Pruebas Vitest + Testing Library + MSW cubriendo lectura, creación, cambio de costo, previsualización y aplicación de incremento, y error 409 `periodo_aprobado` / `cambio_concurrente`.
- Sin errores de `axe`; capturas en 1440 y 390 px.

---

### T8 · Frontend: Franjas, Impuestos y Contrato, y Reglas de franjas (Nutrición líder)

**Hacer** siguiendo `parametros-franjas.md`, `parametros-impuestos-contrato.md`, `configuracion-reglas-franjas.md` y sus nodos de Figma:
- `FranjasPage`: lista de franjas normales con horarios vigentes (mostrando intermedias solo como referencia no editable), crear/editar franja y registrar nuevo horario con `motivo`.
- `ImpuestosContratoPage`: sección de impuestos por concepto (registrar nueva vigencia con motivo) y sección de contrato vigente + tabla de vigencias presupuestales + modal/pantalla «Nuevo contrato» con opción `copiar_de`.
- `ReglasFranjasPage` (`/nutricion/configuracion` como ruta canónica, con alias `/nutricion/configuracion/reglas-franjas`): exclusiva para líder de Nutrición (`franjas.reglas_editar` o `configuracion.editar_nutricion`); edita `antelacion_corte_min` y `ventana_dietas_min` de franjas normales de pacientes (`POST /franjas/{id}/reglas`) y los parámetros de peticiones extra (`PATCH /configuracion/{clave}` de B1, S-16 y S-27).
- Exportar hook/diálogo reutilizable `NuevoPeriodoDialogo` (`POST /periodos`) para que P10/P9 lo integren en `periodos-liquidacion`.
- Registrar rutas en `src/rutas/` con `<ConPermiso>`.

**Aceptación**
- Pruebas Vitest + MSW para líder de hotelería, hotelería general (solo lectura) y líder de Nutrición (reglas de franjas); `npm run lint`, `npm test`, `npm run build` y `axe` en verde en 1440 y 390 px.

---

## 5. Permisos que usa P2

| Permiso | Roles | Reservado al líder | Uso en P2 |
|---|---|---|---|
| `parametros.editar` | `hoteleria_lider` | Sí | Toda escritura de contratos, catálogo, costos, incrementos, impuestos, franjas, horarios y abrir periodos |
| `franjas.reglas_editar` | `nutricion_lider` | Sí | `POST /franjas/{id}/reglas` (S-27) |
| `configuracion.editar_nutricion` *(de B1)* | `nutricion_lider` | Sí | Edición de parámetros de peticiones extra desde la pantalla Reglas de franjas |

---

## 6. Lo que P2 publica para los demás (contrato interno)

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `parametros.servicio` | `periodo_de_fecha`, `validar_fecha_no_en_periodo_aprobado`, `exigir_periodo_abierto` | Validación síncrona en toda escritura de P3–P9 (con `FOR SHARE` donde exige periodo `abierto`) y gancho de B2 |
| `parametros.servicio` | `cambiar_estado_periodo` | Transiciones de estado desde `cierre` (P9) |
| `parametros.servicio` | `obtener_franjas_del_dia`, `obtener_corte_franja`, `obtener_franjas_por_ids`, `obtener_franjas_activas_en_rango` | Programación (P3), peticiones (P4), envíos (P5), convenios mensuales/históricos (P6) y cabecera de F1 |
| `parametros.servicio` | `obtener_item`, `obtener_costo_vigente`, `obtener_impuesto_vigente` | Consulta de ítem vigente (`categoria`, `cantidad_maxima`, `sin_servicio`; **sin** las franjas del ítem) en P4, selección de dieta de mayor costo (P3, S-31) y liquidación (P10) |
| `parametros.servicio` | `franjas_de_item`, `obtener_items_por_ids`, `obtener_menu_dieta` | Franjas normales (`menu_franja`) de un ítem —vacío para adicionales y «Nada vía oral»—, nombres de ítems en lote y detalle del catálogo, en P4 (registro y respuestas de peticiones) |
| `frontend/src/features/parametros/` | `api.js` (hooks de franjas/catálogo/periodos) y `NuevoPeriodoDialogo` | Selectores de dietas/franjas en P3–P7 y gestión de periodos en P9/P10 |

---

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | La ficha `docs/prototipo/p2/configuracion-prioridad.md` aparece en `docs/prototipo/p2/` con ruta `GET/PATCH /api/v1/prioridad (API 6)` | **Confirmado (equipo + [PLAN] fila P3 + [LT 5.1] + [API 7]):** `criterios-prioridad` (`CRITERIO_PRIORIDAD`, `CAMBIO_PRIORIDAD`) y su pantalla pertenecen a `programacion` (**P3**). No implementarlo en P2 |
| 7.2 | La ficha `docs/prototipo/p2/incremento-precios.md` cita `POST /api/v1/parametros/incremento` | Manda [API 6]: los endpoints reales son `POST /incrementos-precio/previsualizar` y `POST /incrementos-precio` |
| 7.3 | [CF] ubica «cierre de peticiones extra» dentro de Parámetros del contrato (hotelería) | Superado por [FC] y [SUP S-27]: corte, ventana de dietas y parámetros de peticiones los configura el **líder de Nutrición** en «Reglas de franjas» |
| 7.4 | La pantalla `periodos-liquidacion.md` está en `docs/prototipo/p10/`, pero `GET /periodos` y `POST /periodos` están en [API 6] (P2) | P2 implementa los endpoints `GET/POST /periodos` y el diálogo reutilizable de abrir periodo; P10/P9 completan la vista de Periodos con cierre y aprobación |

---

## 8. Definición de terminado de P2

- [ ] Todos los endpoints de [API 6] implementados y probados contra MySQL 8 (incluidos 400, 403, 409 `ya_existe`, `periodo_aprobado`, `cambio_concurrente`).
- [ ] Cero `float` en dinero/porcentajes; cero `DELETE` en tablas de negocio; franjas intermedias calculadas automáticamente.
- [ ] Separación de permisos S-27 verificada (`hoteleria_lider` vs `nutricion_lider`) con pruebas numeradas `test_s06_…`, `test_s08_…`, `test_s23_…`, `test_s24_…`, `test_s27_…`.
- [ ] Semillas de `parametros` (`python -m sgda.semillas --grupo parametros`) idempotentes y completas para desbloquear a P3–P11.
- [ ] Pantallas de `docs/prototipo/p2/` (salvo prioridad, que es de P3) implementadas en 1440 y 390 px, con Vitest + MSW + `axe` en verde.
- [ ] `lint-imports`, `pytest`, `ruff`, `npm run lint`, `npm test` y `npm run build` en verde; `docs/sprints/` actualizado.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete P2 (módulo `parametros` en backend, semillas del contrato y pantallas de Parámetros y Reglas de franjas en frontend) del SGDA siguiendo `docs/guias/paquetes/p2-parametros-y-periodos.md`. Lee primero la guía completa, las secciones marcadas «Leer antes de empezar» en su tabla 0.3 y `backend/sgda/modulos/parametros/modelos.py`. Recuerda que nada se borra (`DELETE` prohibido), el dinero va siempre en `Decimal` (hasta 5 decimales en costos), las franjas intermedias son automáticas y las reglas de franjas son del líder de Nutrición (S-27). Trabaja una tarea a la vez, en orden, empezando por T0. Ahora haz T0 y dime qué decisiones de la sección 3 necesitas que te responda.

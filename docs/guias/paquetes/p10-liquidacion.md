# Guía de implementación · P10 · Liquidación

Ubicación en el repositorio: `docs/guias/paquetes/p10-liquidacion.md`. Versión 1.0 · 7 dic 2026.
Paquete P10 del plan de construcción del MVP (5 puntos, fase 3 · desde el día 3; persona F en equipo de 6 / persona E en equipo de 5). Requisitos: RF-26, RNF-08, RNF-07, RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, cómo integrarse con **B1**, **F1**, **B2**, **P2** y los eventos de **P5/P7/P9**, qué casos límite financieros deben quedar blindados con pruebas (incluida la prueba de aceptación RNF-08 de la factura de octubre) y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar», más `backend/README.md`, `frontend/README.md` y el modelo existente en `backend/sgda/modulos/liquidacion/modelos.py`.
2. **Precisión financiera absoluta (RNF-08):** todo cálculo usa `Decimal` (jamás `float`), conserva 5 decimales por línea (`DECIMAL(14,5)` unitario, `DECIMAL(16,5)` subtotal/impuesto/ajustes) y **redondea a pesos únicamente el `total` final**.
3. **Trabajo en paralelo sobre semillas:** si P5, P7 o P9 aún no están todos en `main`, P10 puede construirse y probarse completo desde ya contra **P2** real (costos e impuestos) + semillas de `servicio_prestado` y puertos inyectables para los manejadores de eventos [PLAN «Qué necesita cada paquete»].
4. Trabaja **una tarea a la vez** (sección 4), en el orden dado. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas) con sus pruebas.
5. Para cada pantalla de frontend, mira las fichas en `docs/prototipo/p10/` y sus nodos en Figma, usando exclusivamente F1 (`api()`, `Selector`, `Pantalla`, `useTrabajo`, `useEstadoDeConsulta`, `src/formato.js`, `src/preferencias.js`, `renderizarConRouter`) y `NuevoPeriodoDialogo` de P2.
6. Al terminar cada tarea, entrega en el pull request: qué hiciste, cómo probarlo, capturas en 1440 y 390 px si toca frontend, salida `EXPLAIN` donde aplique, qué quedó pendiente y qué decisiones tomaste.

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15], los criterios de aceptación de la tarea y la matriz de casos límite de la sección 2B.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita.
- La prueba de aceptación de **RNF-08** (coincidencia al 100 % con los totales de la factura de octubre) es el criterio maestro de calidad de P10.

### 0.3 Documentos fuente

Abreviaturas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API v2.6.1; **[MD n]** modelo de datos v1.6.1; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[PROTO]** kit del prototipo; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | Leer antes de empezar |
|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | 4, 5.1–5.4, 6, 7.2–7.4, 8, 9.4, 11.4, 12, 13, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | 1 completa (incl. 1.7, 1.8), 4 (inicio hotelería), **13 completa**, 16, 17 |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | 1, **2.10**, **13 completa** (`servicio_prestado`, `liquidacion`, `liquidacion_resumen`) |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | «Liquidación y costos», «Impuestos», «Eventos y trabajos» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | **S-06, S-19, S-22, S-23, S-26, S-30, S-31, S-33** |
| PROTO | Fichas de pantalla P10 | `docs/prototipo/p10/` | `README.md` y cada ficha antes de su tarea de frontend |
| CF/CM/FC | Diseño | `docs/prototipo/convenciones-figma.md`, `convenciones-movil.md`, `figma-cambios-29nov.md` | «Hotelería · Liquidación», formato de dinero |
| PLAN | Plan de construcción | `docs/plan-construccion-mvp.md` | Fila P10; «Qué necesita cada paquete» |
| B1/F1 | Guías de uso reales | `backend/README.md`, `frontend/README.md` | Completos (incl. `core.exportacion`) |

Orden de autoridad: respuestas del cliente y supuestos (DT, SUP) → MD → API → Figma con FC → CF y CM → LT → PLAN.

---

## 1. Qué entrega P10 y qué no

### 1.1 Entrega

| Pieza | Detalle | Fuente |
|---|---|---|
| Motor de liquidación y consultas (backend) | `GET /liquidacion` (rango hasta 366 días, hasta 2 dimensiones en `agrupar_por`, filtros e `incluir_no_liquidable`), `GET /periodos/{id}/liquidacion` (foto provisional actualizada bajo demanda y foto final inmutable al aprobar), `GET /servicios-prestados` (detalle paginado con lista blanca de filtros) | [API 13], [MD 13] |
| Manejadores de eventos (`liquidacion/manejadores.py`) | Escucha `ENVIO_CONFIRMADO`, `ENTREGA_MARCADA`, `NOVEDAD_RESUELTA`, `COMIDA_REGISTRADA`, `COMIDA_MODIFICADA`, `CARGA_APLICADA`, `CONVENIO_ACTUALIZADO`, `AJUSTE_REGISTRADO` (alimenta `servicio_prestado` de forma idempotente por `clave_origen`) y `PERIODO_APROBADO` (genera foto `final` en `liquidacion` + `liquidacion_resumen`) | [API 13], [API 17], [LT 6] |
| Exportación en plantilla `factura` y `matriz` (backend) | `GET /liquidacion/exportar?formato=` y `GET /periodos/{id}/liquidacion/exportar?formato=&plantilla=factura\|matriz` (trabajo 202 usando `core.exportacion` con **`escribir_formula`** para subtotales y total verificables + `archivos.servicio.guardar_archivo` con expiración a 7 días) | [API 13], [LT 11.4], `core/exportacion.py` |
| Resumen de Inicio Hotelería (`liquidacion/resumen.py`) | Registra el resumen del periodo actual de Hotelería en `inicio.registrar_resumen` (`GET /panel`) | [PLAN fila P10], [API 4], [LT 5.4] |
| Prueba de aceptación RNF-08 | Prueba automatizada en `backend/pruebas/modulos/liquidacion/test_aceptacion_rnf08.py` verificando coincidencia al 100 % con las cantidades, precios e impuestos de la factura de octubre 2026 | [MD 2.10], [API 13], [SUP S-22] |
| Semillas de liquidación | `backend/sgda/semillas/liquidacion.py` (`depende_de=("parametros",)`): lote sintético de `servicio_prestado` de un mes (dietas, adicionales, comidas de médicos liquidables y no liquidables) para pruebas de P10 y P11 | [LT 13.6], [PLAN «Qué necesita cada paquete»] |
| Pantallas de Hotelería (frontend) | `frontend/src/features/liquidacion/`: `TarjetaLiquidacionPeriodo` (montada dentro de `/hoteleria/periodo` de P9), `PeriodosLiquidacionPage` (`periodos-liquidacion.md`, integra `NuevoPeriodoDialogo` de P2), `DetalleLiquidacionPage` (`detalle-liquidacion.md`: liquidación del periodo provisional/final, liquidación por rango con hasta 2 dimensiones de agrupación, toggle `incluir_no_liquidable`, tabla paginada `servicios-prestados` y descarga 202 de plantillas `factura` y `matriz`) | [PROTO `p10/`], [API 13] |
| Pruebas | Suite backend contra MySQL 8 (precisión `Decimal`, redondeo final, idempotencia `clave_origen`, foto final inmutable, `agrupar_por` de 0/1/2 dimensiones, rango > 366 días → 400, exportaciones con fórmulas y anti-inyección) y suite frontend Vitest + MSW + `axe` | [LT 13.2] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Modelos `ServicioPrestado`, `Liquidacion`, `LiquidacionResumen` | Ya creados por B1 en T7 (`backend/sgda/modulos/liquidacion/modelos.py`) | Guía B1 T7, [MD 13] |
| Abrir periodos (`GET/POST /periodos`), catálogo, costos e impuestos | **P2** (`parametros`, nivel 2; ya implementado) | [LT 5.1], [API 6] |
| Cerrar periodo, resolver novedades, registrar ajustes y aprobar | **P9** (`cierre`, nivel 6; emite los eventos que P10 escucha) | [LT 5.1], [API 12] |
| Reportes de desempeño, consumo (ración paciente-día, proyección) y presupuesto por vigencia | **P11** (`reportes`, nivel 7; consulta `liquidacion.servicio` o `servicio_prestado` vía servicio) | [LT 5.1], [API 14] |
| Funciones base seguras de Excel/CSV (`escribir_texto`, `escribir_formula`, `libro_desde_filas`) | Ya entregadas por **B1** en `sgda/core/exportacion.py` | Guía B1 T17 |

### 1.3 Relaciones con otros paquetes

| Relación | Paquete / Nivel | Cómo se conecta P10 | Estado actual |
|---|---|---|---|
| **Usa (infraestructura)** | **B1** (`core` n0, `auditoria` n1) | `@caso_de_uso`, `Codigos.*`, `paginacion.*`, `tiempo.*`, `trabajos.*`, `@eventos.al(...)`, `core.exportacion` (`escribir_texto`, `escribir_formula`, `libro_desde_filas`), `auditoria.servicio.registrar` | **Implementado en `main`** |
| **Usa (frontend e inicio)** | **F1** (`frontend` + `inicio` n1) | `api()`, `useTrabajo`, `Selector`, `Pantalla`, `useEstadoDeConsulta`, `src/formato.js`, `src/preferencias.js`, `renderizarConRouter`; backend `inicio.registrar_resumen` | **Implementado en `main`** |
| **Usa (archivos)** | **B2** (`archivos` n1) | `archivos.servicio.guardar_archivo(..., clase="exportacion", expira_en=ahora + 7 días)` para descargar plantillas `factura` y `matriz` vía `GET /archivos/{id}` | **Implementado en `main`** |
| **Usa (costos, impuestos, periodos)** | **P2** (`parametros` n2) | `obtener_costo_vigente`, `obtener_impuesto_vigente`, `periodo_de_fecha`; en frontend `NuevoPeriodoDialogo` | **Implementado en `main`** |
| **Escucha eventos y lee datos de** | **P3, P4, P5, P6, P7, P9** (niveles 3–6) | Escucha sus eventos en `manejadores.py` (`ENVIO_CONFIRMADO`, `ENTREGA_MARCADA`, `NOVEDAD_RESUELTA`, `COMIDA_REGISTRADA`, `COMIDA_MODIFICADA`, `AJUSTE_REGISTRADO`, `PERIODO_APROBADO`) y consulta sus servicios públicos (puertos de P9 conectados por defecto a `cierre.servicio`) | **Integrado en `main`** |
| **Expone a** | **P11** (`reportes` n8, ADR 015) | `liquidacion.servicio`: `valores_servidos_para_reporte`, `liquidaciones_de_periodos_para_reporte` conectados por `reportes/adaptadores.py` (`AdaptadorLiquidacion`) | **Integrado en `main`** |

---

## 2. Restricciones que no se negocian

1. `liquidacion` es **nivel 7**: puede importar módulos de niveles 0 a 6 (solo su `servicio` público), pero **NUNCA** importa `reportes` (mismo nivel 7) [LT 5.1], [LT 5.3].
2. **Solo se liquida lo confirmado:**
   - Dietas, observaciones y peticiones: `liquidable = True` solo si `estado == 'enviada'` (nunca `no_elaborada`; si `no_entregada`, solo si su novedad se resolvió `resuelta_se_paga`).
   - Comidas de médicos: `liquidable = True` solo si `estado_convenio == 'dentro'` y `marcacion_id IS NOT NULL` (las no liquidables SÍ se guardan en `servicio_prestado` con `liquidable = False` y `motivo_no_liquidable` para análisis con `incluir_no_liquidable=true`).
   - Nada vía oral (`sin_servicio = True`, S-33): **nunca** crea `servicio_prestado` de dieta (solo sus adicionales en `observacion_dieta`).
3. **Precisión decimal y redondeo único (RNF-08):**
   - `valor_unitario` en `DECIMAL(14,5)`, `valor` y `valor_impuesto` en `DECIMAL(16,5)` **sin redondear por línea**.
   - `total` redondeado a pesos (`ROUND_HALF_UP`) **al final**, nunca en cada fila ni por grupo [API 13], [MD 13].
   - Prohibido `float` en todo `liquidacion`.
4. **Inmutabilidad del periodo aprobado y de la foto `final`:**
   - Ningún manejador de eventos modifica `servicio_prestado` de un periodo ya `aprobado`.
   - Una vez creada `Liquidacion(estado='final')` al escuchar `PERIODO_APROBADO`, `GET /periodos/{id}/liquidacion` devuelve esa foto congelada sin recalcularla jamás.
5. **Integridad de `servicio_prestado`:**
   - Respetar siempre `CheckConstraint(_UNA_REFERENCIA)` (exactamente una de las 5 FKs de origen no nula).
   - Usar `clave_origen` única (`dieta:<id>`, `obs:<id>`, `pet:<id>`, `comida:<id>`, `ajuste:<id>`) para que cualquier reintento de evento haga `upsert` idempotente sin duplicar jamás.
6. **Seguridad en exportaciones Excel/CSV [LT 11.4]:**
   - Todo texto proveniente de datos pasa por `core.exportacion.escribir_texto` / `valor_csv` (anti-inyección de fórmulas).
   - Solo los subtotales y totales calculados por el sistema se escriben con `core.exportacion.escribir_formula` [API 13].
   - **Nunca datos personales de pacientes** en exportaciones de liquidación (solo totales, conceptos, códigos, secciones y especialidades).
7. **Rango y lista blanca:** `GET /liquidacion` rechaza rangos > **366 días** (`400 rango_invalido`), más de **2 dimensiones** en `agrupar_por` o cualquier dimensión/filtro fuera de la lista blanca (`400 filtro_no_permitido`).
8. Rama del paquete `paquete/p10`; ramas de tarea `p10/<slug>` sacadas siempre de `paquete/p10`. Commits `tipo(liquidacion): descripción` en español.

---

## 2B. Matriz de casos límite (análisis obligatorio y pruebas)

| # | Escenario límite | Comportamiento esperado | Código / Regla |
|---|---|---|---|
| CL-01 | **Error de redondeo acumulado (RNF-08):** 100 líneas con `valor_unitario = 11899.44333` e impuesto 8 % | Sumar primero todos los `valor` (`DECIMAL(16,5)`) y todos los `valor_impuesto` (`DECIMAL(16,5)`), sumar `valor_ajustes` y redondear a pesos (`ROUND_HALF_UP`) **una sola vez al calcular `total`** | [API 13], [MD 2.10] |
| CL-02 | **Mismo evento entregado dos veces o fuera de orden (`ENVIO_CONFIRMADO` / `COMIDA_MODIFICADA` / `PERIODO_APROBADO`)** | `upsert` por `clave_origen` en `servicio_prestado` (usando `with db.begin_nested():` o `SELECT ... FOR UPDATE` por `clave_origen`). En `PERIODO_APROBADO`, si `Liquidacion(periodo_id, estado='final')` ya existe, no duplica ni falla (`UniqueConstraint(periodo_id, estado)`) | [LT 6], `liquidacion/modelos.py` |
| CL-03 | **Ajustes de solo valor (`accion = 'valor'`, S-26) positivos o negativos** | No se insertan en `servicio_prestado` (porque no tienen `menu_dieta_id`/`costo_id`/`franja_id`); se suman en `valor_ajustes` (`ajustes` en `GET /liquidacion` y `GET /periodos/{id}/liquidacion`) consultando `cierre.servicio`, y se incluyen en el `total` final y en una sección aparte de la plantilla `factura` | `liquidacion/modelos.py`, [SUP S-26] |
| CL-04 | **Cambio de estado posterior al envío (`no_entregada` → `resuelta_no_se_paga` vs `resuelta_se_paga`)** | Al recibir `ENTREGA_MARCADA` (`no_entregada`), marcar `liquidable = False`, `motivo_no_liquidable = 'no_entregada_pendiente'` (hasta resolución). Al recibir `NOVEDAD_RESUELTA`: si `resuelta_se_paga` → `liquidable = True`, `motivo_no_liquidable = None`; si `resuelta_no_se_paga` → `liquidable = False`, `motivo_no_liquidable = 'no_entregada'` | [API 13], [MD 2.10] |
| CL-05 | **Anulación de registro por ajuste (`accion = 'anular'`)** | Al recibir `AJUSTE_REGISTRADO` con un registro anulado, actualizar su fila existente en `servicio_prestado` a `estado = 'anulado'` (nunca `DELETE`). Las sumas de liquidación filtran siempre `estado == 'vigente'` | [MD 13], [LT 9.1] |
| CL-06 | **Comida de médico que pasa de `sin_convenio` / sin marcación a `liquidable = True` (o viceversa)** | Al recibir `COMIDA_MODIFICADA` o `CONVENIO_ACTUALIZADO`, actualizar la fila existente (`clave_origen = f"comida:{id}"`) cambiando `liquidable` y `motivo_no_liquidable` (`sin_convenio`, `sobre_limite`, `fuera_de_fecha`, `sin_marcacion` o `None`), **solo si el periodo no está `aprobado`** | [API 13], [API 10] |
| CL-07 | **Dieta con `sin_servicio = True` (Nada vía oral, S-33) y paciente con 2 registros (S-30)** | NVO no genera fila de dieta en `servicio_prestado`, pero sus `observacion_dieta` enviadas sí (`subcategoria = 'observacion'`). Dos registros del mismo paciente tienen distinto `dieta_programada_id` → distinto `clave_origen` → se cobran ambos | [SUP S-30, S-33] |
| CL-08 | **Consulta `GET /liquidacion` con `pendientes: true`** | Si existen eventos pendientes o en proceso en `evento_pendiente` que afectan a `liquidacion`, devolver `"pendientes": true` para que la UI avise «Actualizando cálculos…» en lugar de mostrar totales aparentemente definitivos | [API 13] |
| CL-09 | **Validación de `agrupar_por` y rango de 366 días** | `desde > hasta` o `(hasta - desde).days > 366` → `400 Codigos.RANGO_INVALIDO`. `agrupar_por` con > 2 dimensiones, repetidas o fuera de las 10 permitidas → `400 Codigos.FILTRO_NO_PERMITIDO` | [API 13] |
| CL-10 | **Foto `provisional` del periodo actual** | Al pedir `GET /periodos/{id}/liquidacion` en periodo `abierto` o `en_revision`: si no existe foto `provisional` o hubo cambios posteriores a `calculada_en`, recalcular y actualizar la fila `provisional` + sus `liquidacion_resumen` (upsert); si el periodo está `aprobado`, leer directamente `estado = 'final'` | [API 13], [MD 13] |

---

## 3. Decisiones que el agente no toma solo

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | `GET /liquidacion` debe devolver `pendientes: true` si hay eventos de liquidación sin procesar en `evento_pendiente`, pero `evento_pendiente` es tabla interna de `core` | Exponer una función pequeña en `sgda/core/eventos.py` (`hay_pendientes(db, nombres: Iterable[str]) -> bool`) mediante PR pequeño a B1, para que `liquidacion` no importe `core.modelos.EventoPendiente` directamente | T2 |
| D2 | `reportes` (P11) y `liquidacion` (P10) son ambos **nivel 7** [LT 5.1], y P11 necesita totales de consumo y presupuesto | Confirmar si en `backend/.importlinter` `reportes` pasará a nivel 8 (por encima de `liquidacion`) o si `reportes` consultará a través de un gancho registrado en `core`/`inicio`; lo más limpio es acordar un ADR corto poniendo `reportes` en nivel 8 o dejando solo lectura acordada | T4 |
| D3 | Para las exportaciones `GET /liquidacion/exportar` y `GET /periodos/{id}/liquidacion/exportar`, ¿P10 implementa ya las plantillas Excel `factura` y `matriz` o espera al servicio común de P11? | P10 implementa el generador de libros Excel `factura` y `matriz` (con `core.exportacion.escribir_formula` y `archivos.servicio.guardar_archivo`, que ya existen en `main`) y los endpoints 202 de [API 13]; P11 solo aporta el botón común de UI si se desea reutilizar | T4 |
| D4 | ¿Qué dato exacto de `FACTURA_OCT.xlsx` se usa en `test_aceptacion_rnf08.py` para no subir información sensible? | Extraer únicamente las cantidades agregadas, códigos de dieta, precios unitarios e impuestos del contrato 305/2025 (cero nombres de pacientes ni datos personales) en un fixture JSON sintético de `backend/pruebas/modulos/liquidacion/muestras/` | T4 |

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

**Hacer**
- Leer las secciones de la tabla 0.3, `backend/README.md`, `frontend/README.md`, `backend/sgda/modulos/liquidacion/modelos.py` y `backend/sgda/core/exportacion.py`.
- Confirmar las decisiones D1–D4 de la sección 3 con quien supervisa.

**Aceptación**
- Rama `paquete/p10` creada a partir de `main` y D1–D4 acordadas.

---

### T1 · Reglas puras de cálculo financiero (`liquidacion/dominio.py`) y pruebas de precisión

**Hacer** [MD 2.10], [API 13], [SUP S-19, S-23, S-26, S-30, S-31, S-33]:
- Crear `backend/sgda/modulos/liquidacion/dominio.py` (sin SQLAlchemy ni FastAPI):
  - `calcular_linea(cantidad, valor_unitario, impuesto_porcentaje)` → `(valor, valor_impuesto)` en `Decimal` sin redondear.
  - `calcular_totales(lineas_liquidables, valor_ajustes)` → `(subtotal, impuestos, valor_ajustes, total_redondeado_pesos)` aplicando CL-01 (`ROUND_HALF_UP` solo en `total`).
  - `validar_rango_y_agrupacion(desde, hasta, agrupar_por)` (máx 366 días, máx 2 dimensiones en lista blanca, CL-09).
  - Generadores de `clave_origen` (`dieta:<id>`, `obs:<id>`, `pet:<id>`, `comida:<id>`, `ajuste:<id>`).

**Aceptación**
- Pruebas unitarias puras (`test_dominio.py`) verificando precisión de 5 decimales, redondeo único al final (CL-01), impuesto 8 % solo en `menu_medico` (`test_s23_…`), ajustes positivos/negativos (`test_s26_…`) y validaciones de `agrupar_por`/366 días.

---

### T2 · Consultas de liquidación (`GET /liquidacion`, `GET /periodos/{id}/liquidacion`, `GET /servicios-prestados`)

**Hacer** [API 13], [MD 13], [LT 9.4]:
- Crear `esquemas.py`, `repositorio.py`, `servicio.py` y `api.py`:
  - `GET /liquidacion` (`hoteleria`): suma sobre `servicio_prestado` (`estado == 'vigente'`, `liquidable == True` salvo `incluir_no_liquidable=true`), agrupación dinámica segura por 0, 1 o 2 dimensiones de la lista blanca (usando diccionario de columnas SQLAlchemy, nunca SQL interpolado), suma de `valor_ajustes` de solo valor (CL-03), `calculada_en` y `pendientes` (D1).
  - `GET /periodos/{id}/liquidacion` (`hoteleria`): devuelve foto `final` si `periodo.estado == 'aprobado'`, o calcula/actualiza foto `provisional` + `liquidacion_resumen` por las 9 dimensiones de `LiquidacionResumen` (CL-10).
  - `GET /servicios-prestados` (`hoteleria`, `Annotated[FiltrosServiciosPrestados, Query()]`): paginado, lista blanca de filtros, `EXPLAIN` sobre los 5 índices de `servicio_prestado`.

**Aceptación**
- Pruebas contra MySQL 8: agrupación por 0, 1 y 2 dimensiones (`concepto,franja`, `area,servicio`, `especialidad`, `fecha`), `incluir_no_liquidable=true/false`, foto provisional actualizada vs foto final congelada, rango > 366 días → 400 `rango_invalido`, dimensión inválida → 400 `filtro_no_permitido`, `EXPLAIN` en el PR.

---

### T3 · Manejadores de eventos (`liquidacion/manejadores.py`) y foto `final` al aprobar

**Hacer** [API 13], [API 17], [LT 6]:
- Crear `backend/sgda/modulos/liquidacion/puertos.py` (protocolos inyectables para leer detalles de P3/P4/P5/P7/P9 mientras todos terminan de integrarse) y `manejadores.py`:
  - `@eventos.al(...)` para `ENVIO_CONFIRMADO`, `ENTREGA_MARCADA`, `NOVEDAD_RESUELTA`, `COMIDA_REGISTRADA`, `COMIDA_MODIFICADA`, `CARGA_APLICADA`, `CONVENIO_ACTUALIZADO`, `AJUSTE_REGISTRADO`: cada uno consulta el **estado actual** del registro en BD (no confía solo en el payload), busca el costo vigente (`parametros.obtener_costo_vigente`) y el impuesto vigente (`parametros.obtener_impuesto_vigente`), respeta `una_referencia_origen` y hace `upsert` idempotente por `clave_origen` (sin tocar periodos aprobados, CL-02, CL-04, CL-05, CL-06, CL-07). **Deben tolerar llegada fuera de orden** (`SKIP LOCKED` con varios trabajadores: p. ej., si `COMIDA_MODIFICADA` o `NOVEDAD_RESUELTA` llega antes que `COMIDA_REGISTRADA` o `ENVIO_CONFIRMADO`, el `upsert` a partir del estado actual de BD produce el resultado correcto sin perder datos).
  - `@eventos.al(Evento.PERIODO_APROBADO)`: calcula y persiste `Liquidacion(estado='final')` + `LiquidacionResumen` de forma idempotente (CL-02).

**Aceptación**
- Pruebas contra MySQL 8: cada manejador corrido dos veces seguidas produce exactamente 1 fila por `clave_origen`; `no_entregada` cambia `liquidable` tras `NOVEDAD_RESUELTA`; ajuste `anular` marca `estado='anulado'`; evento sobre periodo ya `aprobado` se ignora sin alterar la foto `final`.

---

### T4 · Exportaciones `factura` y `matriz` (trabajo 202), prueba de aceptación RNF-08, resumen de Inicio y semillas

**Hacer** [API 13], [LT 11.4], [MD 2.10]:
- Crear `backend/sgda/modulos/liquidacion/exportacion.py` y `trabajos.py`:
  - **Registro en el trabajador (importante):** `backend/sgda/trabajador.py` solo auto-importa `("manejadores", "lector", "resumen", "tareas")` (no `"trabajos"`), así que `liquidacion/manejadores.py` debe importar `liquidacion/trabajos.py` para que `@manejador("exportar_liquidacion")` quede registrado al arrancar el trabajador (o agregar `"trabajos"` a `trabajador.py` en PR a B1).
  - `GET /periodos/{id}/liquidacion/exportar?formato=xlsx&plantilla=factura|matriz` y `GET /liquidacion/exportar?formato=xlsx` (responde 202 con trabajo `exportar_liquidacion`, incluyendo `usuario_solicitante_id` en el payload del trabajo).
  - Plantilla **`factura`**: formato de hotelería («DESAYUNO DIETA BLANDA (BL)», valor unitario, cantidad, total por secciones: dietas, residentes con impuesto, adicionales, ajustes de valor y total final con **`core.exportacion.escribir_formula`**).
  - Plantilla **`matriz`**: días × (dieta y tiempo de comida) con subtotales y totales por fórmula (`escribir_formula`).
  - Guardar el archivo generado vía `archivos.servicio.guardar_archivo(..., clase="exportacion", subido_por=usuario_solicitante_id, expira_en=ahora + timedelta(days=7))` — **nunca pasar `ID_SISTEMA` en `subido_por`** (o registrar `archivos.servicio.registrar_verificador_acceso("exportacion", ...)` para la familia `hoteleria`) para evitar **403** al descargar en `GET /archivos/{id}`, y devolver `archivo_id` en el resultado del trabajo.
- Escribir `backend/pruebas/modulos/liquidacion/test_aceptacion_rnf08.py` (D4, `test_s22_…`): verifica coincidencia al 100 % con los totales de la factura de octubre.
- Crear `liquidacion/resumen.py` (`inicio.registrar_resumen` para `hoteleria`: Inicio · Periodo actual) y `sgda/semillas/liquidacion.py` (`depende_de=("parametros",)`).

**Aceptación**
- `test_aceptacion_rnf08.py` en verde al peso exacto; archivos `.xlsx` generados contienen fórmulas `SUM` válidas y textos saneados contra inyección; `GET /panel` como `lmartinez`/`mortega` devuelve el resumen de Periodo actual; semillas idempotentes.

---

### T5 · Frontend: Resumen de Periodo actual, Periodos de liquidación y Detalle/Rango de liquidación

**Hacer** en `frontend/src/features/liquidacion/` siguiendo `docs/prototipo/p10/` (`periodos-liquidacion.md`, `detalle-liquidacion.md`) y `frontend/src/rutas/menus.js`:
- `api.js`: hooks TanStack Query con claves `['liquidacion', ...]`, usando `useTrabajo` de F1 para seguir la exportación 202 y disparar la descarga vía `GET /archivos/{id}`.
- `TarjetaLiquidacionPeriodo`: componente reutilizable con el resumen provisional de liquidación del periodo actual (`GET /panel` / `GET /periodos/{id}/liquidacion`), listo para montarse dentro de **`/hoteleria/periodo`** (la `pantalla_inicio` real de Hotelería definida en `menus.js` y `semillas/acceso.py`, propiedad de P9; **no** crear una ruta separada `/hoteleria/inicio`).
- `PeriodosLiquidacionPage` (`/hoteleria/periodos`): lista `GET /periodos` (P2), integra `NuevoPeriodoDialogo` de P2 (solo líder `parametros.editar`), enlaces a Detalle del periodo (P9) y Liquidación del periodo (P10).
- `DetalleLiquidacionPage` (`/hoteleria/periodos/:id/liquidacion` y `/hoteleria/liquidacion` por rango):
  - Tarjetas de `subtotal`, `impuestos`, `ajustes` y `total` (formateados con `src/formato.js`), aviso cuando `pendientes === true`, badge `Provisional` vs `Final`.
  - Selector de hasta 2 dimensiones de agrupación (`Selector`), filtros y toggle `incluir_no_liquidable` (persistidos en `src/preferencias.js`).
  - Tabla paginada de `servicios-prestados` y botones de descarga «Factura (Excel)» y «Matriz (Excel)» (202 con progreso `useTrabajo`).
- Registrar rutas en `src/rutas/` para Hotelería (`/hoteleria/periodos`, `/hoteleria/periodos/:id/liquidacion`, `/hoteleria/liquidacion`).

**Aceptación**
- Pruebas Vitest + MSW con `renderizarConRouter` cubriendo liquidación provisional, final, por rango con 2 dimensiones, `pendientes: true`, descarga 202 → archivo listo, `npm run lint`, `npm run format:check`, `npm test`, `npm run build` y `axe` en verde en 1440 y 390 px.

---

## 5. Permisos que usa P10

| Permiso | Roles | Reservado al líder | Uso en P10 |
|---|---|---|---|
| Familia `hoteleria` *(sin crear permiso nuevo en `acceso`)* | `hoteleria`, `hoteleria_lider` | No | `GET /liquidacion*`, `GET /periodos/{id}/liquidacion*`, `GET /servicios-prestados` (acceso de consulta validado por familia `hoteleria` igual que `GET /impuestos` y `GET /periodos/{id}` en P2/P9) |
| `parametros.editar` *(de P2)* | `hoteleria_lider` | Sí | Botón «Nuevo periodo» (`NuevoPeriodoDialogo`) en `PeriodosLiquidacionPage` |

---

## 6. Lo que P10 publica para los demás (contrato interno)

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `liquidacion.servicio` | `resumen_consumo_rango(db, desde, hasta, ...)`, `liquidacion_del_periodo(db, periodo_id)` | Consumo consolidado y presupuesto ejecutado para P11 (`reportes`, ver D2) |
| `liquidacion.puertos` | `registrar_fuente_pacientes`, `registrar_fuente_medicos`, `registrar_fuente_cierre` | Conexión desacoplada de los manejadores de eventos mientras P3/P4/P5/P7/P9 se integran |
| `frontend/src/features/liquidacion/` | `TarjetaLiquidacionPeriodo`, `PeriodosLiquidacionPage`, `DetalleLiquidacionPage`, hooks de `api.js` | Resumen en `/hoteleria/periodo` (P9) y navegación integrada con P2 (abrir periodo) y P9 (detalle/cierre/aprobación) |

---

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | `docs/prototipo/p10/periodos-liquidacion.md` está en P10, pero `GET /periodos` y `POST /periodos` pertenecen a **P2** (`parametros`) y cerrar/aprobar a **P9** (`cierre`) | P10 construye `PeriodosLiquidacionPage` montando `NuevoPeriodoDialogo` de P2 y enlazando a `DetallePeriodoPage` (P9) y `DetalleLiquidacionPage` (P10) |
| 7.2 | [API 13] permite `agrupar_por=fecha`, pero `LiquidacionResumen.dimension` (`modelos.py`) solo tiene las 9 dimensiones sin `fecha` | `fecha` se agrupa en vivo sobre `servicio_prestado` en `GET /liquidacion`; `LiquidacionResumen` guarda únicamente las 9 dimensiones del `CheckConstraint` |
| 7.3 | [MD 13] pone `ServicioPrestado` con `menu_dieta_id`, `costo_id` y `franja_id` NOT NULL, mientras `Ajuste(accion='valor')` (S-26) no tiene producto ni franja | Los ajustes `accion='valor'` no crean fila en `servicio_prestado`: se suman directamente en `valor_ajustes` de `Liquidacion` y `ajustes` de `GET /liquidacion` (CL-03) |
| 7.4 | [PLAN fila P10] menciona «inicio · Periodo actual», pero en `frontend/src/rutas/menus.js` y `semillas/acceso.py` la `pantalla_inicio` real de Hotelería es `/hoteleria/periodo` (propiedad de P9) | No crear `/hoteleria/inicio`: P10 registra el resumen en `GET /panel` (`liquidacion/resumen.py`) y aporta `TarjetaLiquidacionPeriodo` dentro de `/hoteleria/periodo` (P9) |

---

## 8. Definición de terminado de P10

- [ ] Todos los endpoints de [API 13] implementados y probados contra MySQL 8 (incluidos 400 `rango_invalido` > 366 días y `filtro_no_permitido`).
- [ ] Prueba de aceptación **RNF-08** (`test_aceptacion_rnf08.py`) coincide al 100 % con el cálculo manual verificado (redondeo a pesos solo en `total`, cero `float`).
- [ ] Todos los casos límite CL-01 a CL-10 y los 9 manejadores de eventos probados e idempotentes por `clave_origen`; foto `final` inmutable tras `PERIODO_APROBADO`.
- [ ] Exportaciones 202 en plantillas `factura` y `matriz` con fórmulas escritas por `core.exportacion.escribir_formula` y guardadas en `archivos` (B2) con expiración de 7 días.
- [ ] Resumen de Inicio Hotelería (`GET /panel`) y semillas de `liquidacion` funcionando.
- [ ] Pantallas de `docs/prototipo/p10/` + `TarjetaLiquidacionPeriodo` (montada en `/hoteleria/periodo`) implementadas en 1440 y 390 px con `renderizarConRouter`, Vitest + MSW + `axe` en verde.
- [ ] `ruff`, `lint-imports`, `pytest`, `npm run lint`, `npm run format:check`, `npm test` y `npm run build` en verde; `docs/sprints/` actualizado.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete P10 (módulo `liquidacion` en backend, manejadores de eventos, exportaciones `factura`/`matriz`, prueba de aceptación RNF-08, semillas y pantallas de liquidación en frontend) del SGDA siguiendo `docs/guias/paquetes/p10-liquidacion.md`. Lee primero la guía completa, `backend/README.md`, `frontend/README.md`, `backend/sgda/modulos/liquidacion/modelos.py` y las secciones de la tabla 0.3. Recuerda: cero `float`, 5 decimales por línea y redondeo a pesos únicamente en `total` (RNF-08), idempotencia por `clave_origen`, foto `final` inmutable tras `PERIODO_APROBADO` y ajustes `accion='valor'` en `valor_ajustes`. Trabaja una tarea a la vez, en orden, empezando por T0. Ahora haz T0 y dime qué decisiones de la sección 3 necesitas que te responda.

# Guía de implementación · P11 · Reportes y exportación

Ubicación en el repositorio: `docs/guias/paquetes/p11-reportes-y-exportacion.md`. Versión 1.0 · 8 dic 2026.
Paquete P11 del plan de construcción del MVP (3 puntos, fase 3 · pieza de exportación arrancable desde fase 1; persona B en equipo de 6 / persona D en equipo de 5). Requisitos: RF-27, RF-28, RNF-07, RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, cómo implementar el servicio y botón transversal de exportación (`…/exportar`) sobre **B1** y **B2**, cómo resolver la relación de nivel entre `reportes` y `liquidacion`, qué casos límite numéricos y de seguridad deben quedar blindados con pruebas y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar», más `backend/README.md`, `frontend/README.md`, `backend/sgda/modulos/reportes/modelos.py` y `backend/sgda/core/exportacion.py`.
2. **Registro en `trabajador.py`:** `backend/sgda/trabajador.py` solo auto-importa `("manejadores", "lector", "resumen", "tareas")` (no `"trabajos"`). Por tanto, `reportes/manejadores.py` debe importar `reportes/trabajos.py` para registrar los `@manejador(...)` de exportaciones pesadas, y registrar allí `archivos.servicio.registrar_verificador_acceso("exportacion", ...)`.
3. **Permisos de descarga en exportaciones 202:** al llamar a `archivos.servicio.guardar_archivo(..., clase="exportacion", subido_por=usuario_solicitante_id, expira_en=ahora + timedelta(days=7))`, pasar **siempre `subido_por = usuario_solicitante_id`** (nunca `ID_SISTEMA`) para evitar **403** en `GET /archivos/{id}`.
4. Trabaja **una tarea a la vez** (sección 4), en el orden dado. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas) con sus pruebas.
5. Para cada pantalla de frontend, mira las fichas en `docs/prototipo/p11/` y sus nodos en Figma, respetando las rutas exactas de `frontend/src/rutas/menus.js` (`/hoteleria/reportes`, `/hoteleria/historiales/reportes`) y usando exclusivamente F1 (`api()`, `Selector`, `GraficaBarras`, `Pantalla`, `useTrabajo`, `useEstadoDeConsulta`, `src/formato.js`, `src/preferencias.js`, `renderizarConRouter`).
6. Al terminar cada tarea, entrega en el pull request: qué hiciste, cómo probarlo, capturas en 1440 y 390 px si toca frontend, qué quedó pendiente y qué decisiones tomaste.

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15], los criterios de aceptación de la tarea y la matriz de casos límite de la sección 2B.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita (en particular **D1** sobre nivel 7 vs 8 de `reportes` en `.importlinter` y **D2** sobre librería de PDF).
- Recuerda que la parte transversal de exportación (T1 + T4 `BotonExportar`) puede construirse y fusionarse antes de que terminen P5, P9 y P10.

### 0.3 Documentos fuente

Abreviaturas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API v2.6.1; **[MD n]** modelo de datos v1.6.1; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[PROTO]** kit del prototipo; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | Leer antes de empezar |
|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | 4, 5.1–5.4, 6, 7.2, 8, 9.4, **11.4–11.6**, 12, 13, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | 1 completa (especialmente **1.7, 1.8, 1.11**), **14 completa**, **16 completa**, 17 |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | 1, **2.10**, **13 (`reporte`)** |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | «Reportes y exportación», «Archivos y almacenamiento» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | **S-12, S-16** |
| PROTO | Fichas de pantalla P11 | `docs/prototipo/p11/` | `README.md`, `reportes.md`, `historial-reportes.md` |
| CF/CM/FC | Diseño | `docs/prototipo/convenciones-figma.md`, `convenciones-movil.md`, `figma-cambios-29nov.md` | «Hotelería · Reportes», `GraficaBarras` |
| PLAN | Plan de construcción | `docs/plan-construccion-mvp.md` | Fila P11; «Trabajo repetido entre roles»; «Reglas para trabajar en paralelo» (regla 1) |
| B1/F1 | Guías de uso reales | `backend/README.md`, `frontend/README.md` | Completos (`core/exportacion.py`) |

Orden de autoridad: respuestas del cliente y supuestos (DT, SUP) → MD → API → Figma con FC → CF y CM → LT → PLAN.

---

## 1. Qué entrega P11 y qué no

### 1.1 Entrega

| Pieza | Detalle | Fuente |
|---|---|---|
| Servicio común de exportación (`reportes/exportacion.py` + `trabajos.py`) | Motor reutilizable para exportar cualquier lista o reporte a **XLSX** o **PDF** (CSV solo para uso interno, no se ofrece por la API: D4): síncrono (**200** con `Content-Disposition: attachment`) si `<= UMBRAL_EXPORTACION_SYNC` filas (**5.000**, D4) y asíncrono (**202** con trabajo `exportar_archivo` + `archivos.servicio.guardar_archivo` a 7 días) si supera el umbral; registro obligatorio en `bitacora` (`accion="exportar"`) y `registrar_verificador_acceso("exportacion", ...)` | [API 1.8], [API 16], [LT 11.4], [PLAN «Reglas» 1] |
| Endpoints de reportes (backend) | `GET /reportes/desempeno`, `GET /reportes/desempeno/exportar?formato=`, `GET /reportes/consumo`, `GET /reportes/presupuesto`, `GET /reportes`, `GET /reportes/{id}` | [API 14], [MD 13 `reporte`] |
| Fotos guardadas por evento (`reportes/manejadores.py`) | `@eventos.al(Evento.PERIODO_CERRADO)` y `@eventos.al(Evento.PERIODO_APROBADO)`: guarda como datos (`reporte.datos`) **solo las fotos de `desempeno`** (las de `liquidacion` son de P10: D6, [SUP S-48]), manteniendo solo la última `vigente = True` por `(periodo_id, tipo)` e inmutables las de periodos aprobados | [API 14], [API 17], [MD 13 `reporte`] |
| Endpoints `…/exportar` transversales | Conexión de `GET /programacion/exportar?formato=pdf` (guía de entrega del carro por servicio, sección y prioridad, P5) y los endpoints `…/exportar?formato=xlsx` de las listas de [API 16] sobre el servicio común de exportación | [API 7], [API 16], [PLAN «Reglas» 1] |
| Semillas de reportes | `backend/sgda/semillas/reportes.py` (`depende_de=("parametros",)`): un reporte guardado de desempeño y uno de liquidación sintéticos para pruebas de historial | [LT 13.6] |
| Pantallas de reportes y `BotonExportar` común (frontend) | `frontend/src/features/reportes/`: `BotonExportar` reutilizable (maneja 200 directo y 202 con `useTrabajo` + descarga de `/archivos/{id}`), `ReportesPage` (`/hoteleria/reportes` con pestañas Desempeño, Consumo y Presupuesto + `GraficaBarras`), `HistorialReportesPage` (`/hoteleria/historiales/reportes`) y `DetalleReportePage` (`/hoteleria/reportes/:id`) | [PROTO `p11/`], [PLAN «Trabajo repetido»], `frontend/src/rutas/menus.js` |
| Pruebas | Suite backend contra MySQL 8 + MinIO/S3 (anti-inyección de fórmulas, exportación 200 vs 202, descarga sin 403, división por cero en ración/proyección, precisión `Decimal` en presupuesto, fotos inmutables al aprobar) y suite frontend Vitest + MSW + `axe` | [LT 13.2] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Modelo `Reporte` en `backend/sgda/modulos/reportes/modelos.py` | Ya creado por B1 en T7; P11 pasa a ser su dueño | Guía B1 T7, [MD 13] |
| Funciones base `escribir_texto`, `valor_csv`, `escribir_formula`, `libro_desde_filas` | Ya entregadas por **B1** en `backend/sgda/core/exportacion.py` | Guía B1 T17 |
| Depuración automática de archivos de exportación vencidos (> 7 días) | Ya entregada por **B2** en `archivos` (TP-04) | Guía B2 T2 |
| Liquidación por rango, fotos `liquidacion` y plantillas `factura`/`matriz` | **P10** (`liquidacion`) | [API 13], guía P10 |

### 1.3 Relaciones con otros paquetes

| Relación | Paquete / Nivel | Cómo se conecta P11 | Estado actual |
|---|---|---|---|
| **Usa (infraestructura)** | **B1** (`core` n0, `auditoria` n1) | `@caso_de_uso`, `core.exportacion.*`, `configuracion.valor(db, Parametros.PETICIONES_PLAZO_ENTREGA_MIN)`, `trabajos.*`, `@eventos.al(...)`, `paginacion.*`, `auditoria.servicio.registrar` | **Implementado en `main`** |
| **Usa (frontend y archivos)** | **F1** (`frontend`) y **B2** (`archivos` n1) | `api()`, `useTrabajo`, `GraficaBarras`, `Selector`, `Pantalla`, `src/formato.js`, `src/preferencias.js`, `renderizarConRouter`; `archivos.servicio.guardar_archivo` y `registrar_verificador_acceso` | **Implementado en `main`** |
| **Usa (contrato, censo, médicos)** | **P2** (`parametros`), **P3** (`programacion`), **P6** (`convenios`), **P7** (`consumos_medicos`) | Vigencias presupuestales (P2), camas ocupadas del censo y especialidades (P3), comidas de médicos frente a convenios (P6/P7) | **Los módulos están en `main`, pero faltan las lecturas sin usuario que P11 necesita** (ver §6B.5–6B.7). Hoy se usan dobles de `reportes/puertos.py` |
| **Usa (operación y consolidación)** | **P4** (`peticiones`), **P5** (`envios`), **P9** (`cierre`), **P10** (`liquidacion`) | Oportunidad de peticiones (P4/P5), cumplimiento/tardanza de envíos (P5), novedades (P9) y totales liquidados/consumo (P10 — ver D1 sobre nivel 7 vs 8). Usar `reportes/puertos.py` con dobles mientras alguno no esté en `main` | Por integrar: P4 y P9 en ramas sin fusionar, P5 y P10 sin código (ver §6B.1–6B.4) |
| **Expone a** | Todos los paquetes (P1–P10) | **Solo en frontend:** componente `BotonExportar`. En backend, **ningún módulo de niveles 1–7 importa `reportes`**: los endpoints `…/exportar` de [API 16] se montan en `reportes/api.py` (nivel 7/8 importando hacia abajo los servicios de consulta de P1–P10) para respetar `import-linter` | Transversal |

---

## 2. Restricciones que no se negocian

1. **Resolución de niveles (`import-linter`):** `reportes` no puede importar `liquidacion` mientras ambos estén en nivel 7 [LT 5.1]. Aplicar **D1** antes de escribir imports hacia `liquidacion` para mantener `lint-imports` en verde.
2. **Anti-inyección de fórmulas en toda exportación [LT 11.4]:**
   - Ningún campo de texto se escribe crudo en XLSX o CSV: **todo** pasa por `core.exportacion.escribir_texto`, `valor_csv` o `libro_desde_filas`.
   - Solo totales/subtotales calculados por el sistema usan `core.exportacion.escribir_formula`.
3. **Privacidad y auditoría de exportaciones (Ley 1581):**
   - **Toda exportación** (síncrona 200 o asíncrona 202) queda en `bitacora` con `accion = "exportar"`, usuario, tipo y filtros aplicados (sin datos personales).
   - Exportaciones de Hotelería **nunca** incluyen `dieta_texto`, `observaciones_texto`, `restricciones` ni diagnósticos.
   - `subido_por` en `archivos.servicio.guardar_archivo` siempre es `usuario_solicitante_id` (nunca `ID_SISTEMA`).
4. **Precisión decimal y divisiones seguras:**
   - Todos los montos (consumo, ración paciente-día, proyección del mes, presupuesto ejecutado y saldo) se calculan en **`Decimal`** (nunca `float`).
   - Proteger siempre división por cero (`camas_ocupadas == 0` → `racion_paciente_dia[].costo = None`; `dias_transcurridos == 0` → `proyeccion_mes = Decimal("0")`).
5. **Parámetro de oportunidad desde `core.configuracion`:** el plazo de entrega de peticiones extra (30 min por defecto, S-16) se lee siempre con `configuracion.valor(db, Parametros.PETICIONES_PLAZO_ENTREGA_MIN)` (sin caché ni constantes quemadas).
6. **Fotos inmutables:** los reportes guardados (`reporte`) de periodos `aprobado` nunca se sobrescriben ni recalculan; un rango que no corresponde a un periodo se calcula al vuelo y **no** se guarda en `reporte` [API 14].
7. **Rango y lista blanca:** `GET /reportes/*` exige `periodo_id` o un rango `desde`..`hasta` (≤ 366 días, `400 rango_invalido`) y `Annotated[Filtros, Query()]` (`400 filtro_no_permitido`).
8. Rama del paquete `paquete/p11`; ramas de tarea `p11/<slug>` sacadas siempre de `paquete/p11`. Commits `tipo(reportes): descripción` en español.

---

## 2B. Matriz de casos límite (análisis obligatorio y pruebas)

| # | Escenario límite | Comportamiento esperado | Código / Regla |
|---|---|---|---|
| CL-01 | **División por cero en consumo:** día sin censo (`camas_ocupadas == 0`) o mes sin días transcurridos (`dias_transcurridos == 0`) | `racion_paciente_dia[].costo` devuelve `null` (con `camas_ocupadas: 0`) y `proyeccion_mes` devuelve `0` sin lanzar `ZeroDivisionError` ni `InvalidOperation` | [API 14], [MD 2.10] |
| CL-02 | **Valor con fórmula maliciosa en exportación (`=CMD\|' /C calc'!A0`, `+SUM(...)`, `-1+1`, `@SUM`)** | `core.exportacion.escribir_texto` / `valor_csv` lo escapa como texto literal (en XLSX `data_type="s"`, en CSV prefijo `'`), incluso con espacios iniciales o saltos de línea | [LT 11.4], `core/exportacion.py` |
| CL-03 | **Exportación 200 (corta) vs 202 (grande) y descarga por otro usuario** | Si `total_filas <= UMBRAL_EXPORTACION_SYNC` (5.000, D4) y formato XLSX → `200` streaming + bitácora; si supera el umbral → `202` con trabajo `exportar_archivo`, guarda en `archivos` con `subido_por = usuario_solicitante_id` y `expira_en = ahora + 7 días`. Otro usuario intentando `GET /archivos/{id}` recibe **`403`** | [API 1.8], B2 `archivos` |
| CL-04 | **Oportunidad de peticiones extra (`PETICIONES_PLAZO_ENTREGA_MIN`, S-16)** | Una petición cuenta como «a tiempo» si `envio.confirmado_en - peticion.registrada_en <= timedelta(minutes=plazo)` (o respecto a `hora_entrega` si es programada — ver D3). Si cambia el parámetro en `/configuracion`, el reporte refleja el nuevo valor inmediatamente sin reiniciar | [API 14], [SUP S-16] |
| CL-05 | **Ejecución de presupuesto con múltiples vigencias anuales y periodo actual `abierto`** | Para cada año en `vigencia_presupuestal` del contrato vigente: `ejecutado = suma(liquidaciones finales del año) + liquidacion provisional del periodo abierto/en revisión del año` (sin contar dos veces un periodo que tenga provisional y final!), `saldo = valor - ejecutado` | [API 14], [MD 2.10] |
| CL-06 | **Periodo cerrado y luego aprobado (`PERIODO_CERRADO` → `PERIODO_APROBADO`)** | Al cerrar guarda foto con `vigente = True`; al aprobar marca la foto previa de cierre como `vigente = False` e inserta la foto final con `vigente = True` (inmutable). Re-entregar `PERIODO_APROBADO` es idempotente y no duplica la foto final | [API 14], [MD 13 `reporte`] |
| CL-07 | **Rango arbitrario (`desde`..`hasta` sin `periodo_id`) vs periodo aprobado** | Rango libre se calcula al vuelo y **no inserta** fila en `reporte`. Si envían `periodo_id` Y `desde`/`hasta` a la vez → `400 datos_invalidos`; si el rango > 366 días → `400 rango_invalido` | [API 14] |
| CL-08 | **PDF «Descargar lista» de Por despachar (`GET /programacion/exportar?formato=pdf`)** | Agrupado por servicio y sección, ordenado estrictamente por `prioridad_orden`, incluyendo dietas, observaciones y restricciones (solo para `contratista` y `nutricion`; si lo pide `hoteleria`, omite textos clínicos!) | [API 7], Ley 1581 |

---

## 3. Decisiones que el agente no toma solo

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | `reportes` y `liquidacion` son ambos nivel 7 en `backend/.importlinter` [LT 5.1], y `reportes` necesita datos de `liquidacion` para Consumo y Presupuesto | Subir `reportes` a **nivel 8** en `backend/.importlinter` (encima de `liquidacion`, nivel 7) documentándolo en un ADR corto (`015-reportes-nivel-8.md`), ya que `reportes` es capa puramente de lectura/salida y nunca es importado por `liquidacion` | T1 |
| D2 | ¿Qué librería de Python se agrega a `pyproject.toml`/`uv.lock` para generar PDFs (`reportes` y «Descargar lista» del contratista)? [LT 11.8] | Usar `reportlab` (puro Python, sin dependencias nativas pesadas como GTK/Cairo/Chromium de WeasyPrint, ideal para Docker y CI), justificándola en el PR de T1 | T1 |
| D3 | En el indicador de oportunidad de peticiones extra (`peticiones_plazo_entrega_min = 30 min`), ¿el plazo se mide desde `registrada_en` (para `ahora`) y desde `hora_entrega` (para `franja`/`hora`)? | Sí: para `entrega_tipo == 'ahora'`, `confirmado_en <= registrada_en + plazo`; para `franja`/`hora`, `confirmado_en <= hora_entrega + plazo` (aislado en una función pura en `reportes/dominio.py` para ajustarlo fácil) | T2 |

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

**Hacer**
- Leer las secciones de la tabla 0.3, `backend/README.md`, `frontend/README.md`, `backend/sgda/modulos/reportes/modelos.py` y `backend/sgda/core/exportacion.py`.
- Confirmar las decisiones D1–D3 de la sección 3 con quien supervisa.

**Aceptación**
- Rama `paquete/p11` creada a partir de `main`, D1–D3 acordadas (y ADR de D1 si aplica).

---

### T1 · Servicio común de exportación (`reportes/exportacion.py` + `trabajos.py`) y verificador de acceso en `archivos`

**Hacer** [API 1.8], [LT 11.4], [PLAN «Reglas» 1]:
- Crear `backend/sgda/modulos/reportes/exportacion.py`:
  - Generadores seguros de XLSX (usando `core.exportacion.libro_desde_filas`, `escribir_texto`, `escribir_formula`) y PDF (D2); CSV (`csv_desde_filas`) solo para uso interno, no como formato de la API (D4).
  - Función `exportar_o_encolar(db, usuario, *, nombre_base, formato, total_filas, generar_sync, tipo_trabajo, payload)`: si `total_filas <= UMBRAL_EXPORTACION_SYNC` (5.000, D4) y no es PDF complejo → devuelve `StreamingResponse` (200) + `auditoria.servicio.registrar(..., accion="exportar")`; si no → encola trabajo con `usuario_solicitante_id = usuario.id` y responde **202** (`trabajos.respuesta_aceptada`).
- Crear `backend/sgda/modulos/reportes/trabajos.py` (importado desde `reportes/manejadores.py` para que `trabajador.py` lo registre!): `@manejador("exportar_archivo")` genera el archivo, lo guarda con `archivos.servicio.guardar_archivo(..., clase="exportacion", subido_por=usuario_solicitante_id, expira_en=ahora + timedelta(days=7))` y devuelve `{"archivo_id": archivo.id}`.
- Nota sobre descarga en `archivos`: `archivos.servicio` **ya exige `subido_por == usuario.id` por defecto** cuando no hay verificador registrado para `"exportacion"`; pasar siempre `subido_por = usuario_solicitante_id` ya evita 403 y evita chocar con P10. Registrar `archivos.servicio.registrar_verificador_acceso("exportacion", ...)` en `reportes/manejadores.py` **solo** si se acuerda una regla adicional compartida (p. ej. permitir descarga a cualquier usuario de la misma familia), coordinándolo con P10.

**Aceptación**
- Pruebas contra MySQL + MinIO: exportación síncrona 200 y asíncrona 202 → descarga en `GET /archivos/{id}` por el solicitante (200) y por otro usuario (403); verificación anti-inyección de fórmulas (CL-02); registro en `bitacora`.

---

### T2 · Dominio de métricas y endpoints de reportes (`GET /reportes/desempeno`, `/consumo`, `/presupuesto`, `/reportes*`)

**Hacer** [API 14], [MD 2.10], [MD 13 `reporte`]:
- Crear `backend/sgda/modulos/reportes/dominio.py` (reglas puras en `Decimal`, protección de división por cero CL-01, oportunidad de peticiones D3/CL-04, proyección del mes, saldo presupuestal CL-05) y `puertos.py` (para P4/P5/P9/P10 si alguno aún no entra a `main`).
- Crear `repositorio.py`, `esquemas.py` (`extra="forbid"`, `FiltrosReportes(FiltrosBase, RangoFechas)`), `servicio.py` y `api.py`:
  - `GET /reportes/desempeno` y `GET /reportes/desempeno/exportar?formato=` (familia `hoteleria`; usa `Parametros.PETICIONES_PLAZO_ENTREGA_MIN`).
  - `GET /reportes/consumo` (familia `hoteleria`: totales diarios, promedio, por piso/área, residentes con impuesto, costo ración paciente-día y proyección del mes).
  - `GET /reportes/presupuesto` (familia `hoteleria`: contrato vigente + vigencias presupuestales + ejecutado sin doble conteo + saldo).
  - `GET /reportes` (paginado) y `GET /reportes/{id}` (foto guardada).

**Aceptación**
- Pruebas unitarias de `dominio.py` (CL-01, CL-04, CL-05, `test_s16_…`) y pruebas contra MySQL 8: cada endpoint con `periodo_id` y con rango libre, rango > 366 días → 400 `rango_invalido`, `periodo_id` + `desde` juntos → 400, no Hotelería → 403.

---

### T3 · Manejadores de fotos (`PERIODO_CERRADO`/`PERIODO_APROBADO`), endpoints `…/exportar` transversales y semillas

**Hacer** [API 7], [API 14], [API 16], [API 17]:
- En `reportes/manejadores.py`: `@eventos.al(Evento.PERIODO_CERRADO)` y `@eventos.al(Evento.PERIODO_APROBADO)` para guardar las fotos de `desempeno` en `reporte` (CL-06, D6; idempotentes, sin alterar periodos aprobados).
- Montar directamente en **`reportes/api.py`** (nivel 7/8 importando hacia abajo los servicios de lectura de P1–P10, nunca al revés para no romper `import-linter`) la ruta `GET /programacion/exportar?formato=pdf` (guía de entrega del carro por servicio, sección y prioridad, respetando CL-08) y los endpoints `…/exportar?formato=xlsx` de las listas de [API 16], todos usando `reportes.exportacion`.
- Crear `backend/sgda/semillas/reportes.py` (`depende_de=("parametros",)`).

**Aceptación**
- Pruebas: `PERIODO_CERRADO` y `PERIODO_APROBADO` guardan fotos con una sola `vigente = True` por `(periodo_id, tipo)`; PDF de Por despachar omite textos clínicos si lo descarga Hotelería (CL-08); semillas idempotentes y `lint-imports` en verde.

---

### T4 · Frontend: `BotonExportar` común, Reportes (Desempeño, Consumo, Presupuesto) e Historial de reportes

**Hacer** en `frontend/src/features/reportes/` siguiendo `docs/prototipo/p11/` (`reportes.md`, `historial-reportes.md`) y `frontend/src/rutas/menus.js`:
- `BotonExportar`: componente reutilizable en todas las listas del SGDA (elige formato `XLSX`/`PDF`, maneja respuesta 200 con descarga directa y 202 con progreso vía `useTrabajo` + descarga automática de `/archivos/{id}` + `useNotificaciones`).
- `ReportesPage` (`/hoteleria/reportes`): pestañas **Desempeño**, **Consumo** y **Presupuesto** con selector de periodo o rango (`Selector`), `GraficaBarras`, tablas con `src/formato.js`, filtros persistidos con `src/preferencias.js`, `useEstadoDeConsulta` y `BotonExportar`.
- `HistorialReportesPage` (`/hoteleria/historiales/reportes`) y `DetalleReportePage` (`/hoteleria/reportes/:id`).
- Registrar rutas en `src/rutas/` alineadas con `menus.js`.

**Aceptación**
- Pruebas Vitest + MSW con `renderizarConRouter` cubriendo `BotonExportar` (200 y 202), las 3 pestañas de Reportes, estado sin camas (`racion_paciente_dia[].costo: null`) e Historial; `npm run lint`, `npm run format:check`, `npm test`, `npm run build` y `axe` en verde en 1440 y 390 px.

---

## 5. Permisos que usa P11

| Permiso | Roles | Reservado al líder | Uso en P11 |
|---|---|---|---|
| Familia `hoteleria` | `hoteleria`, `hoteleria_lider` | No | `GET /reportes*` |
| Permiso de consulta del módulo dueño | Según cada lista de [API 16] | No | Cada endpoint `…/exportar` hereda el mismo permiso y alcance de su `GET` correspondiente |

---

## 6. Lo que P11 publica para los demás (contrato interno)

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `reportes/api.py` *(endpoints HTTP `…/exportar`)* | `GET /programacion/exportar` y `…/exportar` de [API 16] | Montados en `reportes/api.py` importando hacia abajo (ningún módulo de P1–P10 importa `reportes.servicio` ni `reportes.exportacion`, cumpliendo `import-linter`) |
| `frontend/src/features/reportes/` | `BotonExportar` | Botón común de exportación a Excel/PDF para todas las listas e historiales del SGDA |

---

## 6B. Contrato esperado de las dependencias

Esta sección es para quien integra otro paquete con P11. Dice qué tiene que entregar cada dependencia para que los reportes y las exportaciones funcionen con datos reales, y cómo comprobarlo. La fuente es el código de P11: `backend/sgda/modulos/reportes/puertos.py` (los protocolos), `servicio.py` y `dominio.py` (cómo se usan los datos) y `backend/pruebas/modulos/reportes/dobles.py` (los dobles que hoy los simulan). Estado revisado el 9 dic 2026 contra `main` (`c3c7d46`) y las ramas `origin/paquete/p4` (`20940f4`) y `origin/paquete/p9` (`6b744ed`).

### 6B.0 Cómo se conecta una dependencia

- P11 no importa los módulos de otros paquetes para leer. Define un **puerto** (un protocolo pequeño) y el dueño, o quien integra, registra un **adaptador** sobre su servicio real: `puertos.registrar_puerto("<nombre>", adaptador)`. El registro rechaza nombres desconocidos y objetos que no cumplen el protocolo (`TypeError`).
- Mientras un puerto no está registrado, `puerto_<nombre>()` devuelve `None`. Entonces el reporte responde **200** con esa sección en `null` y el nombre del puerto en `fuentes_pendientes`; un `…/exportar` que depende de él responde **503**; y `periodo_id` responde **404** mientras no esté el de P2. Por eso **`None` significa «no conectado»**: una lectura conectada nunca devuelve `None` para decir «sin datos», salvo donde la firma lo dice (`periodo`, `contrato_vigente`).
- Hoy **ningún puerto tiene adaptador real** (estado: Pendiente). En producción los reportes salen con todas las fuentes pendientes.

**Reglas comunes a todas las lecturas para reporte** (las que no empiezan por `pagina_`):

| Regla | Qué se espera |
|---|---|
| Permisos | **No** comprueban permisos ni alcance: P11 ya comprobó `reportes.consultar` (o el permiso del `…/exportar`). No reciben `usuario`. |
| Transacción | Solo leen. No abren ni confirman transacciones, no escriben y no publican eventos. Reciben la `Session` de P11. |
| Rango | `desde`..`hasta` con **los dos extremos incluidos**. `desde == hasta` (un solo día) es válido. P11 ya validó `desde <= hasta` y el tope de 366 días, salvo en Presupuesto (ver P10). |
| Rango sin datos | Devuelve la colección vacía (`[]`, `{}`) o ceros, **nunca `None`** ni una excepción. |
| Consultas | En lote: una o pocas consultas para todo el rango, sin una consulta por fila ni por día. |
| Montos | `Decimal` exacto, **nunca `float`**. P11 redondea al mostrar. |
| Fechas | `date` del día local del hospital (el que da `core.tiempo.fecha_local`). |
| Instantes | `datetime` **en UTC y sin zona**, como los guarda la base (`core.tiempo.ahora_utc().replace(tzinfo=None)`). |
| Nombres | Junto a cada id de servicio, franja o producto viene su **nombre** (`servicio_nombre`, `franja_nombre`, `producto_nombre`), para que ni la pantalla ni el archivo muestren ids. Si el catálogo no tiene el nombre, `None`. |
| Datos personales | **Nunca**: nombre, documento ni historia clínica de pacientes o médicos, ni ningún dato que identifique a una persona. La cama es el único dato de ubicación permitido. La única excepción es `FilaDespacho` (P3), que lleva texto clínico que P11 quita cuando descarga Hotelería (CL-08). |
| Orden, paginación y límite | No se exige orden (P11 ordena), salvo donde se indica. No paginan ni cortan: devuelven **todo** el rango. Para que el volumen sea manejable, las filas agregadas ya vienen agrupadas. |

**Reglas de las páginas para exportar** (`pagina_*` y `ajustes_de_periodo`): estas sí reciben `usuario` y **sí** comprueban el mismo permiso y alcance que el `GET` del dueño que reflejan (403 con `SinPermiso`). Reciben los filtros ya validados con la lista blanca del `GET`, con `pagina` y `tamano`, y devuelven `PaginaExportable(elementos, total)`: los mismos diccionarios que ese `GET` pone en `elementos` y el `total` de la consulta sin paginar. El trabajo de exportación (202) pide página tras página hasta llegar a `total`. P11 repite la lista blanca de filtros del dueño en `reportes/esquemas.py`: si el dueño la cambia, `test_listas_exportar.py` falla y hay que actualizar la copia.

### 6B.1 P4 · `peticiones` (rama `origin/paquete/p4`, PR #43, sin fusionar)

**Funciones que debe exponer** (puerto `"peticiones"`, `PuertoPeticiones`):

| Firma | Retorno | Estado |
|---|---|---|
| `peticiones_para_reporte(db: Session, desde: date, hasta: date)` | `list[PeticionReporte]` | **No existe.** La rama solo tiene `listar(db, usuario, filtros)`, que pagina y comprueba permisos. |
| `pagina_peticiones(db: Session, usuario: UsuarioActual, filtros: Any)` | `PaginaExportable` | Se puede armar sobre `servicio.listar(db, usuario, filtros)` de la rama. **Falta el adaptador.** |

**Datos.** `PeticionReporte`: `id: int`, `fecha: date` (día del servicio), `franja_id: int`, `servicio_id: int`, `menu_dieta_id: int`, `cantidad: int`, `entrega_tipo: str` (`'ahora'`, `'franja'` o `'hora'`), `registrada_en: datetime` (UTC sin zona), `hora_entrega: datetime | None` (UTC sin zona; para `franja` es el inicio de la franja, para `hora` la hora pedida), `estado: str` (`registrada`, `enviada`, `cancelada`, `no_elaborada`, `no_entregada`), `envio_id: int | None` (el envío de P5 que la llevó), `servicio_nombre: str | None` y `producto_nombre: str | None`. **No debe traer** el paciente, su documento ni su historia clínica, ni la cama, ni textos libres de la petición.

**Comportamiento.**
- Todas las peticiones cuya `fecha` cae en el rango, de **todo el hospital** (Hotelería no tiene alcance por servicio).
- **Incluye las canceladas** con `estado = 'cancelada'`: P11 las excluye del indicador ([SUP S-44]). Si P4 las quitara, el resultado sería el mismo, pero no se podrían auditar.
- `hora_entrega` debe venir en `franja` y `hora` (la columna es `NOT NULL`). Si faltara, P11 mide desde `registrada_en` (D3).
- `envio_id` debe coincidir con el `id` de `EnvioReporte` de P5: así P11 cruza la petición con su `confirmado_en`.

**Eventos, permisos y rutas.** No emite eventos para P11. `pagina_peticiones` aplica `peticiones.consultar` y su alcance, como `GET /peticiones-extra`. La rama ya declara `/{peticion_id:int}`, así que `/peticiones-extra/exportar` no queda sombreada (ver 6B.12).

**Cómo se verifica.**
- P11 hoy: `test_dominio.py` (`test_s44_cl04_indicador_excluye_canceladas_y_cuenta_sin_enviar_en_contra`, `test_cl04_d3_*`, `test_peticiones_por_servicio_y_producto_suma_cantidades_sin_canceladas`); `test_reportes_api_bd.py::test_s16_cl04_desempeno_lee_el_plazo_en_cada_consulta`; `test_listas_exportar_bd.py` (`test_peticiones_por_puerto_200_con_formula_neutralizada`, `test_puertos_aplican_el_permiso_del_get_del_dueno`, `test_puertos_lista_vacia_200`), todo con `DoblePeticiones`.
- Lo que debe pasar P4 con su adaptador real (Pendiente): una prueba contra MySQL que lo registre con `registrar_puerto("peticiones", …)` y compruebe, con datos sintéticos, rango con extremos incluidos y de un día, canceladas incluidas, nombres presentes, ausencia de datos del paciente, y 403 de `pagina_peticiones` sin `peticiones.consultar`. Con eso, las pruebas de P11 que hoy usan el doble deben dar lo mismo con el adaptador.

### 6B.2 P5 · `envios` (sin código: solo `modelos.py` en `main`)

**Funciones que debe exponer** (puerto `"envios"`, `PuertoEnvios`):

| Firma | Retorno | Estado |
|---|---|---|
| `envios_para_reporte(db: Session, desde: date, hasta: date)` | `list[EnvioReporte]` | No existe |
| `entregas_fallidas(db: Session, desde: date, hasta: date)` | `list[ConteoEntrega]` | No existe |
| `pagina_envios(db: Session, usuario: UsuarioActual, filtros: Any)` | `PaginaExportable` | No existe (tampoco `GET /envios`) |

**Datos.**
- `EnvioReporte`: `id: int`, `fecha: date`, `franja_id: int`, `servicio_id: int`, `limite_en: datetime | None` (hora límite de la franja, UTC sin zona), `confirmado_en: datetime | None` (UTC sin zona), `servicio_nombre: str | None` y `franja_nombre: str | None`.
- `ConteoEntrega`: `fecha: date`, `franja_id: int`, `servicio_id: int`, `estado: str` (solo `'no_elaborada'` o `'no_entregada'`) y `cantidad: int`, ya agrupado por esas claves.
- **No debe traer** pacientes, camas, dietas ni quién confirmó.

**Comportamiento.**
- `envios_para_reporte`: todos los envíos con `fecha` en el rango, **también los no confirmados** (`confirmado_en = None`), porque cuentan como «sin confirmar» en el cumplimiento. Un envío sin límite lleva `limite_en = None`.
- `entregas_fallidas`: solo las marcas fallidas; el rango sin fallas devuelve `[]`.
- El `id` de cada envío es el que P4 guarda en `envio_id`.

**Eventos, permisos y rutas.**
- No emite eventos para P11.
- **Debe definir el permiso de consulta de su historial** ([API 9]). Hoy no existe: el doble usa `envios.confirmar` de forma provisional. Cuando P5 lo defina, hay que ajustar `DobleEnvios.permiso`.
- Si declara `GET /envios/{id}`, debe ser `/{id:int}` o ir después de `/envios/exportar`.

**Cómo se verifica.**
- P11 hoy: `test_dominio.py` (cumplimiento, `test_cl01_envios_sin_tardanzas_dan_promedio_none`); `test_exportacion.py::test_doble_de_envios_filtra_por_rango`; `test_reportes_api_bd.py::test_desempeno_trae_todas_sus_secciones`; `test_listas_exportar_bd.py` (`/envios/exportar` por puerto: 200, vacía, 403, 503), con `DobleEnvios`.
- Lo que debe pasar P5 (Pendiente): prueba contra MySQL de su adaptador con envíos confirmados, sin confirmar y sin límite, rango de un día, conteos agrupados por estado, y 403 de `pagina_envios` sin su permiso.

### 6B.3 P9 · `cierre` (rama `origin/paquete/p9`, sin PR)

**Funciones que debe exponer** (puerto `"cierre"`, `PuertoCierre`):

| Firma | Retorno | Estado |
|---|---|---|
| `novedades_por_tipo(db: Session, desde: date, hasta: date)` | `dict[str, int]` | **No existe.** La rama tiene `resumen_novedades_periodo(db, periodo_id) -> dict`, por periodo y no por rango. |
| `contingencias_por_tipo(db: Session, desde: date, hasta: date)` | `dict[str, int]` | No existe. **Dueño por confirmar:** P9 o P8 (la rama `origin/paquete/p8` tiene `cierre/contingencia_envios.py`). |
| `pagina_novedades(db: Session, usuario: UsuarioActual, filtros: Any)` | `PaginaExportable` | Se puede armar sobre `listar_novedades(db, usuario, filtros)` de la rama. **Falta el adaptador.** |
| `ajustes_de_periodo(db: Session, usuario: UsuarioActual, periodo_id: int)` | `PaginaExportable` | Se puede armar sobre `listar_ajustes(db, usuario, periodo_id)` de la rama. **Falta el adaptador.** |

**Datos.**
- `novedades_por_tipo` y `contingencias_por_tipo` devuelven `{tipo: cantidad}` con el código del tipo (por ejemplo `comida_sin_convenio`). Sin ids de personas ni textos de seguimiento.
- `ajustes_de_periodo` devuelve **todos** los ajustes del periodo en una sola página (esa lista no pagina), con `total = len(elementos)`.

**Comportamiento.**
- Rango vacío → `{}`. P11 ordena las claves.
- **Pendiente (P9):** qué fecha ubica una novedad en el rango (la del hecho o la de creación) y si se cuentan todas o solo algunas según su estado. La propuesta es contar todas por la fecha del hecho, pero lo decide P9.
- `pagina_novedades` devuelve la bandeja del rol del usuario, igual que `GET /novedades`.

**Eventos que debe emitir** (P11 los escucha en `reportes/manejadores.py` para guardar las fotos de desempeño):

| Evento | Carga | Cuándo |
|---|---|---|
| `Evento.PERIODO_CERRADO` | `{"periodo_id": int}` | Al terminar el cruce, cuando el periodo ya quedó en su estado nuevo. En la rama se publica dentro de `cruzar_periodo`. |
| `Evento.PERIODO_APROBADO` | `{"periodo_id": int}` | Al aprobar, con el periodo ya en `aprobado`. En la rama se publica en `aprobar_periodo`. |

- Se publican con `eventos.publicar(db, …)` dentro de la misma transacción del cambio de estado, para que P11 lea el estado nuevo con el puerto de P2. P11 es idempotente: un evento repetido no duplica la foto. Si el periodo no existe o falta el puerto de P2, el manejador falla para que el evento se reintente.
- La carga lleva solo el id, sin datos personales.

**Permisos y rutas.**
- Hoy la rama decide el acceso a novedades y ajustes **por rol**, no por permiso: `admin_ti` no ve novedades y solo `hoteleria` ve ajustes. El doble copia esa regla. **P9 debe definir si pasa a permisos con nombre**; si lo hace, hay que ajustar `DobleCierre`.
- **Debe corregir `/novedades/{novedad_id}` → `/novedades/{novedad_id:int}`**, o declarar `/novedades/exportar` antes; si no, `GET /novedades/exportar` responde con el detalle de una novedad inexistente.

**Cómo se verifica.**
- P11 hoy: `test_fotos_bd.py` (`test_cl06_cerrar_y_aprobar_dejan_una_sola_vigente_e_idempotentes`, `test_cl06_foto_aprobada_es_inmutable`, `test_cl06_de_punta_a_punta_por_la_cola_de_eventos`, `test_evento_sin_puerto_de_p2_falla_para_reintentarse`, `test_evento_de_periodo_desconocido_falla_sin_guardar`); `test_listas_exportar_bd.py` (`/novedades/exportar` y `test_ajustes_de_un_periodo_con_filas`), con `DobleCierre`; y `test_rutas_exportar.py`.
- Lo que debe pasar P9 (Pendiente):
  - una prueba contra MySQL que cierre y apruebe un periodo sintético por su flujo real y compruebe que `reporte` queda con una sola foto `vigente` por momento;
  - una prueba de su adaptador (conteos por rango, rango vacío, 403 de `pagina_novedades` y `ajustes_de_periodo` según su regla);
  - al fusionar, `test_rutas_exportar.py` debe seguir en verde (hoy falla si aparece una ruta sombreada nueva).

### 6B.4 P10 · `liquidacion` (sin código: solo `modelos.py` en `main`)

**Funciones que debe exponer** (puerto `"liquidacion"`, `PuertoLiquidacion`):

| Firma | Retorno | Estado |
|---|---|---|
| `valores_servidos(db: Session, desde: date, hasta: date)` | `list[ValorServido]` | No existe |
| `liquidaciones_de_periodos(db: Session, desde: date, hasta: date)` | `list[LiquidacionPeriodo]` | No existe |

**Datos.**
- `ValorServido`: lo servido y liquidado, **ya agregado** por `fecha: date`, `franja_id: int | None` (los adicionales no tienen franja), `servicio_id: int | None`, `area: str` (`'hospitalizacion'`, `'urgencias'`, …), `concepto: str` (`'dieta'`, `'adicional'`, `'residente'`, `'interno'`, …), con `cantidad: int`, `subtotal: Decimal`, `impuesto: Decimal`, `total: Decimal` y `servicio_nombre: str | None`. P11 usa `dieta` y `adicional` para la ración paciente-día y `residente` e `interno` para la tabla de residentes: si P10 usa otros códigos, hay que cambiar `CONCEPTOS_PACIENTE` o `CONCEPTOS_RESIDENTES` en `reportes/dominio.py`.
- `LiquidacionPeriodo`: `periodo_id: int`, `anio: int` (año de la vigencia a la que se carga), `desde: date`, `hasta: date`, `tipo: str` (`'final'` o `'provisional'`) y `total: Decimal`.
- **No debe traer** pacientes, médicos, documentos ni filas de detalle por persona.

**Comportamiento.**
- `valores_servidos`: todas las filas con `fecha` en el rango. Un día sin consumo no aparece: P11 lo rellena con ceros.
- `liquidaciones_de_periodos`: los periodos que **tocan** el rango (`periodo.desde <= hasta` y `periodo.hasta >= desde`). Un periodo puede venir **dos veces**, con su `provisional` y su `final`: P11 toma la final y no suma dos veces (CL-05, [SUP S-47]). Un periodo abierto o en revisión viene solo con su provisional.
- **Excepción al tope de 366 días:** para Presupuesto, P11 pide desde el 1 de enero del primer año de las vigencias hasta el 31 de diciembre del último, que puede abarcar varios años. La lectura no debe aplicar el tope.
- **Pendiente (P10):** si `valores_servidos` usa la liquidación final o la provisional de cada día, y si `total` incluye impuestos. La propuesta es que sean las mismas cifras que muestra `GET /periodos/{id}/liquidacion` para esos días.

**Eventos, permisos y rutas.** No emite eventos para P11. Las fotos `liquidacion` y sus exportaciones (`/liquidacion/exportar`, `/periodos/{id}/liquidacion/exportar`) son de P10 (D6). P11 no las monta, y `test_rutas_exportar.py` lo comprueba.

**Cómo se verifica.**
- P11 hoy: `test_dominio.py` (`test_cl01_*`, `test_cl05_*`, `test_consumo_sin_datos_da_listas_vacias`); `test_reportes_api_bd.py` (`test_consumo_montos_exactos_como_texto`, `test_s47_cl05_presupuesto_por_vigencia_sin_doble_conteo`, `test_periodo_sin_datos_responde_ceros_y_vacios_sin_dividir_por_cero`), con `DobleLiquidacion`.
- Lo que debe pasar P10 (Pendiente): prueba contra MySQL de su adaptador con un periodo aprobado (provisional y final), uno abierto, días sin consumo, adicionales sin franja, montos de 13 cifras exactos en `Decimal` y un rango de varios años.

### 6B.5 P2 · `parametros` (en `main`; faltan las lecturas)

**Funciones que debe exponer** (puerto `"parametros"`, `PuertoParametros`):

| Firma | Retorno | Estado |
|---|---|---|
| `periodo(db: Session, periodo_id: int)` | `PeriodoReporte \| None` | **No existe.** `main` tiene `periodo_de_fecha(db, fecha)` (por fecha) y `listar_periodos(db, usuario, filtros)` (con permisos). |
| `contrato_vigente(db: Session, fecha: date)` | `ContratoPresupuesto \| None` | **No existe como lectura sin usuario.** `obtener_contrato(db, usuario)` exige Hotelería y, si no hay contrato vigente, devuelve el más reciente. |

**Datos.**
- `PeriodoReporte`: `id: int`, `desde: date`, `hasta: date`, `estado: str` (`'abierto'`, `'cerrando'`, `'en_revision'` o `'aprobado'`).
- `ContratoPresupuesto`: `contrato_id: int`, `valor_total: Decimal` y `vigencias: tuple[VigenciaPresupuestal, ...]`; cada vigencia tiene `anio: int` y `valor: Decimal` (tabla `vigencia_presupuestal`, ya en `main`).

**Comportamiento.**
- `periodo` devuelve `None` si el id no existe (P11 responde 404) y el estado **actual** del periodo, porque P11 lo lee dentro del manejador de los eventos de P9.
- `contrato_vigente` devuelve el contrato **vigente en `fecha`** con **todas** sus vigencias, también las de otros años, o `None` si no hay ninguno. **Sin** la regla de «el más reciente» de `GET /contrato` ([SUP S-47]).

**Eventos, permisos y rutas.** No emite eventos para P11. Sin permisos en la lectura. No hay rutas de P2 afectadas.

**Cómo se verifica.**
- P11 hoy: `test_reportes_api_bd.py` (`test_periodo_inexistente_responde_404`, `test_con_periodo_id_usa_el_rango_del_periodo`, `test_s47_cl05_presupuesto_por_vigencia_sin_doble_conteo`); `test_fotos_bd.py::test_evento_sin_puerto_de_p2_falla_para_reintentarse`, con `DobleParametros`.
- Lo que debe pasar P2 (Pendiente): prueba contra MySQL de su adaptador con un periodo existente, uno inexistente, un contrato con dos vigencias y una fecha sin contrato vigente.

### 6B.6 P3 · `programacion` (en `main`; faltan las lecturas)

**Funciones que debe exponer** (puerto `"programacion"`, `PuertoProgramacion`):

| Firma | Retorno | Estado |
|---|---|---|
| `camas_ocupadas_por_dia(db: Session, desde: date, hasta: date)` | `dict[date, int]` | **No existe.** `censo_de_referencia(db, area_codigo, hasta)` es por área y además sincroniza (escribe). |
| `dietas_por_especialidad(db: Session, desde: date, hasta: date)` | `list[ConteoEspecialidad]` | No existe |
| `lista_por_despachar(db: Session, fecha: date, franja_id: int, servicio_id: int \| None = None, seccion_id: int \| None = None)` | `list[FilaDespacho]` | **No existe como lectura sin usuario.** `programacion_del_dia(db, usuario, filtros)` comprueba permisos. |

**Datos.**
- `camas_ocupadas_por_dia`: `{fecha: camas}` de **todo** el hospital.
- `ConteoEspecialidad`: `especialidad: str` (nombre) y `cantidad: int`.
- `FilaDespacho`: `servicio: str`, `seccion: str`, `prioridad_orden: int`, `cama: str`, `dieta: str`, `observaciones: str | None` y `restricciones: str | None`. **Nunca** el nombre ni la historia clínica del paciente. `dieta`, `observaciones` y `restricciones` son texto clínico: P11 los quita si descarga Hotelería (CL-08).

**Comportamiento.**
- `camas_ocupadas_por_dia`: **un día sin censo no aparece** en el diccionario; P11 lo trata como 0 camas y muestra la ración en `null` (CL-01). Debe ser una lectura pura: sin sincronizar ni escribir. **Pendiente (P3):** qué censo vale cuando hay varios en el día. La propuesta es el último del día.
- `dietas_por_especialidad`: rango vacío → `[]`. P11 ordena por nombre. **Pendiente (P3):** si se cuentan dietas programadas o servidas.
- `lista_por_despachar`: la **única** lectura que exige orden: por servicio, sección y `prioridad_orden`, con servicios y secciones en el **orden del hospital** (no alfabético). Sin paginar: P11 rechaza con 400 un PDF de más filas que el umbral.

**Eventos, permisos y rutas.**
- No emite eventos para P11.
- El permiso `programacion.descargar_lista` (contratista, nutrición y Hotelería) lo creó P11 en `semillas/acceso.py`. P3 debe saber que existe.
- **Debe corregir `/dietas-programadas/{dieta_id}` y `/versiones-programacion/{version_id}` → `/{…:int}`.** Hoy sombrean `/dietas-programadas/exportar` y `/versiones-programacion/exportar` en `main`. `/pacientes/{paciente_id}` no sombrea nada de P11, pero conviene corregirla igual.

**Cómo se verifica.**
- P11 hoy: `test_dominio.py::test_cl01_racion_dia_sin_censo_o_con_cero_camas_da_none`; `test_listas_exportar_bd.py` (`test_cl08_hoteleria_sin_textos_clinicos_nutricion_con_ellos`, `test_por_despachar_*`); `test_rutas_exportar.py`, con `DobleProgramacion`.
- Lo que debe pasar P3 (Pendiente): prueba contra MySQL de su adaptador con un día sin censo, un rango de un día y el orden de Por despachar con servicios como «Piso 2» y «Piso 10». Tras corregir las rutas, hay que sacarlas de `SOMBREADAS_CONOCIDAS` en `test_rutas_exportar.py`.

### 6B.7 P7 · `consumos_medicos` (en `main`; falta la lectura)

**Función que debe exponer** (puerto `"medicos"`, `PuertoMedicos`):

| Firma | Retorno | Estado |
|---|---|---|
| `comidas_frente_a_convenios(db: Session, desde: date, hasta: date)` | `ResumenComidasMedicos` | **No existe.** `main` tiene `comidas_del_periodo_para_cruce(db, desde, hasta)`, que devuelve las comidas y marcaciones fila por fila para P9, sin clasificar frente al convenio. |

**Datos.** `ResumenComidasMedicos`: tres enteros, `dentro_convenio`, `fuera_convenio` y `sin_marcacion`. **Sin** ids ni nombres de médicos.

**Comportamiento.** Cuenta las comidas con fecha en el rango; rango vacío → `ResumenComidasMedicos(0, 0, 0)`, nunca `None`. **Pendiente (P7 con P6):** la regla exacta de «dentro» y «fuera» del convenio debe ser la misma que usa P9 para crear la novedad `comida_sin_convenio`, para que las dos cifras cuadren.

**Eventos, permisos y rutas.** No emite eventos para P11. Sin permisos en la lectura. `GET /medicos/{medico_id}/comidas/exportar` no queda sombreada.

**Cómo se verifica.** P11 hoy: `test_reportes_api_bd.py::test_desempeno_trae_todas_sus_secciones`, con `DobleMedicos`. Lo que debe pasar P7 (Pendiente): prueba contra MySQL de su adaptador con comidas dentro y fuera del convenio, una sin marcación y un rango vacío.

### 6B.8 B1 · base técnica (`core`, `auditoria`), en `main`

P11 ya usa, sin cambios pendientes:
- `core.exportacion`: `escribir_texto`, `valor_csv`, `escribir_formula` y `libro_desde_filas`, contra la inyección de fórmulas (CL-02).
- `core.configuracion.valor(db, Parametros.PETICIONES_PLAZO_ENTREGA_MIN)`, leído en cada consulta ([SUP S-16]).
- `core.trabajos`: `@manejador("exportar_archivo")` y la respuesta 202.
- `core.eventos`: `@eventos.al(...)`, `Evento.PERIODO_CERRADO` y `Evento.PERIODO_APROBADO`, que ya existen.
- `core.tiempo`: `ahora_utc` y `fecha_local`.
- `core.seguridad.exigir_permiso` y `auditoria.servicio.registrar(..., accion="exportar")`.

Lo que se espera de B1: que estas firmas no cambien sin avisar, y que `trabajador.py` siga importando `manejadores` (P11 registra ahí su trabajo). **Pendiente (senior):** subir `reportes` al nivel 8 en `.importlinter` (D1, [ADR 015](../../adr/015-reportes-nivel-8.md)) antes de conectar el adaptador de P10. Lo verifican `lint-imports` y `test_exportacion.py::test_manejador_exportar_archivo_queda_registrado_al_importar_manejadores`.

### 6B.9 B2 · `archivos` y `cargas`, en `main`

P11 usa `archivos.servicio.guardar_archivo(db, *, nombre_original: str, clase: str, flujo: BinaryIO, subido_por: int, expira_en: datetime | None = None, filas: int | None = None) -> InfoArchivo`, con `clase="exportacion"`, `subido_por` = quien pidió la exportación y `expira_en` a 7 días, y la descarga `GET /archivos/{id}`. No registra `registrar_verificador_acceso("exportacion", …)`: vale la regla por defecto, en la que solo descarga quien subió.

Lo que P11 necesita y hoy falta:
1. **`GET /archivos/{id}` responde 500 en toda descarga permitida** (`InvalidRequestError: A transaction is already begun`). La corrección propuesta es `cerrar_lectura(db)` antes de `registrar_descarga` en `archivos/api.py`. Lo verifican `archivos/test_api.py::test_descarga_los_bytes_exactos_y_deja_bitacora` y, en P11, `test_exportacion_bd.py` (`test_cl03_exportacion_grande_202_…` y `test_el_trabajo_respeta_el_alcance_…`), que se dejan fallando a propósito hasta la corrección.
2. **`guardar_archivo` no acepta PDF** (solo `xls`, `xlsx` y `csv`). Por eso P11 rechaza con 400 un PDF sobre el umbral, en vez de generarlo con un 202.
3. **`/cargas/{carga_id}` → `/cargas/{carga_id:int}`**: hoy sombrea `/cargas/exportar`.

### 6B.10 F1 · base de frontend, en `main`

P11 usa `api()`, `apiDescargar(ruta, nombrePorDefecto)`, `extraerNombreDescarga`, `ErrorApi`, `EVENTO_NO_AUTORIZADO` (de `src/api/cliente.js`), `useTrabajo`, `erroresDeCampo`, `useNotificaciones`, `useEstadoDeConsulta`, los componentes de `src/ui/`, `src/preferencias.js` y `renderizarConRouter`. Las rutas de P11 se registraron en `rutasPorRol.js`, `vistas.js` y `rutas/README.md`, como hizo P4.

Lo que falta: **`apiExportar(ruta, nombrePorDefecto)` en `cliente.js`**. Debe devolver `{tipo: 'descargado', nombre}` tras descargar el binario de un 200, o `{tipo: 'trabajo', trabajoId}` con un 202, con el mismo manejo de 401, de errores y de red que `api()`. Hoy vive en `features/reportes/api.js` (`solicitarExportacion`) con `fetch` y la regla `no-restricted-globals` desactivada en esa línea. Lo verifica `boton-exportar.test.jsx`, que debe seguir en verde al moverla.

### 6B.11 Resumen

| Dependencia | Qué falta | Quién la implementa | Estado |
|---|---|---|---|
| P4 `peticiones` | `peticiones_para_reporte`; adaptador con `pagina_peticiones` sobre `listar` | P4 (o quien integre P4) | Pendiente: rama con PR #43 |
| P5 `envios` | Las tres lecturas, `GET /envios` y el permiso de su historial | P5 | Pendiente: sin código |
| P9 `cierre` | `novedades_por_tipo`, adaptador de `pagina_novedades` y `ajustes_de_periodo`; `/novedades/{id:int}`; permisos con nombre o no | P9 | Pendiente: rama sin PR. Los eventos ya existen en la rama |
| P9 o P8 | `contingencias_por_tipo` | Por decidir | Pendiente: sin dueño |
| P10 `liquidacion` | `valores_servidos` y `liquidaciones_de_periodos`; códigos de `concepto` | P10 | Pendiente: sin código |
| P2 `parametros` | `periodo` por id y `contrato_vigente` sin usuario | P2 | Pendiente: en `main` sin estas lecturas |
| P3 `programacion` | Las tres lecturas; `/{id:int}` en dietas programadas y versiones | P3 | Pendiente: en `main` sin estas lecturas |
| P7 `consumos_medicos` | `comidas_frente_a_convenios` | P7 (con P6) | Pendiente: en `main` sin esta lectura |
| B1 | `reportes` al nivel 8 en `.importlinter` (D1) | Senior | Pendiente |
| B2 `archivos`/`cargas` | Error 500 de la descarga, PDF y `/cargas/{id:int}` | B2 | Pendiente: escalado al senior |
| F1 | `apiExportar` en `cliente.js` | F1 | Pendiente |
| Todos | Registrar los adaptadores reales en producción (`registrar_puerto`) | Quien integra cada paquete | Pendiente |

### 6B.12 Decisiones de otros paquetes aún abiertas

1. **B2: `GET /archivos/{id}` responde 500.** Sin la corrección, ninguna exportación grande (202) se puede descargar. Escalado al senior; las 2 pruebas de P11 siguen fallando a propósito.
2. **B2 no guarda PDF, y la liquidación en PDF de P10.** [API 1.8] prevé que la liquidación en PDF salga por 202 cuando es grande, pero `archivos` solo acepta hojas de cálculo. Hay que decidir si B2 acepta `application/pdf` con la clase `exportacion` o si P10 genera siempre su PDF en el momento (200). Hasta entonces P11 responde 400 a un PDF sobre el umbral.
3. **F1: falta `apiExportar` en `cliente.js`.** Decidir si F1 la agrega con la forma descrita en 6B.10.
4. **`fetch` con la regla de lint desactivada.** Mientras F1 no tenga `apiExportar`, P11 mantiene esa única excepción, comentada, en `features/reportes/api.js`. Decidir si se acepta temporalmente o si bloquea la fusión de T4.
5. **Rutas `/{id}` sin `:int`.** Cada dueño corrige las suyas (P3, B2, P9; P4 ya lo hizo en su rama). `test_rutas_exportar.py` falla en cuanto cambia el conjunto, para que se actualice la lista.
6. **Permisos de P5 y P9.** El historial de envíos no tiene permiso, y P9 decide el acceso a novedades y ajustes por rol.
7. **Dueño de `contingencias_por_tipo`** (P8 o P9) y las reglas de conteo pendientes de P3, P7, P9 y P10 descritas arriba.

---

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | La ficha `docs/prototipo/p11/reportes.md` cita `GET /api/v1/reportes/liquidacion` | Manda [API 14] y [API 13]: los reportes de P11 son `/reportes/desempeno`, `/reportes/consumo`, `/reportes/presupuesto`, `/reportes` y `/reportes/{id}`; la liquidación es `/periodos/{id}/liquidacion` (P10) |
| 7.2 | [LT 5.1] coloca a `reportes` y `liquidacion` en el mismo nivel 7, pero Consumo y Presupuesto necesitan totales de `liquidacion` | Resolver mediante D1 (subir `reportes` a nivel 8 en `backend/.importlinter` con ADR corto) |

---

## 8. Definición de terminado de P11

- [ ] Servicio común de exportación (200 síncrono / 202 asíncrono con `subido_por = usuario_solicitante_id` y verificador de acceso) probado contra MySQL + MinIO con escape anti-inyección de fórmulas y registro en `bitacora`.
- [ ] `GET /reportes/desempeno`, `/consumo`, `/presupuesto`, `/reportes` y `/reportes/{id}` implementados en `Decimal`, con división por cero protegida y plazo de oportunidad desde `Parametros.PETICIONES_PLAZO_ENTREGA_MIN`.
- [ ] Manejadores `PERIODO_CERRADO` y `PERIODO_APROBADO` guardando fotos idempotentes en `reporte` (inmutables al aprobar).
- [ ] `BotonExportar` reutilizable y pantallas `/hoteleria/reportes`, `/hoteleria/historiales/reportes` y `/hoteleria/reportes/:id` en verde en 1440 y 390 px con `renderizarConRouter`, Vitest + MSW + `axe`.
- [ ] `ruff`, `lint-imports`, `pytest`, `npm run lint`, `npm run format:check`, `npm test` y `npm run build` en verde; `docs/sprints/` actualizado.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete P11 (servicio y botón común de exportación, reportes de desempeño, consumo y presupuesto, fotos por evento e historial en frontend) del SGDA siguiendo `docs/guias/paquetes/p11-reportes-y-exportacion.md`. Lee primero la guía completa, `backend/README.md`, `frontend/README.md`, `backend/sgda/core/exportacion.py`, `backend/sgda/modulos/reportes/modelos.py` y las secciones de la tabla 0.3. Recuerda: importar `trabajos.py` desde `manejadores.py`, pasar siempre `subido_por = usuario_solicitante_id` en `archivos.servicio.guardar_archivo`, usar `core.exportacion` contra inyección de fórmulas y proteger toda división por cero en `Decimal`. Trabaja una tarea a la vez, en orden, empezando por T0. Ahora haz T0 y dime qué decisiones de la sección 3 necesitas que te responda.

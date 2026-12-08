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
| Servicio común de exportación (`reportes/exportacion.py` + `trabajos.py`) | Motor reutilizable para exportar cualquier lista o reporte a **XLSX**, **CSV** o **PDF**: síncrono (**200** con `Content-Disposition: attachment`) si `<= UMBRAL_EXPORTACION_SYNC` filas y asíncrono (**202** con trabajo `exportar_archivo` + `archivos.servicio.guardar_archivo` a 7 días) si supera el umbral; registro obligatorio en `bitacora` (`accion="exportar"`) y `registrar_verificador_acceso("exportacion", ...)` | [API 1.8], [API 16], [LT 11.4], [PLAN «Reglas» 1] |
| Endpoints de reportes (backend) | `GET /reportes/desempeno`, `GET /reportes/desempeno/exportar?formato=`, `GET /reportes/consumo`, `GET /reportes/presupuesto`, `GET /reportes`, `GET /reportes/{id}` | [API 14], [MD 13 `reporte`] |
| Fotos guardadas por evento (`reportes/manejadores.py`) | `@eventos.al(Evento.PERIODO_CERRADO)` y `@eventos.al(Evento.PERIODO_APROBADO)`: guarda como datos (`reporte.datos`) las fotos de `desempeno` y `liquidacion`, manteniendo solo la última `vigente = True` por `(periodo_id, tipo)` e inmutables las de periodos aprobados | [API 14], [API 17], [MD 13 `reporte`] |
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
| **Usa (contrato, censo, médicos)** | **P2** (`parametros`), **P3** (`programacion`), **P6** (`convenios`), **P7** (`consumos_medicos`) | Vigencias presupuestales (P2), camas ocupadas del censo y especialidades (P3), comidas de médicos frente a convenios (P6/P7) | **Implementados en `main`** |
| **Usa (operación y consolidación)** | **P4** (`peticiones`), **P5** (`envios`), **P9** (`cierre`), **P10** (`liquidacion`) | Oportunidad de peticiones (P4/P5), cumplimiento/tardanza de envíos (P5), novedades (P9) y totales liquidados/consumo (P10 — ver D1 sobre nivel 7 vs 8). Usar `reportes/puertos.py` con dobles mientras alguno no esté en `main` | En curso / por integrar |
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
   - Proteger siempre división por cero (`camas_ocupadas == 0` → `costo_racion_paciente_dia = None`; `dias_transcurridos == 0` → `proyeccion_mes = Decimal("0")`).
5. **Parámetro de oportunidad desde `core.configuracion`:** el plazo de entrega de peticiones extra (30 min por defecto, S-16) se lee siempre con `configuracion.valor(db, Parametros.PETICIONES_PLAZO_ENTREGA_MIN)` (sin caché ni constantes quemadas).
6. **Fotos inmutables:** los reportes guardados (`reporte`) de periodos `aprobado` nunca se sobrescriben ni recalculan; un rango que no corresponde a un periodo se calcula al vuelo y **no** se guarda en `reporte` [API 14].
7. **Rango y lista blanca:** `GET /reportes/*` exige `periodo_id` o un rango `desde`..`hasta` (≤ 366 días, `400 rango_invalido`) y `Annotated[Filtros, Query()]` (`400 filtro_no_permitido`).
8. Rama del paquete `paquete/p11`; ramas de tarea `p11/<slug>` sacadas siempre de `paquete/p11`. Commits `tipo(reportes): descripción` en español.

---

## 2B. Matriz de casos límite (análisis obligatorio y pruebas)

| # | Escenario límite | Comportamiento esperado | Código / Regla |
|---|---|---|---|
| CL-01 | **División por cero en consumo:** día sin censo (`camas_ocupadas == 0`) o mes sin días transcurridos (`dias_transcurridos == 0`) | `costo_racion_paciente_dia` devuelve `null` (con conteo de camas 0) y `proyeccion_mes` devuelve `0` sin lanzar `ZeroDivisionError` ni `InvalidOperation` | [API 14], [MD 2.10] |
| CL-02 | **Valor con fórmula maliciosa en exportación (`=CMD\|' /C calc'!A0`, `+SUM(...)`, `-1+1`, `@SUM`)** | `core.exportacion.escribir_texto` / `valor_csv` lo escapa como texto literal (en XLSX `data_type="s"`, en CSV prefijo `'`), incluso con espacios iniciales o saltos de línea | [LT 11.4], `core/exportacion.py` |
| CL-03 | **Exportación 200 (corta) vs 202 (grande) y descarga por otro usuario** | Si `total_filas <= UMBRAL_EXPORTACION_SYNC` (ej. 500) y formato XLSX/CSV → `200` streaming + bitácora; si supera el umbral → `202` con trabajo `exportar_archivo`, guarda en `archivos` con `subido_por = usuario_solicitante_id` y `expira_en = ahora + 7 días`. Otro usuario intentando `GET /archivos/{id}` recibe **`403`** | [API 1.8], B2 `archivos` |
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
  - Generadores seguros de XLSX (usando `core.exportacion.libro_desde_filas`, `escribir_texto`, `escribir_formula`), CSV (`csv_desde_filas`) y PDF (D2).
  - Función `exportar_o_encolar(db, usuario, *, nombre_base, formato, total_filas, generar_sync, tipo_trabajo, payload)`: si `total_filas <= 500` y no es PDF complejo → devuelve `StreamingResponse` (200) + `auditoria.servicio.registrar(..., accion="exportar")`; si no → encola trabajo con `usuario_solicitante_id = usuario.id` y responde **202** (`trabajos.respuesta_aceptada`).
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
- En `reportes/manejadores.py`: `@eventos.al(Evento.PERIODO_CERRADO)` y `@eventos.al(Evento.PERIODO_APROBADO)` para guardar las fotos en `reporte` (CL-06, idempotentes, sin alterar periodos aprobados).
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
- Pruebas Vitest + MSW con `renderizarConRouter` cubriendo `BotonExportar` (200 y 202), las 3 pestañas de Reportes, estado sin camas (`costo_racion_paciente_dia: null`) e Historial; `npm run lint`, `npm run format:check`, `npm test`, `npm run build` y `axe` en verde en 1440 y 390 px.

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

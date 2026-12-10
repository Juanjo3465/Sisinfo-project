# Guía de implementación · P8 · Contingencia y datos del periodo

Ubicación en el repositorio: `docs/guias/paquetes/p8-contingencia-y-datos-periodo.md`. Versión 1.0 · 8 dic 2026.
Paquete P8 del plan de construcción del MVP (3 puntos, fase 2 · integra después de P3, P5 y P7; persona E en equipo de 6 / persona B en equipo de 5). Requisitos: RF-22, RNF-07, RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, cómo convivir sin conflictos con **P9** dentro de `sgda/modulos/cierre/`, cómo delegar toda escritura en los módulos dueños (**P3**, **P4**, **P5**, **P7**), qué casos límite deben quedar blindados con pruebas y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar», más `backend/README.md`, `frontend/README.md` y el contrato público real de `cargas.servicio` (`Lector`, tipos y `registrar_lector` — **nunca** importar `cargas.dominio` directamente, pues rompe el contrato `internos-cargas` de `import-linter`).
2. **P8 NO tiene tablas propias:** nunca escribas `INSERT` o `UPDATE` directo sobre tablas de `programacion`, `peticiones`, `envios` ni `consumos_medicos`. Cada lector de contingencia (`PC-01`, `PC-02`, `PC-03`) llama exclusivamente al servicio público del módulo dueño [PLAN «Reglas» 2].
3. **Convivencia estricta con P9 en `sgda/modulos/cierre/`:** P8 trabaja únicamente en `cierre/lector.py` (auto-importado por `main.py` y `trabajador.py`) y `cierre/registros.py` (router propio montado en `cierre/api.py`; si P8 entra antes que P9, crear un `cierre/api.py` mínimo con `router = APIRouter()` que incluya `registros.router`), y en frontend en `frontend/src/features/cierre/datosPeriodo/` + conexión de `/hoteleria/archivos*`. No modifiques la lógica de novedades ni ajustes de P9.
4. **Sin soportes PDF:** los formatos de contingencia son únicamente archivos de datos Excel/CSV (`PC-01`, `PC-02`, `PC-03`) sin PDF firmado adjunto [API «Cambios frente a la versión 1»], [FC «Hotelería»].
5. Trabaja **una tarea a la vez** (sección 4), en el orden dado. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas) con sus pruebas.
6. Al terminar cada tarea, entrega en el pull request: qué hiciste, cómo probarlo, capturas en 1440 y 390 px si toca frontend, qué quedó pendiente y qué decisiones tomaste.

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15], los criterios de aceptación de la tarea y la matriz de casos límite de la sección 2B.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita.
- Verifica que los 3 formatos de contingencia queden aislados en funciones de parseo fáciles de ajustar cuando el hospital entregue los formatos reales (`PC-01`, `PC-02`, `PC-03`, S-17).

### 0.3 Documentos fuente

Abreviaturas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API v2.6.1; **[MD n]** modelo de datos v1.6.1; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[PROTO]** kit del prototipo; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | Leer antes de empezar |
|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | 4, 5.1–5.4, 6, 7.2, 8, 9.4, 11.4–11.6, 12, 13, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | 1 completa, 5 (cargas de `contingencia`), **12 (`/registros*`) y 12.1 completas**, 16, 17 |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | 1, **2.6, 2.9**, 5 (`carga`, `fila_carga`, `observacion_carga`) |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | «Envíos», «Datos tardíos», «Archivos y almacenamiento» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | **S-17** |
| PROTO | Fichas de pantalla P8 | `docs/prototipo/p9/datos-del-periodo.md`, `docs/prototipo/b2/archivos-cargados.md`, `docs/prototipo/b2/cargar-contingencia.md` | Completas |
| CF/CM/FC | Diseño | `docs/prototipo/convenciones-figma.md`, `convenciones-movil.md`, `figma-cambios-29nov.md` | «Hotelería · Contingencia», «Datos del periodo» |
| PLAN | Plan de construcción | `docs/plan-construccion-mvp.md` | Fila P8; «Trabajo repetido entre roles»; «Reglas para trabajar en paralelo» |
| B1/F1 | Guías de uso reales | `backend/README.md`, `frontend/README.md` | Completos |

Orden de autoridad: respuestas del cliente y supuestos (DT, SUP) → MD → API → Figma con FC → CF y CM → LT → PLAN.

---

## 1. Qué entrega P8 y qué no

### 1.1 Entrega

| Pieza | Detalle | Fuente |
|---|---|---|
| Lector de contingencias (`cierre/lector.py`) | Registrado en B2 (`cargas.servicio.registrar_lector`, `tipo = "contingencia"`) despachando por `subtipo`: **`pc01`** (dietas — hotelería, delega en P3), **`pc02`** (envíos — contratista, delega en P5) y **`pc03`** (comidas de médicos — hotelería, delega en P7); soporta periodo `abierto` y `en_revision` (cargas tardías con observaciones `fuera_del_periodo`, `seccion_ya_enviada`, `ya_registrado`) | [API 5], [API 12.1], [MD 2.9], [LT 5.4], [SUP S-17] |
| Endpoints de Datos del periodo y Trazabilidad (`cierre/registros.py`) | `GET /periodos/{id}/registros?fuente=programacion\|peticiones\|envios\|marcaciones\|comidas` (delega en cada módulo dueño acotado al periodo) y `GET /periodos/{id}/registros/{fuente}/{registro_id}` (trazabilidad completa: carga/archivo de origen, envío, marcas, marcación, novedades y ajustes) | [API 12] |
| Contenedor `Datos del periodo` y Trazabilidad (frontend) | `frontend/src/features/cierre/datosPeriodo/`: `DatosDelPeriodoPage` (`/hoteleria/periodo/datos` y `/hoteleria/periodos/:id/datos`) montando las 5 pestañas reutilizables de P3, P4, P5 y P7 sin duplicar código, y `TrazabilidadRegistroPage` (`/hoteleria/periodos/:id/registros/:fuente/:registroId`) | [PROTO `p9/datos-del-periodo.md`], [PLAN «Trabajo repetido»] |
| Vistas de contingencia y archivos cargados de Hotelería (frontend) | Conexión final de `/hoteleria/archivos` (`archivos-cargados.md`) y `/hoteleria/archivos/contingencia` (`cargar-contingencia.md`, exclusivamente `pc01` y `pc03`, con subtítulo dinámico del periodo según la fecha elegida y aviso de carga tardía, sin PDF firmado) | [PROTO `b2/`], [API 12.1] |
| Pruebas | Suite backend contra MySQL 8 + B2 probando `PC-01`, `PC-02` y `PC-03` (en periodo abierto y tardío en revisión, `test_s17_…`), trazabilidad y privacidad de Hotelería; y suite frontend Vitest + MSW + `axe` | [LT 13.2] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Cierre de periodo, novedades, ajustes, `revisar_periodo` y aprobación | **P9** (`cierre`) | [PLAN fila P9], [API 12] |
| Flujo genérico de subida/revisión/aplicación de cargas (`POST /cargas`, `GET /cargas*`) | **B2** (`cargas`, ya en `main`) | [API 5] |
| Pantalla de contingencia de envíos del contratista (`/contratista/contingencia`) | **P5** (monta `FormularioCarga` de B2 que usa el lector `pc02` de P8) | [API 9], guía P5 |
| Componentes de consulta de cada una de las 5 pestañas | **P3** (`ConsultaDietas`), **P4** (`ConsultaPeticiones`), **P5** (`ConsultaEnvios`) y **P7** (`ConsultaMarcaciones`, `ConsultaComidasMedicos`) | [PLAN «Trabajo repetido»] |

### 1.3 Relaciones con otros paquetes

| Relación | Paquete / Nivel | Cómo se conecta P8 | Estado actual |
|---|---|---|---|
| **Usa (infraestructura)** | **B1** (`core` n0, `auditoria` n1), **F1**, **P1** (`acceso` n1) | `@caso_de_uso`, `Codigos.*`, `paginacion.*`, `acceso.servicio.obtener_usuarios_resumen`, F1 UI/`renderizarConRouter` | **Implementado en `main`** |
| **Usa (motor de cargas)** | **B2** (`cargas` n2, `archivos` n1) | `cargas.servicio.registrar_lector` (`tipo = "contingencia"`), `FormularioCarga` / `PanelRevisarCarga` | **Implementado en `main`** |
| **Usa (periodos)** | **P2** (`parametros` n2) | `periodo_de_fecha`, obtención de rango `[desde, hasta]` del periodo | **Implementado en `main`** |
| **Usa (dueños de registros)** | **P3** (`programacion`), **P7** (`consumos_medicos`) | `crear_dieta_contingencia` (P3), `crear_comida_contingencia` (P7), más consultas de pestañas y trazabilidad | **Implementados en `main`** |
| **Usa (dueños de registros)** | **P4** (`peticiones`), **P5** (`envios`) | `crear_envio_contingencia` y `envio_registrado` (P5); `listar`, `detalle` y `trazabilidad_peticion` (P4); `listar` y `detalle` (P5). Ningún formato PC usa `crear_peticion_contingencia` de P4: Enfermería no sube archivos y sus peticiones que faltaron se corrigen con un ajuste [API 12.1] | **Implementados en `main`** (desde el 9 dic 2026; ya no hacen falta puertos provisionales) |
| **Convive con** | **P9** (`cierre` n6) | Comparte `cierre/api.py` (montando `registros.router`) y consulta novedades/ajustes de P9 en la trazabilidad | En paralelo |

---

## 2. Restricciones que no se negocian

1. `cierre` es **nivel 6**: solo importa niveles 0–5 por su `servicio` público; **nunca** importa `liquidacion` ni `reportes` (nivel 7) [LT 5.1], [LT 5.3].
2. **Cero escrituras directas en tablas ajenas:** `PC-01` delega en `programacion.servicio`, `PC-02` en `envios.servicio` y `PC-03` en `consumos_medicos.servicio` [PLAN «Reglas» 2].
3. **Permisos estrictos por subtipo en `POST /cargas` (`tipo = contingencia`):**
   - `pc02` (envíos): solo **`cargas.contingencia_envios`** (`contratista`).
   - `pc01` (dietas) y `pc03` (comidas de médicos): solo **`cargas.contingencia_hoteleria`** (`hoteleria`).
   - En `/hoteleria/archivos/contingencia` **no se muestra `pc02`** (es del contratista).
4. **Reglas de datos tardíos en `en_revision` [API 12.1]:**
   - Una carga no puede mezclar fechas de un periodo `abierto` y uno `en_revision`: en las contingencias, las filas de otro periodo quedan con la observación `fuera_del_periodo` y el mensaje «Sube por separado lo del … y lo del …» [DT P8-D1].
   - Fecha en periodo `aprobado` → observación `fuera_del_periodo` (no corregible; se acepta con nota y queda fuera).
   - `pc01` sobre una sección que ya tiene envíos para esa fecha y franja → observación `seccion_ya_enviada` (queda fuera).
   - `pc02` o `pc03` sobre un elemento/comida que ya existe → observación `ya_registrado` (queda fuera).
5. **Privacidad de Hotelería (Ley 1581):** en `GET /periodos/{id}/registros?fuente=programacion` y en la trazabilidad de `dieta`, Hotelería **nunca** recibe `dieta_texto`, `observaciones_texto` ni `restricciones` [API 7].
6. **Datos de prueba 100 % sintéticos** para los archivos de muestra `PC-01`, `PC-02`, `PC-03` (S-17).
7. Rama del paquete `paquete/p8`; ramas de tarea `p8/<slug>` sacadas siempre de `paquete/p8`. Commits `tipo(cierre): descripción` en español.

---

## 2B. Matriz de casos límite (análisis obligatorio y pruebas)

| # | Escenario límite | Comportamiento esperado | Código / Regla |
|---|---|---|---|
| CL-01 | **Subtipo desconocido o rol equivocado (`hoteleria` sube `pc02` o `contratista` sube `pc01`/`pc03`)** | Subtipo fuera de `{'pc01','pc02','pc03'}` → `400 datos_invalidos`; rol sin el permiso del subtipo → `403 Codigos.SIN_PERMISO` | [API 5] |
| CL-02 | **Carga `pc01`, `pc02` o `pc03` mezclando fechas de dos periodos (uno `abierto` y otro `en_revision`)** | Las filas de otro periodo quedan con la observación `fuera_del_periodo` («Sube por separado lo del … y lo del …»); el resto de la carga sigue | [API 12.1], [DT P8-D1] |
| CL-03 | **Filas con `fuera_del_periodo`, `seccion_ya_enviada` o `ya_registrado` en carga tardía** | Se marcan como observaciones no bloqueantes solo aceptables con nota (nunca se aplican al registro destino); las demás filas válidas de la misma carga sí se aplican al invocar `/aplicar` | [API 12.1], [MD 2.9] |
| CL-04 | **`pc02` aplicado en periodo `en_revision` que cubre una novedad `envio_sin_confirmar`** | `envios.servicio.crear_envio_contingencia` crea el envío con `origen='contingencia'`, `tardio=True`, `fila_carga_id`; al terminar `/aplicar`, B2 publica `CARGA_APLICADA` y `DATOS_TARDIOS_INCLUIDOS` → P9 `revisar_periodo` cierra la novedad | [MD 2.9], [API 12.1] |
| CL-05 | **`GET /periodos/{id}/registros?fuente=` con fuente desconocida o periodo inexistente** | Periodo inexistente → `404`; `fuente` fuera de `{'programacion','peticiones','envios','marcaciones','comidas'}` → `400 Codigos.FILTRO_NO_PERMITIDO` | [API 12] |
| CL-06 | **Trazabilidad de un registro cuyo periodo no coincide con `{id}` de la URL** | `GET /periodos/{id}/registros/{fuente}/{registro_id}` verifica que la fecha del registro pertenezca a `[periodo.desde, periodo.hasta]`; si no, `404 Codigos.NO_ENCONTRADO` | [API 12] |
| CL-07 | **Trazabilidad de un registro de `origen = sistema` vs `origen = contingencia` vs ajustado** | Devuelve `carga` (`id`, `archivo_id`, `nombre_archivo`, `tipo`, `subtipo`, `tardia`) cuando vino de carga/contingencia (`null` si fue digitado en sistema), `envio`, `marcas`, `marcacion` (en comidas), `novedades` y `ajustes` asociados, sin exponer diagnósticos ni textos clínicos a Hotelería | [API 12], Ley 1581 |
| CL-08 | **Encabezados o columnas reales aún no vistas en `PC-01`/`PC-02`/`PC-03` (S-17)** | Ubicar columnas por texto de encabezado normalizado (sin tildes ni espacios sobrantes) y aislar el mapeo de columnas por subtipo en `cierre/lector.py` para ajustarlo sin tocar la lógica de aplicación cuando lleguen los formatos reales | [SUP S-17] |

---

## 3. Decisiones que el agente no toma solo

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | Columnas mínimas esperadas en las plantillas sintéticas de `PC-01`, `PC-02` y `PC-03` mientras el hospital entrega los formatos reales (S-17) | `PC-01`: Historia clínica/Cama, Sección, Dieta (código/nombre), Observaciones; `PC-02`: Fecha, Franja, Sección (o Historia clínica/Cama + Producto), Hora de entrega; `PC-03`: Documento, Nombre, Fecha, Franja, Menú (opcional). Todo documentado en `cierre/lector.py` con `test_s17_…` | T1 |
| D2 | Al aplicar `PC-01` (dietas de contingencia), ¿cómo se invoca `programacion.servicio.crear_dieta_contingencia`? | Invocarlo **por fila** con la firma real ya implementada en `main`: `programacion.servicio.crear_dieta_contingencia(db, *, fecha, franja_id, paciente_id, menu_dieta_id, usuario_id, ...)` dentro de `LectorContingencia.aplicar(db, fila_carga)` | T1 |

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

**Hacer**
- Leer las secciones de la tabla 0.3, `backend/README.md`, `frontend/README.md`, `cargas/servicio.py` (B2) y los contratos de P3, P4, P5, P7 y P9.
- Confirmar las decisiones D1–D2 de la sección 3 con quien supervisa.

**Aceptación**
- Rama `paquete/p8` creada a partir de `main` y D1–D2 acordadas.

---

### T1 · Lector de contingencias (`cierre/lector.py`) para `PC-01`, `PC-02` y `PC-03`

**Hacer** [API 5], [API 12.1], [MD 2.9], [SUP S-17]:
- Crear `backend/sgda/modulos/cierre/lector.py` importando `Lector`, `registrar_lector` y tipos exclusivamente desde **`cargas.servicio`** (nunca `cargas.dominio`, para cumplir `internos-cargas` en `import-linter`) y registrándolo para `tipo = "contingencia"`:
  - Despachar por `subtipo` (`pc01`, `pc02`, `pc03`) validando columnas por encabezado normalizado (D1, CL-08) y sin mezclar periodos `abierto` y `en_revision` (CL-02).
  - Validar por fila generando observaciones `fuera_del_periodo`, `seccion_ya_enviada` (`pc01`) y `ya_registrado` (`pc02`, `pc03`) (CL-03).
  - Al `aplicar(db, fila_carga)`: invocar por fila `programacion.servicio.crear_dieta_contingencia(db, *, fecha, franja_id, paciente_id, menu_dieta_id, usuario_id, ...)` (`pc01`, D2), `envios.servicio.crear_envio_contingencia` (`pc02`, CL-04) o `consumos_medicos.servicio.crear_comida_contingencia` (`pc03`) en la misma transacción del lote (nunca `INSERT` directo en tablas ajenas).

**Aceptación**
- Pruebas integradas con B2 contra MySQL 8 usando archivos `.xlsx` sintéticos de `PC-01`, `PC-02` y `PC-03` (`test_s17_…`), cubriendo periodo abierto, carga tardía en `en_revision`, `seccion_ya_enviada`, `ya_registrado`, `fuera_del_periodo` y permisos por subtipo (CL-01 a CL-04).

---

### T2 · Endpoints de Datos del periodo y Trazabilidad (`cierre/registros.py`)

**Hacer** [API 12], [LT 9.4]:
- Crear `backend/sgda/modulos/cierre/registros.py` (con su `APIRouter` montado en `cierre/api.py`; si P8 entra antes que P9, crear un `cierre/api.py` mínimo con `router = APIRouter()` que incluya `registros.router` para que `main.py` lo descubra automáticamente):
  - `GET /periodos/{id}/registros?fuente=` (familia `hoteleria`, `Annotated[FiltrosRegistrosPeriodo, Query()]`): valida existencia del periodo y `fuente` en lista blanca (CL-05), delega en el servicio dueño (`programacion`, `peticiones`, `envios`, `consumos_medicos`) acotando `desde = periodo.desde`, `hasta = periodo.hasta`, garantizando que Hotelería nunca reciba textos clínicos (CL-07).
  - `GET /periodos/{id}/registros/{fuente}/{registro_id}` (familia `hoteleria`): verifica pertenencia al periodo (CL-06), arma la trazabilidad completa (carga/archivo de origen, versión, envío, marcas, marcación, novedades y ajustes de P9, nombres de usuarios vía `acceso.servicio.obtener_usuarios_resumen`).

**Aceptación**
- Pruebas contra MySQL 8 cubriendo las 5 fuentes, fuente desconocida → 400 `filtro_no_permitido`, registro fuera del periodo → 404, usuario no Hotelería → 403, verificación de que `dieta_texto`/`observaciones_texto`/`restricciones` no aparecen para Hotelería, y `lint-imports` en verde.

---

### T3 · Frontend: `Datos del periodo` (5 pestañas), `Trazabilidad` y `Cargar contingencia` (Hotelería)

**Hacer** en `frontend/src/features/cierre/datosPeriodo/` siguiendo `docs/prototipo/p9/datos-del-periodo.md`, `docs/prototipo/b2/archivos-cargados.md`, `docs/prototipo/b2/cargar-contingencia.md` y `frontend/src/rutas/menus.js`:
- `DatosDelPeriodoPage` (`/hoteleria/periodo/datos` y `/hoteleria/periodos/:id/datos`): contenedor con 5 pestañas (`Programación`, `Peticiones extra`, `Envíos`, `Marcaciones`, `Comidas de médicos`) que monta directamente los componentes compartidos `ConsultaDietas` (P3), `ConsultaPeticiones` (P4), `ConsultaEnvios` (P5), `ConsultaMarcaciones` y `ConsultaComidasMedicos` (P7) fijando el rango `[periodo.desde, periodo.hasta]`.
- `TrazabilidadRegistroPage` (`/hoteleria/periodos/:id/registros/:fuente/:registroId`): `ParesClaveValor`, enlaces a descarga del archivo de carga (`GET /archivos/{id}`), envío y ajuste, sin referencias a PDF firmado.
- Ajustar `/hoteleria/archivos` y `/hoteleria/archivos/contingencia`: solo opciones `PC-01` (Dietas) y `PC-03` (Comidas de médicos) sobre `FormularioCarga`/`PanelRevisarCarga` de B2, con subtítulo dinámico del periodo calculado desde `fecha_servicio` y aviso de carga tardía cuando el periodo está `en_revision`.
- Registrar rutas en `src/rutas/`.

**Aceptación**
- Pruebas Vitest + MSW con `renderizarConRouter` cubriendo las 5 pestañas, trazabilidad de registro de sistema y de contingencia, carga `PC-01`/`PC-03` (verificando ausencia de `PC-02` y de PDF), `npm run lint`, `npm run format:check`, `npm test`, `npm run build` y `axe` en verde en 1440 y 390 px.

---

## 5. Permisos que usa P8

| Permiso | Roles | Reservado al líder | Uso en P8 |
|---|---|---|---|
| `cargas.contingencia_hoteleria` | `hoteleria` | No | `POST /cargas` (`tipo = contingencia`, `subtipo = pc01 \| pc03`) |
| `cargas.contingencia_envios` | `contratista` | No | `POST /cargas` (`tipo = contingencia`, `subtipo = pc02`) |
| Familia `hoteleria` | `hoteleria`, `hoteleria_lider` | No | `GET /periodos/{id}/registros`, `GET /periodos/{id}/registros/{fuente}/{registro_id}` |

---

## 6. Lo que P8 publica para los demás (contrato interno)

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `cierre.lector` | `LectorContingencia` (`tipo = "contingencia"`) | Registrado en B2 para `pc01`, `pc02` (usado desde P5) y `pc03` |
| `cierre.registros` | `router` (`/periodos/{id}/registros*`) | Montado en `cierre/api.py` sin chocar con P9 |
| `frontend/src/features/cierre/datosPeriodo/` | `DatosDelPeriodoPage`, `TrazabilidadRegistroPage` | Enlazadas desde `DetallePeriodoPage` (P9) |

---

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | La ficha `docs/prototipo/p9/datos-del-periodo.md` cita `GET /api/v1/cierre/datos`, paquete P9 y «Soporte del registro» | Manda [API 12] y [PLAN fila P8]: pertenece a **P8**, las rutas reales son `GET /periodos/{id}/registros?fuente=` y `GET /periodos/{id}/registros/{fuente}/{registro_id}`, y es «Trazabilidad del registro» sin soportes PDF |
| 7.2 | En [CF], Hotelería subía la contingencia de envíos (`PC-02`) con soporte PDF firmado | Superado por [DT «Envíos»] y [API 12.1]: `PC-02` lo sube el **contratista** en `/contratista/contingencia`, y no existen soportes PDF |

---

## 8. Definición de terminado de P8

- [ ] `LectorContingencia` registrado en B2 soporta `PC-01`, `PC-02` y `PC-03` delegando en P3, P5 y P7, con pruebas `test_s17_…` y casos límite CL-01 a CL-08 en verde.
- [ ] `GET /periodos/{id}/registros?fuente=` y `GET /periodos/{id}/registros/{fuente}/{registro_id}` probados para las 5 fuentes sin exponer textos clínicos a Hotelería.
- [ ] `DatosDelPeriodoPage` (montando las 5 consultas compartidas sin duplicar código), `TrazabilidadRegistroPage` y `/hoteleria/archivos/contingencia` (`PC-01`/`PC-03`) en verde en 1440 y 390 px con `renderizarConRouter`, Vitest + MSW + `axe`.
- [ ] `ruff`, `lint-imports`, `pytest`, `npm run lint`, `npm run format:check`, `npm test` y `npm run build` en verde; `docs/sprints/` actualizado.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete P8 (lector de contingencias `PC-01`/`PC-02`/`PC-03` en `cierre/lector.py`, endpoints de Datos del periodo y Trazabilidad en `cierre/registros.py`, y pantallas de Datos del periodo y Contingencia de Hotelería en frontend) del SGDA siguiendo `docs/guias/paquetes/p8-contingencia-y-datos-periodo.md`. Lee primero la guía completa, `backend/README.md`, `frontend/README.md` y las secciones de la tabla 0.3. Recuerda: P8 no tiene tablas propias (toda escritura va al servicio del módulo dueño), no hay soportes PDF, `PC-02` es del contratista y deja intactos los archivos de P9 en `cierre/`. Trabaja una tarea a la vez, en orden, empezando por T0. Ahora haz T0 y dime qué decisiones de la sección 3 necesitas que te responda.

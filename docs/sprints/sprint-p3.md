# Sprint P3 — Paquete P3 (Programación de dietas)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.

## Objetivo

Construir el módulo `programacion`: lectores de censo y de listas de Dinámica registrados en B2, diccionario de equivalencias de textos, criterios de prioridad, borrador → publicación → retiro → definitiva al corte, consultas de programación y dietas con filtro de datos clínicos, cancelación de dietas, ficha del paciente, servicios internos para P4/P5/P8, semillas, y las pantallas de Nutrición, Enfermería y Hotelería. Nada de B1/B2/P1/P2 cambia de comportamiento.

## Decisiones (propuestas por defecto de la guía, sección 3)

- **D1 (peticiones y envíos en las dietas):** ganchos de lectura opcionales en `programacion` (`registrar_enriquecedor_peticiones`, `registrar_enriquecedor_envios`); sin proveedor se devuelve `peticiones: []`. Respeta `import-linter`. **Aprobado / Implementado**.
- **D2 (consumos del paciente):** `registrar_proveedor_consumos_peticiones` para que P4 aporte las peticiones del historial. **Aprobado / Implementado**.
- **D3 (lista de Dinámica sin archivo real):** lector de bloques en `lector.py` con muestras sintéticas; el parseo de bloques queda aislado para ajustarlo cuando llegue el archivo real. **Aprobado / Implementado**.
- **D4 (versión tardía sobre secciones ya enviadas):** se rechaza con `409 operacion_no_permitida` y no se sobreescribe ninguna sección enviada. **Aprobado / Implementado**.
- **7.1 y 7.2 (rutas de los prototipos):** se usan las rutas de [API 7]: `/criterios-prioridad*`, `PATCH /secciones/{id}`, `/equivalencias*`, `/dietas-programadas/{id}`.
- **7.4 (exportación PDF/Excel):** es de **P11**; P3 deja `GET /programacion` ordenado por piso, sección y prioridad.

## Ajustes de integración detectados

- **Censo en el borrador:** B2 no tiene un gancho de «carga lista»; los censos se registran en `registro_censo` al abrir el borrador o el tablero de hoy (`sincronizar_censos`, idempotente). **Implementado**.
- **Visibilidad por permisos:** los textos clínicos se entregan solo con `programacion.cargar`, `peticiones.registrar` o `envios.confirmar` (Hotelería no los recibe); la ficha del paciente usa `peticiones.registrar`. Nunca se revisan nombres de rol. **Implementado**.
- **Rutas del frontend:** se agregaron solo líneas de P3 en `src/rutas/rutasPorRol.js` y `src/rutas/vistas.js` (autorizado); ninguna ruta existente cambió. **Implementado**.
- **Pantallas de B2 reutilizadas:** «Cargar archivos» e «Inconsistencias / comparación con el censo» se abren en las pantallas de B2 (`/nutricion/cargas/nueva`, `/nutricion/cargas/:id`) desde el tablero de Programación de hoy, sin duplicarlas. **Implementado**.
- **Entrada a Equivalencias y Prioridad:** la pantalla de Configuración es de P2 y no tiene esos accesos; se enlazan desde Programación de hoy (Prioridad solo con `prioridad.configurar`). **Implementado**.
- **Resultados en la misma pantalla:** Programación de hoy muestra el resultado de publicar/retirar como aviso en la pantalla, porque la prueba de accesibilidad de P1 la abre sin los proveedores de notificaciones y diálogos. **Implementado**.
- **CLI de semillas:** se registró el grupo `programacion` (`depende_de=("parametros",)`) en `sgda/semillas/__init__.py` (`_TODOS` y la importación) y en las `choices` de `sgda/semillas/__main__.py`, igual que P2 (autorizado). Corre con `python -m sgda.semillas --grupo programacion` o `--grupo todo`. **Implementado**.
- **TP-04:** se actualizó su estado en `docs/tareas-pendientes.md` con la tarea `marcar_versiones_definitivas` de P3. **Implementado**.
- **Extensiones para P4 y P5:** `registrarAccionDieta(Componente)` (exportado en `features/programacion`) monta botones de otros paquetes en Detalle de la dieta; cada componente recibe `dieta` y `rolBase`. **Implementado**.
- **Endurecimiento T0 y T1:** validación vía `parametros.servicio` de vigencia/categoría (`menu_dieta_id`) y franja activa de pacientes (`franja_id`) en equivalencias; reactivación/actualización con `FOR UPDATE` y auditoría en `guardar_equivalencia_desde_carga`; bloqueo `bloquear_criterios` al crear criterios; evaluación `AND` en `_aplica_por_edad` con ambos límites; búsqueda `contains` en `consulta_equivalencias`; y ajuste de rango `T1–T6` y reglas de T1 en la guía de P3. **Implementado**.
- **Endurecimiento micro-borde T1 + T2/T3:** desactivación de equivalencias con ítem vencido sin cambiar destino; caché de `LectorDinamica` aislado por sesión (`db.info`) en lugar de `self._contexto`; sincronización automática de censos pendientes en `censo_de_referencia`; inclusión de ítems vigentes de `menu_dieta` (`nombre` y `codigo`) en `diccionario_activo` con prioridad de equivalencias; tolerancia de puntuación común en `_palabras`; fallback `latin-1` y delimitador `;`/`,` en `_leer_csv`; conteo `camas_censo_faltantes` en `LectorDinamica.resumen`; y actualización de T2/T3 en la guía de P3. **Implementado**.
- **Endurecimiento T4 y T5:** orden de bloqueo `ORDEN_BLOQUEO` (`periodo` → `version_programacion` ascendente por `id` → `dieta_programada`) con `populate_existing=True` y `409 tarea_en_curso` en `cerrando` para `publicar_version`, `retirar_version` y `cancelar_dieta`; `fecha` pasada a `diccionario_activo` en `_armar_dietas`; gancho `enriquecedor_envios` más `numero_ingreso` y `dietas_reconocidas` (con `salud=True`) en `_dieta_salida`; `ficha_paciente` para pacientes dados de alta (`activo_en_censo: False`, ubicación en `None`); carga en lote de `buscar_pacientes` sin N+1; y actualización de T4/T5 en la guía de P3. **Implementado**.
- **Endurecimiento T6 y T7:** `crear_dieta_contingencia` valida periodo (`409 periodo_aprobado`/`tarea_en_curso`), soporta pacientes dados de alta (último `RegistroCenso` o `seccion_id`/`cama_id`) y guarda `fila_carga_id`; `reemplazar_dieta_por_peticion` bloquea `version` antes de `dieta_programada`; `patron_coincide` evalúa subcadena sin comodines; `resumen_nutricion` filtra cortes ya pasados; `EquivalenciasPage` omite selector en `derivacion`; `ProgramacionPage` condiciona publicar/retirar a `programacion.publicar` y oculta retirar si `definitiva`; `PrioridadPage` permite editar `nombre` y `patron_nombre` en criterios de sección; y actualización de §6/T7 en la guía de P3. **Implementado**.
- **Endurecimiento T8:** validación visible de motivo vacío/corto en `DialogoCancelar` (`intentado`) más secciones de `Envío` y `Peticiones extra` en `DetalleDietaPage`; selectores de `Piso` y `Sección` en `DietasDelDiaPage`; filtros de `Franja`, `Piso`, `Sección` y chip `Solo prioritarias` en `ConsultaDietas` respetando `filtrosFijos`; aviso de paciente dado de alta (`activo_en_censo === false`), filtro `Franja` y tabla de peticiones en `FichaPacientePage`. **Implementado**.

## Entregables por tarea

| Tarea | Entregable | Estado |
|---|---|---|
| T1 | Servicios, secciones, criterios de prioridad (orden, activación, asignación de secciones con `cambio_prioridad`) y equivalencias con separación líder/general (`test_s10`) | Implementado |
| T2 | Lector de censos de hospitalización y urgencias, totales de control, cero diagnósticos guardados (`test_s09`, `test_s11`, `test_s12`, `test_s18`) | Implementado |
| T3 | Lector de listas de Dinámica: combinaciones por mayor costo, NVO, varios registros, adicionales y onces por observación, comparación con el censo y guardar equivalencia al corregir (`test_s19`, `test_s21`, `test_s28` a `test_s37`) | Implementado |
| T4 | `GET /programacion/hoy`, borrador con diferencias, publicar, retirar, versiones tardías (nacen `definitiva`, publican `datos_tardios_incluidos` para P9 y no reemplazan secciones con envíos), tarea `marcar_versiones_definitivas` (TP-04) y verificador de corte para B2; concurrencia en publicar | Implementado |
| T5 | `GET /programacion` (incluye `corte`: desde cuándo puede enviar la cocina), historial y detalle de dietas, cancelación con `dietas.cancelar` (`test_s13`), pacientes, ficha y consumos; `EXPLAIN` verificado sobre los índices de `dieta_programada`; concurrencia en retirar y cancelar | Implementado |
| T6 | Servicios internos para P4/P5/P8, resumen de Inicio y semillas `python -m sgda.semillas.programacion` | Implementado |
| T7 | Programación de hoy (tablero por franja, borrador, publicar, retirar), Versiones publicadas, Versión publicada, Equivalencias de textos y Prioridad | Implementado |
| T8 | Dietas del piso (filtros prioritaria, con cambios, con extras), Detalle de la dieta, Historial de dietas (Nutrición, Enfermería, Hotelería) y Ficha del paciente con Historial de consumo; piezas reutilizables `ConsultaDietas`, `DetalleDieta`, `FichaPaciente`, `VersionPublicada` y los hooks de `api.js` exportados en `features/programacion` | Implementado |

## Pendiente fuera de P3

- Copiar al PR de `paquete/p3` a `main` el resultado de `test_explain_dietas_t5.py` (índices `fecha_franja_estado`, `seccion_fecha_franja`, `servicio_fecha` y `paciente_fecha`).

## Verificación

- Backend contra MySQL 8: suite completa en verde, incluidas las pruebas de concurrencia de publicar, retirar y cancelar (`pytest -m concurrencia`); `ruff` e `import-linter` (14 contratos, 0 rotos) limpios.
- Frontend: `features/programacion/__tests__` con Vitest + MSW + `axe` (pantallas nuevas auditadas a 1440 y 390 px), Nutrición general frente a líder, Nutrición con y sin `dietas.cancelar`, Enfermería y Hotelería sin datos clínicos; `npm run lint`, `npm test` y `npm run build` limpios.

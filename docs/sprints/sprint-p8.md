# Sprint P8 — Paquete P8 (Contingencia y datos del periodo)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.

## Objetivo

Construir el lector de formatos de contingencia (`PC-01`, `PC-02`, `PC-03`) registrado en B2, los endpoints de Datos del periodo y Trazabilidad del registro, y las pantallas de Hotelería: Datos del periodo (5 pestañas), Trazabilidad del registro y Cargar formato de contingencia (`PC-01`/`PC-03`). Nada de B1/B2/P3/P7 cambia de comportamiento.

## Decisiones (propuestas por defecto de la guía, sección 3)

- **D1 (columnas de las plantillas sintéticas):** encabezados normalizados (sin tildes ni puntuación) con alias por columna en `cierre/lector.py`; `PC-01` exige Historia clínica y Dieta, `PC-02` Sección y Hora de entrega, `PC-03` Documento. **Aprobado / Implementado**.
- **D2 (aplicar `PC-01`):** `programacion.servicio.crear_dieta_contingencia` por fila dentro de `LectorContingencia.aplicar`, en un `SAVEPOINT` por fila. **Aprobado / Implementado**.
- **7.1 (ruta de Datos del periodo):** se usan `GET /periodos/{id}/registros?fuente=` y `GET /periodos/{id}/registros/{fuente}/{registro_id}`; la pantalla se llama «Trazabilidad del registro» y no hay soportes PDF. **Implementado**.
- **7.2 (`PC-02`):** lo sube el contratista; la pantalla de Hotelería solo ofrece `PC-01` y `PC-03`. **Implementado**.

## Ajustes de integración detectados

- **Periodos mezclados (CL-02):** una carga no se puede rechazar entera desde `validar`; las filas de otro periodo, de uno `cerrando` o `aprobado`, o sin periodo, quedan con la observación `fuera_del_periodo` («Sube por separado…»). **Implementado**.
- **`PC-02` sin P5:** mientras P5 no estaba en `main`, el lector usaba el puerto `cierre/contingencia_envios.py`. **Superado** por la integración con P4 y P5 (ver abajo).
- **`cierre/api.py` mínimo:** P9 tiene su propio `cierre/api.py` y su `cierre/puertos.py`; P8 deja un `api.py` que solo agrega las rutas de `cierre/registros.py` con `router.routes.extend(...)` (con `include_router` las rutas no entran en las revisiones de `test_main.py`). Al juntar con P9 se conserva el `api.py` de P9 con esas dos líneas. **Implementado**.
- **Periodo por id:** `main` no tiene una consulta pública de un periodo por id; `cierre/registros.py` lo busca con `parametros.servicio.listar_periodos`. **Implementado**.
- **Origen de un registro (B2):** se agregó `cargas.servicio.cargas_de_origen` (solo lectura, líneas nuevas) para que la Trazabilidad muestre la carga, el archivo y la fila de origen (autorizado). **Implementado**.
- **Trazabilidad de una dieta (P3):** se agregó `programacion.servicio.trazabilidad_dieta` (fila de carga, cargas de la versión, versión y marca). **Implementado**.
- **Marcaciones (P7):** P7 no tiene detalle de una marcación; se ubica con `comidas_del_periodo_para_cruce` y `listar_marcaciones`. **Implementado**.
- **Peticiones y envíos:** mientras P4 y P5 no estaban en `main`, el backend los descubría por `importlib` y devolvía `disponible = false`. **Superado** por la integración con P4 y P5 (ver abajo); las pestañas del frontend se cambian en `p8/pestanas-p4-p5`.
- **`ConsultaDietas` (P3):** acepta `rango` (fechas limitadas al periodo) y `rutaDetalle` (enlace a la Trazabilidad). **Implementado**.
- **Cargar formato de contingencia:** la ruta `/hoteleria/archivos/contingencia` monta `CargarContingenciaHoteleriaPage` (P8) sobre `FormularioCarga` y `PanelRevisarCarga` de B2; a `FormularioCarga` se le agregó la prop opcional `alCambiarCampo` para calcular el subtítulo del periodo desde la fecha de servicio y avisar la carga tardía (`en_revision`) antes de subir (autorizado). **Implementado**.
- **Rutas del frontend:** solo líneas de P8 en `src/rutas/rutasPorRol.js` y `src/rutas/vistas.js` (autorizado). **Implementado**.
- **Índice de `features/cierre`:** P8 crea `features/cierre/index.js` con sus tres pantallas; P9 tiene el suyo en su rama. Al juntar se conservan las exportaciones de ambos. **Pendiente (al integrar P9)**.

## Integración con P4 y P5 (`p8/integracion-p4-p5`)

Con P4 (#43) y P5 (#44) ya en `main`, `paquete/p8` trae `main` fusionado y se quitan los puertos provisionales.

| Cambio | Estado |
|---|---|
| El lector llama directo a `envios.servicio` (`envio_registrado`, `crear_envio_contingencia`); se borra `cierre/contingencia_envios.py` | Implementado |
| `seccion_ya_enviada` (`PC-01`) mira el registro de envíos de P5 (`envio_registrado` sin paciente), no solo las dietas con `envio_id`: también cuenta una sección enviada solo con peticiones. Se quita `programacion.servicio.seccion_con_envios`, que quedó sin uso | Implementado |
| `aplicar` informa en `detalle` cuántas filas se omitieron y por qué (`omitidas_<código>` u `omitidas_con_observacion`), solo con conteos [LT 11.5] | Implementado |
| `cierre/registros.py` importa directo `peticiones.servicio` y `envios.servicio`; se quita la bandera `disponible` | Implementado |
| **Error corregido:** `peticiones.listar`/`detalle` son `@caso_de_uso` y chocaban con la lectura previa del periodo («A transaction is already begun»), lo que daba un 500. Ahora se llama a `cerrar_lectura(db)` antes [LT 7.2] | Implementado |
| Nuevo `peticiones.servicio.trazabilidad_peticion` (P4, solo lectura): fila de carga y envío de origen de una petición, que `GET /peticiones-extra/{id}` no expone | Implementado |
| Pruebas con P4 y P5 reales en lugar de dobles: envío de contingencia (`origen`, `tardio`, `fila_carga_id`, dieta marcada), `ya_registrado` real, motivo de filas omitidas, pestañas y trazabilidad de peticiones y envíos | Implementado |
| CL-02 (mezcla de periodos): observación `fuera_del_periodo` por fila; decidido como [DT P8-D1](../decisiones-tecnicas.md) y reflejado en [API 12.1](../api/mapa-api.md) y la guía | Aprobado / Implementado |

## Pestañas de P4 y P5 (`p8/pestanas-p4-p5`)

| Cambio | Estado |
|---|---|
| Las pestañas «Peticiones extra» y «Envíos del contratista» montan `ConsultaPeticiones` (P4, modo `rango`) y `ConsultaEnvios` (P5); se borra la tabla genérica `TablaRegistrosPeriodo` y el hook `useRegistrosPeriodo` [PLAN «Trabajo repetido»] | Implementado |
| `ConsultaPeticiones` y `ConsultaEnvios` aceptan la prop opcional `rango` (`{ desde, hasta }`): fechas iniciales, `min`/`max` y recorte al periodo; sin `rango` se comportan igual que antes | Implementado |
| La Trazabilidad enlaza al detalle real: `/hoteleria/peticiones/:id`, `/hoteleria/envios/:id` y «Ver detalle del envío» | Implementado |
| La prueba «muestra el periodo de hoy…» espera hasta 5 s la primera carga (fallaba de forma intermitente con la suite completa) | Implementado |

## Novedades en la trazabilidad (`p8/novedades-trazabilidad`)

| Cambio | Estado |
|---|---|
| Un envío muestra sus `envio_sin_confirmar`: `novedad` no tiene `envio_id`, así que se buscan por fecha, franja y sección (las claves de `LIMITE_ENVIO_PASADO` de P5). La consulta usa el índice `fecha_estado` | Implementado |
| Una marcación muestra las novedades de la comida que tiene enlazada (`diferencia_biometrico` va atada a `comida_medico_id`) | Implementado |
| Depende de que P9 guarde `franja_id` y `seccion_id` al crear `envio_sin_confirmar` desde `LIMITE_ENVIO_PASADO` | Pendiente (al integrar P9) |

## Archivos cargados de Hotelería (`p8/archivos-hoteleria`)

| Cambio | Estado |
|---|---|
| La tabla de cargas (B2, compartida) muestra el formato de la contingencia: «Contingencia · PC-01 Dietas» (`etiquetaTipoCarga`) | Implementado |
| «Cargar formato de contingencia» acepta `?periodo=<id>`, para llegar desde «Detalle del periodo» (P9) [API 12.1, paso 2]: muestra el periodo, avisa si la fecha es de otro y vuelve a `/hoteleria/periodos/<id>` | Implementado |
| Se borra `CargarContingenciaPage` de B2: desde P8 la ruta la sirve `CargarContingenciaHoteleriaPage` y ya no tenía uso | Implementado |
| P9 debe enlazar «Cargar formato de contingencia» de su detalle a `/hoteleria/archivos/contingencia?periodo=<id>` | Pendiente (al integrar P9) |
## Pendientes menores (`p8/pendientes-menores`)

| Cambio | Estado |
|---|---|
| El lector ya no arma un `UsuarioActual` falso (rol `hoteleria`, sin permisos) para P7: pasa solo el `id` de quien subió la carga (`SimpleNamespace`, igual que P5). La bitácora guarda el usuario real sin un rol inventado | Implementado |
| `cargas.servicio.cargas_de_origen` lee la fila con `repositorio.fila_por_id`, no con `db.get` desde el servicio [LT 5] | Implementado |
| Trazabilidad: «Origen» distingue Contingencia, Carga de archivo y Sistema. Antes una dieta de una lista de Dinámica salía como «Sistema» | Implementado |
| `PC-03` consulta las comidas del día una vez por fila (`comidas_del_periodo_para_cruce`). Aceptable para los tamaños del MVP; si los formatos reales son grandes, conviene que P7 exponga una consulta puntual | Pendiente (deuda conocida) |

## Correcciones de la revisión general (`p8/correcciones-revision`)

| Hallazgo | Corrección | Estado |
|---|---|---|
| `PC-03`: una comida repetida en el archivo podía quedar sin aplicar ninguna de sus dos copias (cada una veía a la otra como duplicada) | Solo una fila **anterior** cuenta como la otra copia | Implementado (`test_s17_pc03_comida_repetida_en_el_archivo_entra_una_vez`) |
| CSV de Excel en español (cp1252): perdía las tildes y no reconocía «Historia clínica» ni «Sección» | Se lee como UTF-8 y, si no lo es, como cp1252 (igual que los lectores de P3 y P7) | Implementado |
| `.xls`: la hora 00:00 se leía como la fecha 1899-12-31 | La fecha base de Excel se mira antes que «medianoche = fecha» | Implementado |
| «12:00 m.» y «14:00 hrs» no se reconocían como horas | Se quita el sufijo | Implementado |
| Pestañas: borrar una fecha mostraba registros de fuera del periodo (el dueño usa los últimos 15 días) | `fechaEnRango` (`src/fechas.js`) en las 5 consultas: una fecha vacía o fuera vuelve al periodo; `ConsultaMarcaciones` y `ConsultaComidasMedicos` aceptan `rango` | Implementado |
| La pestaña Marcaciones no llevaba a la Trazabilidad | `ConsultaMarcaciones` acepta `rutaDetalle` | Implementado |
| Enlaces a pantallas de P9 que aún no existen («Ver ajuste», volver a «Detalle del periodo») | `hayRutaHoteleria`: se enlazan solo cuando P9 registra su ruta | Implementado |
| `registros.py` consultaba `Novedad`, `Ajuste` y `AjusteDetalle` directamente | Las consultas pasan a `cierre/repositorio_registros.py` (archivo propio de P8, no choca con P9) | Implementado |
| Sin tope de días en `GET /periodos/{id}/registros` | `TOPE_DIAS` (93) como las consultas de los dueños [API 1.5] | Implementado |

## Hallazgo de la prueba end to end (`p8/franjas-por-formato`)

| Hallazgo | Corrección | Estado |
|---|---|---|
| Con las semillas, «Almuerzo» existe como franja de pacientes y como franja de médicos. Un `PC-03` con la columna «Franja = Almuerzo» tomaba la de pacientes y fallaba («Esa franja no es de médicos») | La columna «Franja» se resuelve primero entre las del tipo del formato (`APLICA_A_POR_SUBTIPO`: pacientes para `PC-01`/`PC-02`, médicos para `PC-03`) | Implementado (`test_s17_franja_con_el_mismo_nombre_para_pacientes_y_medicos`) |
| Una fila `fuera_del_periodo` seguía validándose (médico, menú, convenio) y sumaba errores bloqueantes que impedían aplicar las demás filas de la carga | Si una fila queda fuera del periodo solo lleva esa observación (se acepta con nota, [API 12.1]) | Implementado (`test_cl02_fila_fuera_del_periodo_no_bloquea_la_carga`) |

## Entregables por tarea

| Tarea | Entregable | Estado |
|---|---|---|
| T1 | `LectorContingencia` (`pc01`, `pc02`, `pc03`): lectura xlsx/xls/csv, encabezados por alias, `fuera_del_periodo`, `seccion_ya_enviada`, `ya_registrado`, aplicación por fila con los servicios de P3, P5 y P7 | Implementado |
| T2 | `GET /periodos/{id}/registros?fuente=` (5 fuentes, lista blanca de filtros, sin textos clínicos) y `GET /periodos/{id}/registros/{fuente}/{registro_id}` (carga y archivo de origen, versión, marca, envío, marcación, novedades y ajustes) | Implementado |
| T3 | Datos del periodo (`/hoteleria/periodo/datos`, `/hoteleria/periodos/:id/datos`), Trazabilidad del registro (`/hoteleria/periodos/:id/registros/:fuente/:registroId`) y Cargar formato de contingencia de Hotelería | Implementado |

## Pendiente fuera de P8

- **P9:** agregar las rutas de `cierre/registros.py` a su `cierre/api.py` y juntar `features/cierre/index.js`; enlazar Datos del periodo desde `DetallePeriodoPage`.
- **`npm run format:check`:** en `main` ya hay archivos de otros paquetes sin el formato de Prettier; los de P8 y P3 quedan formateados.

## Verificación

- Backend contra MySQL 8: suite completa en verde; `ruff` e `import-linter` (14 contratos, 0 rotos) limpios.
- Frontend: `features/cierre/datosPeriodo/__tests__` con Vitest + MSW + `axe` a 1440 y 390 px (5 pestañas, trazabilidad de registro del sistema y de contingencia, carga `PC-01`/`PC-03` sin `PC-02` ni PDF); `npm run lint`, `npm test` y `npm run build` limpios.

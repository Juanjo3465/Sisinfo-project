# Sprint P4 — Paquete P4 (Dietas del piso y peticiones extra)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.

Rama de trabajo única: `p4/t1-dominio` (sin commits hasta terminar todas las tareas). Cada tarea lista sus archivos para separarla después en commits.

## Objetivo

Construir el módulo `peticiones` (nivel 4): registro, edición, cancelación y consulta de peticiones extra (adicionales y dietas adicionales), servicios para P5/P8/P9, integración con `inicio` y pantallas de Enfermería, Nutrición y Contratista. Guía: [p4-peticiones-extra](../guias/paquetes/p4-peticiones-extra.md). Requisitos: RF-04, RNF-07, RNF-11.

## Decisiones acordadas

- **D1:** una petición «Ahora» se cancela mientras siga `registrada`; no se modifica. Regla única `dominio.puede_cancelar`. Supuesto **S-42**. **Aprobado / Implementado** (dominio).
- **D2:** dieta con `entrega_tipo = franja` ya empezada: `hora_entrega = max(inicio, ahora)` y se conserva la `franja_id` elegida aunque la entrega quede después de su fin; `editable_hasta` vacío si no hay margen. Adicionales exigen franja no empezada (400). Toda consulta por franja filtra por `franja_id`, no por rango de `hora_entrega`. **Aprobado / Implementado** (dominio y repositorio; falta sumar `peticiones_pendientes_de_envio` a la prueba en T5).
- **D3:** `POST /peticiones-extra/{id}/vista` exige `envios.confirmar`. **Aprobado / Pendiente** (T4).
- **D4:** una dieta sin efectos se registra sin 409 `requiere_confirmacion`. **Aprobado / Implementado** (dominio).
- **D5:** Nada vía oral (`sin_servicio`) no se pide como petición (400). **Aprobado / Implementado** (dominio).
- **D6:** `confirmar(extra)` en `useAccionConConfirmacion`: PR separado a F1 con su prueba. **Aprobado / Pendiente** (T7).
- **D7:** columnas `modificada_en` / `modificada_por` en `peticion_extra`; migración en PR separado revisado por B1. **Aprobado / Pendiente** (T4).
- **Adicionales por franja (S-43, provisional):** un adicional vigente se ofrece en cualquier franja; `dominio.adicional_se_ofrece_en` devuelve verdadero. **Aprobado (provisional) / Implementado**. Falta que el hospital confirme si los adicionales se restringen por franja.
- **`dieta_ya_enviada`:** la calcula `peticiones.dominio`, no se toma de P3. Cuentan `enviada` y `no_entregada`; `no_elaborada` no cuenta (no se preparó ni se envió) [API 8], [SUP S-30]. **Aprobado / Implementado** (dominio).
- **P3:** no se fusiona `paquete/p3`. `peticiones/puertos.py` define un `Protocol` con las firmas de `origin/paquete/p3` (f70606b) y los dobles se usan solo en pruebas. El flujo de dieta no se da por terminado hasta probarlo contra P3 real en MySQL. **Aprobado**.
- **Periodo `cerrando`:** 409 `tarea_en_curso` según [API 1.10] (se corrigieron CL-17 y §8 de la guía). **Implementado**.

## Tareas

### T0 · Preparación — Implementado

- Lectura de la guía, los READMEs, [LT 14] y [API 8]; decisiones D1–D7 acordadas.
- **Archivos:** `docs/guias/paquetes/p4-peticiones-extra.md` (CL-17 y §8: `tarea_en_curso`).

### T1 · Reglas puras de dominio — Implementado (pendiente revisión)

- `dominio.py`: franjas del día desde `parametros.obtener_franjas_del_dia` (instantes UTC, `[inicio, fin)` cubriendo el día completo), resolución de entrega y franja, producto y cantidad, ventana de dietas, `editable_hasta`, modificar/cancelar, alcance S-20, umbral S-14 y efectos del cambio de dieta (formato unificado `dietas_reemplazadas`, §7.6).
- **Archivos:**
  - `backend/sgda/modulos/peticiones/dominio.py` (nuevo)
  - `backend/pruebas/modulos/peticiones/test_dominio.py` (nuevo)
  - `docs/supuestos-por-confirmar.md` (S-42)

### T2 · Registro (`POST /peticiones-extra`) — Implementado (adicionales y, desde la integración con P3, dietas)

- `esquemas.py`: `PeticionNueva` (`extra="forbid"`, `hora_entrega` con zona obligatoria), `PeticionSalida` con la forma de [API 8] y `FiltrosPeticiones(FiltrosBase, RangoFechas)` con lista blanca (se usa en T4).
- `dominio.py`: `validar_datos_de_entrega` (400 con el campo exacto), S-43 en `adicional_se_ofrece_en` y la decisión sobre `dieta_ya_enviada` documentada.
- `puertos.py`: `Protocol` de P3 (`ubicacion_actual`, `prioridad_de`, `pacientes_que_coinciden`, `obtener_version_definitiva`, `obtener_dieta_para_peticion`, `reemplazar_dieta_por_peticion`) y `programacion()`, con import perezoso del servicio real.
- `repositorio.py`: `agregar` con punto de guardado (`PeticionDuplicada` según `clave_unica` / `clave_cambio_dieta`), `peticiones_activas_paciente_franja` (con `FOR UPDATE` opcional), `productos_distintos` (S-14: sin dietas ni canceladas), `activa_del_mismo_producto` / `activa_de_dieta` para el 409.
- `servicio.registrar` (`@caso_de_uso`): permiso → ubicación (P3) → fecha local, franjas y periodo `FOR SHARE` → producto vigente → reglas → inserción → bitácora y evento `peticion_registrada` (solo IDs) → `novedad_creada`. El 409 `ya_existe` dice quién la registró y a qué hora (Bogotá).
- `api.py`: `POST /peticiones-extra` con `@con_idempotencia`.
- **Archivos:**
  - `backend/sgda/modulos/peticiones/esquemas.py` (nuevo)
  - `backend/sgda/modulos/peticiones/puertos.py` (nuevo)
  - `backend/sgda/modulos/peticiones/repositorio.py` (nuevo)
  - `backend/sgda/modulos/peticiones/servicio.py` (nuevo)
  - `backend/sgda/modulos/peticiones/api.py` (nuevo)
  - `backend/sgda/modulos/peticiones/dominio.py` (S-43, `validar_datos_de_entrega`, nota sobre `dieta_ya_enviada`)
  - `backend/pruebas/modulos/peticiones/conftest.py` (nuevo)
  - `backend/pruebas/modulos/peticiones/test_registro_t2.py` (nuevo)
  - `backend/pruebas/modulos/peticiones/test_dominio.py` (S-43 reemplaza «adicional no ofrecido»; `no_elaborada`; coherencia de entrega)
  - `docs/supuestos-por-confirmar.md` (S-43)
  - `docs/guias/paquetes/p4-peticiones-extra.md` (§7.7 y §7.8)

### Arranque sin P3 (tras T2) — Implementado

- `crear_app()` arranca sin `programacion.servicio` (verificado): el import de P3 es perezoso. Sin P3, `puertos.programacion()` lanza `ProgramacionNoDisponible`, un 503 `servicio_no_disponible` con un mensaje claro, en vez de un 500 por `ModuleNotFoundError`.
- **Archivos:** `backend/sgda/modulos/peticiones/puertos.py`.

### D7 · Columnas `modificada_en` / `modificada_por` — Implementado (para PR aparte a B1)

- Migración `132f1cbdf436` (sobre `a7b1c2d3e4f5`, una sola cabeza; el id original `e5f8c4d6a032` chocaba con `convenios_festivo_activo` de P6) y columnas en el modelo. `pruebas/test_migracion.py`: 5 en verde.
- **Archivos (separar en su propio commit/PR):**
  - `backend/migraciones/versions/20261207_1000_peticiones_modificada.py` (nuevo)
  - `backend/sgda/modulos/peticiones/modelos.py` (2 columnas)

### T3 · Edición y cancelación — Implementado

- `PATCH /peticiones-extra/{id}` (`peticiones.registrar`, `version` obligatoria) y `POST /peticiones-extra/{id}/cancelar` (`peticiones.cancelar`, `@con_idempotencia`).
- Patrón de bloqueo: fecha sin bloqueo → periodo(s) `FOR SHARE` en orden de fecha (la de origen y, si cambia, la de destino) → fila `FOR UPDATE` → revalidar la fecha.
- **Orden de validación en PATCH: estado antes que versión.** Con la fila ya bloqueada, primero se valida el estado (`ya_enviado`, `operacion_no_permitida`, `edicion_vencida`) y después la `version` (`cambio_concurrente`).
  - Motivo: `marcar_enviadas` (P5) también sube la `version`. Si la edición pierde la carrera con el envío, comparar primero la versión respondería «cambió, recarga», cuando lo cierto es «ya se envió; no se edita».
  - Lo detectó `test_patch_y_envio_a_la_vez_nunca_queda_modificada_tras_enviarse`, y lo cubren también las pruebas CL-14 de T3.
- CL-13: un adicional recalcula fecha, franja y `editable_hasta`, y la edición se guarda aunque quede sin margen; una dieta no cambia de franja (400); un choque en la franja nueva da 409 `ya_existe`.
- Los cambios se aplican dentro del punto de guardado (`repositorio.guardar(db, peticion, cambios)`): `begin_nested()` hace flush de lo pendiente antes del SAVEPOINT.
- Sin cambios reales no se escribe nada. Bitácora `modificar` y `cancelar` (solo diferencias); eventos `peticion_modificada` (con `franja_anterior_id`; core no admite `fecha_anterior`) y `peticion_cancelada`.
- **Archivos:**
  - `backend/sgda/modulos/peticiones/servicio.py` (`modificar`, `cancelar`, `_bloquear_con_periodo`, armado de respuestas)
  - `backend/sgda/modulos/peticiones/repositorio.py` (`fecha_de`, `guardar`)
  - `backend/sgda/modulos/peticiones/esquemas.py` (`PeticionEditar`)
  - `backend/sgda/modulos/peticiones/api.py` (PATCH y cancelar)
  - `backend/pruebas/modulos/peticiones/ayudas.py` (nuevo; ayudas sin tocar `conftest.py`)
  - `backend/pruebas/modulos/peticiones/test_edicion_cancelacion_t3.py` (nuevo; 45 en verde)

### T4 · Consultas y vista — Implementado

- `GET /peticiones-extra`: lista blanca de filtros (400 `filtro_no_permitido`), rango con tope (400 `rango_invalido`), orden `fecha DESC, id DESC` y paginación. `q` busca pacientes con P3. Los nombres de usuarios se resuelven en lote; los de producto y franja se leen de P2.
- `GET /peticiones-extra/{id}`: detalle con seguimiento (`registrada`, `modificada` por D7, `vista_por_cocina`, `enviada` sin instante, `cancelada` y marcas).
- `POST /peticiones-extra/{id}/vista` (D3 `envios.confirmar`): bloquea la fila y conserva el primer instante (CL-18). Bitácora `marcar_vista`.
- EXPLAIN con la tabla casi vacía: el filtro por piso usa `servicio_fecha`. Los de franja+estado y paciente listan `fecha_franja_estado` y `paciente_fecha_franja` como posibles, pero el optimizador eligió otro índice por el volumen. Hay que repetirlo con datos de volumen.
- **Archivos:**
  - `backend/sgda/modulos/peticiones/servicio.py` (`listar`, `detalle`, `marcar_vista`)
  - `backend/sgda/modulos/peticiones/repositorio.py` (`consulta_lista`)
  - `backend/sgda/modulos/peticiones/esquemas.py` (`Hito`, `PeticionDetalle`; nombres de referencia opcionales)
  - `backend/sgda/modulos/peticiones/api.py` (GET lista, GET detalle, vista)
  - `backend/pruebas/modulos/peticiones/test_consultas_t4.py` (nuevo; en verde)

### T5 · Servicios para P5/P9, Inicio y concurrencia — Implementado (lo que dependía de P3, en «Integración con P3 real»)

- Hecho: `marcar_enviadas` (todo o nada, `FOR UPDATE` en orden de id), `marcar_entrega` (`no_elaborada` desde registrada, `no_entregada` desde enviada, con justificación), `cancelar_por_novedad` (motivo `novedad`) y `peticiones_pendientes_de_envio` (por `franja_id`, prioridad y hora; añadida a la prueba de D2).
- Hecho: `resumen.py` registra el resumen de `enfermeria` en `/panel` y los avisos de `contratista` en `/notificaciones` (nuevas sin ver, modificadas y canceladas, sin datos personales). Probado de punta a punta.
- Concurrencia (`dos_peticiones_a_la_vez`): POST duplicado (201 + 409 `ya_existe`) y PATCH contra `marcar_enviadas` (nunca queda modificada después de enviarse). En verde. El supuesto cuelgue era la creación del esquema de la sesión (`_esquema_sesion`, más de 60 s, visto en el volcado de `faulthandler`), no un bloqueo. Se movió el login antes de la barrera. Pendiente para B1: `ejecutar_en_paralelo` espera sin límite en `shutdown(wait=True)` si un hilo se cuelga, lo que tapa su timeout de 15 s.
- Fuera (dependen del flujo de dieta o de P3 real): `crear_peticion_contingencia` (formato PC-01 sin ver, S-17, y trae dietas), ganchos de lectura de P3 (`registrar_enriquecedor_peticiones`, `registrar_proveedor_consumos_peticiones`), semillas `peticiones` (dependen del grupo `programacion`) y concurrencia del doble cambio de dieta.
- **Archivos:**
  - `backend/sgda/modulos/peticiones/servicio.py` (servicios públicos)
  - `backend/sgda/modulos/peticiones/repositorio.py` (`bloquear_varias`, `pendientes_de_envio`, `contar_por_estado`, `novedades_para_cocina`)
  - `backend/sgda/modulos/peticiones/dominio.py` (`validar_puede_enviarse`, `validar_cancelacion_por_novedad`, `validar_marca_entrega`)
  - `backend/sgda/modulos/peticiones/resumen.py` (nuevo)
  - `backend/pruebas/modulos/peticiones/test_servicios_t5.py` (nuevo)
  - `backend/pruebas/modulos/peticiones/test_registro_t2.py` (D2 con `peticiones_pendientes_de_envio`)

### Integración con `main` (P6 y P7) — Implementado

- Supuestos de P4 renumerados para no chocar con P7: «Ahora» se cancela pasa de S-40 a **S-42**, y adicionales en toda franja (provisional) pasa de S-41 a **S-43**. Cambiaron las pruebas `test_s42_…` y `test_s43_…`, `dominio.py`, `servicio.py`, la guía y este registro. El conflicto de `docs/supuestos-por-confirmar.md` se resolvió dejando intactas S-40 y S-41 de P7.
- D7: el id de revisión `e5f8c4d6a032` chocaba con `convenios_festivo_activo` (P6). Ahora es `132f1cbdf436`, sobre `a7b1c2d3e4f5`, con una sola cabeza. `test_migracion`: 5 en verde.

### T6 · Frontend: cliente API, `ConsultaPeticiones` y `PeticionesExtraPage` — Implementado

- `api.js`: `usePeticiones`, `usePeticion`, `useRegistrarPeticion` (compatible con `useAccionConConfirmacion`), `useEditarPeticion`, `useCancelarPeticion` y `useMarcarPeticionVista`, con claves `['peticiones', …]`. Invalidan `['peticiones']`, `['programacion']` e `['inicio']`. `useServiciosFiltro` lee `GET /servicios` (P3) con la clave `['programacion','servicios']`.
- `ConsultaPeticiones`: modo `dia` o `rango`; filtros de fecha, franja, piso, sección, estado, tipo y búsqueda `q`; `Tabla` con su vista móvil (`FilaLista`); estados de consulta con `useEstadoDeConsulta`. Se guardan en `preferencias.js` solo franja, piso, sección, estado y tipo. La búsqueda y las fechas **no** se guardan, por posibles datos personales. Tiene botón «Restablecer filtros».
- `PeticionesExtraPage`: horario Oculto, sin migas, «Nueva petición extra» solo con `peticiones.registrar`.
- `simulacion.js`: MSW con estado propio por llamada. Reproduce la lista blanca de filtros, el orden estado→versión, `requiere_confirmacion` para dietas, la vista idempotente y los 404.
- Base antes de tocar código: `lint` y `build` en verde, 128 pruebas. `format:check` ya fallaba en 23 archivos de `main` que no son de P4.
- Tras T6: `lint` sin avisos, 140 pruebas (12 nuevas) y `build` en verde.
- **Archivos:**
  - `frontend/src/features/peticiones/api.js` (nuevo)
  - `frontend/src/features/peticiones/simulacion.js` (nuevo)
  - `frontend/src/features/peticiones/ConsultaPeticiones.jsx` (nuevo)
  - `frontend/src/features/peticiones/PeticionesExtraPage.jsx` (nuevo)
  - `frontend/src/features/peticiones/Peticiones.module.css` (nuevo)
  - `frontend/src/features/peticiones/index.js` (nuevo)
  - `frontend/src/features/peticiones/__tests__/peticiones-t6.test.jsx` (nuevo)
- **Pendiente (T6):**
  - Registrar la vista en `rutas/vistas.js` (T8).
  - Detalles que solo están en Figma: columnas, textos de estado y vacío, vista móvil.
  - Variante de `EstadoComida` para los estados de una petición (F1).
  - Permiso `peticiones.crear` en las semillas de F1, en vez de `peticiones.registrar`.
  - Simulación MSW en el navegador (`pruebas/navegador.js` es de F1).

### Integración con P3 real y flujo de dieta (T2 parte 2, resto de T5) — Implementado (2026-12-08)

- **`main` traído** (`d92abb0`, PR #41 de P3) con `merge --ff-only`, sin conflictos. Una sola cabeza de Alembic (`132f1cbdf436`, D7 sigue colgada de `a7b1c2d3e4f5`). `lint-imports`: 14 contratos en verde.
- **P3 fusionado = `dbdea1c`:** ninguna de las 6 firmas cambió. No hay lectura de pacientes en lote.
- **Sin dobles de P3:**
  - `puertos.programacion()` devuelve `programacion.servicio` (import directo; se quitan el 503 y el import perezoso).
  - `pruebas/modulos/peticiones/conftest.py` arma un censo real con `Carga` + `FilaCarga` + `registrar_fila_censo` (dos pacientes sintéticos en 12S, camas 122701 y 122702).
  - `entorno.programar_dieta(...)` pone una versión vigente con sus dietas y observaciones en las tablas de P3.
  - Se renombró `paciente_sin_cama_id` → `paciente_sin_prioridad_id`: con P3 real toda fila del censo trae cama.
- **Campos que antes salían `null`:** `servicio.nombre`, `seccion.codigo`/`nombre` y `prioridad.criterio` salen ahora de `listar_servicios` y `listar_criterios` de P3 (dos lecturas por respuesta, sin N+1). Siguen en `null`, fuera del POST, `paciente.nombre`, `historia_clinica` y `cama.codigo`.
- **Flujo de dieta en `servicio.registrar`** — Implementado:
  - Orden: periodo `FOR SHARE` → `obtener_dieta_para_peticion` (bloquea versión y dietas) → peticiones de la franja `FOR UPDATE` → efectos en el dominio → inserción → `reemplazar_dieta_por_peticion` → cancelación de las demás peticiones de la franja (`motivo_cancelacion = cambio_de_dieta`, con bitácora y evento) en la misma transacción.
  - Los nombres salen de `parametros.obtener_items_por_ids`.
  - `dieta_ya_enviada` lo calcula `dominio.py` (`enviada`/`no_entregada`; no cuenta `no_elaborada`).
  - Con `confirmar: true` se vuelve a bloquear y validar todo (CL-10).
  - El evento lleva `cambio_dieta_enviada`.
  - Las franjas del ítem salen de `parametros.obtener_menu_dieta(...)["franjas"]` hasta que se fusione `franjas_de_item` (P2).
  - Se retiró la guarda 409 `operacion_no_permitida`.
- **T5 completado:**
  - `consumos_de_paciente`, registrado en P3 como `proveedor_consumos_peticiones` desde `resumen.registrar()`.
  - `peticiones_por_dieta(db, {dieta_id: (paciente_id, fecha, franja_id)})`, listo pero **sin registrar** (ver Pendiente).
  - `crear_peticion_contingencia` (solo adicionales; admite periodo abierto o en revisión).
  - Semillas `sgda/semillas/peticiones.py` (idempotentes, no siembran en producción).
  - Concurrencia del doble cambio de dieta.
- **Resultado:** `pytest pruebas/modulos/peticiones` → 266 en verde (7 min 18 s); `ruff` y `lint-imports` en verde; una sola cabeza. Suite completa del backend: Pendiente (antes del PR).
- **PR a P2 (`franjas_de_item`)** aplicado sobre `d92abb0` en `../Sisinfo-project-p2-franjas`, sin conflictos y sin commit. Su prueba (`test_franjas_de_item.py`, 1 prueba) y `lint-imports` pasan.
- Archivos:
  - `backend/sgda/modulos/peticiones/{servicio,dominio,repositorio,puertos,resumen}.py`
  - `backend/sgda/semillas/{peticiones,__init__}.py`
  - `backend/pruebas/modulos/peticiones/{conftest,test_registro_t2,test_consultas_t4,test_servicios_t5}.py`
  - Nuevos: `test_dieta_t2.py` y `test_ganchos_contingencia_t5.py`.

### T7 · Frontend: `NuevaPeticionExtraPage` y flujo `409 requiere_confirmacion` — Implementado (dieta provisional con MSW)

- Paciente:
  - Se busca con `GET /pacientes?q=` (P3) desde 2 caracteres y se elige en una `OpcionLista`.
  - Desde DetalleDieta llega preseleccionado en el **estado de navegación**, no en la URL.
- Producto o cambio:
  - Sale de `GET /menus-dietas` (`useMenusDietas` de P2) en dos grupos: adicionales (S-43) y cambio de dieta.
  - Las dietas se filtran por las `franjas` del ítem cuando la franja de entrega ya se conoce.
- Cantidad: tope `cantidad_maxima`; fija en 1 para dietas.
- Entrega: Ahora, En una franja (`GET /franjas`) o A una hora, enviada con zona `-05:00`.
- D2: para dietas, «Ahora» se deshabilita y se explica cuando el instante cae en una franja intermedia. Las franjas que se ofrecen siguen D2: para un adicional, las que no han empezado; para una dieta, las normales que no han terminado.
- Errores: `erroresDeCampo` enfoca el primer campo con error en un 400. Los 409 (`antes_del_corte`, `fuera_de_ventana`, `ya_existe`) se muestran sin perder lo escrito.
- `SalirSinGuardar` protege la salida con cambios. Al registrar, se notifica (con aviso de `novedad_creada`) y se vuelve con `resaltadoId`.
- `useAccionConConfirmacion`:
  - El 409 `requiere_confirmacion` abre el `DialogoConfirmacion` con el contrato unificado: `dietas_reemplazadas` (S-30, dos registros), `observaciones_canceladas`, `peticiones_canceladas` y `dieta_ya_enviada`.
  - «Sí, registrar» reenvía con `confirmar: true` y la misma clave de idempotencia.
- **D6 temporal (sin tocar `ayudas.js`):**
  - La justificación va en el formulario principal (visible para dietas).
  - `ejecutar` la lee del estado actual: `confirmar()` se recrea en cada render.
  - Si llega `dieta_ya_enviada` sin justificación, el 409 se convierte en un error de campo 400 enfocado; el usuario la escribe y vuelve a registrar.
  - **Cambio propuesto a F1:** `confirmar(extra = {})` en `useAccionConConfirmacion`, que llame `ejecutar({ ...ultimoArgumento, ...extra }, { claveIdempotencia: clave, confirmar: true })`. Con su prueba en `src/api/__tests__`. Así el campo podría ir dentro del diálogo.
- **Provisional:** todo lo de dieta se prueba solo con MSW (`EFECTOS_DIETA_MOCK`) hasta integrar P3 real en el backend.
- Verificación: `lint` limpio, 154 pruebas (14 nuevas) y `build` en verde.
- **Archivos:**
  - `frontend/src/features/peticiones/NuevaPeticionExtraPage.jsx` (nuevo)
  - `frontend/src/features/peticiones/entrega.js` (nuevo)
  - `frontend/src/features/peticiones/__tests__/peticiones-t7.test.jsx` (nuevo)
  - `frontend/src/features/peticiones/api.js` (`usePacientesBusqueda`)
  - `frontend/src/features/peticiones/simulacion.js` (catálogo, pacientes, efectos S-30, `novedad_creada`)
  - `frontend/src/features/peticiones/Peticiones.module.css`
  - `frontend/src/features/peticiones/index.js`

### Ajustes antes de T8 — Implementado (2026-12-08)

- `backend/pruebas/conftest.py` (global) **sin cambios**: el censo sintético y `programar_dieta` ya vivían en `pruebas/modulos/peticiones/conftest.py`.
- Mocks MSW (`frontend/src/features/peticiones/simulacion.js`):
  - Errores con la forma real `{codigo, mensaje, campos, efectos?}`.
  - Textos reales del backend en `MENSAJES_API`.
  - `FRANJAS_MOCK` con `ventana_dietas_hasta`.
  - Simulación de `antes_del_corte` y `fuera_de_ventana` (con `ahora` fijo) y de `cambio_dieta_repetido`.
  - Al confirmar una dieta se cancelan las peticiones de `efectos`.
  - El seguimiento sigue a `servicio._seguimiento` (con `modificada`, D7).
  - El PATCH guarda `modificada_en` y `modificada_por`.
  - `EFECTOS_DIETA_MOCK` ya tenía la forma real (`{id, producto}`).
- `crear_peticion_contingencia(..., usuario=None)`: con usuario escribe la fila `crear` en la bitácora; sin usuario, no. Pruebas en `test_ganchos_contingencia_t5.py`.
- [API 8]: el ejemplo del 409 `requiere_confirmacion` pasa a `dietas_reemplazadas` (lista con `registro`) y `dieta_ya_enviada`, con las notas de S-30 y CL-10. **Implementado**.

### T8 · Frontend: detalle, edición, cancelación, rutas e integración con P3 — Implementado (2026-12-08)

- `DetallePeticionExtraPage.jsx`:
  - `EstadoComida`, `ParesClaveValor` (paciente y petición), fechas con `formato.js` y seguimiento (registrada, modificada con quién según D7, vista en cocina, enviada, cancelada con motivo, marcas).
  - «Editar» (formulario en línea: cantidad y entrega) solo si sigue en plazo y no es «Ahora».
  - «Cancelar petición» con `DialogoConfirmacion` («Sí, cancelar» / «Cancelar»).
  - Los 409 `edicion_vencida`, `ya_enviado`, `operacion_no_permitida` y `cambio_concurrente` se muestran en un aviso y el detalle se recarga.
  - Contratista (`envios.confirmar`): `POST /vista` una sola vez por petición (`useRef`, probado en StrictMode).
- `HistorialPeticionesExtraPage.jsx` (rango de fechas, migas).
- `AccionNuevaPeticionDieta.jsx`: se registra en el slot `registrarAccionDieta` de P3 desde `index.js`. El paciente viaja en el estado de navegación.
- Rutas en `src/rutas/rutasPorRol.js`, `vistas.js` y `README.md`:
  - Nutrición y Enfermería: lista, `nueva` (`peticiones.registrar`), `:id` (`peticiones.consultar`) e historial.
  - `/contratista/peticiones/:id`.
  - `/hoteleria/peticiones/:id` e historial.
- Pruebas: `__tests__/peticiones-t8.test.jsx` (22) para los cuatro roles, incluido que Enfermería y Hotelería no disparan `/vista`; axe a 1440 y 390 px. En T7 se cambiaron los 409 simulados por los textos y las simulaciones reales.
- Resultado:
  - `npm run lint` en verde.
  - `prettier --check` en verde en los archivos tocados. El `format:check` global falla en 28 archivos ajenos a P4 que ya fallaban.
  - `npm test`: 29 archivos y 229 pruebas en verde.
  - `npm run build` en verde (solo el aviso de un chunk de más de 500 kB).

### Endurecimiento T0–T2 — Implementado (2026-12-08)

Rama `p4/endurecimiento-t0-t2` (sacada de `paquete/p4`). Hallazgos revisados contra el código real:

- **F1/G1/M1 · cancelar una petición de dieta → `409 operacion_no_permitida`:** cancelar una dieta reemplazada dejaría al paciente sin dieta activa en la franja, y S-13 (que es otro caso, en P3) no lo define. Regla provisional encapsulada en `dominio.validar_puede_cancelar` (campo `EstadoPeticion.es_dieta`), ajustable en una línea cuando el cliente decida. Pruebas `test_s44_…` en `test_dominio.py` (dominio) y `test_edicion_cancelacion_t3.py` (integración, 409 + dieta sigue `registrada`). Supuesto nuevo registrado en [supuestos-por-confirmar.md](../supuestos-por-confirmar.md) (S-44).
- **F2 · orden de bloqueo en `registrar`:** confirmado que `programacion.ubicacion_actual` es lectura sin bloqueo (SELECT del último censo, sin `FOR SHARE/UPDATE`); leerla antes del periodo no invierte `ORDEN_BLOQUEO` ni arriesga deadlock. Comentario aclaratorio en `servicio.registrar`. Sin cambio de comportamiento.
- **H1/M4 · contrato `parametros.franjas_de_item`:** nuevo servicio público de P2 (franjas normales del ítem, vacío para adicionales y «Nada vía oral»), sustituye el atajo `obtener_menu_dieta(...)["franjas"]` en `peticiones._comun._producto_para_registrar`. Documentado en la guía de P2 §6.
- **H2/G2 · CL-06 vs S-43:** se mantiene el comportamiento permisivo (S-43 gana por orden de autoridad SUP > API); `test_s43_…` ya lo fijaba y se añadió `test_cl06_adicional_en_franja_normal_no_ofrecida_responde_400` como **interruptor** en `skip` documentado para el día que el hospital confirme la restricción por franja.
- **H3 · firma de `validar_alcance_rol`:** se conserva `rol_base: str` (no `usuario`) para que `dominio.py` siga puro; divergencia y parámetros reservados documentados en el docstring.
- **G3 · guías:** corregido en [p4-peticiones-extra.md](../guias/paquetes/p4-peticiones-extra.md) §1.3 y [p2-parametros-y-periodos.md](../guias/paquetes/p2-parametros-y-periodos.md) §6 que `obtener_item` **no** trae las franjas del ítem.
- **M2 · partición de `servicio.py`:** 936 → 596 líneas, extrayendo `peticiones/_comun.py` (helpers de bajo nivel, sin reloj) y `peticiones/_respuestas.py` (armado de respuestas y consumos). Partición por *concern*, no por subtarea, para no romper la inyección del reloj de pruebas (`monkeypatch` sobre el único módulo `peticiones.servicio.ahora_utc`).
- **M3 · higiene:** trabajo en rama por tramo `p4/endurecimiento-t0-t2`; la migración D7 (`1722ef7`) ya es un commit aislado (migración + 3 líneas en `modelos.py`), separable como PR de propiedad de **B1**.
- **Verificación:** `ruff check`/`ruff format` en verde; `lint-imports` 14 contratos KEPT, 0 rotos; **374 passed, 1 skipped** (interruptor CL-06) de `pruebas/modulos/peticiones/` + `pruebas/modulos/parametros/` contra MySQL 8 (7 min).

### Endurecimiento T3–T4 — Implementado (2026-12-08)

Rama `p4/endurecimiento-t3-t4` (sacada de `paquete/p4` tras fusionar T0–T2).

- **F-a · `puede_cancelar` no revisaba `es_dieta`:** la regla única de cancelación (D1) ahora bloquea las dietas en `dominio.puede_cancelar` (devuelve `False`); `validar_puede_cancelar` conserva el 409 `operacion_no_permitida` (S-44) poniéndolo antes del chequeo de vencimiento. `test_s44` de dominio cubre ambas.
- **F-b/G-b · `POST /vista` ya no exige periodo abierto:** marcar vista es un acuse de cocina, no una edición; `marcar_vista` bloquea solo la fila (`_bloquear_fila`) en vez de `_bloquear_con_periodo`. CL-17 solo cubre `POST`/`PATCH`/cancelar. Prueba `test_fb_vista_no_exige_periodo_abierto` (`en_revision` y `aprobado` → 200). Guía P4 (CL-17 y T4) aclarada.
- **F-c/M-a · EXPLAIN:** el test solo miraba `possible_keys`. Con volumen real (`insertar_volumen`, 200 filas) se añade `test_explain_franja_estado_usa_un_indice_con_volumen` que verifica que el plan **usa** un índice (`key` no nulo) y **no** hace table scan (`type != 'ALL'`); los de `possible_keys` ahora corren con volumen. No se fija un índice concreto: con todo el volumen `cancelada`, MySQL puede preferir el índice FK de `franja_id` al compuesto `fecha_franja_estado` (uso legítimo de índice); el compuesto se comprueba como candidato.
- **H-a · test de `franjas_de_item`:** `test_franjas_de_item_dieta_y_adicional` en `pruebas/modulos/parametros/test_catalogo_t3.py` (dieta → sus franjas; adicional → `[]`). El cambio de P2 se mantiene en esta integración por decisión del supervisor (no se mueve a un PR aparte de P2).
- **H-d · revalidar la ventana al editar una dieta:** `modificar` llama `validar_ventana_dieta` cuando `es_dieta=True` y cambia la entrega. Prueba `test_hd_editar_la_entrega_de_una_dieta_revalida_la_ventana` (editar en la misma franja tras fin+ventana → 409 `fuera_de_ventana`; requiere `editable_hasta` holgada porque en el flujo normal esa validación queda cubierta antes por `editable_hasta`).
- **G-a · orden de validación en T3:** la guía ahora refleja que `PATCH` valida el estado (`validar_puede_modificar`) **antes** que la `version`, para dar el 409 específico en vez de un `cambio_concurrente` genérico.
- **Pendientes (dependen de otros paquetes, sin acción en P4):** **H-b** 409 `ya_enviado` sin quién/hora (lo expone P5); **H-c** búsqueda `q` por nombre de producto (falta lectura pública en P2); **H-e** D6 del frontend (PR a F1, tramo T7); **M-b** pedidos de lectura a P3 (`resumen_pacientes`, `codigos_de_camas`, `claves_de_dietas`); **M-c** enviar a B1 el arreglo del helper de concurrencia (`ejecutar_en_paralelo`). Todos ya registrados en «Pendiente» más abajo.
- **Verificación:** `ruff check`/`ruff format` en verde; **379 passed, 1 skipped** (interruptor CL-06) de `pruebas/modulos/peticiones/` + `pruebas/modulos/parametros/` contra MySQL 8 (~9 min).

### Endurecimiento dependencias — Implementado (2026-12-08)

Rama `p4/endurecimiento-dependencias` (sacada de `paquete/p4` tras fusionar T3–T4). Como B1, P2 y P3 ya están integrados, los hallazgos que dependían de ellos se aplican ahora; el único que pertenece a un paquete **no** integrado (P5) se deja anotado para su guía.

- **M-b · lecturas en lote de P3 + enriquecedor de dietas:** se añadieron a `programacion.servicio` (delegando en `repositorio.por_ids`, sin `select` crudo en el servicio) `resumen_pacientes`, `codigos_de_camas` y `claves_de_dietas`, y al `Protocol` de `peticiones.puertos.ServicioProgramacion`. `peticiones._respuestas._nombres`/`_campos_salida` ya rellenan `paciente.nombre`, `paciente.historia_clinica` y `cama.codigo` en lista y detalle (antes siempre `null`). `peticiones.resumen` registra por fin el gancho `enriquecedor_peticiones` (`enriquecer_dietas`: `claves_de_dietas` → `peticiones_por_dieta`), así las peticiones de la franja aparecen en el detalle de dieta de P3 (D2).
  - **Privacidad (LT 11.5):** la identidad del paciente solo se resuelve si el usuario **ve datos de salud**; `peticiones` reutiliza la regla única de P3 vía el puerto (`ve_datos_de_salud`), sin duplicar el conjunto de permisos. Hotelería tiene `peticiones.consultar` pero **no** ese permiso: recibe `null` en nombre, historia y código de cama. Nutrición, enfermería y contratista (este por `envios.confirmar`, que necesita para la entrega) sí los ven. Pruebas `test_mb_identidad_visible_con_permiso_de_salud` y `test_mb_hoteleria_no_ve_identidad_del_paciente` en `test_consultas_t4.py`.
- **H-c · búsqueda `q` por nombre o código de producto (P2):** nuevos `parametros.buscar_items_por_nombre` y `repositorio.ids_de_items_por_nombre` (prefijo por `nombre_normalizado` o `codigo`); `repositorio.consulta_lista(..., menus=...)` admite la lista de `menu_dieta_id` y la petición entra si coincide **por paciente o por producto**. Prueba `test_hc_q_busca_por_nombre_o_codigo_de_producto`.
- **H-e · `confirmar(extra)` del frontend (D6):** `useAccionConConfirmacion` fusiona un objeto plano extra sobre el último argumento (`{...ultimoArgumento, ...extra}`), para enviar `justificacion` desde el diálogo de confirmación; un evento de `onClick` **no** se fusiona (guardia `Object.getPrototypeOf`, que también acepta `Object.create(null)`). `NuevaPeticionExtraPage` usa el mecanismo real (deja el workaround D6): el ejecutor lee `justificacion` de `datos` y la confirmación llama `confirmar({ justificacion })`. Pruebas en `src/api/__tests__/ayudas.test.jsx`.
- **M-c · ayuda de concurrencia de B1:** `backend/pruebas/concurrencia/ayudas.py` crea el pool sin `with` y lo cierra con `shutdown(wait=False, cancel_futures=True)` en un `finally`, para que un bloqueo real falle a los 15 s en vez de esperar `innodb_lock_wait_timeout`.
- **H-b · deferido a P5 (no integrado):** el 409 `ya_enviado` sin quién/hora necesita que `envios` (P5) exponga esos datos; P5 no está integrado ni tiene guía en este repositorio (vive en `docs/guias-p5-p8-p11`). Queda por **anotar en la guía de P5** cuando esa rama se integre; sin acción posible en P4 hoy.
- **Mapeo de P3 (frontend):** `DetalleDietaPage` y `FichaPacientePage` leían `tipo`/`detalle`, que P4 no entrega; ahora muestran `producto`, `franja`, `estado` (y `fecha` en el historial). `_como_consumo` añade `fecha` (aditivo) para el historial por rango; P3 solo cambia su frontend. Falta aún que P3 ajuste el **detalle de dieta** si quisiera otra presentación (su decisión).
- **Verificación:** `ruff check` en verde sobre peticiones, `programacion/servicio.py` y parametros; `lint-imports` **14 contratos KEPT, 0 rotos**; integración con MySQL 8 (`127.0.0.1:3311`): **384 passed, 1 skipped** (interruptor CL-06) en peticiones + parametros, incluidas las nuevas `test_mb_…` del gate de identidad y `test_hc_…`. Frontend: **29 archivos / 232 pruebas** en verde con Vitest 5 (ejecutado desde PowerShell; ver nota de toolchain). ESLint limpio.
- **Nota de toolchain (Vitest + Git Bash en Windows):** las pruebas de Vitest fallan con «failed to find the current suite» cuando se lanzan desde **Git Bash**, porque el cwd llega con la letra de unidad en minúscula (`c:`) y Vite normaliza a `C:`, cargando dos instancias de `vitest`. Solución: ejecutar las pruebas frontend desde **PowerShell** (`npx vitest run`). `vite.config.js` usa `defineConfig` de `vitest/config` (requerido en Vitest 5).

### Endurecimiento T5–T6 — Implementado (2026-12-09)

Rama `p4/endurecimiento-t5-t6` (sacada de `paquete/p4` tras fusionar el endurecimiento de dependencias). Hallazgos T5/T6 revisados contra el código real; decisiones del supervisor incorporadas (F-1 cursor completo; F-2 sin duplicar auditoría; M-3 dos avisos).

- **F-1 · avisos del contratista ordenados y con cursor:** `repositorio.novedades_para_cocina` ordena por **última actividad** (`GREATEST(registrada_en, COALESCE(modificada_en…), COALESCE(cancelada_en…))`) descendente, no por `id`, para no perder los avisos recientes al topar con `limite`. El feed de Inicio (`inicio.obtener_notificaciones`) gana cursor temporal: parámetros `antes` y `limite` (por defecto 50, tope `LIMITE_AVISOS_MAX` = 200) y campo `siguiente` en la respuesta (instante del último aviso cuando hay más; `null` si no). `inicio` pide a cada proveedor `limite + 1` para detectar la página siguiente, ordena el conjunto unido y corta a `limite`. Compatibilidad hacia atrás: `_invocar_proveedor_avisos` pasa `antes`/`limite` solo a los proveedores que los declaran (`inspect.signature`). Documentado en [mapa-api.md](../api/mapa-api.md) §4. Pruebas `test_fa_notificaciones_ordenan_por_actividad_no_por_id` y `test_fa_notificaciones_paginan_con_cursor_sin_perder_avisos`.
  - **Salvedad (microsegundos):** el cursor es por instante; dos avisos con el mismo instante exacto en el borde de página podrían repetirse o saltarse. En la práctica los instantes difieren; anotado en el docstring de `novedades_para_cocina` y en la guía de API.
- **F-2 / M-2 · bitácora de las marcas, sin duplicar la del envío:** `marcar_entrega` (no_elaborada/no_entregada) y `cancelar_por_novedad` (motivo `novedad`) ahora exigen `usuario: UsuarioActual`, guardan `marcada_por` y **escriben bitácora** (`marcar_entrega` con estado anterior→nuevo y la justificación; `cancelar` con motivo `novedad`). `marcar_enviadas` **no** escribe bitácora a propósito: el envío lo audita P5 (nivel superior); auditarlo también aquí duplicaría el rastro del mismo evento (decisión del supervisor). Docstring de `marcar_enviadas` lo deja explícito. Pruebas en `test_servicios_t5.py` (actor `_actor()`, aserción de bitácora).
- **M-2 · `crear_peticion_contingencia` siempre deja rastro:** la firma pasó de `usuario=None` opcional a `usuario: UsuarioActual` obligatorio; `registrada_por = usuario.id` y **siempre** escribe la fila `crear` en la bitácora (se quitó el `if usuario is not None`). Sustituye lo descrito en «Ajustes antes de T8». Pruebas: `test_contingencia_siempre_escribe_bitacora` (reemplaza `…_sin_usuario_no_escribe_bitacora`) en `test_ganchos_contingencia_t5.py`.
- **M-3 · un aviso por hito:** `resumen._avisos` emite avisos **separados** para «nueva» (registrada sin ver), «modificada» y «cancelada» ocurridos desde `desde`, cada uno con su propio instante; una petición registrada y luego modificada genera **dos** avisos (antes solo el último). Así el feed los ordena y pagina por separado. Cambió la expectativa de `test_notificaciones_del_contratista_sin_datos_personales`.
- **M-1 · franjas del historial en una sola consulta:** `_respuestas._nombres_para_consumos` resuelve productos y franjas por id con `parametros.obtener_items_por_ids` / `obtener_franjas_por_ids` (dos consultas), en vez de una consulta de franjas por cada fecha distinta del rango (el historial puede abarcar hasta 31 días; era N+1). `_como_consumo` ya llevaba `fecha` para el historial por rango.
- **H-1 · stubs MSW de `/peticiones-extra` en el conjunto base:** `pruebas/manejadores.js` añade stubs vacíos (`GET` lista → `{elementos: [], …}`; `GET /:id` → 404) para que el trabajador de desarrollo (`navegador.js`) y las pruebas que **no** los sustituyen no choquen con peticiones sin manejar. Las pruebas de P4 siguen trayendo su propio estado con `crearManejadoresPeticiones` (`features/peticiones/simulacion.js`); el conjunto base se mantiene autocontenido, sin acoplarse a una feature.
- **G-1 · comentario en `ConsultaPeticiones`:** corregido `HistorialPeticionesPage` → `HistorialPeticionesExtraPage`.
- **H-3 · cobertura de Enfermería (sin cambio):** verificada; Enfermería es el rol principal del alta en `peticiones-t7.test.jsx` y aparece en `peticiones-t6` (lista, navegación, filtros, estados vacío/error/403, axe) y `peticiones-t8` (detalle, cancelar, editar, rutas). No requería refuerzo.
- **Pendientes de otros paquetes (sin acción en P4):** **G-2** — P5 debe bloquear el periodo antes de llamar `marcar_enviadas` (anotar en la guía de P5 al integrarla, junto con **H-b**). **H-2 = H-b** sigue deferido a P5.
- **Verificación:** `ruff check`/`ruff format` en verde; `lint-imports` **14 contratos KEPT, 0 rotos**. Frontend: **29 archivos / 232 pruebas** en verde con Vitest 5 (desde PowerShell; ver nota de toolchain). Integración con MySQL 8 (`127.0.0.1:3311`): la corrida completa de peticiones + inicio + parametros marcó al inicio 2 fallos de **aserción propios** (las pruebas de `marcar_entrega` y `cancelar_por_novedad` contaban la fila `crear` del registro además de la nueva fila de bitácora); corregidas para filtrar por acción y confirmar **exactamente una** fila nueva (el servicio nunca duplicó el rastro). Resultado final **385 passed, 1 skipped** (interruptor CL-06, ~9 min).

### Endurecimiento T5–T8 — Implementado (2026-12-09)

Rama `p4/endurecimiento-t5-t8` (sacada de `paquete/p4` tras fusionar T5–T6). Hallazgos T5–T8 revisados contra el código real; decisiones del supervisor: F-4+M-4 con banderas del servidor; M-5 registro en el arranque.

- **F-3 · cursor del feed por hito (no por actividad máxima):** `repositorio.novedades_para_cocina` ahora ordena por el **hito más reciente dentro de la ventana** `(antes, desde]` (`_actividad_en_ventana`, GREATEST sobre los hitos elegibles con piso `desde`) y filtra la ventana **por hito** (`_condiciones_hitos` aplica `< antes` a cada hito). `inicio.obtener_notificaciones` descarta además los hitos `>= antes` de las filas traídas. Antes, una petición con dos hitos (p. ej. nueva y modificada) a ambos lados del corte se perdía el más viejo (la fila se ordenaba y filtraba por su actividad máxima). Prueba `test_f3_cursor_corta_entre_dos_hitos_de_una_misma_peticion`.
- **F-4 + M-4 · editar/cancelar según el servidor, no el reloj del navegador:** el detalle (`GET /peticiones-extra/{id}`) devuelve `puede_editar` y `puede_cancelar`, que calcula el backend con `dominio.puede_modificar` / `dominio.puede_cancelar` (estado, "Ahora", `editable_hasta`, y para cancelar `es_dieta`). `DetallePeticionExtra` se guía por esas banderas; una **dieta** llega con `puede_cancelar=false` (S-44), así «Cancelar» no se ofrece (F-4). El `PATCH`/`cancelar` igual revalida y el 409 se maneja (el estado pudo cambiar entre la carga y la acción). Nueva `dominio.puede_modificar` (booleano), reutilizada por `validar_puede_modificar`. Pruebas `test_m4_detalle_trae_banderas_puede_editar_y_cancelar` (backend) y «F-4: una dieta registrada no ofrece Cancelar» (frontend t8).
- **H-4 · filtro de `/menus-dietas` por `categoria` y `franja_id` (ya existía):** verificado que el servidor **ya** filtra por ambos (`FiltrosMenusDietas` → `repositorio.consulta_items`). `NuevaPeticionExtraPage` agrupa adicionales y dietas en un solo selector a propósito, por eso trae el catálogo vigente y separa en el cliente. **Sin cambio.**
- **H-5 · bitácora de `marcar_enviadas` (obligación de P5):** se mantiene la decisión del tramo anterior (P4 no audita el envío para no duplicar; lo audita P5). Como P5 no está integrado ni tiene guía en este repositorio, queda **anotado para la guía de P5** (junto con H-b y G-2): P5 debe registrar en bitácora el envío con su actor.
- **H-6 · mocks de desarrollo con POST/PATCH:** el trabajador MSW de desarrollo (`navegador.js`) ahora monta la simulación completa de peticiones (`crearManejadoresPeticiones`: GET/POST/PATCH, catálogos y pacientes), antes solo tenía los stubs GET vacíos del conjunto base (H-1). El servidor de pruebas (`servidor.js`) sigue con `manejadoresBase` a secas; cada prueba arma su propio estado.
- **H-7 · el feed no traga fallos en silencio:** `obtener_notificaciones` marca `incompleto: true` en la respuesta cuando un proveedor de avisos falla (sigue devolviendo lo que sí pudo armar). El `ETag` incluye ese estado (no lo oculta un 304). El frontend (`useAvisos` → `Campana`) avisa «Algunos avisos no se pudieron cargar». Pruebas: `test_notificaciones_...aisla_fallo_de_proveedor` (backend, `incompleto is True`) y «H-7: Campana avisa cuando el feed viene incompleto» (frontend).
- **M-5 · registro en el arranque, no al importar:** `AccionNuevaPeticionDieta` ya no se registra como efecto de importar `features/peticiones/index.js`; ahora hay `registrarPeticiones()` que llama `main.jsx` al iniciar la app (idempotente). La prueba t8 llama `registrarPeticiones()` explícitamente.
- **M-6 · no repetir el POST `/vista`:** `useMarcarPeticionVista` escribe `vista_por_cocina_en` en la caché del detalle de inmediato (además de invalidarlo para refrescar el seguimiento), cerrando la ventana en la que reabrir el detalle antes del refetch relanzaba el POST. Prueba «M-6: al reabrir el detalle ya marcado no repite el POST /vista».
- **G-3 · guía §1.1:** corregido en [p4-peticiones-extra.md](../guias/paquetes/p4-peticiones-extra.md) que la edición es **en línea** en el detalle (no `EditarPeticionModal`, que no existe) y guiada por las banderas del servidor.
- **G-4 · cambio en el módulo compartido `inicio` (F1):** el cursor (F-1/F-3) y `incompleto` (H-7) son cambios de P4 sobre `inicio` (nivel 1, de F1). Se mantienen compatibles hacia atrás (proveedores de 3 argumentos siguen funcionando; campos nuevos con valor por defecto). **Corresponden a F1/`inicio`**: al integrarse con esa base, su dueño debe revisarlos y adoptarlos.
- **Verificación:** `ruff check`/`ruff format` en verde; `lint-imports` **14 contratos KEPT, 0 rotos**; ESLint y Prettier (archivos tocados) en verde. Frontend: **29 archivos / 235 pruebas** en verde con Vitest 5 (desde PowerShell; ver nota de toolchain). Integración con MySQL 8 (`127.0.0.1:3311`): **387 passed, 1 skipped** (interruptor CL-06) en peticiones + inicio + parametros, incluidas `test_f3_...`, `test_m4_...` y la aserción `incompleto` de H-7 (~28 min).

### Endurecimiento del feed (F-5, F-6, F-7, M-1, H-4) — Implementado (2026-12-09)

Rama `p4/endurecimiento-feed` (sacada de `paquete/p4`). Hallazgos revisados contra el código real; decisiones del supervisor: F-6 «Ver más» en la campana; F-7 implementar el solapamiento nosotros (el encargado asume estos problemas del feed compartido sin importar de qué paquete son); H-4 mantener el agrupado en el cliente y justificarlo.

- **F-5 · el límite del feed corta por aviso, no por petición (ya cubierto por F-3):** confirmado que la corrección F-3 ya lo previene: `novedades_para_cocina` pide `limite+1` filas ordenadas por el hito máximo **en la ventana** de cada petición, de modo que los `limite` avisos más recientes siempre caen dentro de las filas traídas (los avisos de una fila no traída son ≤ la clave de la fila (limite+1)-ésima ≤ las claves de las traídas). **Sin cambio de código**; se agrega la prueba de regresión `test_f5_paginacion_no_pierde_avisos_con_peticion_de_dos_hitos`: con 4 peticiones (más que `limite`) y una con dos hitos a lados opuestos del corte, recorrer todas las páginas recupera los 5 avisos sin pérdida ni duplicado.
- **F-6 · «Ver más» en la campana (el cliente ya pide páginas anteriores):** `useAvisos` ahora consume `siguiente` como cursor hacia el pasado (`cargarMas()` pide `GET /notificaciones?antes=<cursor>` y fusiona; `hayMas` indica si queda cola). El sondeo con `desde` solo trae lo nuevo y **no** toca ese cursor (se fija en la primera carga). `Campana` muestra el botón «Ver más» mientras `hayMas`. Antes el cliente solo pedía la primera página (24 h, 50) y nunca usaba `siguiente`. Prueba «F-6: «Ver más» pide la página anterior con ?antes= y la agrega».
- **F-7 · carrera de confirmación en el feed compartido (F1):** el feed de inicio es una lista por marca de tiempo de F1; si una transacción se confirma justo después de que el cliente leyó una `marca` más reciente, su aviso quedaría por detrás del cursor y no se volvería a pedir. `useAvisos` ahora sondea con **solapamiento** hacia atrás (`desde = marca − 30 s`); repedir unos segundos ya vistos es barato y la deduplicación por `id` (ya existente) descarta lo repetido. Implementado en P4 por decisión del encargado del feed (aunque el dueño del módulo sea F1). Prueba «F-7: useAvisos sondea con solapamiento (desde = marca − 30s)».
- **M-1 · prueba de conteo de consultas (faltaba en P4):** nueva `test_m1_nombres_para_consumos_dos_consultas_sin_importar_fechas`: con un listener `before_cursor_execute`, confirma que `_nombres_para_consumos` emite **exactamente 2 consultas** (una por ítems, una por franjas) aunque las peticiones tengan 10 fechas distintas — sin N+1 por fecha.
- **H-4 · agrupado del catálogo en el cliente (mantener + justificar):** se mantiene traer el catálogo vigente y agrupar adicional/dieta en `NuevaPeticionExtraPage` (el usuario elige la franja de entrega de forma reactiva en el mismo formulario; refiltrar en el servidor por cada cambio añadiría viajes sin reducir el payload). Añadido un comentario que lo justifica y recuerda que el servidor revalida vigencia, categoría y franja al registrar. **Sin cambio de comportamiento.**
- **P6 convenios (prueba intermitente):** un test de convenios falló una vez en la suite completa del frontend y pasó al repetirlo; no reproducido ni con causa identificada. **Solo anotado**, fuera del alcance de este tramo.
- **Verificación:** backend `ruff check` en verde (archivos de prueba tocados); sin cambios en código de producción del backend, los 14 contratos de `import-linter` no se ven afectados. Frontend: **29 archivos / 237 pruebas** en verde con Vitest 5 (desde PowerShell; ver nota de toolchain), ESLint y Prettier (archivos tocados) en verde. MySQL 8 (`127.0.0.1:3311`): `test_f5_...` y `test_m1_...` en verde.

### Endurecimiento 2 (P6 flaky, H-5, H-8, H-9, G-5, G-6, M-8, M-9) — Implementado (2026-12-09)

Rama `p4/endurecimiento-feed-2` (sacada de `paquete/p4`). Revisión del segundo lote de hallazgos; por decisión del supervisor **G-4** (revisión de F1 sobre el cursor/`incompleto`) y **M-7** (mover el commit de P3 a una rama de P3) se consideran hechos o innecesarios y no se tocan; el fallo intermitente de **P6** se corrige aquí (no se difiere a otro paquete).

- **P6 · test intermitente de convenios (corregido):** en «muestra err.message en 409 cambio_concurrente…» la invalidación tras el 409 dispara un refetch **asíncrono** del detalle; la aserción `recargasDetalle > recargasAntes` se leía de una vez y a veces corría antes de que la recarga terminara. Ahora va dentro de `await waitFor(...)`. Cambio acotado a `convenios.test.jsx` (P6); su reformateo Prettier global pre-existente no se toca (ver G-6).
- **M-8 · la hora de la franja en el detalle viene del servidor, no del navegador:** `GET /peticiones-extra/{id}` ahora incluye `ahora_servidor` (instante ISO UTC que el servidor ya calculaba para `puede_editar`/`puede_cancelar`). `FormularioEdicion` (`DetallePeticionExtraPage`) filtra las franjas ofrecidas (un adicional solo se redirige a una franja que aún no empezó) con ese instante en vez de `Date.now()`; si faltara (caché vieja) recae en la hora local. Coherente con M-4 («el servidor manda»). Esquema `PeticionDetalle.ahora_servidor`, simulación MSW y [mapa-api §Banderas del detalle] actualizados. Prueba: aserción `ahora_servidor` en `test_m4_detalle_trae_banderas_puede_editar_y_cancelar`.
- **M-9 · prueba de conteo en `novedades_para_cocina`:** nueva `test_m9_novedades_para_cocina_una_sola_consulta`: con un listener `before_cursor_execute` confirma que el feed se resuelve en **una sola SELECT** sin importar cuántas peticiones coincidan (5 filas → 1 consulta); nada de N+1 por fila.
- **H-5 · auditoría de `marcar_enviadas` vs `marcar_entrega` (decidido y documentado):** ~~`marcar_entrega` **sí** audita en P4~~ **Revisado en Endurecimiento 3 (abajo): por la guía de P5 (CL-05), `marcar_entrega` tampoco audita en P4; audita P5.** `marcar_enviadas` **no** audita en P4 (el envío es el hecho de P5 y lo audita P5 con su actor, para no duplicar el mismo rastro).
- **H-8 · guía P4 §6 completada:** se añadió a §6 la **lectura por periodo** (P8/P9/P10/P11 leen un periodo por su rango de fechas con `consumos_de_paciente(..., desde, hasta, ...)` o `GET /peticiones-extra`; P10/P11 escuchan los eventos `PETICION_*` de solo IDs y releen por id, clave `pet:<id>`; sin lector por `periodo_id` dedicado hoy — pendiente, no se adelanta) y la **trazabilidad** (bitácora por acción + `seguimiento`, con la excepción H-5). También se listaron en la tabla de contrato los ganchos `consumos_de_paciente`/`peticiones_por_dieta` y los eventos del dominio.
- **H-9 · `alembic check` verificado:** sobre una base limpia, `alembic upgrade head` corre sin errores hasta `132f1cbdf436` (peticiones_modificada) y `alembic check` responde **«No new upgrade operations detected»**: las migraciones coinciden con los modelos. (La base de pruebas usa `create_all`, por eso `check` directo sobre ella decía «not up to date»; la verificación real es sobre una base migrada desde cero.)
- **G-5 · sprint al día:** «Siguiente acción» actualizada (abajo). El mapeo de P3 en `DetalleDietaPage` ya lee los campos que entrega P4 (`producto`, `cantidad`, `franja`, `hora_entrega`, `estado`); el pendiente correspondiente queda marcado como resuelto.
- **G-6 · «Prettier en verde» aclarado:** el `format:check` **global** del frontend falla en ~26 archivos (deuda pre-existente de otros paquetes: acceso, cargas, convenios, parámetros, programación, pruebas, rutas), **ninguno de P4** (`features/peticiones` ni `features/inicio` cumplen Prettier). Las verificaciones de P4 se refieren a los **archivos tocados**, no al `format:check` global. Limpiar los 26 archivos es trabajo transversal fuera de P4.
- **Verificación:** backend `ruff check`/`ruff format` en verde; `lint-imports` **14 contratos KEPT, 0 rotos**; `alembic check` «No new upgrade operations» sobre base migrada desde cero. Frontend: **72 pruebas** (convenios + peticiones + inicio) en verde con Vitest 5 (desde PowerShell), ESLint en verde; Prettier en verde en los archivos tocados por P4. MySQL 8 (`127.0.0.1:3311`): `test_m8/m9/m1/f5/m4` en verde.

### Endurecimiento 3 (H-8 real, H-5 realineado, P6 causa raíz, formato global) — Implementado (2026-12-09)

Rama `p4/endurecimiento-feed-3` (sacada de `paquete/p4`). Segunda revisión del supervisor sobre el lote anterior: H-8 y H-5 no quedaban bien resueltos y la corrección de P6 era un parche sin causa; además se decidió limpiar el formato global.

- **H-8 · lectura por periodo de verdad (`peticiones_del_periodo`):** el lote anterior proponía `consumos_de_paciente` como lectura por periodo, pero esa función **exige `paciente_id`**; P8/P9/P10 necesitan leer **todas** las peticiones de un periodo sin usuario de sesión y eso no existía. Se añadió `repositorio.del_rango(db, desde, hasta, *, estados=None)` (una sola consulta, todas las peticiones del rango, filtro opcional por estado, orden estable) y el servicio público `peticiones_del_periodo(db, desde, hasta, *, estados=None)` (sin paciente ni usuario; forma de consumo sin datos personales; `desde > hasta` → `DatosInvalidos`). Guía P4 §6 corregida. Prueba `test_h8_peticiones_del_periodo_sin_usuario_ni_paciente` (dos pacientes sin sesión, filtro por estado, rango invertido, sin datos personales).
- **H-5 · realineado con la guía de P5 (decisión: audita P5):** la guía de P5 (CL-05) también registra bitácora al marcar entregas, así que auditar en P4 **duplicaría** el rastro al integrar. Se **quitó** `auditoria.registrar` de `marcar_entrega` en P4: ahora solo muta el estado y deja `marcada_por`/`marcada_en` (visibles en el `seguimiento`); la bitácora de esa marca la escribe P5, dueño del flujo de envío (mismo criterio que `marcar_enviadas`). Guía P4 §6 (Trazabilidad) actualizada con la alineación que debe cumplir la guía de P5. Prueba `test_marcar_no_elaborada_desde_registrada` ahora exige que P4 **no** deje fila `marcar_entrega` en la bitácora.
- **P6 · causa raíz identificada (no solo el `waitFor`):** el refetch intermitente venía de `useEditarConvenio.onError`, que ante `cambio_concurrente` hace `qc.invalidateQueries(['convenios'])`; `invalidateQueries` **reconsulta de forma asíncrona** mientras el mensaje de error se pinta de forma síncrona. La aserción `recargasDetalle > recargasAntes` leía el contador antes de que la reconsulta corriera → fallo intermitente. `await waitFor(...)` es el idioma correcto para afirmar un efecto asíncrono (no un parche). Verificado con **8/8** corridas del archivo de convenios sin fallos.
- **Formato del frontend (decisión del supervisor):** se corrió `prettier --write` sobre los **27 archivos** de `src/**` que incumplían el estilo (deuda pre-existente de acceso, cargas, convenios, parámetros, programación, `api`, pruebas y rutas; ninguno de P4). Cambios **solo de formato** (sin tocar comportamiento), verificados con la suite completa del frontend. _Nota: toca archivos de otros paquetes; conviene integrarlo pronto para evitar choques con sus ramas._ **Corrección (ver Endurecimiento 4):** este tramo solo corrió `prettier --check` sobre `src/**`; el script del proyecto es `prettier --check .` (todo el repo), que **seguía fallando en `vite.config.js`** (tocado en `e492eb9`). No era «global en verde».
- **Verificación:** backend `ruff check`/`ruff format` en verde; `lint-imports` **14 contratos KEPT, 0 rotos**. Frontend: suite completa en verde con Vitest 5 (desde PowerShell), `prettier --check src/**` en verde (no el repo completo; ver corrección arriba), ESLint en verde. MySQL 8 (`127.0.0.1:3311`): `test_h8_...`, `test_marcar_no_elaborada_...` y los 3 archivos backend afectados (**70 pruebas**) en verde. **La suite completa del backend no se corrió en este tramo** (ver Endurecimiento 4).

### Endurecimiento 4 (Prettier real, tope de rango, suite completa, alembic) — Implementado (2026-12-09)

Rama `p4/endurecimiento-feed-4`. Cuatro precisiones del supervisor sobre el tramo anterior:

- **G-6 · Prettier de verdad en verde:** el script del proyecto es `prettier --check .` (todo el repo), no `src/**`; `vite.config.js` (tocado en `e492eb9`) seguía fallando. Se formateó (una línea, solo estilo: `environmentOptions` compactado) y ahora **`prettier --check .` pasa** en todo el repo. La CI no exige Prettier (solo `lint`, `test`, `build`), pero el sprint ya no afirma lo contrario.
- **H-8 · `peticiones_del_periodo` con tope de rango (LT 9.4):** faltaba el tope que exige la guía. Ahora valida `desde ≤ hasta` y rango ≤ `TOPE_DIAS_AGRUPADO` (366 días, el techo de la liquidación por rango de P10); fuera de eso lanza `RangoInvalido` (400 `rango_invalido`), igual que las listas. **Prueba de rendimiento:** `test_h8_del_rango_usa_indice_de_fecha_con_explain` comprueba que existe un índice con `fecha` como líder (`fecha_franja_estado`) y que `EXPLAIN ... FORCE INDEX` da acceso indexado (`key = fecha_franja_estado`, `type` ≠ `ALL`), no escaneo completo. El tope también tiene su caso (367 días → `RangoInvalido`).
- **Suite completa del backend sobre este commit:** `pytest pruebas/` contra MySQL 8 (`127.0.0.1:3311`) → **1156 passed, 142 skipped** (17:37). **Limitación conocida:** de esos 142 omitidos, 141 son de `cargas`/`archivos`, que dependen de MinIO/S3 y de las variables `SGDA_TEST_S3_*` no configuradas en este entorno, así que **esos módulos quedan sin verificar** (se omiten, no fallan); el otro omitido es el interruptor S-43 de `peticiones`. Hay que correr `cargas`/`archivos` donde S3 esté disponible antes del PR a `main`.
- **`alembic check` re-ejecutado (no reportado de oídas):** sobre una base limpia, `alembic upgrade head` + `alembic check` → **«No new upgrade operations detected»**. Este tramo no agrega migraciones (el índice `fecha_franja_estado` ya existía; `del_rango` es solo una consulta).
- **Verificación:** backend `ruff check`/`ruff format` en verde; `lint-imports` **14 contratos KEPT, 0 rotos**; `alembic check` limpio sobre base migrada desde cero. Frontend: `prettier --check .` (repo completo) en verde, ESLint en verde. MySQL 8 (`127.0.0.1:3311`): tope y EXPLAIN de H-8 en verde; **suite completa del backend 1156 passed, 142 skipped** (S3 sin configurar; ver arriba).

## Pruebas

- `pruebas/modulos/peticiones/test_dominio.py` (sin base de datos): CL-01 a CL-09, CL-11 a CL-16 y `test_s14_…`, `test_s16_…`, `test_s20_…`, `test_s24_…`, `test_s30_…`, `test_s42_…`, `test_s43_…`.
- `pruebas/modulos/peticiones/test_dieta_t2.py` (MySQL 8, P3 real): CL-08 (antes del corte, fuera de ventana), dieta que no se sirve en la franja, CL-09 (409 con `efectos` y confirmación), CL-10 (enviada entre el 409 y la confirmación; otro ganó; clave reusada), CL-11 (sin efectos → directo), `test_s30_…`, dieta enviada con y sin justificación, `no_elaborada`, `cambio_dieta_repetido`.
- `pruebas/modulos/peticiones/test_ganchos_contingencia_t5.py`: proveedor de consumos registrado en P3, `peticiones_por_dieta`, contingencia (periodos, dietas, duplicado, 404), doble cambio de dieta a la vez y semillas idempotentes.
- `pruebas/modulos/peticiones/test_registro_t2.py` (MySQL 8): adicionales con `ahora`, `franja` y `hora`; CL-01, CL-03, CL-04, CL-11, CL-12 y CL-17; 400, 403, 404 y 409 `ya_existe`; idempotencia (misma clave, sin clave, clave liberada tras un 409); `test_s14_…`, `test_s16_…`, `test_s20_…`, `test_s27_…`, `test_s43_…`; D2 (`franja_id`, no `hora_entrega`).

## Pendiente

- ~~**Pedidos a P3 (sin editar su código):** `resumen_pacientes`, `codigos_de_camas`, `claves_de_dietas` y registro de `peticiones_por_dieta`.~~ **Resuelto en el endurecimiento de dependencias (2026-12-08, M-b):** P3 ya está integrado, así que las tres lecturas se añadieron a `programacion.servicio` y el gancho `enriquecedor_peticiones` quedó registrado.
- ~~**PR a P2 `franjas_de_item`:** cuando se fusione, cambiar `_producto_para_registrar` a `parametros.franjas_de_item`.~~ **Resuelto en el endurecimiento T0–T2 (2026-12-08):** `parametros.franjas_de_item` ya existe y `peticiones._comun._producto_para_registrar` lo usa.
- `crear_peticion_contingencia`: formato PC-01 sin ver (S-17). `usuario` es ya **obligatorio** (M-2, 2026-12-09): P8 debe pasarlo y la bitácora queda siempre.
- ~~La tabla «Peticiones extra» de `DetalleDieta` (P3) lee `tipo`/`detalle`, pero el gancho de P4 entrega `{id, producto, cantidad, franja, hora_entrega, estado}` ([API 7]).~~ **Resuelto (G-5, 2026-12-09):** `DetalleDietaPage` de P3 ya mapea `producto`, `cantidad`, `franja`, `hora_entrega` y `estado` que entrega el enriquecedor de P4 (registrado en M-b).
- Peticiones de franja intermedia no se adjuntan a la dieta de la franja normal (D2: por `franja_id`). El ejemplo de [API 7] muestra una «Entre almuerzo y onces» en el almuerzo; queda por confirmar.
- **Obligaciones para la guía de P5** (P5 no está integrado ni tiene guía en este repositorio; sin acción posible en P4 hoy):
  - 409 `ya_enviado` sin quién ni a qué hora (**H-b**): esos datos están en `envio` (P5, nivel superior).
  - P5 debe **auditar el flujo de envío** con su actor (**H-5**): P4 no audita `marcar_enviadas` **ni `marcar_entrega`** a propósito, para no duplicar el rastro del mismo hecho. La guía de P5 (CL-05) debe registrar la bitácora de marcar entregas **una sola vez** (en P5).
  - P5 debe **bloquear el periodo** antes de llamar `marcar_enviadas` (**G-2**).
- **Cambios de P4 en el módulo compartido `inicio` (F1) (G-4):** el cursor del feed (F-1/F-3) y `incompleto` (H-7) viven en `inicio` (nivel 1, de F1), compatibles hacia atrás. _Decisión del supervisor (2026-12-09): G-4 se considera atendido/innecesario desde P4; la revisión de F1 corre por cuenta del dueño de `inicio` al integrar, sin acción pendiente en P4._
- Evento `peticion_modificada` sin la fecha anterior (core solo admite `*_id`, `fecha`, `desde`, `hasta` o banderas). P9 recibe `franja_anterior_id`.
- ~~Búsqueda `q` por nombre de producto: falta una lectura pública en P2.~~ **Resuelto (2026-12-08, H-c):** `parametros.buscar_items_por_nombre` + `repositorio.ids_de_items_por_nombre`.
- ~~**Defecto en la ayuda de concurrencia de B1** (`ejecutar_en_paralelo`): el `with ThreadPoolExecutor` espera sin límite al hilo colgado.~~ **Resuelto (2026-12-08, M-c):** pool sin `with`, `shutdown(wait=False, cancel_futures=True)` en `finally`.
- ¿Hotelería debe ver `justificacion`? [API 1.4] no lo restringe; queda la pregunta abierta. (Nota: con M-b, hotelería **no** ve identidad del paciente —nombre, historia, cama— por no tener permiso de datos de salud; `justificacion` sí sigue visible, pendiente de confirmar.)

## Siguiente acción

Fusionar `p4/endurecimiento-feed-4` a `paquete/p4` (cuarto lote: Prettier real en todo el repo, tope + prueba de rendimiento de `peticiones_del_periodo`, suite completa del backend y `alembic check` re-ejecutados). Antes del PR del paquete a `main` (que **se pregunta** a quien supervisa): suite completa del backend, ajuste del mapeo de `DetalleDieta` en P3 (código de P3) y la revisión visual contra Figma del detalle y el historial. Al integrar P5: anotar **H-b**, **H-5** y **G-2** en su guía; al integrar con F1: que el dueño de `inicio` revise el cursor y `incompleto` (G-4).

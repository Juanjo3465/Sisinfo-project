# Guía de implementación · P1 · Acceso, cuenta, usuarios y roles

Ubicación en el repositorio: `docs/guias/paquetes/p1-acceso-y-usuarios.md`. Versión 1.0 · 1 dic 2026.
Paquete P1 del plan de construcción del MVP (5 puntos, fase 1 · desde el día 3, persona A). Requisitos: RF-32, RNF-01, RNF-07, RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, con qué restricciones y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar».
2. Trabaja **una tarea a la vez** (sección 4), en el orden dado. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas) con sus pruebas.
3. **B1 ya implementó la base mínima de `acceso`** (`POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, sesiones con cookie + CSRF, Argon2id y modelos en `backend/sgda/modulos/acceso/`). Antes de editar, lee `backend/sgda/modulos/acceso/{api,servicio,esquemas,modelos}.py` para extender sin romper lo que ya usan los demás paquetes.
4. Para cada pantalla de frontend, mira la ficha en `docs/prototipo/p1/` y su nodo en Figma. No inventes textos ni cambies el vocabulario del glosario («creación de usuario» y «desactivación», nunca «alta» ni «baja»; «Mi cuenta», «Cambiar contraseña», «Restablecer contraseña», «Recuperar contraseña»).
5. Cuando dos documentos se contradigan, aplica la sección 7. Si encuentras una contradicción nueva, anótala en la descripción del pull request.
6. Al terminar cada tarea, entrega en el pull request: qué hiciste, cómo probarlo, capturas en 1440 y 390 px si toca frontend, qué quedó pendiente y qué decisiones tomaste.

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15] más los criterios de aceptación de la tarea.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita.
- P1 es dueño del módulo `acceso` a partir de la base que dejó B1. Ningún cambio en `GET /auth/me`, `POST /auth/login` o `POST /auth/logout` puede romper los contratos que ya usan F1 y el resto de paquetes.

### 0.3 Documentos fuente

Abreviaturas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API v2.6.1; **[MD n]** modelo de datos v1.6.1; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[ADR NNN]** decisiones de arquitectura; **[PROTO]** kit del prototipo; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | Leer antes de empezar |
|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | 4, 5.1–5.4, 6, 7.2–7.4, 9.4, 11.1–11.6, 12, 13, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | 1 completa, 3 completa, 4 (panel Admin TI), 15 completa, 16, 17 |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | 1, 2.1, 4 completa (`rol`, `permiso`, `rol_permiso`, `usuario_permiso`, `usuario`, `sesion`, `cambio_usuario`, `enlace_recuperacion`, `contrasena_anterior`) |
| ADR | Sesión y auth | `docs/adr/002-sesion-en-cookie-de-servidor.md`, `012-creado-por-y-usuario-sistema.md`, `013-auth-me-debe-cambiar-contrasena.md` | Completos |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | «Seguridad», «Roles y líderes» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | S-38, S-39 |
| PROTO | Fichas de pantalla P1 | `docs/prototipo/p1/` | `README.md` y cada ficha antes de su tarea de frontend |
| CF/CM/FC | Diseño | `docs/prototipo/convenciones-figma.md`, `convenciones-movil.md`, `figma-cambios-29nov.md` | «Mi cuenta», «Administración TI», heurísticas 1–10 |
| PLAN | Plan de construcción | `docs/plan-construccion-mvp.md` | Fila P1; «Trabajo repetido entre roles»; «Reglas para trabajar en paralelo» |

Orden de autoridad: respuestas del cliente y supuestos (DT, SUP) → MD → API → Figma con FC → CF y CM → LT → PLAN.

---

## 1. Qué entrega P1 y qué no

### 1.1 Entrega

| Pieza | Detalle | Fuente |
|---|---|---|
| Reglas de contraseña y recuperación (backend) | Política de contraseñas (≥ 12 caracteres, mayúsculas, minúsculas, número, distinta de las últimas 5), `POST /auth/recuperar-contrasena` (202), `POST /auth/restablecer-contrasena`, cierre de demás sesiones al cambiarla | [API 3], [MD 4], [CF «Mi cuenta»] |
| Mi cuenta (backend) | `GET /cuenta`, `PATCH /cuenta` (solo correo, teléfono, cargo, con `version`), `PATCH /cuenta/contrasena` (valida actual, limpia `debe_cambiar_contrasena`, cierra otras sesiones) | [API 3], [MD 4] |
| Administración de usuarios y roles (backend) | `GET /usuarios`, `POST /usuarios` (`admin_ti` y líderes para su rol general), `GET /usuarios/{id}`, `PATCH /usuarios/{id}`, `POST /usuarios/{id}/desactivar`, `POST /usuarios/{id}/reactivar`, `POST /usuarios/{id}/restablecer-contrasena`, `GET /usuarios/cambios`, `GET /roles`, `GET /roles/{id}` | [API 15], [MD 4] |
| Envío de correos en segundo plano | Manejador de eventos `contrasena_solicitada` y `usuario_creado` en `acceso/manejadores.py` | [API 17], [LT 6] |
| Panel de Inicio Admin TI | Proveedor de resumen registrado en `inicio.registrar_resumen` (`acceso/resumen.py`) | [API 4], [LT 5.4] |
| Semillas completas de líderes | Completar en `sgda/semillas/acceso.py` los usuarios líderes faltantes (Nutrición, Enfermería, Contratista, Docencia) | Guía B1 T20 |
| Pantallas de autenticación y cuenta (frontend) | `frontend/src/features/acceso/`: Ingreso, Recuperar contraseña (+ «Revisa tu correo»), Restablecer contraseña (+ «Enlace vencido»), Mi cuenta (datos personales y Cambiar contraseña, incluyendo flujo forzado `debe_cambiar_contrasena`) | [PROTO `p1/`], [API 3] |
| Pantallas de Administración TI y líderes (frontend) | Inicio Admin TI (incl. ajuste del tiempo de inactividad de la sesión vía `/configuracion` de B1), Usuarios (lista + creación por admin_ti y líderes), Detalle/Editar usuario (desactivar con Deshacer, restablecer contraseña), Roles y permisos (lista + detalle), Historial de usuarios y permisos | [PROTO `p1/`], [API 2], [API 15], [API 16] |
| Pruebas | Suite backend contra MySQL 8 (incluidos S-38, S-39, alcance de líderes, concurrencia `version`, desactivar cierra sesiones en la misma tx) y suite frontend Vitest + MSW + `axe` | [LT 13.2] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Base de sesiones en cookie, CSRF, `usuario_actual`, `exigir_permiso`, `/auth/login` mínimo, `/auth/logout` y `/auth/me` | Ya entregados por B1 (P1 los extiende y mantiene) | Guía B1 T9, [ADR 013] |
| Edición de roles o creación de roles nuevos | Fuera del MVP (los 11 roles son fijos y vienen en semillas) | [API 15], [MD 4 `rol`] |
| Verificación en dos pasos (2FA) | Fuera del MVP | [DT «Seguridad»], `docs/contexto-sgda.md` |
| Bloqueo temporal por cuenta tras N fallos | No aplica en MVP (S-38: el límite 10/min por IP lo aplica Nginx) | [SUP S-38] |
| Botón/endpoint de exportación `GET /usuarios/cambios/exportar` | P11 | [API 1.8] |

### 1.3 Quién depende de P1

- Todos los roles dependen de P1 para el flujo completo de ingreso, cambio obligatorio de contraseña (`debe_cambiar_contrasena`), recuperación y *Mi cuenta*.
- Los líderes de Nutrición, Enfermería, Contratista, Docencia y Hotelería dependen de `POST /usuarios` y `GET /usuarios` (acotados a su rol) para crear usuarios de su equipo.

---

## 2. Restricciones que no se negocian

**Arquitectura**

1. `acceso` es **nivel 1**: solo importa `core` (nunca `auditoria` directamente porque ambos son nivel 1; los eventos de seguridad usan el gancho de `core.seguridad` y la bitácora el gancho de `core.bitacora`) [LT 5.1], [LT 5.3], `docs/sprints/sprint-1.md`.
2. Todo cambio sobre cuentas de usuario se guarda en `cambio_usuario` (con `accion`, `detalle` antes/después, `motivo` obligatorio y `realizado_por`) **y** en `bitacora` dentro de la misma transacción [MD 4], [API 15], [API 1.11].

**Seguridad y privacidad**

3. **Sin enumeración de usuarios:**
   - `POST /auth/login` responde siempre el mismo 401 `credenciales_invalidas` («Usuario o contraseña incorrectos») tanto si no existe el usuario como si falla la contraseña [API 3].
   - `POST /auth/recuperar-contrasena` responde siempre **202** con el mismo mensaje («Si la cuenta existe, enviamos un enlace al correo registrado») exista o no la cuenta [API 3].
4. **Tokens de recuperación:** 32 bytes aleatorios criptográficos; en `enlace_recuperacion` solo se guarda el hash SHA-256 (`token_hash`), vence a los **30 minutos**, es de un solo uso (`usado_en`), y vencido o usado responde **409 `enlace_vencido`** [MD 4], [API 3].
5. **Contraseñas:** mínimo 12 caracteres, mayúsculas y minúsculas, al menos un número, distinta de las últimas 5 (`contrasena_anterior` → **409 `contrasena_reutilizada`**), hash Argon2id con `argon2-cffi` [LT 11.2], [API 3], [CF «Mi cuenta»].
6. **Cierre de sesiones:**
   - Al cambiar o restablecer contraseña se cierran todas las **demás** sesiones del usuario (en restablecer, todas) [API 3].
   - Al desactivar un usuario se cierran **todas sus sesiones en la misma transacción** [LT 6], [API 15].
7. **Permisos y alcance:**
   - El código siempre revisa el permiso (`exigir_permiso`), nunca el nombre del rol [LT 11.3].
   - Un líder solo puede listar usuarios de su rol y crear usuarios de su **rol general** (nunca líderes ni otros roles → **403 `sin_permiso`**); solo puede asignar `permisos_extra` otorgables al crear; después solo `admin_ti` los modifica [API 15], [MD 4 `usuario_permiso`].
   - Un usuario no puede desactivarse a sí mismo (**409**) [API 15].
8. **Nunca datos personales ni contraseñas/tokens** en URL (el token de restablecimiento va en el cuerpo del `POST`, nunca en logs), eventos (`evento_pendiente` solo lleva `usuario_id` o `enlace_id`) ni mensajes de error [LT 11.5], [LT 11.6].
9. **Respetar supuestos S-38 y S-39** con pruebas numeradas `test_s38_…` y `test_s39_…` [SUP S-38], [SUP S-39].

**Transacciones, concurrencia y API**

10. `PATCH /cuenta` y `PATCH /usuarios/{id}` exigen `version` y devuelven **409 `cambio_concurrente`** si cambió [LT 7.3], [API 15].
11. `POST /usuarios`, `POST /usuarios/{id}/desactivar`, `POST /usuarios/{id}/reactivar` y `POST /usuarios/{id}/restablecer-contrasena` exigen `Idempotency-Key` [API 1.6]. (Las rutas `/auth/*` están exentas de `Idempotency-Key`.)
12. Nunca `DELETE` sobre `usuario`, `cambio_usuario` ni `contrasena_anterior` (solo `sesion` es tabla técnica depurable) [LT 9.1].

**Interfaz (frontend)**

13. Todo vive en `frontend/src/features/acceso/`, usando exclusivamente los componentes de F1.
14. Vocabulario exacto del prototipo: «creación de usuario», «desactivación» (nunca «alta» ni «baja»), «Mi cuenta», «Cambiar contraseña», «Restablecer contraseña», «Recuperar contraseña» [API 15], [CF «Mi cuenta»].
15. Escritorio 1440 px y móvil 390 px, WCAG 2.2 AA, estados cargando, vacío, error, sin permiso y 409 [LT 4.2].

**Forma de trabajo**

16. Rama del paquete `paquete/p1`; ramas de tarea `p1/<slug>` sacadas siempre de `paquete/p1`. Commits `tipo(acceso): descripción` en español [CLAUDE.md].

---

## 3. Decisiones que el agente no toma solo

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | ¿Cómo se envían los correos (`contrasena_solicitada`, `usuario_creado`) en desarrollo/CI donde no hay servidor SMTP del hospital? | Crear un adaptador `CorreoServicio` configurado por entorno (`SMTP_HOST` vacío → adaptador de desarrollo en memoria para pruebas unitarias/CI; en Docker Compose, donde API y trabajador son procesos/contenedores distintos, usar Mailpit o buzón en archivo compartido en `/tmp` sin escribir tokens en logs); en producción usa SMTP con credenciales en `/run/secrets` | T3 |
| D2 | Al crear un usuario (`POST /usuarios`) o restablecer con `modo = "temporal"`, ¿la contraseña temporal se genera aleatoriamente y se devuelve una sola vez en la respuesta o solo va por correo? | En `modo = "temporal"` (restablecimiento por Admin TI en mesa de ayuda) generar contraseña aleatoria que cumpla la política, marcar `debe_cambiar_contrasena = true` y devolverla una sola vez en la respuesta 200 (sin loguearla ni guardarla en `cambio_usuario`); en `POST /usuarios` enviar enlace de activación/contraseña inicial por correo (evento `usuario_creado`) | T5 |
| D3 | ¿Qué métricas exactas muestra `GET /panel` para `admin_ti` (Inicio Admin TI)? | Conteos en tiempo real de: usuarios activos, usuarios desactivados, usuarios activos sin actividad > 30 días (incluye `ultimo_ingreso IS NULL` o `< ahora_utc() - 30 días`) y últimos 5 registros de `cambio_usuario`, siguiendo el formato de bloques de F1 (`inicio.registrar_resumen`) | T7 |
| D4 | Nombres de usuario semilla para los 4 líderes que B1 dejó a elección de P1 (Nutrición, Enfermería, Contratista, Docencia) | `npardo.lider` (o `mcastro`), `dsuarez.lider` (o `lrojas`), `jrios.lider`, `cmendez.lider` — o confirmar nombres exactos del prototipo de Figma | T7 |

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

**Hacer**
- Leer las secciones de la tabla 0.3, `backend/README.md`, `frontend/README.md` y el código actual de `backend/sgda/modulos/acceso/`.
- Confirmar las decisiones D1–D4 de la sección 3 con quien supervisa.

**Aceptación**
- Rama `paquete/p1` creada a partir de la base integrada y D1–D4 acordadas.

---

### T1 · Dominio de contraseñas, vigencia de acceso y repositorio de `acceso`

**Hacer** [MD 4], [API 3], [LT 11.2], [CF «Mi cuenta»]:
- Crear `backend/sgda/modulos/acceso/dominio.py`:
  - `validar_politica_contrasena(clave)` (≥ 12 chars, mayúscula, minúscula, dígito; devuelve errores claros por requisito).
  - `verificar_no_reutilizada(clave, hashes_anteriores)` (compara con las últimas 5 en `contrasena_anterior` → 409 `contrasena_reutilizada`).
  - `esta_en_vigencia(usuario, hoy_local)` (`estado == 'activo'` y `acceso_desde <= hoy <= acceso_hasta` si existe `acceso_hasta` → si no, 403 `cuenta_desactivada`).
  - `validar_permisos_extra(rol_objetivo, permisos_solicitados, catalogo)` (solo `otorgable = True` y `rol_base_permitido == rol_objetivo.codigo_base`; si no → 400).
- Crear `backend/sgda/modulos/acceso/repositorio.py` extrayendo y ampliando las consultas SQLAlchemy de `servicio.py`.
- Verificar que `POST /auth/login` también rechaza con 403 `cuenta_desactivada` si la fecha actual está fuera de `acceso_desde`/`acceso_hasta` [API 3].

**Aceptación**
- Pruebas unitarias puras de `dominio.py` (política de contraseñas, últimas 5, vigencias, permisos otorgables).
- Pruebas de regresión de `/auth/login`, `/auth/logout`, `/auth/me` (incluidas `test_s38_…` y `test_s39_…`) en verde.

---

### T2 · Recuperación y restablecimiento de contraseña (`POST /auth/recuperar-contrasena`, `POST /auth/restablecer-contrasena`)

**Hacer** [API 3], [MD 4 `enlace_recuperacion`, `contrasena_anterior`], [API 17]:
- `POST /auth/recuperar-contrasena` (público, sin CSRF si el usuario no tiene sesión — revisar configuración de ruta pública en `main.py`): busca usuario por usuario o correo; si existe y está activo, crea `enlace_recuperacion` (token 32 bytes, guarda `token_hash` SHA-256, `vence_en = ahora + 30 min`) y publica evento `contrasena_solicitada` (solo `enlace_id` y `usuario_id`, nunca el correo ni el token en claro en el evento si se puede derivar, o siguiendo D1). Responde siempre **202** con el mismo mensaje exista o no.
- `POST /auth/restablecer-contrasena`: valida token (hash en `enlace_recuperacion`), bloquea la fila con `FOR UPDATE` para evitar doble uso concurrente; si no existe, venció o `usado_en IS NOT NULL` → 409 `enlace_vencido`. Valida política y últimas 5 contraseñas (409 `contrasena_reutilizada`), actualiza `contrasena_hash`, inserta en `contrasena_anterior` (solo inserción, sin `DELETE`; se consultan las últimas 5), marca `usado_en`, limpia `debe_cambiar_contrasena`, cierra todas las sesiones del usuario y registra en bitácora.

**Aceptación**
- Pruebas: cuenta inexistente devuelve igual 202; token válido cambia contraseña y cierra sesiones previas; segundo uso del mismo token → 409 `enlace_vencido`; token expirado → 409 `enlace_vencido`; reutilizar cualquiera de las últimas 5 → 409 `contrasena_reutilizada`.

---

### T3 · Mi cuenta (`GET /cuenta`, `PATCH /cuenta`, `PATCH /cuenta/contrasena`) y manejador de correos

**Hacer** [API 3], [MD 4], [API 17]:
- `GET /cuenta`: devuelve información personal (`nombre_completo`, `documento`, `correo`, `telefono`, `cargo`, `dependencia`), rol, permisos, `ultimo_ingreso`, `contrasena_cambiada_en`, `version`.
- `PATCH /cuenta`: solo permite editar `correo`, `telefono` y `cargo`; exige `version` (409 `cambio_concurrente`); ignora o rechaza intentos de cambiar `nombre_completo`, `documento`, `rol_id` o `dependencia`; registra en bitácora.
- `PATCH /cuenta/contrasena`: exige `contrasena_actual` y `contrasena_nueva`; valida la actual (400/401 si no coincide), valida política y últimas 5 (409 `contrasena_reutilizada`), guarda hash, actualiza `contrasena_anterior` y `contrasena_cambiada_en`, limpia `debe_cambiar_contrasena = False`, cierra las **demás** sesiones del usuario (conserva la sesión actual) y registra en bitácora.
- Crear `backend/sgda/modulos/acceso/manejadores.py` con `@eventos.al("contrasena_solicitada")` y `@eventos.al("usuario_creado")` usando el adaptador de correo de D1.

**Aceptación**
- Pruebas: editar `correo`/`telefono`/`cargo` con `version` correcta y conflicto 409 con `version` vieja; cambiar contraseña mantiene la sesión actual y cierra una segunda sesión del mismo usuario; `debe_cambiar_contrasena` pasa a `false`.

---

### T4 · Consulta y creación de usuarios (`GET /usuarios`, `GET /usuarios/{id}`, `POST /usuarios`)

**Hacer** [API 15], [MD 4 `usuario`, `usuario_permiso`, `cambio_usuario`]:
- `GET /usuarios`: exige `usuarios.administrar` o `usuarios.crear_de_su_rol`. Si es líder (no `admin_ti`), filtra estrictamente por su familia de rol. Lista blanca de filtros (`rol`, `estado`, `q`, `sin_actividad`, `pagina`, `tamano`), con `EXPLAIN` revisado sobre `(rol_id, estado)` y `(ultimo_ingreso)`.
- `GET /usuarios/{id}`: mismo alcance por rol; devuelve datos, rol, permisos del rol + `permisos_extra`, `ultimo_ingreso`, `contrasena_cambiada_en`, últimos cambios y `version`.
- `POST /usuarios` (`Idempotency-Key`):
  - Exige `usuarios.administrar` o `usuarios.crear_de_su_rol`.
  - Si es líder: solo puede crear usuarios de su **rol general** (nunca líder ni otro rol → 403 `sin_permiso`).
  - Valida unicidad de `usuario` y `documento` (409 `ya_existe`), `motivo` obligatorio, `permisos_extra` solo otorgables del rol base (400 si no).
  - Guarda `creado_por = usuario_actual.id`, inserta en `usuario_permiso`, registra `cambio_usuario` (`accion = 'creacion'`, `motivo`) y bitácora, publica evento `usuario_creado`.

**Aceptación**
- Pruebas: `admin_ti` crea cualquier rol y líder; líder crea usuario de su rol general con `dietas.cancelar` (Nutrición); líder intentando crear líder u otro rol → 403; `permisos_extra` inválido → 400; `usuario` o `documento` duplicado → 409; idempotencia verificada.

---

### T5 · Edición, desactivación, reactivación y restablecimiento por Admin TI

**Hacer** [API 15], [MD 4]:
- `PATCH /usuarios/{id}` (`exigir_permiso("usuarios.administrar")`): edita datos, rol, vigencia (`acceso_desde`, `acceso_hasta`) o `permisos_extra`; exige `version` (409 `cambio_concurrente`) y `motivo`; registra en `cambio_usuario` (`edicion`, `cambio_de_rol` o `cambio_de_permisos` según corresponda) y en bitácora.
- `POST /usuarios/{id}/desactivar` (`Idempotency-Key`, `usuarios.administrar`): exige `motivo`; si `id == usuario_actual.id` → 409; bloquea fila con `FOR UPDATE`, cambia `estado = 'desactivado'`, cierra **todas las sesiones** del usuario en la misma transacción, registra `cambio_usuario` (`desactivacion`) y bitácora.
- `POST /usuarios/{id}/reactivar` (`Idempotency-Key`, `usuarios.administrar`): bloquea fila, cambia `estado = 'activo'`, registra `cambio_usuario` (`reactivacion`) y bitácora.
- `POST /usuarios/{id}/restablecer-contrasena` (`Idempotency-Key`, `usuarios.administrar`): `modo` en `{"enlace", "temporal"}` y `motivo` obligatorio; cierra sesiones del usuario; en `enlace` genera `enlace_recuperacion` y publica `contrasena_solicitada`; en `temporal` genera contraseña según D2 y marca `debe_cambiar_contrasena = True`; registra `cambio_usuario` (`restablecimiento`) y bitácora.

**Aceptación**
- Pruebas: autodesactivación → 409; desactivar invalida inmediatamente la sesión activa del usuario afectado (su siguiente request da 401); reactivar permite volver a ingresar; líder intentando editar/desactivar → 403; prueba de concurrencia en `PATCH /usuarios/{id}` con misma `version`.

---

### T6 · Historial de usuarios y consulta de roles (`GET /usuarios/cambios`, `GET /roles`, `GET /roles/{id}`)

**Hacer** [API 15], [API 16], [MD 4]:
- `GET /usuarios/cambios` (`usuarios.administrar`): lista paginada con lista blanca de filtros (`desde`, `hasta`, `accion`, `q`), rango de fechas con tope.
- `GET /roles` (`roles.consultar`): lista los 11 roles con descripción, alcance, permisos del rol, permisos reservados al líder y conteo de usuarios activos.
- `GET /roles/{id}` (`roles.consultar`): detalle del rol con lista de permisos (indicando `reservado_lider` y `alcance`) y usuarios activos con ese rol.

**Aceptación**
- Pruebas: permisos (no `admin_ti` → 403), filtro desconocido → 400 `filtro_no_permitido`, conteo de usuarios activos correcto tras desactivar/reactivar.

---

### T7 · Resumen de Inicio Admin TI y semillas de líderes

**Hacer** [API 4], [LT 5.4], guía B1 T20:
- Crear `backend/sgda/modulos/acceso/resumen.py` registrando el proveedor de resumen de `admin_ti` en `inicio.registrar_resumen` (D3).
- Completar en `backend/sgda/semillas/acceso.py` los 4 usuarios líderes faltantes (D4) de forma idempotente, usando la misma contraseña de desarrollo leída del secreto.

**Aceptación**
- `GET /panel` como `rgomez` (`admin_ti`) devuelve los bloques de resumen de Admin TI.
- `python -m sgda.semillas --grupo acceso` corrido dos veces no duplica registros y los 11 roles tienen al menos un usuario semilla para pruebas.

---

### T8 · Frontend: Ingreso, Recuperar/Restablecer contraseña y Mi cuenta

**Hacer** en `frontend/src/features/acceso/` siguiendo las fichas `ingreso.md`, `recuperar-contrasena.md`, `restablecer-contrasena.md`, `mi-cuenta.md` y sus nodos de Figma:
- `IngresoPage`: formulario de usuario y contraseña, manejo de 401/403/429, redirección a la ruta original o a `/cuenta/cambiar-contrasena` si `debe_cambiar_contrasena === true`.
- `RecuperarContrasenaPage` (con estado «Revisa tu correo») y `RestablecerContrasenaPage` (con estado «Enlace vencido» e indicadores de los 4 requisitos de contraseña).
- `MiCuentaPage`: vista y edición de correo/teléfono/cargo (nombre, documento, rol y dependencia deshabilitados con sus textos de ayuda exactos de [CF «Mi cuenta»]) + formulario «Cambiar contraseña» con aviso de cierre de sesiones en otros equipos y `SalirSinGuardar`.

**Aceptación**
- Pruebas Vitest + Testing Library + MSW para todos los flujos y errores (401, 403, 409 `contrasena_reutilizada`, 409 `enlace_vencido`, flujo forzado `debe_cambiar_contrasena`).
- Sin errores de `axe`; capturas en 1440 y 390 px.

---

### T9 · Frontend: Administración TI y gestión de usuarios para líderes

**Hacer** en `frontend/src/features/acceso/` siguiendo `inicio-admin.md`, `usuarios.md`, `detalle-editar-usuario.md`, `roles-y-permisos.md`, `historial-usuarios.md`:
- `InicioAdminPage` (consume `/panel` con los bloques de T7).
- `UsuariosPage` (filtros, búsqueda `q`, botón «Nuevo usuario» visible para `admin_ti` y para líderes con `usuarios.crear_de_su_rol`, acotando el selector de rol y `permisos_extra` cuando es líder).
- `DetalleEditarUsuarioPage`: edición con `version` y `motivo`, diálogo «Desactivar usuario» con notificación que incluye acción «Deshacer» (`POST /usuarios/{id}/reactivar`), diálogo «Restablecer contraseña» (`enlace` o `temporal`).
- `RolesPermisosPage` (lista y detalle de rol) e `HistorialUsuariosPage` (`GET /usuarios/cambios`).
- Registrar todas las rutas en `src/rutas/` con `<ConPermiso>`.

**Aceptación**
- Pruebas Vitest + MSW para `admin_ti` y para un líder (verificando que el líder no ve acciones reservadas a `admin_ti`).
- `npm run lint`, `npm test`, `npm run build` y `axe` en verde en 1440 y 390 px.

---

## 5. Permisos que usa o mantiene P1

| Permiso | Roles | Reservado al líder | Otorgable por usuario | Uso en P1 |
|---|---|---|---|---|
| `usuarios.crear_de_su_rol` | Todos los líderes (`*_lider`) | Sí | No | `GET /usuarios` (su rol), `GET /usuarios/{id}` (su rol), `POST /usuarios` (solo su rol general) |
| `usuarios.administrar` | `admin_ti` | — | No | CRUD completo de usuarios, desactivar, reactivar, restablecer, `GET /usuarios/cambios` |
| `roles.consultar` | `admin_ti` | — | No | `GET /roles`, `GET /roles/{id}` |
| `dietas.cancelar` *(referenciado)* | Ninguno por rol | No | **Sí** (`rol_base_permitido = nutricion`) | Único permiso otorgable en `permisos_extra` en el MVP |

---

## 6. Lo que P1 publica para los demás (contrato interno)

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `acceso.servicio` | `autenticar`, `cerrar_sesion`, `datos_me`, `verificar_permiso` | Contrato base mantenido para todos los módulos y `core.seguridad` |
| `acceso.servicio` | `obtener_usuario_resumen(db, usuario_id)` | Consulta de nombre/estado sin que otros módulos lean la tabla `usuario` directamente |
| `frontend/src/features/acceso/` | Pantallas de ingreso, recuperación y Mi cuenta | Flujo de autenticación común para los 6 roles |

---

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | B1 escribió `/auth/login`, `/auth/logout` y `/auth/me` aunque `acceso` pertenece a P1 | Acordado en B1 D1 y sección 7.4: P1 hereda esos archivos y los extiende sin romper su contrato |
| 7.2 | [CF «Mi cuenta»] no aclara si el usuario tiene sesiones concurrentes o sesión única | Aplicar [SUP S-39]: se permiten sesiones concurrentes; cambiar contraseña cierra las demás sesiones |
| 7.3 | [API 3] menciona 10 intentos fallidos por minuto → 429, sin aclarar si hay bloqueo temporal por cuenta | Aplicar [SUP S-38]: no hay bloqueo por cuenta en el MVP; el límite por IP lo aplica Nginx |
| 7.4 | `PATCH /cuenta` vs `cambio_usuario` y envío de enlaces/claves en trabajador separado | La autoedición en `PATCH /cuenta` (sin `motivo`) se registra solo en `bitacora` (`cambio_usuario` queda para gestión administrativa con `motivo`). La generación de `token_plano`/enlace (invalidando enlaces previos activos) y de contraseña temporal se ejecuta en el manejador del `trabajador` al despachar `contrasena_solicitada` / `usuario_creado`, evitando estado en RAM entre contenedores |
| 7.5 | Código 409 `operacion_no_permitida`, usuario técnico `sistema` y `DELETE` en `usuario_permiso` | Se registra `Codigos.OPERACION_NO_PERMITIDA` (`409 operacion_no_permitida`) para autodesactivación, autocambio de rol y cualquier mutación/restablecimiento del usuario técnico `sistema` (excluido también de `GET /usuarios`). `infra/mysql/post-migracion-permisos.sql` otorga `GRANT DELETE ON sgda.usuario_permiso` a `sgda_app` por ser tabla pivote sin borrado lógico; el historial queda en `cambio_usuario` y `bitacora` |

---

## 8. Definición de terminado de P1

- [ ] `POST /auth/recuperar-contrasena`, `POST /auth/restablecer-contrasena`, `GET/PATCH /cuenta`, `PATCH /cuenta/contrasena` y todos los endpoints de [API 15] implementados y probados contra MySQL 8.
- [ ] Política de contraseñas (12 chars, mayúscula, minúscula, número, últimas 5) y cierre de sesiones al cambiar contraseña o desactivar cuenta verificados por pruebas.
- [ ] Alcance de líderes estrictamente validado (403 si intentan crear líderes o usuarios de otro rol, o editar/desactivar).
- [ ] Todos los cambios quedan en `cambio_usuario` (con `motivo`) y en `bitacora` en la misma transacción; nunca datos personales ni tokens en logs o eventos.
- [ ] Semillas de los 4 líderes restantes funcionando de forma idempotente y resumen de `admin_ti` visible en `/panel`.
- [ ] Las 9 fichas de `docs/prototipo/p1/` implementadas en frontend, en 1440 y 390 px, con pruebas Vitest + MSW + `axe` en verde.
- [ ] `lint-imports`, `pytest`, `ruff`, `npm run lint`, `npm test` y `npm run build` en verde; `docs/sprints/` actualizado.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete P1 (módulo `acceso` completo en backend y pantallas de ingreso, Mi cuenta y Administración TI en frontend) del SGDA siguiendo `docs/guias/paquetes/p1-acceso-y-usuarios.md`. Lee primero la guía completa, las secciones marcadas «Leer antes de empezar» en su tabla 0.3 y el código existente en `backend/sgda/modulos/acceso/`. Recuerda que `acceso` es nivel 1 (no importa `auditoria` directamente), no hay enumeración de usuarios ni bloqueo por cuenta (S-38), y todo cambio en cuentas exige `motivo` y queda en `cambio_usuario` y `bitacora`. Trabaja una tarea a la vez, en orden, empezando por T0. Ahora haz T0 y dime qué decisiones de la sección 3 necesitas que te responda.

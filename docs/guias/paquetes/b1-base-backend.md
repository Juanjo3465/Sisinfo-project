# Guía de implementación · B1 · Base backend

Ubicación en el repositorio: `docs/guias/paquetes/b1-base-backend.md`. Versión 1.0 · 29 nov 2026.
Paquete B1 del plan de construcción del MVP (4 puntos, días 1 a 3, persona B). Requisitos: RNF-01, RNF-07.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, con qué restricciones y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee completas las secciones citadas en la tabla 0.3 marcadas como «Leer antes de empezar».
2. Trabaja **una tarea a la vez** (sección 4), en el orden dado. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas, sin contar la migración inicial ni archivos generados) con sus pruebas.
3. Antes de cada tarea, vuelve a leer las secciones citadas en ella. Si un detalle no está en esta guía, **la fuente manda**; si la fuente tampoco lo dice, no inventes una regla de negocio: detente y pregunta (sección 3).
4. Cuando dos documentos se contradigan, aplica la sección 7 («Inconsistencias conocidas»). Si encuentras una contradicción nueva, no la resuelvas en silencio: anótala en la descripción del pull request.
5. Nombres del dominio en español, iguales al modelo y al glosario (`periodo`, `franja`, `bitacora`); palabras técnicas de la librería pueden ir en inglés [LT 13.1].
6. Al terminar cada tarea, entrega en la descripción del pull request: qué hiciste, cómo probarlo (comandos), qué quedó pendiente y qué decisiones tomaste (con la fuente que las respalda).

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de la sección 15 de los lineamientos [LT 15] más los criterios de aceptación de la tarea.
- Responde los puntos de la sección 3 antes de que el agente llegue a la tarea que los necesita.
- B1 es dueño del esquema: después de la tarea T7, toda migración de otro paquete la revisas tú [LT 9.2].
- No aceptes código que «funciona» pero rompe una restricción de la sección 2: esas reglas protegen a los demás paquetes.

### 0.3 Documentos fuente

Abreviaturas usadas en las citas: **[LT n]** lineamientos técnicos, sección n; **[API n]** mapa de API; **[MD n]** modelo de datos; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[PLAN]** plan de construcción.

| Abrev. | Documento | En el repositorio | En el proyecto de Claude | Leer antes de empezar |
|---|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | `claude/lineamientos-tecnicos.md` | 1, 2, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15 (todo menos 3 y 4) |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | `claude/mapa-api.md` | 1 completa, 2, 3, 17 |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | `claude/modelo-datos.md` | 1, 3, 14, 15 (y cada sección de tablas en T7) |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | `claude/decisiones-tecnicas.md` | Todo «Aprobado» |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | `claude/supuestos-por-confirmar.md` | S-16, S-27 |
| PLAN | Plan de construcción | — | https://claude.ai/artifact/1gpUa2yHV8nYrEH8i7fBff | Tablas de paquetes, «Pantallas, endpoints y tablas», «Orden de trabajo», «Reglas para trabajar en paralelo» |

Orden de autoridad cuando algo no cuadra: respuestas del cliente y supuestos [DT «Respuestas del cliente», SUP] → modelo de datos (tablas y reglas del negocio) → mapa de API (contrato) → lineamientos (cómo se programa) → plan (quién y cuándo). Entre dos versiones del mismo tema, manda la más reciente.

---

## 1. Qué entrega B1 y qué no

### 1.1 Entrega [PLAN, fila B1; PLAN «Pantallas, endpoints y tablas», fila B1]

| Pieza | Detalle | Fuente |
|---|---|---|
| Proyecto del backend | Estructura de carpetas, dependencias fijadas, herramientas de calidad | [LT 2], [LT 5.2] |
| Esquema completo | Modelos SQLAlchemy y migración inicial de **las 70 tablas** del modelo v1.6.1 (el plan dice «60 tablas del modelo v1.1»: está desactualizado, ver 7.1) | [MD 3], [MD 4–14] |
| `core` | Configuración, sesión de BD y transacciones (`@caso_de_uso`), tiempo, errores, paginación, eventos, trabajos, idempotencia, utilidades de exportación segura, parámetros del sistema | [LT 5.1], [LT 6–8], [LT 11.4], [LT 12] |
| `auditoria` | Bitácora de solo inserción y registro de eventos de seguridad | [LT 5.1], [MD 14], [API 1.11] |
| Sesión, CSRF y permisos | Cookie de sesión con hash, CSRF, `usuario_actual`, `exigir_permiso` (rol + permisos por usuario), permisos reservados al líder | [LT 11.1], [LT 11.3], [API 1.3–1.4] |
| Proceso trabajador | `python -m sgda.trabajador`: eventos, trabajos con préstamo, latido y tareas programadas | [LT 8], [MD 14] |
| Endpoints | `/auth/me`, `/salud`, `/trabajos/{id}`, `/configuracion`, `PATCH /configuracion/{clave}` | [API 2], [API 3] |
| Infraestructura | Docker Compose con Nginx, backend, trabajador, MySQL y MinIO; secretos en `/run/secrets`; usuarios de base de datos; configuración de Nginx | [LT 3], [LT 8.1], [LT 9.3], [LT 11.7] |
| Control de dependencias y CI | Archivos de bloqueo, `pip-audit`, `npm audit`, `gitleaks`, Dependabot o Renovate, `import-linter`, una sola cabeza de Alembic | [LT 11.8], [LT 13.4] |
| Semillas base | Mecanismo de semillas y las semillas de `core` (parámetros, tareas) y de acceso mínimo (roles, permisos, un usuario por rol del prototipo) | [LT 13.6], [MD 14] |
| ADR iniciales | 001 a 006 | [LT 13.5] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién | Fuente |
|---|---|---|
| Ingreso completo, recuperar contraseña, Mi cuenta, usuarios, roles y su administración | P1 (B1 deja solo lo mínimo de 4.9) | [PLAN fila P1], [API 3], [API 15] |
| `archivos` (MinIO con permiso) y el flujo común de cargas | B2 (B1 solo levanta MinIO en Compose) | [LT 5.1], [PLAN fila B2] |
| Módulo `inicio` (`/panel`, `/notificaciones`) | F1 | [LT 5.1], [PLAN fila F1] |
| Servicio y botón de exportación, `…/exportar` | P11 (B1 entrega solo las funciones seguras de escritura de 4.17) | [PLAN «Reglas para trabajar en paralelo», regla 1] |
| La lógica de las tareas `marcar_versiones_definitivas`, `revisar_limites_envio`, `cerrar_periodos` | P3, P5/P9 y P9 (B1 deja el mecanismo y el registro) | [MD 14] |
| Pantallas | Ninguna | [PLAN «Pantallas, endpoints y tablas», fila B1] |

### 1.3 Quién depende de B1 [PLAN «Qué necesita cada paquete»]

Todos los paquetes necesitan de B1 las tablas, la sesión y los permisos desde el día 3. Por eso el orden de la sección 4 deja primero lo que desbloquea a los demás (T1 a T10) y después lo que solo usa el trabajador.

---

## 2. Restricciones que no se negocian

Cada una con su fuente. Si una tarea parece pedir romper alguna, detente y pregunta.

**Arquitectura**

1. Monolito modular; un módulo solo importa de **niveles inferiores** y de otro módulo **solo su `servicio` público** [LT 5.1], [LT 5.3]. `core` (nivel 0) no importa ningún módulo; `auditoria` y `acceso` (nivel 1) solo `core`.
2. `import-linter` verifica las reglas en CI; un import que las rompa falla la construcción [LT 5.3].
3. **Nadie arranca nada al importarse** ni en el `lifespan` de FastAPI: ni bucles, ni hilos, ni tareas [LT 5.3 regla 6].
4. **Registro en vez de importación:** lectores, resúmenes, manejadores de eventos, de trabajos y tareas programadas se registran al importarse su módulo; `main.py` y `trabajador.py` importan esos archivos [LT 5.4].
5. El backend **no guarda estado en memoria** (sesiones, cachés, contadores): todo en MySQL o MinIO [LT 1 principio 2].
6. **Ninguna petición hace trabajo pesado**; lo que tarda va al trabajador con avance visible [LT 1 principio 6], [DT «Eventos y trabajos»].

**Transacciones y concurrencia**

7. Una transacción por caso de uso, abierta y cerrada por `core`; **ningún módulo llama `commit()` ni `rollback()`** [LT 7.2].
8. Endpoints `def` síncronos; nunca `async def` con código bloqueante [LT 7.1].
9. `usuario_actual` usa **su propia sesión de BD corta** [LT 7.2 regla 5], [DT «Concurrencia»].
10. Ediciones con columna `version` y 409 `cambio_concurrente`; cambios de estado con `FOR UPDATE`, bloquear primero y validar después, orden fijo periodo → versión → envío → registros [LT 7.3], [LT 7.4].
11. `innodb_lock_wait_timeout` ≈ 5 s; reintento único ante deadlock (error 1213) [LT 7.4], [LT 7.2].

**Base de datos**

12. MySQL 8, InnoDB, `utf8mb4`, collation `utf8mb4_0900_ai_ci`; instantes `DATETIME(6)` en UTC terminados en `_en`; fechas de servicio `DATE` locales de Bogotá; dinero `DECIMAL(14,5)` (precios unitarios) y `DECIMAL(16,5)` (valores y totales), nunca `FLOAT`; estados `VARCHAR(30)` con `CHECK` [MD 1], [LT 9.1].
13. **Nunca `DELETE`** en datos del negocio; solo se depuran tablas técnicas [MD 1], [LT 9.1].
14. Claves foráneas siempre declaradas, también entre módulos, `ON DELETE RESTRICT` [MD 1], [LT 5.3 regla 7].
15. Únicos condicionales con columna generada `STORED` que vale `NULL` cuando la regla no aplica [MD 1].
16. El esquema solo cambia con Alembic; un solo historial; CI falla con más de una cabeza [LT 9.2].
17. Usuario `sgda_app` sin `UPDATE` ni `DELETE` sobre `bitacora` [LT 9.1], [LT 9.3].

**Seguridad**

18. Sesión de servidor en cookie `sgda_sesion` (32 bytes aleatorios, `HttpOnly; Secure; SameSite=Strict`); en la tabla se guarda **el hash**; vence a los 10 min sin uso (configurable) y a las 12 h; **no JWT**; **sin verificación en dos pasos** [LT 11.1], [API 1.3], [DT «Seguridad»].
19. CSRF: cookie `sgda_csrf` legible, encabezado `X-CSRF-Token` en todo lo que no sea GET; sin él, 403 `csrf_invalido` [API 1.3].
20. **El código revisa el permiso, nunca el nombre del rol**; los permisos de un usuario son los de su rol más los suyos (`usuario_permiso`) [LT 11.3], [MD 4].
21. Argon2id con `argon2-cffi` (m = 19 MiB, t = 2, p = 1) y rehash al ingresar [LT 11.2].
22. Secretos solo en secretos de Docker Compose (`/run/secrets`); `.env` solo para configuración no secreta; nada de secretos en imagen, repositorio ni variables de entorno [LT 11.7].
23. **Nunca datos personales** en URL, registros (logs), eventos ni datos de trabajos [LT 6 reglas de eventos 2], [LT 11.5], [LT 11.6].
24. Nunca datos reales fuera de producción: desarrollo y pruebas usan solo semillas [LT 11.5].
25. Solo SQLAlchemy o consultas con parámetros; nunca SQL armado con texto [LT 11.3].

**API**

26. Formato único de error `{"error": {"codigo", "mensaje", "campos"}}`; códigos y mensajes del glosario, sin trazas [LT 12], [API 1.9].
27. Listas `{"elementos", "total", "pagina", "tamano"}`; 50 por defecto, 200 máximo; filtro desconocido → 400 `filtro_no_permitido` [API 1.5], [LT 9.4].
28. Todo POST salvo `/auth` lleva `Idempotency-Key`; repetida del mismo usuario devuelve la misma respuesta exitosa; vale 24 h [API 1.6], [LT 7.4 regla 7].
29. Tareas pesadas responden 202 con `trabajo` y `recurso` [API 1.7].
30. Toda escritura queda en la bitácora, también ingresos fallidos, 403, exportaciones y descargas [API 1.11].

**Forma de trabajo**

31. Commits `tipo(modulo): descripción` en español; ramas `b1/<tema>` [LT 13.3].
32. Supuestos: se implementan tal como dicen, fáciles de cambiar y con prueba `test_sNN_…`; lo «Fuera del MVP (Should)» no se construye [LT 13.7].
33. Antes de agregar una librería, se justifica en el pull request [LT 11.8].

---

## 3. Decisiones que el agente no toma solo

Llévalas a quien supervisa. Cada una trae una propuesta por defecto, para que la respuesta sea rápida.

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| D1 | ¿Quién escribe el ingreso mínimo (`POST /auth/login` y `/auth/logout`) para que todos puedan probar desde el día 3? Es de P1 [API 3] | B1 escribe en `acceso` una versión mínima que cumple las reglas de [API 3] (mismo 401 para usuario o contraseña, sesión nueva, cuenta desactivada → 403); P1 la extiende con `debe_cambiar_contrasena`, recuperación y Mi cuenta. Se acuerda con P1 el día 1 | T9 |
| D2 | `parametro_sistema` no tiene columna `version`, pero [API 1.6] pide `version` en todo PATCH | Agregar `version` a `parametro_sistema` y actualizar [MD 14] en el mismo pull request | T7 |
| D3 | `vigilar_transacciones` necesita privilegios (`PROCESS`, `CONNECTION_ADMIN`) que `sgda_app` no tiene [LT 7.5], [LT 9.3] | Un cuarto usuario `sgda_vigilancia` con solo esos privilegios, con su propio secreto, usado únicamente por el trabajador; ADR corto | T14 |
| D4 | Catálogo inicial de permisos: no existe una lista cerrada en los documentos | Usar la propuesta de la sección 5 y que cada paquete agregue o corrija los suyos por pull request | T9 |
| D5 | Plataforma de CI | GitHub Actions y Dependabot (los documentos mencionan Dependabot o Renovate [LT 11.8]) | T21 |
| D6 | Gestor de dependencias de Python | `uv` con `uv.lock` (los lineamientos aceptan `requirements` con hashes o `uv.lock` [LT 11.8]) | T1 |
| D7 | Qué hace la idempotencia si la misma clave llega con otra ruta o mientras la primera sigue en curso (no está escrito) | Otra ruta: 400 `datos_invalidos` («Esta clave ya se usó en otra acción»). En curso: 409 `tarea_en_curso`. Anotarlo en [API 1.6] | T10 |

---

## 4. Tareas en orden

Cada tarea: qué hacer, detalles que importan, criterios de aceptación y fuentes. Las tareas T1 a T10 desbloquean a los demás paquetes: apúntalas a los días 1 a 3.

### T0 · Preparación (sin código)

- Leer la tabla 0.3.
- Llevar las decisiones D1, D2, D4, D6 a quien supervisa.
- Revisar con F1 cómo comparten Nginx, CI y Docker Compose (F1 aporta el build del frontend, B1 el resto).

### T1 · Repositorio y herramientas

**Hacer**

- Estructura de [LT 2 «Estructura del repositorio»] completa, con carpetas vacías (`__init__.py`) para los 14 módulos y el archivo de capas de cada uno solo cuando se use [LT 5.2].
- `backend/pyproject.toml` con dependencias fijadas: FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, pydantic-settings, PyMySQL o mysqlclient, `argon2-cffi`, `openpyxl`, `defusedxml`, `xlrd` 2.x, `minio` o `boto3`, Gunicorn, Uvicorn. De desarrollo: `pytest`, `ruff`, `import-linter`, `pip-audit`, cliente de pruebas de FastAPI (httpx) [LT 2].
- Archivo de bloqueo (D6).
- `ruff` (lint y formato) y `pytest` configurados; `.pre-commit-config.yaml` con `ruff` y `gitleaks` [LT 11.7], [LT 13.1].
- `backend/.importlinter` con el contrato de niveles de [LT 5.3] y un contrato `internos-<modulo>` por cada módulo (prohíbe importar `modelos`, `repositorio`, `api` y `esquemas` de otro módulo). Verifica si tu versión de `import-linter` admite `|` para hermanos; si no, usa `independence` o contratos aparte [LT 5.3, nota].
- Prueba que demuestre el contrato: un import prohibido en un archivo temporal hace fallar `lint-imports` (se borra después).

**Aceptación**

- `ruff check`, `ruff format --check`, `pytest` y `lint-imports` corren en verde en un repositorio recién clonado.
- `gitleaks` en el pre-commit detecta un secreto de prueba.

### T2 · Infraestructura: Docker Compose, MySQL, MinIO y Nginx

**Hacer**

- `infra/docker-compose.yml` con `nginx`, `backend`, `trabajador`, `mysql`, `minio` y un servicio `migraciones` de un solo uso que corre `alembic upgrade head` con el usuario `sgda_migraciones` [LT 8.1], [LT 13.6].
- `backend` con Gunicorn y trabajadores Uvicorn (unos 4) y `--timeout 90`; `trabajador` con `python -m sgda.trabajador` y `restart: unless-stopped` [LT 8.1]. Ambos con la misma imagen.
- Secretos de Compose (`/run/secrets/…`): `bd_aplicacion`, `bd_migraciones`, `bd_lectura`, `bd_raiz` (solo para el contenedor de MySQL), `minio_clave`, `clave_sesion`, `correo_saliente` y, si se aprueba D3, `bd_vigilancia`. Cada servicio monta solo los suyos [LT 11.7].
- `infra/secretos.ejemplo/` con un archivo por secreto **sin valor** y un README que dice dónde se guardan (gestor de contraseñas del equipo en desarrollo; TI del hospital en producción) [LT 11.7].
- Script de inicio de MySQL que crea `sgda_app`, `sgda_migraciones` y `sgda_lectura` con los permisos de [LT 9.3]. Como la bitácora se crea después por migración, los permisos por tabla se aplican en la propia migración inicial (T7) o en un script que corre después: `sgda_app` con `SELECT, INSERT, UPDATE` en todo y **solo `SELECT, INSERT`** en `bitacora`.
- Configuración de MySQL: `innodb_lock_wait_timeout=5`, `default-time-zone='+00:00'`, `character-set-server=utf8mb4`, `collation-server=utf8mb4_0900_ai_ci`, `sql_mode` estricto, `wait_timeout` mayor que `pool_recycle` (280 s en [LT 7.2]), `max_connections` mayor que procesos × (pool + overflow) + trabajador [LT 7.1].
- MinIO con su bucket creado al arrancar (un servicio de inicio o el propio backend en una orden de administración, no en el `lifespan`).
- Imagen del backend: usuario sin privilegios, `tzdata` instalado (zona `America/Bogota`), sin herramientas de compilación en la imagen final.
- `infra/nginx/` con la configuración de referencia de [LT 3], `seguridad.conf` y `proxy.conf` (encabezados `X-Forwarded-*`, `proxy_read_timeout 60s`). Además: `location = /api/v1/salud` solo para la red interna (`allow` la red de Docker y la del hospital, `deny all`) [API 2]; límite en `/api/v1/auth/recuperar-contrasena` igual que en el ingreso [LT 3]; certificado de desarrollo autofirmado generado por un script, nunca guardado en el repositorio.
- En Gunicorn o Uvicorn, `forwarded_allow_ips` solo para la IP de Nginx, para que la IP de la bitácora sea la real del usuario y no se pueda falsificar.

**Aceptación**

- `docker compose up` levanta todo sin instalar nada a mano [LT 13.6]; `curl -k https://localhost/api/v1/salud` desde la máquina anfitriona responde (o 403 desde fuera de la red permitida).
- `docker compose exec mysql` con `sgda_app`: `DELETE FROM bitacora` y `UPDATE bitacora` fallan por permisos.
- Ningún secreto aparece en `docker inspect` como variable de entorno.
- Respuesta de Nginx con los cuatro encabezados de seguridad en `/`, `/assets/…` y `/api/…` [LT 3, nota de `add_header`].
- El registro de accesos de Nginx guarda `$uri` (sin parámetros) [LT 3].

### T3 · `core`: configuración, tiempo y registros

**Hacer**

- `core/config.py` con pydantic-settings: lee `.env` para lo no secreto (`ENTORNO`, `BD_HOST`, `BD_NOMBRE`, `MINIO_URL`, `ZONA_HORARIA=America/Bogota`, `ORIGEN_PUBLICO`) y `secrets_dir="/run/secrets"` para lo secreto. Expone `ajustes.url_bd` armada con el secreto [LT 7.2 ejemplo], [LT 11.7].
- `core/tiempo.py`: `ahora_utc()`, `fecha_local(instante)`, `a_local(instante)`, `inicio_del_dia_local(fecha)` con `zoneinfo`. Una sola fuente de «ahora», sustituible en pruebas [MD 1], [API 1.1].
- `core/registro.py`: registros en JSON con identificador por petición, nivel y módulo [LT 11.6]. Middleware que toma `X-Request-ID` de Nginx o genera uno, lo guarda en un `contextvar` y lo devuelve en la respuesta. Filtro que impide registrar cuerpos de petición, cookies y encabezados `Authorization`, `Cookie`, `X-CSRF-Token`.

**Aceptación**

- Prueba: una fecha a las 23:30 de Bogotá en UTC da la fecha local correcta (día anterior en UTC).
- Prueba: un registro de una petición incluye `id_peticion` y no incluye la cookie.

### T4 · `core.db`: motor, sesiones y `@caso_de_uso`

**Hacer**

- `core/db.py` como en [LT 7.2]: `Base`, `motor` con `pool_pre_ping=True` y `pool_recycle=280`, `FabricaSesion(expire_on_commit=False)`, dependencia `sesion_bd()` y decorador `caso_de_uso` que abre la transacción, confirma antes de responder y reintenta una vez ante deadlock 1213.
- Convención de nombres de restricciones en `Base.metadata` (`ix_`, `ux_`, `fk_`, `ck_`, `pk_`) para que Alembic genere nombres estables.
- Ayudas de concurrencia en `core/concurrencia.py`:
  - `bloquear(db, Modelo, id)` con `with_for_update()` por clave primaria [LT 7.4 regla 3];
  - `mensaje_conflicto(que, quien, cuando)` que arma el texto «Este piso ya fue confirmado por J. Ríos a las 12:48.» con la hora en Bogotá [LT 7.4 regla 5];
  - documentación (docstring) del orden de bloqueo periodo → versión → envío → registros [LT 7.4 regla 2].

**Aceptación**

- Prueba contra MySQL en Docker: dos casos de uso que se bloquean en orden cruzado provocan deadlock; el que pierde se reintenta una vez y termina.
- Prueba: una excepción dentro de un `@caso_de_uso` deja la base sin cambios.
- Prueba: llamar `db.commit()` dentro de un módulo está prohibido por una regla de `ruff` o por una prueba que busca `commit(` y `rollback(` fuera de `core` (elige una y documéntala).

### T5 · `core.errores` y formato de respuesta

**Hacer**

- Excepciones `DatosInvalidos(campos, mensaje=None)`, `SinPermiso`, `NoEncontrado`, `Conflicto(mensaje, codigo)` y `SinSesion` [LT 12].
- Un solo juego de manejadores que las traduce al formato de [API 1.9]:
  - `RequestValidationError` → 400 `datos_invalidos` con `campos` por campo; un parámetro no declarado en un esquema `extra="forbid"` de consulta → 400 `filtro_no_permitido`; rango de fechas fuera de tope → 400 `rango_invalido`;
  - `StaleDataError` de SQLAlchemy → 409 `cambio_concurrente` con «Otra persona cambió este registro; recarga para ver sus cambios.» [LT 7.3];
  - cualquier otra excepción → 500 con mensaje genérico y el `id_peticion` como «Código para soporte», sin traza.
- Los códigos 409 de [API 1.9] como constantes en un solo lugar, para que los demás paquetes no escriban cadenas sueltas.
- OpenAPI en `/api/v1/docs` solo cuando `ENTORNO=desarrollo` [API, encabezado].

**Aceptación**

- Pruebas por cada traducción (400 por campo, 400 filtro, 403, 404, 409 de cada tipo, 409 por `version`, 500 sin traza).

### T6 · `core.paginacion` y filtros

**Hacer**

- `FiltrosBase` (Pydantic, `extra="forbid"`) con `pagina` (≥ 1), `tamano` (1 a 200, 50 por defecto) y `q` (máximo 60) [API 1.5], [LT 9.4].
- `RangoFechas` con `desde`/`hasta`: si no llegan, los últimos 15 días; tope de 93 días, o 366 en consultas agrupadas (parámetro de la clase) [API 1.5].
- `Pagina[T]` genérica y una función `paginar(db, consulta, filtros)` con orden estable [LT 9.4 regla 7].

**Aceptación**

- Pruebas: valores por defecto, 94 días → 400 `rango_invalido`, `tamano=201` → 400, parámetro desconocido → 400 `filtro_no_permitido`.

### T7 · Modelos y migración inicial de las 70 tablas

Es la tarea más larga. Puede ir en varios pull requests por grupo de módulos, pero **una sola migración inicial** al final (`core_esquema_inicial`), para que el historial arranque limpio.

**Hacer**

- Un `modelos.py` por módulo con sus tablas, siguiendo columna por columna las secciones 4 a 14 del modelo: tipos, nulos (**N**), únicos (**UK**), claves foráneas (**FK**), `CHECK` (**CK**), columnas generadas e índices [MD 1], [MD 4–14]. Tablas por módulo en [MD 3].
- Reglas transversales [MD 1]: `BIGINT UNSIGNED` en tablas de alto volumen (filas de carga, dietas, observaciones, peticiones, marcaciones, servicios prestados, bitácora, eventos, trabajos), `INT UNSIGNED` en las demás; `version INT UNSIGNED NOT NULL DEFAULT 1` con `version_id_col` en tablas editables; `creado_en` y `creado_por` en todas las del negocio [LT 9.1]; FK con `ON DELETE RESTRICT`.
- Únicos condicionales con `Computed(..., persisted=True)` e índice único, como el ejemplo de `peticion_extra.clave_unica` [LT 14 «modelos.py»]. Revisa [MD 15] para no olvidar ninguno.
- `parametro_sistema` con `version` si se aprueba D2.
- Permisos de la bitácora para `sgda_app` en la migración (o el script de T2).
- Quien supervisa reparte la revisión: cada dueño revisa los modelos de sus tablas antes de unir [LT 9.2].
- Después de esta tarea, **cada paquete es dueño de los `modelos.py` de su módulo** y de sus migraciones siguientes; B las revisa [LT 9.2], [PLAN «Reglas», regla 1].

**Aceptación**

- `alembic upgrade head` sobre una base vacía crea exactamente las 70 tablas de [MD 3] (prueba que compara el conjunto de nombres) y `alembic heads` devuelve una sola cabeza.
- `alembic check` (o `--autogenerate` de prueba) no encuentra diferencias entre modelos y base.
- Prueba por cada único condicional de [MD 15]: insertar dos filas que deben chocar falla; dos con `NULL` no chocan.
- Prueba: un `DELETE` sobre una fila referenciada falla por `RESTRICT`.

### T8 · `auditoria`: bitácora

**Hacer**

- `auditoria/servicio.py` con `registrar(db, usuario, accion, tabla=None, registro_id=None, antes=None, despues=None)`: inserta en la misma transacción del caso de uso, con `en`, `usuario_id`, `rol`, `ip` e `id_peticion` tomados del contexto de la petición [MD 14], [LT 6 «Casos definidos»: si falla, no se guarda la operación].
- `antes` y `despues` solo con los campos cambiados [API 1.11]. Ayuda `diferencias(antes: dict, despues: dict)`.
- Acciones de [MD 14] como constantes (`crear`, `modificar`, `anular`, `publicar`, `aprobar`, `exportar`, `descargar`, `ingreso_fallido`, `permiso_negado`…); los paquetes agregan las suyas.
- Eventos de seguridad (403, ingreso fallido): ocurren cuando el caso de uso se revierte, así que se escriben en **una sesión aparte y corta** con `registrar_evento_seguridad(...)`. Para que `core` (manejador de `SinPermiso`) pueda llamarla sin importar `auditoria`, `core.seguridad` expone `registrar_al_negar(funcion)` y `auditoria` se registra ahí al importarse (regla 4 de la sección 2).
- No hay endpoint de consulta en el MVP [API 1.11].

**Aceptación**

- Prueba: un caso de uso que escribe deja una fila en `bitacora` con `id_peticion`; si el caso de uso falla, no queda ni la operación ni la fila.
- Prueba: un 403 deja una fila `permiso_negado` aunque el caso de uso se revierta.
- Prueba: `antes` y `despues` no contienen campos sin cambio.

### T9 · Sesión, CSRF y permisos

**Hacer en `core/seguridad.py`** (sin importar `acceso`) [LT 11.1], [LT 11.3]:

- `UsuarioActual` (dataclass inmutable): `id`, `usuario`, `nombre`, `rol`, `rol_base`, `es_lider`, `permisos: frozenset[str]`, `sesion_id`, `ip`.
- `registrar_resolutor_sesion(funcion)`: `acceso` registra la función que busca la sesión.
- Dependencia `usuario_actual(request)`: abre su propia sesión de BD corta; lee `sgda_sesion`; calcula su SHA-256; llama al resolutor; si no hay sesión válida, 401 `sin_sesion`; si el método no es GET, HEAD ni OPTIONS, compara `X-CSRF-Token` con la sesión (comparación de tiempo constante) y si no coincide, 403 `csrf_invalido` [API 1.3].
- `exigir_permiso(usuario, codigo)` → `SinPermiso` si el código no está en `usuario.permisos` [LT 11.3]. Nunca una función que pregunte por el rol.
- Contraseñas: `PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)`, `verificar()` y `necesita_rehash()` [LT 11.2].
- Ayudas para cookies (`poner_cookies_sesion`, `borrar_cookies_sesion`) con `HttpOnly; Secure; SameSite=Strict` para `sgda_sesion` y `Secure; SameSite=Strict` (sin `HttpOnly`) para `sgda_csrf`, `Path=/`.

**Hacer en `acceso`** (mínimo, según D1; P1 lo extiende):

- `resolver_sesion(db, token_hash, ahora)`: busca `sesion` por `token_hash`, revisa `vence_en` (12 h) y `ultima_actividad_en` + `sesion_inactividad_min` (de `parametro_sistema`), revisa que el usuario esté `activo` y dentro de `acceso_desde`/`acceso_hasta`, carga permisos de `rol_permiso` **más** `usuario_permiso` [MD 4], y actualiza `ultima_actividad_en` (conviene hacerlo solo si pasó más de un minuto, para no escribir en cada petición).
- `crear_sesion(db, usuario_id, ip)`: 32 bytes aleatorios para la sesión y para el CSRF, guarda sus hashes, devuelve los valores para las cookies. Al ingresar siempre se crea una sesión nueva [API 3 «Reglas»].
- `POST /auth/login` y `POST /auth/logout` mínimos (D1) con las reglas de [API 3]: 401 `credenciales_invalidas` igual para usuario o contraseña; 403 `cuenta_desactivada`; ingreso fallido a la bitácora; rehash si cambiaron los parámetros. El límite de intentos lo pone Nginx (429) [LT 3].
- `GET /auth/me` con el formato de [API 3 «Ejemplo»]: `id`, `usuario`, `nombre`, `rol`, `rol_base`, `es_lider`, `permisos` (y lo que F1 necesite para el menú: `pantalla_inicio` del rol [MD 4 `rol`]).
- Semillas: los 11 roles de [MD 4 `rol`], el catálogo de permisos de la sección 5 con `reservado_lider` y `otorgable`, `rol_permiso` (cada líder con lo de su rol general más lo reservado) y un usuario por rol con los nombres del prototipo [PLAN «Reglas», regla 4]. Ver T20.
- Ayuda para pruebas `sesion_de(cliente, usuario)` (fixture de `pytest`) que crea la sesión directamente, para que los demás paquetes prueben sin pasar por el ingreso.

**Aceptación**

- Pruebas: sin cookie → 401; cookie vencida por inactividad (con `ahora` simulado) → 401; POST sin `X-CSRF-Token` → 403 `csrf_invalido`; usuario desactivado → 401 en la siguiente petición; un usuario de Nutrición con `dietas.cancelar` en `usuario_permiso` lo tiene en `permisos`; uno sin él, no.
- Prueba: la tabla `sesion` nunca guarda el valor de la cookie (solo 32 bytes de hash).
- Prueba: un endpoint con `exigir_permiso(u, "x.reservado")` responde 403 a `nutricion` y 200 a `nutricion_lider`.
- `GET /auth/me` coincide campo por campo con [API 3].

### T10 · Idempotencia

**Hacer**

- `core/idempotencia.py` con el decorador `con_idempotencia` que usa el ejemplo de [LT 14 «api.py»].
- Tabla `clave_idempotencia` (`usuario_id`, `clave` UK con usuario, `ruta`, `estado_http`, `respuesta`, `creada_en`) [MD 14].
- Flujo: (1) en una transacción corta propia, insertar la clave en estado «en curso»; si ya existe y terminó con éxito, devolver la misma respuesta y el mismo código sin ejecutar nada; si está en curso o es de otra ruta, según D7. (2) Ejecutar el caso de uso. (3) Guardar la respuesta solo si fue exitosa (2xx); si falló, liberar la clave para que el reintento vuelva a intentar [API 1.6], [LT 7.4 regla 7].
- Encabezado obligatorio en todo POST salvo `/auth/*`: sin él, 400 `datos_invalidos` con `campos: {"Idempotency-Key": "…"}`.
- Vigencia de 24 h (la depura `depurar_tecnicas`).

**Aceptación**

- Prueba: dos POST con la misma clave → una sola ejecución, misma respuesta y código.
- Prueba de concurrencia: dos POST simultáneos con la misma clave → uno ejecuta y el otro recibe la misma respuesta o 409 `tarea_en_curso`, nunca dos ejecuciones [LT 13.2 «Concurrencia»].
- Prueba: la misma clave de otro usuario no choca.

### T11 · Eventos

**Hacer**

- `core/eventos.py`: `publicar(db, nombre, datos)` inserta en `evento_pendiente` **en la transacción del caso de uso** [LT 6 «Reglas de eventos» 3]; decorador `@eventos.al(nombre)` para registrar manejadores [LT 6 ejemplo].
- Validación al publicar: nombre en pasado y `snake_case`; `datos` solo con identificadores y valores simples (enteros, booleanos, fechas en texto ISO, listas de enteros); si llega un texto largo o un diccionario anidado, error de programación [LT 6 regla 2].
- Despacho en el trabajador: toma eventos con `FOR UPDATE SKIP LOCKED` y préstamo igual que los trabajos; corre cada manejador en su propia transacción; reintentos con espera creciente; `fallido` al llegar al máximo [LT 8.2].
- Catálogo de eventos de [API 17] como constantes (los paquetes las usan; nadie escribe el nombre a mano).

**Aceptación**

- Prueba: si el caso de uso se revierte, el evento no existe; si se confirma, el trabajador lo entrega.
- Prueba: un manejador que falla se reintenta; los demás manejadores del mismo evento no se repiten (prueba con dos manejadores, uno que falla una vez).
- Prueba: `publicar(db, "x_registrado", {"nombre": "Juan"})` falla.

### T12 · Trabajos en segundo plano y `GET /trabajos/{id}`

**Hacer**

- `core/trabajos.py` [LT 8.2], [LT 8.3]:
  - `encolar(db, tipo, datos, creado_por) -> Trabajo` (solo inserta; lo pueden llamar los trabajadores Uvicorn);
  - `@trabajos.manejador(tipo, reanudable=False)`;
  - `tomar(db, yo)` con `SKIP LOCKED`, incluidos `en_proceso` con préstamo vencido; `renovar(db, trabajo_id, yo)` condicionado al dueño, que lanza `PrestamoPerdido` si no actualizó nada; préstamo de unos 2 min renovado cada lote o cada 30 s;
  - `avanzar(db, trabajo, hechas, total)` para `avance_hechas` y `avance_total`;
  - `guardar_punto_control(db, trabajo, valor)` para que el manejador lo guarde **en la misma transacción que su lote**;
  - reintentos con espera creciente hasta `max_intentos`; `fallido` con `ultimo_error` (mensaje sin datos personales).
- `respuesta_aceptada(trabajo, recurso)` que arma el 202 de [API 1.7].
- `GET /trabajos/{id}`: solo quien lo lanzó; a otro usuario, 404 [API 2], [API 1.4 «alcance»]. Respuesta con `estado`, `avance` (`{"hechas", "total"}`), `resultado` y `mensaje` si falló.
- Un trabajo de muestra (`muestra_contar`) solo en pruebas, para probar el mecanismo de punta a punta.

**Aceptación**

- Prueba: dos trabajadores en paralelo nunca toman el mismo trabajo.
- Prueba: un trabajo cuyo trabajador «muere» (préstamo vencido) lo retoma otro; si es reanudable, sigue desde su punto de control sin repetir lotes ya guardados [LT 8.3].
- Prueba: `renovar` desde un trabajador que ya no es dueño lanza `PrestamoPerdido`.
- Prueba: `GET /trabajos/{id}` de otro usuario → 404.

### T13 · Proceso trabajador

**Hacer**

- `sgda/trabajador.py` como en [LT 8.1]: `registrar_manejadores()` importa los `manejadores.py`, `lector.py`, `resumen.py` y `tareas.py` de cada módulo; `ciclo()` repite: latido → tareas programadas vencidas → eventos → trabajos → espera corta si no hubo nada.
- Latido en `latido_trabajador` cada pocos segundos con `version_codigo` [LT 8.4], [MD 14].
- Identidad del trabajador (`yo`): nombre del contenedor + PID.
- Apagado ordenado con SIGTERM: termina el lote en curso, no toma más, sale.
- Solo el trabajador ejecuta; nadie más llama a `ciclo()` [LT 8.1].

**Aceptación**

- `docker compose up` deja el latido actualizándose; `docker compose kill trabajador` lo reinicia (`restart: unless-stopped`).
- Prueba: importar `sgda.main` no arranca ningún hilo ni bucle (regla 3 de la sección 2).

### T14 · Tareas programadas

**Hacer**

- Tabla `tarea_programada` (`nombre`, `cada`, `hora`, `proxima_en`, `ultima_en`) y el despachador: toma la tarea vencida con `FOR UPDATE SKIP LOCKED`, la corre, calcula `proxima_en` (cada minuto, o a una hora local fija) [MD 14].
- Registro `@tareas.programada("nombre")`. Si una tarea sembrada no tiene función registrada, el trabajador la salta y deja una advertencia en el registro (así B1 no espera a los demás).
- Semillas de las 5 tareas de [MD 14]:

| Tarea | Cuándo | Quién escribe la función |
|---|---|---|
| `marcar_versiones_definitivas` | Cada minuto | P3 (`programacion`) |
| `revisar_limites_envio` | Cada minuto | P5 (`envios`), publica `limite_envio_pasado` que escucha P9 [API 17] |
| `cerrar_periodos` | 00:05 diario (hora de Bogotá) | P9 (`cierre`) |
| `vigilar_transacciones` | Cada minuto | **B1** |
| `depurar_tecnicas` | 03:00 diario (hora de Bogotá) | **B1** |

- `vigilar_transacciones`: consulta `information_schema.innodb_trx`; advertencia en el registro si una transacción pasa de 10 s y `KILL` a la conexión si pasa de 60 s [LT 7.5]. Necesita D3.
- `depurar_tecnicas`: sesiones vencidas, claves de idempotencia de más de 24 h, trabajos y eventos terminados de más de 30 días; exportaciones de más de 7 días solo cuando exista la función de B2 o P11 que las borra (se registra como gancho) [MD 14], [API 1.8]. Nunca borra datos del negocio [LT 9.1].
- Las tareas deben ser idempotentes: correr dos veces seguidas no produce efecto doble.

**Aceptación**

- Prueba: con `ahora` simulado, `depurar_tecnicas` borra lo vencido y deja lo vigente.
- Prueba: dos trabajadores no corren la misma tarea en el mismo minuto.
- Prueba: una tarea sin función registrada no rompe el ciclo.

### T15 · Parámetros del sistema y `/configuracion`

**Hacer**

- `core/configuracion.py`: `valor(db, clave)` con conversión por `tipo` (entero, texto); sin caché en memoria (regla 5 de la sección 2).
- Semillas de [API 2 «Claves»] y [MD 14] con su `permiso_edicion` [SUP S-16], [SUP S-27]:

| Clave | Valor inicial | Permiso para editar (propuesta) | Quién lo tiene |
|---|---|---|---|
| `sesion_inactividad_min` | 10 | `configuracion.editar_sesion` | `admin_ti` |
| `peticiones_antelacion_min` | 30 | `configuracion.editar_nutricion` (reservado) | Líder de Nutrición (S-27) |
| `muchas_peticiones_umbral` | 3 | `configuracion.editar_nutricion` (reservado) | Líder de Nutrición (S-27) |
| `peticiones_plazo_entrega_min` | 30 | `configuracion.editar_hoteleria` (reservado) | Líder de hotelería |
| `periodo_duracion_predeterminada` | `mensual` | `configuracion.editar_hoteleria` (reservado) | Líder de hotelería |

- `GET /configuracion`: roles `hoteleria`, `nutricion`, `admin_ti` [API 2]; cada uno ve las claves que puede ver (propuesta: las que edita su rol o su líder), con valor, quién y cuándo se cambió.
- `PATCH /configuracion/{clave}` con `valor`, `motivo` (obligatorio) y `version` (D2): `exigir_permiso(usuario, fila.permiso_edicion)`, validación del valor por tipo y rango (entero > 0), bitácora con antes y después.
- Las edades de prioridad no se configuran [API 2].
- El corte y la ventana de dietas **no** están aquí: van en `regla_franja` (P2, `/franjas/{id}/reglas`) [API 6], [MD 6].
- Prueba que nombre el supuesto: `test_s27_lider_nutricion_edita_antelacion` y `test_s27_hoteleria_no_edita_antelacion`; `test_s16_valores_iniciales` [LT 13.7].

**Aceptación**

- Las pruebas anteriores, más: `PATCH` sin `motivo` → 400; con `version` vieja → 409 `cambio_concurrente`; `nutricion` (no líder) → 403.

### T16 · `GET /salud`

**Hacer** [API 2], [LT 8.4]:

- Revisa la base (`SELECT 1`), MinIO (existe el bucket), último latido del trabajador, trabajos pendientes, antigüedad del más viejo y trabajos fallidos.
- 200 si todo está bien; 503 si la base o MinIO no responden, si el latido tiene más de un minuto o si los pendientes se acumulan (umbral en la configuración del entorno, no en el código).
- Sin sesión; Nginx lo restringe a la red interna (T2). No devuelve datos personales ni nombres de máquinas internas más allá de lo necesario.

**Aceptación**

- Pruebas: con el trabajador detenido más de un minuto (latido simulado) → 503; todo bien → 200 con los campos.

### T17 · Utilidades de exportación segura

**Hacer** en `core/exportacion.py` [LT 11.4], [API 1.8]:

- `escribir_texto(hoja, fila, columna, valor)` que fuerza tipo texto en XLSX, y `valor_csv(valor)` que antepone `'` a `=`, `+`, `-`, `@`, tabulación o retorno de carro.
- `libro_desde_filas(columnas, filas)` que usa `escribir_texto` para todo texto y permite fórmulas solo si las escribe el sistema (subtotales, totales).
- El servicio de exportación, `…/exportar`, el límite de 5.000 filas y el trabajo de exportaciones grandes son de P11 (sección 1.2).

**Aceptación**

- Prueba: una celda con `=HYPERLINK("http://x")` escrita por un usuario queda como texto al abrir el archivo con `openpyxl`; una fórmula del sistema queda como fórmula.
- Prueba: `valor_csv("-2+3")` → `"'-2+3"`.

### T18 · `main.py` y registro de rutas

**Hacer**

- Fábrica de la aplicación: middlewares (identificador de petición, registros), manejadores de errores, routers de cada módulo bajo `/api/v1`, importación de `lector.py`, `resumen.py` y `manejadores.py` de cada módulo para que se registren [LT 5.4].
- Sin trabajo en el `lifespan` [LT 5.3 regla 6].
- Cada router se registra solo si su módulo lo define; un módulo sin `api.py` no rompe el arranque.

**Aceptación**

- Prueba: la aplicación arranca con todos los módulos vacíos salvo `core`, `auditoria` y `acceso`.

### T19 · Guía de uso de la base para los demás paquetes

Los demás paquetes empiezan el día 3 con lo que B1 deja; necesitan saber cómo usarlo sin leer el código.

**Hacer** `backend/README.md` (corto, con ejemplos que compilan) con:

- Cómo escribir un caso de uso (`@caso_de_uso`, `exigir_permiso`, `auditoria.registrar`, `eventos.publicar`), tomando como modelo el módulo de muestra de [LT 14].
- Cómo publicar y escuchar un evento; cómo encolar un trabajo con avance y punto de control; cómo registrar una tarea programada.
- Cómo leer un parámetro; cómo usar `RangoFechas`, `paginar` y `con_idempotencia`.
- Cómo escribir una prueba con `sesion_de(...)`, semillas y MySQL en Docker.
- Cómo crear una migración (nombre con el módulo, traer lo último de `main` antes) [LT 9.2].

**Aceptación**

- Quien supervisa (o un compañero) sigue el README y escribe un endpoint de prueba sin preguntar.

### T20 · Semillas

**Hacer**

- Orden `python -m sgda.semillas [--grupo core|acceso|todo]`, idempotente (correrla dos veces no duplica nada), que corre después de las migraciones.
- Cada módulo registra sus semillas en `semillas/<modulo>.py`; cada paquete mantiene las suyas [LT 13.6].
- Semillas de B1: `parametro_sistema` (T15), `tarea_programada` (T14), roles, permisos, `rol_permiso` y usuarios del prototipo, uno por rol y líder: `lmartinez` (hotelería), `mortega` (hotelería · líder), `npardo` (Nutrición), `dsuarez` (Enfermería), `jrios.ext` (contratista), `cmendez` (Docencia), `rgomez` (Administración TI), con líderes de Nutrición, Enfermería, contratista y Docencia a elección de P1 [PLAN «Reglas», regla 4], [convenciones de Figma, «Administración TI · Datos»].
- Contraseñas de desarrollo: una sola, leída de un secreto de desarrollo, nunca escrita en el repositorio [LT 11.7].
- Las semillas del contrato (franjas, catálogo, impuestos, presupuesto, festivos, equivalencias) **no** son de B1: P2, P3 y P6 [LT 13.6].
- Prepara el gancho para «un año de volumen realista» [LT 13.6]: una opción `--volumen` que cada paquete llena con sus tablas.

**Aceptación**

- `docker compose up` + migraciones + semillas deja un sistema donde cada usuario del prototipo ingresa y `GET /auth/me` devuelve su rol y permisos.

### T21 · Integración continua y dependencias

**Hacer** [LT 13.4], [LT 11.8]:

- Un flujo por pull request: `ruff check` y `ruff format --check`; `pytest` contra un servicio MySQL 8 (no SQLite) [LT 13.2]; `lint-imports`; `alembic heads` con una sola cabeza; `pip-audit`; `npm ci`, `npm run lint`, `npm test`, `npm audit` y `npm run build` del frontend (F1 escribe los scripts); `gitleaks`.
- Una vulnerabilidad alta o crítica falla el flujo [LT 11.8].
- El mismo flujo de auditoría una vez por semana.
- Dependabot (o Renovate) para `pip`/`uv`, `npm` y Docker.
- Protección de `main`: solo por pull request, CI en verde y una revisión [LT 13.3].
- Plantilla de pull request con la lista de [LT 15].

**Aceptación**

- Un pull request de prueba con un import prohibido, una segunda cabeza de Alembic o un secreto falla en el paso correcto.

### T22 · Pruebas de concurrencia base

**Hacer** en `backend/pruebas/concurrencia/` [LT 13.2]:

- Ayuda para lanzar dos peticiones a la vez (dos hilos con dos clientes y una barrera).
- Pruebas de: idempotencia (T10), toma de trabajos (T12), tareas programadas (T14) y `PATCH /configuracion` con la misma `version` (una gana, la otra 409).

### T23 · ADR iniciales

**Hacer** en `docs/adr/` con contexto, decisión, opciones descartadas y consecuencias [LT 13.5]. Los primeros, sacados de [DT «Aprobado»]:

1. `001-stack.md` (React + Vite, FastAPI, SQLAlchemy síncrono, MySQL, Nginx).
2. `002-sesion-en-cookie.md` (sesión de servidor, CSRF, sin JWT, sin dos pasos).
3. `003-archivos-en-minio.md`.
4. `004-tabla-de-trabajos.md` (MySQL + trabajador, sin Redis ni Celery).
5. `005-avisos-por-consulta-periodica.md` (con F1).
6. `006-niveles-de-modulos.md`.

Y los que salgan de la sección 3 (por ejemplo, `007-usuario-de-vigilancia.md`).

---

## 5. Propuesta inicial de permisos

No hay una lista cerrada en los documentos (D4). Esta sale de las tablas de roles de [API 1.4] y [LT 11.3] y del ejemplo de `/auth/me` [API 3]. Convención: `<recurso>.<accion>`, en español. Cada paquete revisa y completa los suyos por pull request; B1 solo siembra la estructura y los de la base.

| Permiso | Roles | Reservado al líder | Otorgable por usuario | Dueño |
|---|---|---|---|---|
| `configuracion.consultar` | `nutricion`, `hoteleria`, `admin_ti` | No | No | B1 |
| `configuracion.editar_sesion` | `admin_ti` | — | No | B1 |
| `configuracion.editar_nutricion` | `nutricion_lider` | Sí | No | B1 |
| `configuracion.editar_hoteleria` | `hoteleria_lider` | Sí | No | B1 |
| `usuarios.crear_de_su_rol` | Todos los líderes | Sí | No | P1 |
| `usuarios.administrar`, `roles.consultar` | `admin_ti` | — | No | P1 |
| `dietas.consultar` | `nutricion`, `enfermeria`, `contratista`, `hoteleria` | No | No | P3 |
| `dietas.cancelar` | (ninguno por rol) | No | **Sí**, solo `rol_base_permitido = nutricion` | P3 |
| `programacion.cargar`, `programacion.publicar` | `nutricion` | No | No | P3 |
| `prioridad.configurar`, `equivalencias.editar`, `franjas.reglas_editar` | `nutricion_lider` | Sí | No | P3, P2 |
| `peticiones.registrar`, `peticiones.cancelar`, `peticiones.consultar` | `nutricion`, `enfermeria` (consultar también `contratista`, `hoteleria`) | No | No | P4 |
| `novedades.cerrar_muchas_peticiones` | `nutricion`, `enfermeria` | No | No | P9 |
| `envios.confirmar`, `entregas.marcar`, `cargas.contingencia_envios` | `contratista` | No | No | P5 |
| `convenios.cargar` | `docencia` | No | No | P6 |
| `convenios.editar`, `festivos.editar` | `docencia_lider` | Sí | No | P6 |
| `comidas_medicos.registrar`, `cargas.biometrico`, `cargas.contingencia_hoteleria` | `hoteleria` | No | No | P7, P8 |
| `parametros.editar`, `periodos.cerrar`, `novedades.resolver`, `ajustes.registrar`, `periodos.aprobar` | `hoteleria_lider` | Sí | No | P2, P9 |

Regla de siembra: cada rol líder recibe en `rol_permiso` los permisos de su rol general más los reservados [MD 4 `rol_permiso`]. Un permiso reservado nunca se asigna a un rol general [DT «Seguridad»].

---

## 6. Lo que B1 publica para los demás (contrato interno)

Cambiar cualquiera de estas firmas es un cambio de API: se avisa en el canal del equipo y se anota en el README del backend [LT 5.3 regla 2], [PLAN «Reglas», regla 3].

| Módulo | Función o pieza | Para qué |
|---|---|---|
| `core.db` | `Base`, `sesion_bd`, `caso_de_uso` | Modelos, dependencia de FastAPI, transacción por caso de uso |
| `core.concurrencia` | `bloquear`, `mensaje_conflicto` | Cambios de estado con `FOR UPDATE` y 409 legibles |
| `core.errores` | `DatosInvalidos`, `SinPermiso`, `NoEncontrado`, `Conflicto`, códigos 409 | Errores de dominio |
| `core.seguridad` | `usuario_actual`, `exigir_permiso`, `UsuarioActual` | Sesión y permisos |
| `core.idempotencia` | `con_idempotencia` | POST de acciones |
| `core.paginacion` | `FiltrosBase`, `RangoFechas`, `Pagina`, `paginar` | Listas |
| `core.eventos` | `publicar`, `al`, nombres de eventos | Comunicación hacia módulos superiores |
| `core.trabajos` | `encolar`, `manejador`, `avanzar`, `guardar_punto_control`, `respuesta_aceptada` | Trabajos con avance |
| `core.tareas` | `programada` | Tareas del trabajador |
| `core.configuracion` | `valor` | Parámetros del sistema |
| `core.tiempo` | `ahora_utc`, `fecha_local`, `a_local` | Fechas y zonas |
| `core.exportacion` | `escribir_texto`, `valor_csv`, `libro_desde_filas` | Excel seguro |
| `auditoria.servicio` | `registrar`, `diferencias` | Bitácora |
| Pruebas | `sesion_de`, fixtures de MySQL y semillas | Pruebas de cada paquete |

---

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución | Corrige |
|---|---|---|---|
| 7.1 | El plan dice «migraciones de las 60 tablas del modelo v1.1» | Son **70** tablas en el modelo v1.6.1 [MD 3]. Manda el modelo | Plan (fila B1) |
| 7.2 | El plan dice que B1 crea todas las tablas; [LT 9.2] dice que cada migración la escribe el dueño de las tablas | B1 escribe los modelos y la migración inicial de todo (T7); desde ahí, cada dueño escribe las siguientes y B las revisa | Nota en [LT 9.2] |
| 7.3 | [LT 5.1] pone «exportación» en `core`; el plan dice que el servicio de exportación es de P11 | `core` tiene solo las funciones seguras de escritura (T17); el servicio y los endpoints, P11 | Nota en [LT 5.1] |
| 7.4 | `/auth/me` está en la fila B1 del plan, pero `acceso` es de P1 | B1 escribe en `acceso` lo mínimo de T9 (D1); P1 es dueño del módulo desde el día 3 | Acuerdo con P1 |
| 7.5 | [MD 17] dice que la antelación de peticiones la configura el líder de hotelería | Superado por S-27: la configura el líder de Nutrición [API 2], [SUP S-27] | [MD 17] |
| 7.6 | [API 1.6] pide `version` en todo PATCH; `parametro_sistema` no la tiene [MD 14] | D2 | [MD 14] |
| 7.7 | [LT 5.1] llama «sesiones» a la tabla; el modelo la llama `sesion` | Manda el modelo: `sesion` | [LT 5.1] |
| 7.8 | El árbol de [LT 2] no muestra `docs/modelo/` ni `docs/supuestos-por-confirmar.md`, que el resto de documentos citan | Crear las dos rutas | [LT 2] |

---

## 8. Definición de terminado de B1

B1 está listo cuando, además de los criterios de cada tarea:

- [ ] `docker compose up` levanta Nginx, backend, trabajador, MySQL y MinIO; migraciones y semillas corren con una orden cada una [LT 13.6].
- [ ] Las 70 tablas existen y coinciden con el modelo [MD 3].
- [ ] Cada usuario semilla ingresa y `GET /auth/me` responde como dice [API 3].
- [ ] `/salud`, `/trabajos/{id}`, `/configuracion` y `PATCH /configuracion/{clave}` responden como dice [API 2], incluidos 400, 403 y 409 [LT 15 «Un paquete está listo cuando»].
- [ ] Toda escritura de B1 y todo 403 o ingreso fallido quedan en la bitácora [API 1.11].
- [ ] El trabajador procesa eventos, trabajos y tareas, escribe su latido y se recupera si se cae [LT 8].
- [ ] CI corre todo lo de [LT 13.4] y falla donde debe (T21).
- [ ] El README del backend permite a otro paquete escribir su primer endpoint (T19).
- [ ] La lista «Antes de abrir un pull request» de [LT 15] se cumple en todos los pull requests de B1.
- [ ] Quedan escritos los ADR 001 a 006 y los de las decisiones de la sección 3.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete B1 (base del backend) del SGDA siguiendo `docs/guias/paquetes/b1-base-backend.md`. Lee primero la guía completa y las secciones marcadas «Leer antes de empezar» en su tabla 0.3. Trabaja una tarea a la vez, en orden, empezando por T1. Cada tarea termina en un pull request con pruebas y una descripción que dice qué hiciste, cómo probarlo y qué decidiste, citando la sección de la fuente. Las restricciones de la sección 2 no se negocian. Si llegas a una decisión de la sección 3 sin respuesta, o a algo que ningún documento dice, detente y pregúntame. No inventes reglas de negocio. Ahora haz T0 y dime qué necesitas que te responda.

Ciclo de cada tarea: el agente lee las fuentes de la tarea → propone en tres a cinco líneas lo que va a hacer → quien supervisa aprueba o corrige → el agente implementa con pruebas → corre `ruff`, `pytest` y `lint-imports` → abre el pull request → revisión con [LT 15].

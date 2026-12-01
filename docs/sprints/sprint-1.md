# Sprint 1 — Paquete B1 (base del backend)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.

## Objetivo

Construir la base del backend de SGDA (`core` + `acceso` + `auditoría`): esquema
de datos, sesión/permisos, transacciones, errores, idempotencia, y la tubería de
pruebas contra MySQL en Docker. Desbloquea a los demás paquetes.

## Qué se documentó y dónde (documento dueño)

- Contrato de idempotencia y casos límite D7 → [API 1.6](../api/mapa-api.md#16-concurrencia). **Implementado**.
- Códigos 503 (`sistema_ocupado`, `servicio_no_disponible`) → API 1.9. **Implementado**.
- Decisión del usuario sistema `id=1` → [D8](../decisiones-tecnicas.md). **Aprobado**.
- Flujo de ramas por paquete → `CLAUDE.md`. **Aprobado**.
- Almacenamiento de objetos tras el fin de MinIO CE → [ADR 007](../adr/007-almacenamiento-objetos.md). **Aprobado**.
- Tareas futuras (nivel de alerta de import-linter) → [tareas-pendientes](../tareas-pendientes.md). **Pendiente**.

## Cambios técnicos relevantes (por tarea)

| Tarea | Entregable | Estado |
|---|---|---|
| T7 | Migración única Alembic de las 70 tablas; tipos reutilizables (`core/tipos.py`); convención de nombres ≤64 | Implementado |
| T7 (fix) | FK cíclica `novedad`↔`ajuste` (`use_alter`) se crea con `op.create_foreign_key` tras ambas tablas y se suelta en el `downgrade`. `op.create_table` omitía la FK inline sin emitir el ALTER | Implementado |
| T8 | Servicio de bitácora: `registrar` (misma tx), `registrar_evento_seguridad` (sesión aparte, sobrevive al rollback), `diferencias`, `Acciones` | Implementado |
| T9 | Sesión del servidor (cookie con hash), CSRF doble-envío, permisos (rol ∪ usuario), Argon2id, `GET /auth/me`; eventos de seguridad vía gancho en `core.seguridad` (acceso/auditoría son mismo nivel) | Implementado |
| T10 | `core/idempotencia.py` `con_idempotencia`: reserva en sesión propia, replay de misma respuesta/código, D7 (otra ruta→400, en curso→409), libera la clave si el caso de uso falla | Implementado |
| T8/T9 (endurecimiento) | El logger de seguridad no tumba la respuesta; saneado y enmascarado de la bitácora; IP en ingreso fallido; CSRF/cookies/401 probados; logout registrado; `/auth/me` suma `debe_cambiar_contrasena` (D1, aditivo; API 3); supuestos S-38/S-39 | Implementado |
| T10 (endurecimiento) | Identidad = método+ruta+huella del cuerpo (columna `huella`); reintoma de clave huérfana (+5 min); solo 2xx se cachea; tope de tamaño; validación del encabezado | Implementado |
| T11 | `core/eventos.py`: `publicar` en la tx del caso de uso (validado contra catálogo API 17 y por forma), despacho con SKIP LOCKED, por manejador (`manejadores_hechos`), evento sin manejadores→terminado, reintentos con backoff | Implementado |
| T12 | `core/trabajos.py`: `encolar`, `@manejador`, `tomar`/`renovar` (SKIP LOCKED + préstamo), punto de control en la tx del lote, reintentos/fallido, `GET /trabajos/{id}` (404 por alcance), 202, `muestra_contar` solo en pruebas; índice `(estado, disponible_desde)` | Implementado |
| T13 | `sgda/trabajador.py`: `registrar_manejadores` (tolera submódulos ausentes), `ciclo` resiliente (cada paso en su try/except; equidad por límites; espera 1 s si no hay nada), latido en hilo aparte, SIGTERM por bandera, identidad `host:PID`. Importarlo no arranca el ciclo | Implementado |
| T14 | `core/tareas.py`: despachador (reclama + avanza `proxima_en` antes de ejecutar; recuperación sin ráfaga; tarea sin función se salta), `depurar_tecnicas` (borra por lotes solo tablas técnicas, nunca la bitácora; `DELETE` otorgado a `sgda_app` solo en esas tablas), `vigilar_transacciones` (avisa 10 s / corta 60 s inactiva o bloqueando; hash de la consulta, nunca el SQL) | Implementado |
| T15 | `core/configuracion.py`: `valor()` única fuente sin caché (falla claro si falta), constantes `Parametros`, validadores por clave; `GET /configuracion` filtrado por familia de rol; `PATCH /configuracion/{clave}` con permiso de la fila, rango, `version` (D2→409) y bitácora con `motivo` vía gancho `core.bitacora` (core no importa auditoría). `sgda_app` con `DELETE` solo en técnicas | Implementado |
| T16 | `core/salud.py`: `GET /salud/vivo` (simple, para el healthcheck) y `GET /salud` (listo: base, almacenamiento vía gancho boto3, latido, pendientes/fallidos), motor propio con timeouts, umbrales en el entorno, respuesta solo con códigos/conteos; `/salud` a DEBUG en el log de acceso | Implementado |
| T17 | `core/exportacion.py`: escape anti inyección de fórmulas (XLSX `data_type="s"`; CSV `'` ante `= + - @` tab/CR/LF, incl. espacios iniciales), tipos reales (número/fecha) conservados, `escribir_formula` solo para el sistema, `csv_desde_filas` (utf-8-sig), cabeceras también escapadas | Implementado |
| T18 | `sgda/main.py`: fábrica `crear_app()` (sin app global), middleware de petición/registro, manejadores de error, routers bajo `/api/v1`, carga defensiva de módulos (ausente se salta / roto falla fuerte), rutas duplicadas fallan, red de seguridad de auth por ruta, docs solo en desarrollo, sin trabajo en lifespan, CORS cerrado. Compose: Gunicorn `crear_app()` y healthcheck con `/salud/vivo` | Implementado |
| T19 | `backend/README.md`: guía para los demás paquetes (ruta feliz de punta a punta, piezas de core, prohibiciones, lo que se olvida fácil, cómo probar, migraciones, cómo pedir algo de B1); los ejemplos canónicos son las pruebas reales | Implementado |
| T20 | `sgda/semillas/` (CLI `python -m sgda.semillas --grupo core|acceso|todo`): idempotente por clave natural, no pisa lo editado; `core` (parámetros, 5 tareas), `acceso` (11 roles, catálogo §5 con `rol_permiso` heredando el rol base, usuario sistema id=1, 7 usuarios del prototipo solo fuera de producción); contraseña de desarrollo desde secreto; gancho `--volumen` | Implementado |

## Pruebas

- Suite contra MySQL 8 en Docker (`SGDA_TEST_BD_URL`). **Implementado**, 100 pruebas verdes.
- Migración real: `alembic upgrade head` desde base vacía (70 tablas) y `alembic check` sin diferencias (cubre la FK cíclica). **Implementado**.
- Idempotencia: misma clave una sola ejecución, sin encabezado→400, otra ruta→400, en curso→409, otra persona no choca, fallo libera la clave, concurrencia (dos hilos → una sola ejecución). **Implementado**.
- Rendimiento de la tubería: el esquema creable se crea **una vez por sesión** y cada prueba solo vacía datos (`DELETE`); la suite pasó de ~324 s a ~71 s. **Implementado**.

## Requisitos tocados (trazabilidad)

RNF-07 (nunca DELETE en datos del negocio; solo tablas técnicas), RNF de seguridad
(sesión, CSRF, Argon2id). Sin métricas nuevas.

## Riesgos, decisiones y deuda documental

- Idempotencia: el encabezado obligatorio se exige **por endpoint** vía el decorador;
  la verificación global «todo POST salvo `/auth`» conviene reforzarla con middleware
  en **T18** (main.py). **Pendiente**.
- Una reserva «en curso» que quede huérfana (proceso caído a mitad) bloquea con 409
  hasta la depuración de 24 h (`depurar_tecnicas`, T14). **Aprobado** (asumido para el MVP).
- `import-linter` con alerta silenciada hasta completar módulos (ver tareas-pendientes). **Pendiente**.

## Siguiente acción recomendada

T21 (integración continua: ruff, pytest contra MySQL, lint-imports, una sola cabeza
Alembic, pip-audit, gitleaks, Dependabot, protección de `main`), T22 (pruebas de
concurrencia con dos procesos reales) y T23 (ADR de cierre). Pendientes de
infraestructura: TP-03 (`sgda_vigilancia`, D3) y TP-04 (gancho de exportaciones; las
semillas de `tarea_programada` ya quedaron en T20).

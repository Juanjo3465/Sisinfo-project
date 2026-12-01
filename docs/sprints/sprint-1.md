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

T13 (proceso trabajador `sgda/trabajador.py`: `registrar_manejadores` + `ciclo`
latido → tareas → eventos → trabajos) y T14 (tareas programadas, incluida
`depurar_tecnicas` que depura idempotencia/eventos/trabajos y las reservas huérfanas).

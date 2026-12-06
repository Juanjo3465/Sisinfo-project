# Sprint P1 — Paquete P1 (Acceso, cuenta, usuarios y roles)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.

## Objetivo

Completar el módulo `acceso` en el backend (nivel 1, extendiendo la base de B1 sin romper `/auth/login`, `/auth/logout` ni `/auth/me`) y construir las pantallas de autenticación, *Mi cuenta*, *Administración TI* y gestión de usuarios para líderes en el frontend.

## Decisiones acordadas (D1–D4)

- **D1 (`CorreoServicio`):** Adaptador por entorno; con `SMTP_HOST` vacío usa buzón en memoria para pruebas unitarias/CI (para pruebas manuales en Docker Compose, donde API y trabajador son contenedores distintos, se recomienda Mailpit o buzón en archivo compartido en `/tmp` sin tokens en logs); en producción usa SMTP con `/run/secrets/correo_saliente`. **Implementado**.
- **D2 (contraseña temporal vs. enlace):** En `POST /usuarios` se envía enlace de activación por correo (`usuario_creado`). En `POST /usuarios/{id}/restablecer-contrasena` con `modo = "temporal"`, la contraseña temporal aleatoria se envía **únicamente por correo** (no se expone en la respuesta HTTP 200 ni en logs/bitácora) y marca `debe_cambiar_contrasena = true`. **Implementado**.
- **D3 (métricas de `GET /panel` para `admin_ti`):** Conteos en tiempo real de usuarios activos, desactivados, usuarios activos sin actividad > 30 días (incluye `ultimo_ingreso IS NULL` o `< ahora_utc() - 30 días`) y últimos 5 cambios en `acceso/resumen.py`. **Implementado**.
- **D4 (semillas de líderes faltantes):** Se agregaron `lrojas` (Laura Rojas, `enfermeria_lider`) y `pvega.ext` (Pedro Vega, `contratista_lider`) con datos sintéticos; los 11 roles tienen usuario semilla. **Implementado**.

## Entregables por tarea

| Tarea | Entregable | Estado |
|---|---|---|
| T1 | `acceso/dominio.py` (política ≥ 12 chars, últimas 5 contraseñas, vigencia, permisos extra, parámetros S-38/S-39) y `acceso/repositorio.py` | Implementado |
| T2 | `POST /auth/recuperar-contrasena` (202 sin enumeración, token 32B SHA-256) y `POST /auth/restablecer-contrasena` (`FOR UPDATE`, 409 `enlace_vencido`/`contrasena_reutilizada`, cierra sesiones) | Implementado |
| T3 | `GET /cuenta`, `PATCH /cuenta` (`version`), `PATCH /cuenta/contrasena` (cierra otras sesiones), `acceso/correo.py` y `acceso/manejadores.py` | Implementado |
| T4 | `GET /usuarios` (lista blanca + `EXPLAIN`), `GET /usuarios/{id}`, `POST /usuarios` (`Idempotency-Key`, alcance por rol de líderes, `cambio_usuario` + `bitacora`) | Implementado |
| T5 | `PATCH /usuarios/{id}`, `POST /usuarios/{id}/desactivar` (cierra sesiones en la misma tx, sin autodesactivación 409), `reactivar`, `restablecer-contrasena` | Implementado |
| T6 | `GET /usuarios/cambios` (rango con tope y lista blanca), `GET /roles`, `GET /roles/{id}` | Implementado |
| T7 | `acceso/resumen.py` (`inicio.registrar_resumen`) y semillas de los 11 roles en `sgda/semillas/acceso.py` | Implementado |
| T8 | Frontend: `IngresoPage`, `RecuperarContrasenaPage`, `RestablecerContrasenaPage`, `MiCuentaPage` (incl. flujo forzado `debe_cambiar_contrasena`) | Implementado |
| T9 | Frontend: `InicioAdminPage`, `UsuariosPage`, `DetalleEditarUsuarioPage`, `RolesPermisosPage`, `HistorialUsuariosPage` + rutas en `RutasSgda.jsx` | Implementado |

## Ajustes de integración detectados

- **`backend/.importlinter`:** `sgda.modulos.inicio` se ubicó en su propia capa por debajo de `auditoria | acceso | archivos` y por encima de `core` para permitir que `acceso/resumen.py` importe `sgda.modulos.inicio.servicio` manteniendo el aislamiento entre módulos. **Implementado**.
- **`acceso/api.py`:** las rutas se registran directamente en `router` (en vez de `include_router` anidado) para que `sgda.main.rutas_declaradas` inspeccione cada `APIRoute` y `test_main.py` valide las rutas públicas explícitas. **Implementado**.
- **Endurecimiento T0–T1:** `contrasena_anterior` es de solo inserción (sin `DELETE`; `ultimas_contrasenas(..., limite=5)` acota la consulta); `obtener_usuario_por_nombre_o_correo` evita `MultipleResultsFound` cuando el correo no es único; índice no único `usuario.correo` con migración Alembic `20261202_1058_acceso_indice_correo.py`; prueba de humo con `sgda_app` anotada en `TP-05`. **Implementado**.
- **Endurecimiento T2–T3:** eliminados diccionarios en RAM (`_tokens_enlace_pendientes` / `_claves_temporales_pendientes`) moviendo la generación de enlaces y contraseñas temporales al manejador en `trabajador` con invalidación previa de enlaces activos (`invalidar_enlaces_activos_usuario`); configuración `SMTP_*` y secreto `correo_saliente` en `Ajustes` y `infra/docker-compose.yml` (con `ehlo()` + `starttls()` y soporte opcional `SMTP_BUZON_ARCHIVO`); validación de formato de correo y espacios en `esquemas.py`; `acceso_desde`/`acceso_hasta` en `GET`/`PATCH /cuenta`; alineación de `mi-cuenta.md`, sección 7 y ADR 013. **Implementado**.

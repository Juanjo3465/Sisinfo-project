# ADR 012 · `creado_por` y usuario de sistema `id = 1`

- **Estado:** Propuesto
- **Fecha:** 1 dic 2026
- **Decidido por:** Pendiente de aprobación (propuesto en B1)
- **Fuente:** `docs/guias/lineamientos-tecnicos.md` (sección 9.1); `backend/sgda/semillas/`.

## Contexto

Varias tablas de negocio y técnicas registran `creado_por` o `usuario_id` en la bitácora. Cuando una acción la dispara un proceso automático (semillas iniciales, cierre automático de periodos o tareas del trabajador) no hay un usuario humano autenticado en la petición.

## Decisión

Reservar el registro **`id = 1` como usuario técnico de sistema** (inactivo para login interactivo) o permitir `NULL` explícito en `creado_por` únicamente para procesos del sistema, manteniendo `NOT NULL` en acciones iniciadas por endpoints HTTP. Queda pendiente la confirmación del equipo sobre si se estandariza `id = 1` en todas las tablas con auditoría automática.

## Opciones descartadas

- **Usar un usuario administrador real para tareas automáticas:** contamina la bitácora atribuyendo acciones automáticas del trabajador a una persona real.
- **Crear cuentas técnicas distintas por módulo:** multiplica filas especiales en `usuario` sin aportar trazabilidad adicional frente a identificar el proceso en `bitacora` / `trabajo`.

## Consecuencias

- La bitácora distingue claramente acciones humanas de acciones automáticas del sistema.
- Las semillas y pruebas deben respetar que `id = 1` (si se aprueba) queda reservado y no debe usarse como usuario humano de prueba.

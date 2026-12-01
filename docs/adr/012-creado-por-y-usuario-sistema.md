# ADR 012 · `creado_por` y usuario de sistema `id = 1`

- **Estado:** Aceptada
- **Fecha:** 1 dic 2026
- **Decidido por:** Aprobado por supervisión del proyecto (B1)
- **Fuente:** `docs/guias/lineamientos-tecnicos.md` (sección 9.1); `backend/sgda/semillas/`.

## Contexto

Varias tablas de negocio y técnicas registran `creado_por` o `usuario_id` en la bitácora. Cuando una acción la dispara un proceso automático (semillas iniciales, cierre automático de periodos o tareas del trabajador) no hay un usuario humano autenticado en la petición.

## Decisión

Reservar el registro **`id = 1` como usuario técnico de sistema** (inactivo para login interactivo) para atribuir `creado_por` y registros de bitácora generados por procesos automáticos del sistema (semillas, trabajador y tareas programadas), manteniendo un identificador válido de usuario en lugar de depender de un actor humano.

## Opciones descartadas

- **Usar un usuario administrador real para tareas automáticas:** contamina la bitácora atribuyendo acciones automáticas del trabajador a una persona real.
- **Dejar `creado_por = NULL` como regla general para lo automático:** obliga a hacer anulables columnas y rutas de auditoría donde siempre se espera un `usuario_id` válido.
- **Crear cuentas técnicas distintas por módulo:** multiplica filas especiales en `usuario` sin aportar trazabilidad adicional frente a identificar el proceso en `bitacora` / `trabajo`.

## Consecuencias

- La bitácora distingue claramente acciones humanas de acciones automáticas del sistema (`id = 1`).
- Las semillas y pruebas deben respetar que `id = 1` queda reservado como usuario de sistema y no debe usarse como usuario humano de prueba.

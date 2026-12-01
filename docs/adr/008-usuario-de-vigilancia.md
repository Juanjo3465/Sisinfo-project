# ADR 008 · Usuario de vigilancia de transacciones en MySQL (D3)

- **Estado:** Aceptada
- **Fecha:** 1 dic 2026
- **Decidido por:** Aprobado por supervisión del proyecto (B1)
- **Fuente:** `docs/decisiones-tecnicas.md` (D3); lineamientos técnicos, sección 7.5; guía B1, T14.

## Contexto

La tarea programada `vigilar_transacciones` detecta transacciones abiertas demasiado tiempo (aviso a los 10 s, corte a los 60 s) para evitar que un bloqueo retenido paralice al resto del sistema. Ejecutar `KILL` requiere privilegios que el usuario operativo `sgda_app` no debe tener por principio de mínimo privilegio.

## Decisión

Crear un usuario de MySQL dedicado **`sgda_vigilancia`** con los privilegios mínimos necesarios (`PROCESS` y `CONNECTION_ADMIN` / `KILL` sobre hilos de la aplicación), configurado mediante variable de entorno propia para el trabajador. Mientras infraestructura no lo cablee, `sgda.core.tareas._motor_vigilancia` usa el motor de la aplicación y registra la falta de permiso sin interrumpir el ciclo.

## Opciones descartadas

- **Dar `SUPER` o `CONNECTION_ADMIN` a `sgda_app`:** amplía innecesariamente la superficie si una consulta web llegara a comprometerse.
- **No cortar transacciones colgadas y depender solo de `innodb_lock_wait_timeout`:** el timeout de InnoDB solo aborta al que espera el bloqueo, no a la sesión que lo retiene inactiva.

## Consecuencias

- Separa el privilegio operativo (`sgda_app`) del administrativo acotado (`sgda_vigilancia`).
- Añade una credencial más que rotar y configurar en Compose y producción.
- Mientras no se aprovisione en producción, el corte automático queda en modo solo-aviso si `sgda_app` carece de `KILL`.

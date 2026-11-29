# ADR 002 · Sesión en cookie de servidor (sin JWT)

- **Estado:** Aceptada
- **Fecha:** 29 nov 2026
- **Fuente:** `docs/decisiones-tecnicas.md` (sección «Seguridad»); lineamientos técnicos, sección 11.1.

## Contexto

El sistema maneja datos personales y de salud, y los roles tienen alcances distintos. Hay que poder **cerrar una sesión de inmediato** (al salir, al desactivar una cuenta o al cambiar permisos) y limitar su duración. Como frontend y API comparten dominio ([ADR 001](001-stack-tecnologico.md)), no hace falta un token portable entre dominios.

## Decisión

**Sesión de servidor en una cookie**, no JWT.

- Cookie `sgda_sesion` con valor aleatorio de 32 bytes, `HttpOnly; Secure; SameSite=Strict`. En la tabla de sesiones se guarda su **hash**, nunca el valor.
- Vence tras **10 minutos** sin uso (configurable por Administración TI) y a las **12 horas** como máximo. El identificador se cambia al iniciar sesión. Salir o desactivar la cuenta la elimina de inmediato.
- **CSRF por doble cookie:** el servidor entrega `sgda_csrf` (legible por el frontend) ligada a la sesión; el frontend la reenvía en `X-CSRF-Token` en toda petición que no sea GET, y el backend la compara con la de la sesión.
- Contraseñas con **Argon2id** (`argon2-cffi`, m = 19 MiB, t = 2, p = 1), con rehash al ingresar si cambian los parámetros.
- **Sin verificación en dos pasos** en ningún rol (decisión del cliente, 28 nov 2026).

## Opciones descartadas

- **JWT (token en el navegador):** no se puede revocar antes de que expire sin montar una lista de revocación (que recrea el estado de servidor que el JWT buscaba evitar), y obligaría a guardarlo en el navegador. El requisito de cierre inmediato lo descarta.
- **Guardar la sesión en `localStorage`/`sessionStorage`:** expuesto a XSS; además nunca se guardan sesión ni datos de pacientes en el navegador (solo preferencias sin datos personales).
- **Doble factor (TOTP/SMS):** el cliente decidió no incluirlo en el MVP.

## Consecuencias

- La tabla de sesiones vive en MySQL (coherente con el backend sin estado en memoria del [ADR 001](001-stack-tecnologico.md)); desactivar una cuenta y cerrar sus sesiones ocurre en la misma transacción.
- La dependencia `usuario_actual` lee la sesión en su **propia sesión de BD corta**, para que la del caso de uso llegue sin transacción abierta.
- Enlaces de recuperación: aleatorios, guardados como hash, de un solo uso, vencen en 30 minutos; no se reutilizan las últimas 5 contraseñas.
- Todo el tráfico va sobre TLS; sin CORS gracias al dominio único.

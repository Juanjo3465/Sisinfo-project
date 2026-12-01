# ADR 013 · Inclusión de `debe_cambiar_contrasena` en `GET /api/v1/auth/me`

- **Estado:** Propuesto
- **Fecha:** 1 dic 2026
- **Decidido por:** Pendiente de aprobación (propuesto en B1)
- **Fuente:** `docs/guias/contrato-api.md` (sección 2); `backend/sgda/modulos/acceso/`.

## Contexto

Cuando Administración TI crea una cuenta o restablece una contraseña, el usuario debe cambiarla antes de operar el sistema. Al recargar la aplicación o abrir una nueva pestaña, el frontend consulta `GET /api/v1/auth/me` para reconstruir la sesión actual y decidir si redirige al flujo obligatorio de cambio de clave.

## Decisión

Incluir el campo booleano **`debe_cambiar_contrasena`** en la respuesta JSON de `GET /api/v1/auth/me` (cambio de contrato aditivo sobre la especificación inicial de API).

## Opciones descartadas

- **Devolverlo solo en `POST /api/v1/auth/login`:** si el usuario recarga la página antes de cambiar la contraseña, el frontend perdería el estado y mostraría temporalmente pantallas protegidas.
- **Exponer un endpoint separado solo para ese booleano:** añade una petición extra en cada arranque de la aplicación sin beneficio.

## Consecuencias

- Cambio aditivo compatible hacia atrás para clientes que ignoren campos extra.
- El backend sigue validando el estado en los endpoints protegidos para no depender solo de la redirección del frontend.
- Requiere aprobación formal como actualización del contrato público de API.

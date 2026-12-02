# ADR 013 · Inclusión de `debe_cambiar_contrasena` en `GET /api/v1/auth/me`

- **Estado:** Aceptada
- **Fecha:** 1 dic 2026
- **Decidido por:** Aprobado por supervisión del proyecto (B1)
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
- En el MVP el bloqueo de navegación por `debe_cambiar_contrasena == true` se aplica en el frontend (redirigiendo a cambio obligatorio de contraseña), manteniendo `GET /api/v1/auth/me`, `POST /api/v1/auth/logout` y `PATCH /api/v1/cuenta/contrasena` disponibles; el bloqueo estricto por middleware en backend para el resto de rutas queda evaluado como endurecimiento posterior si el despliegue lo exige.
- Requiere aprobación formal como actualización del contrato público de API.

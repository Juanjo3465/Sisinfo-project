# ADR 005 · Avisos por consulta periódica (polling)

- **Estado:** Aceptada
- **Fecha:** 29 nov 2026
- **Fuente:** `docs/decisiones-tecnicas.md` (sección «Avisos»); lineamientos técnicos, secciones 4.3 y 6.

## Contexto

Los roles necesitan enterarse de novedades sin recargar: el contratista de versiones publicadas, peticiones y novedades; los demás, de las novedades que les llegan. No es un chat en tiempo real: un retraso de decenas de segundos es aceptable. El backend no guarda estado en memoria ([ADR 001](001-stack-tecnologico.md)) y corre en varios procesos, así que mantener conexiones abiertas por usuario complicaría el despliegue.

## Decisión

**Consulta periódica** (polling) del endpoint `GET /api/v1/notificaciones?desde=` desde el frontend:

- Cada **20–30 s** (`refetchInterval` de TanStack Query) y al volver a la pestaña, para todos los roles salvo Administración TI.
- Devuelve **304** si no hay nada nuevo desde `desde=`.
- El módulo `inicio` (nivel 1) atiende `/panel` y `/notificaciones` recorriendo los **proveedores de resumen y de avisos** que cada módulo registra por rol.
- La marca de «vista» (por ejemplo, una versión vista por la cocina) se guarda en la **tabla del dueño**, de forma síncrona.

## Opciones descartadas

- **WebSockets:** mantienen una conexión con estado por usuario, lo que choca con el backend sin estado y multiproceso detrás de Nginx, y exigen infraestructura y manejo de reconexión que el caso de uso (decenas de segundos de latencia tolerable) no justifica.
- **Server-Sent Events (SSE):** misma objeción de conexiones persistentes por proceso; sobra para la frecuencia requerida.
- **Notificaciones push del navegador / correo para avisos operativos:** fuera del alcance del MVP y peor para datos que no deben salir del sistema.

## Consecuencias

- Simplicidad: los avisos son una consulta más, cacheable y con 304; no hay conexiones que mantener ni escalar.
- La latencia de un aviso es de hasta ~30 s, aceptada por el cliente.
- Ningún flujo que el usuario esté haciendo depende de un evento asíncrono; si necesita el dato ya, es síncrono ([ADR 004](004-cola-de-trabajos-en-mysql.md)).
- El costo de las consultas se controla con el rango `desde=`, el 304 y los índices de las listas.

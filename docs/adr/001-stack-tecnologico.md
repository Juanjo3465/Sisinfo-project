# ADR 001 · Stack tecnológico y arquitectura general

- **Estado:** Aceptada
- **Fecha:** 29 nov 2026
- **Fuente:** `docs/decisiones-tecnicas.md` (secciones «Frontend y servidor web» y «Backend»); lineamientos técnicos, secciones 1 y 2.

## Contexto

El MVP del SGDA lo construye un equipo pequeño en pocas semanas, para la red interna del Hospital Militar Central. Necesita un stack con el que el equipo sea productivo, que se despliegue igual en desarrollo, pruebas y producción, que no obligue a montar infraestructura que TI del hospital tendría que operar, y que deje el servidor como única fuente de verdad de las reglas de negocio.

## Decisión

Una sola aplicación servida tras **Nginx** como proxy inverso, con frontend y API en el **mismo dominio** (`/` y `/api/v1`), de modo que no haya CORS y la sesión viaje en una cookie segura.

| Pieza | Elección |
|---|---|
| Frontend | React + Vite en JavaScript, TanStack Query para datos del servidor, CSS Modules con tokens de Figma |
| Servidor web | Nginx (proxy inverso, archivos estáticos, TLS, encabezados de seguridad) |
| Backend | Python + FastAPI, SQLAlchemy 2 **síncrono**, Alembic, Pydantic v2 |
| Servidor de aplicación | Gunicorn (supervisor) con ~4 trabajadores Uvicorn, cada uno con el backend completo |
| Base de datos | MySQL 8 (InnoDB, utf8mb4) |
| Archivos | MinIO (compatible con S3) en la red del hospital |
| Entorno | Docker Compose, igual en desarrollo, pruebas y producción |

Los endpoints son `def` (síncronos); FastAPI los corre en un grupo de hilos. Nunca `async def` con código bloqueante. Procesos × tamaño del pool de conexiones (más el trabajador) debe quedar por debajo de `max_connections` de MySQL.

## Opciones descartadas

- **SPA con backend en otro dominio + CORS:** añade complejidad de CORS y abre la puerta a guardar la sesión en el navegador. El mismo dominio lo evita.
- **Endpoints `async def`:** con SQLAlchemy síncrono y trabajo que de todos modos va al proceso trabajador, el modelo síncrono en hilos es más simple y menos propenso a bloquear el bucle de eventos.
- **Otro framework/ORM/BD (Django, PostgreSQL):** FastAPI + SQLAlchemy + MySQL 8 cubren las necesidades y el equipo los conoce; MySQL ya es el motor disponible en el hospital.
- **TypeScript en el frontend:** se usa JavaScript con JSDoc donde ayude, para no cargar al equipo con tipado estricto en el plazo del MVP.

## Consecuencias

- El backend **no guarda estado en memoria** (sesiones, cachés ni contadores): todo estado vive en MySQL o MinIO, así dos peticiones del mismo usuario pueden caer en procesos distintos.
- El contrato de la API se versiona en `/api/v1` y se documenta con el OpenAPI que genera FastAPI (`docs/api/mapa-api.md`).
- Las versiones exactas se fijan en `pyproject.toml` / archivo de bloqueo y en `package-lock.json`.
- `docker compose up` levanta Nginx, backend, trabajador, MySQL y MinIO; nadie instala MySQL a mano.
- Habilita las decisiones [ADR 002](002-sesion-en-cookie-de-servidor.md) (sesión), [ADR 003](003-archivos-en-minio.md) (archivos), [ADR 004](004-cola-de-trabajos-en-mysql.md) (trabajos) y [ADR 006](006-modulos-por-niveles.md) (módulos).

# ADR 007 · Almacenamiento de objetos tras el fin de MinIO CE

- **Estado:** Aceptada (parte de producción **Pendiente** de confirmar con TI)
- **Fecha:** 30 nov 2026
- **Fuente:** guía B1 (T2); [ADR 003](003-archivos-en-minio.md); lineamientos técnicos, sección 10.

## Contexto

El [ADR 003](003-archivos-en-minio.md) decidió guardar los archivos en MinIO
(compatible con S3) y dejar en MySQL solo los metadatos. Esa decisión de fondo
—objetos fuera de la base— sigue vigente.

Lo que cambió: en 2025 MinIO retiró la distribución libre de su edición community.
Las imágenes oficiales (`minio/minio`, `minio/mc`) ya **no están en Docker Hub** y
las de `quay.io/minio/*` **no se descargan de forma anónima** (`docker pull` falla
con `unauthorized`). Esto rompía `docker compose up` del stack de dev/CI y obligaba
a pedir acceso a un registro externo. Decidimos no depender de ese acceso.

## Decisión

1. **El backend habla S3 con `boto3`**, no con el SDK propietario de MinIO. `boto3`
   funciona contra cualquier servidor compatible con S3, así que el servidor de
   almacenamiento es intercambiable sin tocar la lógica.
2. **`boto3` se usa en un solo lugar: el módulo `archivos`**, detrás de funciones
   propias (`guardar(...)`, `abrir(...)`, etc.). Ningún otro módulo lo importa. Lo
   verifica el contrato `boto3-solo-archivos` de `backend/.importlinter`. Si algún
   día cambia el servidor de objetos, solo se toca ese módulo (lo implementa B2).
3. **El endpoint y las credenciales S3 son configuración** (`S3_ENDPOINT`,
   `S3_REGION`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`). En dev/CI van en
   `infra/.env` (valores de juguete, no secretos de producción).
4. **Dev/CI usan imágenes "sin distro" de Chainguard**: `cgr.dev/chainguard/minio`
   y `cgr.dev/chainguard/minio-client` (el `mc`), de descarga libre. Se **fijan por
   digest** (`@sha256:…`) porque el plan gratuito solo ofrece la etiqueta `latest` y
   fijar una versión concreta es de pago; así la CI no cambia sola. **Dependabot**
   propone cuándo actualizar el digest.
   - Son imágenes sin shell, `curl` ni `bash`: el servidor de MinIO recibe las
     credenciales por variable de entorno (no hay shell para leer un secreto) y el
     bucket se crea con `mc` configurando el alias por la variable `MC_HOST_<alias>`
     (sin comandos de shell dentro del contenedor).

## Opciones descartadas

- **Pedir acceso a `quay.io/minio/*`:** añade una dependencia de credenciales de un
  registro externo para todo el equipo y la CI; descartado por el objetivo de no
  depender de ese acceso.
- **Seguir con el SDK `minio`:** ata el código a un proveedor; `boto3` es estándar
  S3 y deja el servidor intercambiable.
- **Exponer el almacenamiento al navegador / URLs prefirmadas:** ya descartado en el
  [ADR 003] (saca permisos y bitácora del backend).

## Para producción (opciones, a confirmar con TI)

El almacenamiento de producción lo define y custodia TI del hospital. Opciones
compatibles con S3 (el backend no cambia, solo `S3_ENDPOINT`/credenciales):

| Opción | Notas |
|---|---|
| MinIO con licencia comercial (AIStor) | Continuidad directa; costo de licencia |
| Otro servidor S3 autoalojado (SeaweedFS, Ceph RGW, Garage, Zenko) | Libres; validar operación y respaldos en la red del hospital |
| Almacenamiento/NAS del hospital con pasarela S3 | Reusa infraestructura existente si la hay |

> **Pregunta para TI:** ¿qué servidor de objetos compatible con S3 usará producción
> dentro de la red del hospital, y cómo se provisionan y rotan sus credenciales
> (`S3_ACCESS_KEY`/`S3_SECRET_KEY`) sin ponerlas en variables de entorno visibles?

## Consecuencias

- El servidor de objetos es intercambiable: cambiarlo toca solo el módulo `archivos`
  y la configuración S3; lo garantiza el contrato de `import-linter`.
- Dev/CI quedan sin dependencias de registros de pago ni de acceso externo.
- Las credenciales S3 de dev viven en `.env` (no son secretos de producción); las de
  producción las define TI (pregunta abierta de arriba).
- Las imágenes sin distro reducen superficie de ataque, pero no permiten scripts de
  shell dentro del contenedor: cualquier automatización de MinIO se hace por
  variables de entorno o desde el backend.
- No cambia la decisión de fondo del [ADR 003]: los objetos siguen fuera de MySQL.

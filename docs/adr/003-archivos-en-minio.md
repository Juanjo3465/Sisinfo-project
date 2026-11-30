# ADR 003 · Archivos en MinIO, no como BLOB en MySQL

- **Estado:** Aceptada (actualizada por el [ADR 007](007-almacenamiento-objetos.md))
- **Fecha:** 29 nov 2026
- **Fuente:** `docs/decisiones-tecnicas.md` (sección «Concurrencia y base de datos», punto de archivos); lineamientos técnicos, sección 10.

> **Actualización (ADR 007):** tras el fin de MinIO CE, el servidor concreto y las
> imágenes cambian (boto3 contra S3, imágenes Chainguard en dev/CI). La decisión de
> fondo de este ADR —objetos fuera de MySQL, acceso por el backend con permiso y
> bitácora— se mantiene. Donde este ADR dice «MinIO», léase «almacenamiento
> compatible con S3».

## Contexto

El sistema recibe y entrega archivos: cargas (censo .xls, listas de Dinámica, Excel de convenios, biométrico, contingencias) y exportaciones. Algunos pesan y el usuario debe poder **descargarlos después exactamente iguales**, con sus fórmulas. Guardarlos en la base inflaría MySQL y sus respaldos y mezclaría datos binarios con el modelo transaccional.

## Decisión

Los archivos viven en **MinIO** (compatible con S3), dentro de la red del hospital. En MySQL solo van los **metadatos** (tabla `ARCHIVO`: nombre original, tipo real, tamaño, hash SHA-256, quién lo subió y cuándo). El objeto en MinIO se nombra por su **hash** y nunca se modifica.

- **MinIO no se expone al navegador.** Subidas y descargas pasan por el backend.
  - **Subida:** el backend valida tipo real (por contenido, no por extensión), tamaño y cantidad de filas antes de guardar.
  - **Descarga:** `GET /api/v1/archivos/{id}`; el backend revisa el permiso, entrega el archivo con `Content-Disposition: attachment` y registra la descarga en la bitácora.
- **Sin enlaces firmados.** Si algún día pesa en rendimiento, se añade `X-Accel-Redirect` de Nginx.
- Respaldo diario de MySQL y de MinIO (RNF-10); cifrado del lado del servidor en MinIO y respaldos cifrados (RNF-01).

## Opciones descartadas

- **BLOB en MySQL:** infla la base y los respaldos, complica la replicación y mezcla binarios con el modelo; descartado explícitamente.
- **Exponer MinIO/S3 al navegador con URLs prefirmadas:** saca el control de permisos y de la bitácora del backend; el requisito de registrar cada descarga con permiso lo descarta.

## Consecuencias

- Todo acceso a un archivo pasa por el permiso del rol y queda en la bitácora.
- El nombre por hash hace los objetos inmutables y deduplicados; un archivo subido se recupera idéntico (importante para la trazabilidad de cargas y la prueba de aceptación de la liquidación).
- En el MVP solo hay archivos de carga y exportaciones: **no hay soportes** adjuntos.
- Coherente con el backend sin estado del [ADR 001](001-stack-tecnologico.md): el estado binario vive fuera de los procesos de aplicación.

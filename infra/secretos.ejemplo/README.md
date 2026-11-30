# Secretos del stack SGDA

Esta carpeta lista **los nombres** de los secretos, nunca sus valores [LT 11.7].

## Cómo usarla

1. Copiar esta carpeta a `infra/secretos/` (esa sí se ignora en git):
   ```bash
   cp -r infra/secretos.ejemplo infra/secretos
   ```
2. Poner en cada archivo **un solo valor, sin comillas y sin salto de línea
   final**. Importante en Windows: `>` en Git Bash puede añadir `\r\n` (CRLF),
   y ese `\r` se cuela en la contraseña (MySQL la hornea con el `\r` y luego
   falla el ingreso). Generar los valores quitando saltos:
   ```bash
   openssl rand -base64 24 | tr -d '\r\n' > infra/secretos/bd_aplicacion
   ```
   Repetir por cada secreto. Verificar que no haya CRLF: `file infra/secretos/*`
   no debe decir «CRLF», y `wc -c` debe dar el largo exacto del valor.
3. `docker compose` los monta en `/run/secrets/<nombre>` dentro de cada servicio.

> **MinIO:** las imágenes oficiales (`quay.io/minio/minio`, `quay.io/minio/mc`)
> ya no se descargan de forma anónima; requieren acceso a quay.io (o el espejo de
> registro del hospital). Ver `docs/tareas-pendientes.md` → TP-02.

## Dónde se guardan los valores reales

- **Desarrollo:** en el gestor de contraseñas del equipo (p. ej. Bitwarden),
  nunca por chat ni en el repositorio.
- **Producción:** los genera y custodia TI del hospital.

## Secretos

| Archivo | Para qué | Lo monta |
|---|---|---|
| `bd_raiz` | Contraseña de `root` de MySQL | solo el contenedor `mysql` |
| `bd_aplicacion` | Contraseña de `sgda_app` | `backend`, `trabajador`, `mysql` (init) |
| `bd_migraciones` | Contraseña de `sgda_migraciones` | `migraciones`, `mysql` (init) |
| `bd_lectura` | Contraseña de `sgda_lectura` | `mysql` (init) |
| `minio_clave` | Contraseña raíz de MinIO | `minio`, `minio_init`, `backend`, `trabajador` |
| `clave_sesion` | Clave para las cookies de sesión/CSRF | `backend` |
| `correo_saliente` | Credenciales del correo saliente | `trabajador` |

> Cuando se apruebe la decisión D3 (usuario `sgda_vigilancia` para el trabajador,
> tarea T14), se agrega el secreto `bd_vigilancia` con solo sus privilegios.

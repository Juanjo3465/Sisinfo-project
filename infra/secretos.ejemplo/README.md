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

> **Almacenamiento de objetos:** las credenciales S3 de dev NO son secretos y no
> van aquí, sino en `infra/.env` (ver más abajo y `docs/adr/007-...`).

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
| `clave_sesion` | Clave para las cookies de sesión/CSRF | `backend` |
| `correo_saliente` | Credenciales del correo saliente | `trabajador` |

> **Almacenamiento de objetos (S3/MinIO):** en dev/CI las credenciales NO son
> secretos de producción; van en `infra/.env` (`S3_ACCESS_KEY`/`S3_SECRET_KEY`).
> Las de producción las define TI (ver `docs/adr/007-almacenamiento-objetos.md`).

> Cuando se apruebe la decisión D3 (usuario `sgda_vigilancia` para el trabajador,
> tarea T14), se agrega el secreto `bd_vigilancia` con solo sus privilegios.

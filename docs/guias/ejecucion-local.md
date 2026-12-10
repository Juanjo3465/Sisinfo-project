# Guía de ejecución local del SGDA

Cómo levantar el sistema completo en un computador nuevo, partiendo de un clon del
repositorio remoto. Todo corre en Docker; no hace falta instalar Python, Node ni MySQL.

Estado: **Implementado** — verificado el 2026-12-10 con un clon limpio en Windows 11
(Docker Desktop 25, Compose v2.24): 9 servicios arriba, ingreso de los 11 usuarios de
demostración y recorrido de las consultas de todos los módulos sin errores 5xx.

## 1. Requisitos

| Herramienta | Versión | Nota |
|---|---|---|
| Git | cualquiera reciente | En Windows instala también **Git Bash** (se usa para los scripts). |
| Docker Desktop (o Docker Engine + plugin Compose) | Compose **v2** (`docker compose`, con espacio) | Debe estar abierto antes de empezar. |
| Puertos libres | **80** y **443** | Los usa Nginx. Si otro programa los ocupa (IIS, XAMPP, otro Nginx), deténlo. |
| Recursos | ~4 GB de RAM libres para Docker y ~3 GB de disco | La primera construcción tarda 3–8 min según la red. |

## 2. Clonar

```bash
git clone https://github.com/Juanjo3465/Sisinfo-project.git
cd Sisinfo-project
```

El repositorio fuerza finales de línea LF (`.gitattributes`), así que los scripts
funcionan aunque se clone en Windows.

## 3. Preparar secretos, configuración y certificado (una sola vez)

Desde la raíz del repositorio, en **bash** (Linux/macOS) o **Git Bash** (Windows):

```bash
bash infra/scripts/preparar-entorno.sh
```

El script es idempotente y crea solo lo que falte:

- `infra/secretos/` — contraseñas aleatorias de la base de datos y de la sesión. Nunca se
  versiona. Ver [infra/secretos.ejemplo/README.md](../../infra/secretos.ejemplo/README.md).
- `infra/.env` — configuración no secreta (copia de `infra/.env.example`). Para desarrollo
  no hay que cambiar nada.
- `infra/certs/` — certificado TLS autofirmado para `https://localhost`.

> Los secretos se leen **solo la primera vez** que se crea la base de datos. Si los cambias
> después, debes borrar los volúmenes (ver §8, «Empezar de cero»).

## 4. Construir y levantar

```bash
cd infra
docker compose up -d --build
```

Orden de arranque (lo maneja Compose solo):

1. `mysql` y `minio` arrancan; `minio_init` crea el bucket y termina.
2. `migraciones` aplica el esquema (`alembic upgrade head`) y termina.
3. `post_migracion` aplica los permisos finos de la base y termina.
4. `backend` (API) y `trabajador` (tareas en segundo plano) arrancan.
5. `frontend` copia la aplicación compilada al volumen compartido y termina.
6. `nginx` publica todo en `https://localhost`.

Comprobar el estado:

```bash
docker compose ps -a
```

Resultado esperado:

| Servicio | Estado esperado |
|---|---|
| `mysql` | `Up (healthy)` |
| `minio` | `Up` |
| `backend` | `Up (healthy)` |
| `trabajador` | `Up` |
| `nginx` | `Up` |
| `minio_init`, `migraciones`, `post_migracion`, `frontend` | `Exited (0)` — es lo normal: son tareas de una sola vez |

Cualquier `Exited` con código distinto de 0 es un fallo: ver §9.

## 5. Cargar los datos de demostración

La base queda vacía tras migrar. Las semillas crean los catálogos y los usuarios de
demostración (datos sintéticos). Tú eliges la contraseña común de esos usuarios; aquí
`Demo-Sgda-2026` es solo un ejemplo:

```bash
docker compose run --rm --no-deps -e SGDA_SEMILLAS_CLAVE=Demo-Sgda-2026 backend python -m sgda.semillas
```

Debe terminar con el mensaje `semillas aplicadas`. Es idempotente: se puede repetir.
Con `ENTORNO=produccion` no se crean usuarios de demostración.

## 6. Usar el sistema

Abrir **https://localhost**. El navegador avisará que el certificado no es de confianza
(es autofirmado): aceptar la excepción («Avanzado → Continuar»).

Usuarios de demostración (todos con la contraseña elegida en §5):

| Usuario | Rol |
|---|---|
| `lmartinez` | Hotelería |
| `mortega` | Hotelería (líder) |
| `npardo` | Nutrición |
| `mlopez` | Nutrición (líder) |
| `dsuarez` | Enfermería |
| `lrojas` | Enfermería (líder) |
| `jrios.ext` | Contratista |
| `pvega.ext` | Contratista (líder) |
| `cmendez` | Docencia |
| `aramirez` | Docencia (líder) |
| `rgomez` | Administración TI |

Por seguridad, Nginx limita el ingreso a 10 intentos por minuto por IP: si ves `429`,
espera un minuto.

## 7. Verificación rápida

```bash
# La API responde (desde el equipo, a través de Nginx):
curl -k https://localhost/api/v1/salud/vivo
# -> {"estado":"vivo"}

# Salud completa (base, almacenamiento, trabajador), desde dentro de la red:
docker compose exec backend python -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8000/api/v1/salud').read().decode())"
# -> {"estado":"listo","base":"ok","almacenamiento":"ok",...}

# HTTP redirige a HTTPS:
curl -I http://localhost/
# -> HTTP/1.1 301 Moved Permanently
```

En Windows PowerShell usa `curl.exe` en lugar de `curl`.

## 8. Operación diaria

| Acción | Comando (desde `infra/`) |
|---|---|
| Detener (conserva datos) | `docker compose down` |
| Volver a levantar | `docker compose up -d` |
| Reconstruir tras un `git pull` | `docker compose up -d --build` (aplica migraciones nuevas solo) |
| Ver registros | `docker compose logs -f backend trabajador` |
| Empezar de cero (**borra la base y los archivos**) | `docker compose down -v` y luego §4 y §5 |

## 9. Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| `secret ... file ... not found` o `no such file` al levantar | Falta §3. Ejecuta `bash infra/scripts/preparar-entorno.sh`. |
| `bind: address already in use` en 80/443 | Otro programa usa el puerto. Detenlo o cambia `ports` en `infra/docker-compose.yml`. |
| `Pool overlaps with other one on this address space` | Otra red de Docker usa `172.28.0.0/24`. Busca cuál con `docker network ls` y bórrala (`docker network rm <red>`) o baja el otro proyecto. |
| `migraciones` o `backend` falla con `Access denied for user` | Cambiaste los secretos después de crear la base. Ejecuta `docker compose down -v` y vuelve a §4–§5. |
| Contraseña con `\r` (Windows) | Los secretos deben ir sin salto de línea. El script de §3 ya los genera bien; si los editas a mano, usa un editor con LF. |
| `nginx` no arranca | Falta el certificado (`infra/certs/`). Ejecuta de nuevo el script de §3. |
| El navegador muestra la advertencia de certificado | Normal en desarrollo: certificado autofirmado. |
| `/api/v1/salud` responde 403 desde fuera | Correcto: la salud completa solo se expone a la red interna. Usa `/api/v1/salud/vivo` o el comando de §7. (En Docker Desktop puede responder 200, porque el tráfico del equipo entra por la puerta de enlace de la red interna.) |

## 10. Para desarrollar (opcional)

Para correr pruebas, lint o el servidor de desarrollo fuera de Docker:

- Backend: [backend/README.md](../../backend/README.md) (Python 3.12 + `uv`).
- Frontend: [frontend/README.md](../../frontend/README.md) (Node 22 + npm).

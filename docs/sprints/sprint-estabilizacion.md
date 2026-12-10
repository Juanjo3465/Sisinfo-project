# Sprint de estabilización — Cierre del MVP (rama `estabilizacion/cierre-mvp`, PR #49)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.
Requisitos trazados: Sin cambios (no se tocan reglas de negocio).

## Objetivo

Comprobar que el sistema completo se levanta y responde desde un clon limpio del
repositorio remoto, y dejar una guía de ejecución para quien lo clone.

## Qué se documentó

| Documento | Cambio | Estado |
|---|---|---|
| [guias/ejecucion-local.md](../guias/ejecucion-local.md) | Guía nueva: requisitos, preparación, arranque, semillas, usuarios demo, verificación y problemas frecuentes | Implementado |
| [README.md](../../README.md) (raíz) | Arranque en 4 pasos y enlace a la guía | Implementado |
| [README.md](../README.md) (índice) | Enlace a la guía de ejecución | Implementado |

## Cambios técnicos

| Cambio | Por qué | Estado |
|---|---|---|
| `infra/scripts/preparar-entorno.sh` (nuevo) | Crea secretos sin CRLF, `.env` y certificado en un paso, idempotente | Implementado |
| `generar-cert-dev.sh`: excluir `-subj` de la conversión de rutas de MSYS | En Git Bash (Windows) openssl fallaba («subject name is expected…») | Implementado |
| `docker-compose.yml`: `sgda.conf` montado sobre `default.conf` de Nginx | El `default.conf` de la imagen ganaba en el puerto 80: HTTP servía la app sin redirigir a HTTPS | Implementado |
| `docker-compose.yml`: `frontend` en la red `interna` | La red `default` implícita podía recibir `172.28.0.0/16` y el `up` fallaba con «Pool overlaps» | Implementado |
| `pruebas/modulos/cargas/test_servicio.py`: la prueba de lectores reales fuerza la re-ejecución de los módulos `lector` | Fallaba en la suite completa (CI del PR #49) según el orden de importación | Implementado |

## Pruebas ejecutadas

- Clon limpio del remoto + `up -d --build`: 9 servicios en el estado esperado; dos ciclos `down`/`up` sin errores.
- `/salud`: `listo` (base, almacenamiento y trabajador OK). HTTP → 301 a HTTPS tras el arreglo.
- Semillas completas (10 grupos, 475 registros). Ingreso de los 11 usuarios demo y 451 consultas GET de todos los módulos vía Nginx: 0 respuestas 5xx.
- Exportación asíncrona (`/liquidacion/exportar`): trabajo → trabajador → MinIO → descarga de `.xlsx`.
- Prueba de lectores: falla reproducida con el orden `test_main.py` + `test_servicio.py`; pasa con el arreglo.

## Riesgos y deuda

- La subred fija `172.28.0.0/24` puede chocar con otras redes del equipo: documentado en la guía (§9). Pendiente decidir si se parametriza.
- En Docker Desktop, `/api/v1/salud` responde 200 desde el equipo (entra por la puerta de enlace de la red interna); en servidor responde 403. Sin cambios.
- `infra/secretos.ejemplo/minio_clave` no lo usa el compose (las credenciales S3 de dev van en `.env`). Pendiente retirarlo.

## Siguiente acción

Fusionar el PR #49 a `main` para que el clon por defecto incluya estos arreglos.

# SGDA — Sistema de Gestión de Dietas y Alimentación

MVP para el área de hotelería del Hospital Militar Central. React + Vite tras Nginx,
API FastAPI + MySQL 8, archivos en MinIO (S3) y un proceso trabajador, todo en Docker Compose.

## Ejecutar en 4 pasos

Requisitos: Git (en Windows, con Git Bash), Docker Desktop con Compose v2 y los puertos 80 y 443 libres.

```bash
git clone https://github.com/Juanjo3465/Sisinfo-project.git
cd Sisinfo-project
bash infra/scripts/preparar-entorno.sh          # secretos, .env y certificado de desarrollo
cd infra && docker compose up -d --build         # construye y levanta los 9 servicios
docker compose run --rm --no-deps -e SGDA_SEMILLAS_CLAVE=Demo-Sgda-2026 backend python -m sgda.semillas
```

Abrir **https://localhost** (aceptar el certificado autofirmado) e ingresar, por ejemplo,
con `mortega` y la contraseña puesta en `SGDA_SEMILLAS_CLAVE`.

Guía completa, usuarios de demostración, verificación y solución de problemas:
**[docs/guias/ejecucion-local.md](docs/guias/ejecucion-local.md)**.

## Más documentación

- Índice de la documentación: [docs/README.md](docs/README.md)
- Backend (pruebas, lint, desarrollo): [backend/README.md](backend/README.md)
- Frontend: [frontend/README.md](frontend/README.md)

Solo datos sintéticos (Ley 1581 de 2012): nunca datos reales de pacientes ni secretos en el repositorio.

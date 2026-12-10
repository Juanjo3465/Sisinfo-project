#!/usr/bin/env bash
# Deja listo un clon recién descargado para `docker compose up` (SOLO DESARROLLO):
#   1. infra/secretos/  con contraseñas aleatorias (sin CRLF ni salto final);
#   2. infra/.env       copiado de .env.example;
#   3. infra/certs/     certificado TLS autofirmado (generar-cert-dev.sh).
# Es idempotente: no toca lo que ya existe (un secreto con valor se respeta).
# En Windows se ejecuta desde Git Bash. En producción los secretos los da TI.
set -euo pipefail

INFRA="$(cd "$(dirname "$0")/.." && pwd)"
cd "$INFRA"

command -v openssl >/dev/null || { echo "Falta openssl (en Windows viene con Git Bash)." >&2; exit 1; }

mkdir -p secretos
# Secretos con valor aleatorio. `correo_saliente` queda vacío: en dev no hay SMTP.
for nombre in bd_raiz bd_aplicacion bd_migraciones bd_lectura bd_vigilancia clave_sesion; do
    archivo="secretos/$nombre"
    if [[ -s "$archivo" ]]; then
        echo "  = secretos/$nombre ya tiene valor (se conserva)"
    else
        openssl rand -hex 24 | tr -d '\r\n' > "$archivo"
        echo "  + secretos/$nombre generado"
    fi
done
[[ -e secretos/correo_saliente ]] || : > secretos/correo_saliente

if [[ -f .env ]]; then
    echo "  = .env ya existe (se conserva)"
else
    cp .env.example .env
    echo "  + .env creado desde .env.example"
fi

bash scripts/generar-cert-dev.sh

echo
echo "Listo. Siguiente paso (desde infra/):  docker compose up -d --build"

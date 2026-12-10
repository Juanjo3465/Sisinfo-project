#!/usr/bin/env bash
# Genera un certificado TLS autofirmado para DESARROLLO [guía B1 T2].
# Nunca se versiona (infra/certs/ está en .gitignore). En producción el
# certificado lo provee TI del hospital.
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)/certs"
mkdir -p "$DIR"

if [[ -f "$DIR/sgda.crt" && -f "$DIR/sgda.key" ]]; then
    echo "El certificado de desarrollo ya existe en $DIR"
    exit 0
fi

# En Git Bash (Windows) MSYS convierte "/C=CO/..." en una ruta de Windows y openssl
# falla; se excluye solo ese argumento de la conversión (en Linux/macOS no influye).
MSYS2_ARG_CONV_EXCL="/C=" openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
    -keyout "$DIR/sgda.key" -out "$DIR/sgda.crt" \
    -subj "/C=CO/ST=Bogota/O=SGDA/CN=localhost" \
    -addext "subjectAltName=DNS:localhost,DNS:sgda.hospital.local"

chmod 600 "$DIR/sgda.key"
echo "Certificado de desarrollo creado en $DIR (no se versiona)."

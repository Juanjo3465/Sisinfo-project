#!/usr/bin/env bash
# Respaldo diario del SGDA: volcado consistente de MySQL 8 + espejo del bucket S3/MinIO.
#
# Uso:
#   ./infra/scripts/respaldar.sh [DIRECTORIO_DESTINO]
#
# Variables opcionales:
#   PROYECTO_COMPOSE   Nombre del proyecto Docker Compose (por defecto: sgda)
#   BD_NOMBRE          Nombre de la base de datos (por defecto: sgda)
#   BD_USUARIO_RESP    Usuario de lectura para mysqldump (por defecto: sgda_lectura)
#   S3_BUCKET          Nombre del bucket S3/MinIO (por defecto: sgda)
#   S3_ACCESS_KEY      Usuario S3 para el respaldo (por defecto: sgda-dev)
#   S3_SECRET_KEY      Clave S3 para el respaldo (si no se define, lee infra/secretos/minio_clave)
#   RETENCION_DIAS     Días de retención local antes de depurar respaldos viejos (por defecto: 30)
#   OMITIR_S3          Si vale "1", respalda únicamente MySQL.
set -euo pipefail

RAIZ_INFRA="$(cd "$(dirname "$0")/.." && pwd)"
DESTINO_BASE="${1:-$RAIZ_INFRA/respaldos}"
PROYECTO_COMPOSE="${PROYECTO_COMPOSE:-sgda}"
BD_NOMBRE="${BD_NOMBRE:-sgda}"
BD_USUARIO_RESP="${BD_USUARIO_RESP:-sgda_lectura}"
S3_BUCKET="${S3_BUCKET:-sgda}"
S3_ACCESS_KEY="${S3_ACCESS_KEY:-sgda-dev}"
RETENCION_DIAS="${RETENCION_DIAS:-30}"
OMITIR_S3="${OMITIR_S3:-0}"

MARCA="$(date -u +%Y%m%dT%H%M%SZ)"
DIR_RESPALDO="$DESTINO_BASE/$MARCA"
mkdir -p "$DIR_RESPALDO"
umask 077

echo "[$MARCA] Iniciando respaldo del SGDA en $DIR_RESPALDO"

# 1. Respaldo lógico consistente de MySQL (--single-transaction, sin bloquear lecturas/escrituras).
#    La clave se lee desde el secreto montado dentro del contenedor, nunca por línea de comandos.
ARCHIVO_SQL="$DIR_RESPALDO/${BD_NOMBRE}_${MARCA}.sql.gz"
docker compose -p "$PROYECTO_COMPOSE" -f "$RAIZ_INFRA/docker-compose.yml" exec -T mysql \
    sh -c 'MYSQL_PWD="$(cat /run/secrets/bd_lectura)" exec mysqldump \
        --single-transaction --quick --routines --triggers --hex-blob \
        --default-character-set=utf8mb4 \
        -u "$1" "$2"' _ "$BD_USUARIO_RESP" "$BD_NOMBRE" \
    | gzip -9 > "$ARCHIVO_SQL"

if [[ ! -s "$ARCHIVO_SQL" ]]; then
    echo "ERROR: el respaldo de MySQL quedó vacío ($ARCHIVO_SQL)." >&2
    exit 1
fi
sha256sum "$ARCHIVO_SQL" > "$ARCHIVO_SQL.sha256"
echo "[$MARCA] MySQL respaldado: $ARCHIVO_SQL"

# 2. Espejo del bucket S3/MinIO usando la misma imagen fijada de `mc` de docker-compose.yml.
if [[ "$OMITIR_S3" != "1" ]]; then
    CLAVE_S3="${S3_SECRET_KEY:-}"
    if [[ -z "$CLAVE_S3" && -f "$RAIZ_INFRA/secretos/minio_clave" ]]; then
        CLAVE_S3="$(cat "$RAIZ_INFRA/secretos/minio_clave")"
    fi
    if [[ -z "$CLAVE_S3" ]]; then
        echo "AVISO: no se encontró clave S3; omitiendo respaldo del bucket." >&2
    else
        DIR_S3="$DIR_RESPALDO/s3_${S3_BUCKET}"
        mkdir -p "$DIR_S3"
        RED="${PROYECTO_COMPOSE}_interna"
        docker run --rm \
            --network "$RED" \
            -e "MC_HOST_sgda=http://${S3_ACCESS_KEY}:${CLAVE_S3}@minio:9000" \
            -v "$DIR_S3:/respaldo" \
            cgr.dev/chainguard/minio-client@sha256:955cfc89a3fb595fa4424fbcbc667a3852a49d445c4ce7c67c0bd4a6ac60530e \
            mirror --quiet "sgda/${S3_BUCKET}" /respaldo
        ARCHIVO_S3="$DIR_RESPALDO/s3_${S3_BUCKET}_${MARCA}.tar.gz"
        tar -czf "$ARCHIVO_S3" -C "$DIR_RESPALDO" "s3_${S3_BUCKET}"
        rm -rf "$DIR_S3"
        sha256sum "$ARCHIVO_S3" > "$ARCHIVO_S3.sha256"
        echo "[$MARCA] Bucket S3 respaldado: $ARCHIVO_S3"
    fi
fi

# 3. Depuración de respaldos locales anteriores a RETENCION_DIAS días.
if [[ "$RETENCION_DIAS" =~ ^[0-9]+$ && "$RETENCION_DIAS" -gt 0 ]]; then
    find "$DESTINO_BASE" -mindepth 1 -maxdepth 1 -type d -mtime "+$RETENCION_DIAS" -exec rm -rf {} +
fi

echo "[$MARCA] Respaldo completado correctamente."

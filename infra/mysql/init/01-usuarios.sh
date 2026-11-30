#!/usr/bin/env bash
# Crea los usuarios de base de datos del SGDA con sus permisos [LT 9.3].
# Corre una sola vez, al inicializar el volumen de MySQL. Lee las contraseñas de
# los secretos montados en /run/secrets (nunca de variables de entorno).
#
# La restricción fina de la bitácora (sgda_app solo SELECT, INSERT; nunca UPDATE
# ni DELETE) se aplica cuando la tabla existe, en la migración inicial de T7.
set -euo pipefail

DB="${MYSQL_DATABASE:-sgda}"
ROOT_PWD="$(cat /run/secrets/bd_raiz)"
APP_PWD="$(cat /run/secrets/bd_aplicacion)"
MIG_PWD="$(cat /run/secrets/bd_migraciones)"
LEC_PWD="$(cat /run/secrets/bd_lectura)"

mysql --protocol=socket -uroot -p"${ROOT_PWD}" <<SQL
-- Migraciones: cambia el esquema. Solo lo usa el servicio de migraciones.
CREATE USER IF NOT EXISTS 'sgda_migraciones'@'%' IDENTIFIED BY '${MIG_PWD}';
GRANT ALL PRIVILEGES ON \`${DB}\`.* TO 'sgda_migraciones'@'%';

-- Aplicación: datos del negocio. (La bitácora se restringe a SELECT/INSERT en T7.)
CREATE USER IF NOT EXISTS 'sgda_app'@'%' IDENTIFIED BY '${APP_PWD}';
GRANT SELECT, INSERT, UPDATE ON \`${DB}\`.* TO 'sgda_app'@'%';

-- Lectura: reportes y revisiones.
CREATE USER IF NOT EXISTS 'sgda_lectura'@'%' IDENTIFIED BY '${LEC_PWD}';
GRANT SELECT ON \`${DB}\`.* TO 'sgda_lectura'@'%';

FLUSH PRIVILEGES;
SQL

echo "[sgda] usuarios de base de datos creados: sgda_migraciones, sgda_app, sgda_lectura"

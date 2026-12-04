#!/usr/bin/env bash
# Crea los usuarios de base de datos del SGDA con sus permisos [LT 9.3], [D3].
# Corre una sola vez, al inicializar el volumen de MySQL. Lee las contraseñas de
# los secretos montados en /run/secrets (nunca de variables de entorno).
#
# La restricción fina de la bitácora (sgda_app solo SELECT, INSERT; nunca UPDATE
# ni DELETE) y DELETE en tablas técnicas se aplican en post-migracion-permisos.sql.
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

-- Aplicación: datos del negocio. (La bitácora se restringe tras migrar.)
CREATE USER IF NOT EXISTS 'sgda_app'@'%' IDENTIFIED BY '${APP_PWD}';
GRANT SELECT, INSERT, UPDATE ON \`${DB}\`.* TO 'sgda_app'@'%';

-- Lectura: reportes y revisiones.
CREATE USER IF NOT EXISTS 'sgda_lectura'@'%' IDENTIFIED BY '${LEC_PWD}';
GRANT SELECT ON \`${DB}\`.* TO 'sgda_lectura'@'%';

FLUSH PRIVILEGES;
SQL

if [[ -f /run/secrets/bd_vigilancia ]]; then
    VIG_PWD="$(cat /run/secrets/bd_vigilancia)"
    mysql --protocol=socket -uroot -p"${ROOT_PWD}" <<SQL
-- Vigilancia de transacciones (D3): solo PROCESS y CONNECTION_ADMIN para KILL.
CREATE USER IF NOT EXISTS 'sgda_vigilancia'@'%' IDENTIFIED BY '${VIG_PWD}';
GRANT PROCESS, CONNECTION_ADMIN ON *.* TO 'sgda_vigilancia'@'%';
FLUSH PRIVILEGES;
SQL
    echo "[sgda] usuario sgda_vigilancia creado (D3)"
fi

echo "[sgda] usuarios de base de datos creados: sgda_migraciones, sgda_app, sgda_lectura"

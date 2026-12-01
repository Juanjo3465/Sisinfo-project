-- Permisos de la bitácora para sgda_app [LT 9.1], [LT 9.3], [guía B1 T7].
--
-- Corre DESPUÉS de las migraciones (cuando la tabla `bitacora` ya existe), como
-- root, NO dentro de una migración. sgda_app tiene SELECT, INSERT, UPDATE sobre
-- `sgda.*` (nivel de base); aquí se le quita UPDATE sobre `bitacora` para que el
-- registro legal sea de solo inserción. DELETE no se otorga a nivel de base; solo
-- por las tablas técnicas de abajo.
--
-- Requiere `partial_revokes=ON` en el servidor (se fija en el arranque de MySQL):
-- MySQL no puede revocar por tabla un privilegio dado a nivel de base sin esa
-- opción.

REVOKE UPDATE ON `sgda`.`bitacora` FROM 'sgda_app'@'%';

-- DELETE SOLO en tablas técnicas: lo usan `logout` (borra la sesión) y la tarea
-- `depurar_tecnicas` (sesiones vencidas, idempotencia vieja, trabajos y eventos
-- terminados de más de 30 días). Nunca en `bitacora` ni en tablas del negocio
-- [LT 9.1], [guía B1 T14].
GRANT DELETE ON `sgda`.`sesion` TO 'sgda_app'@'%';
GRANT DELETE ON `sgda`.`clave_idempotencia` TO 'sgda_app'@'%';
GRANT DELETE ON `sgda`.`trabajo` TO 'sgda_app'@'%';
GRANT DELETE ON `sgda`.`evento_pendiente` TO 'sgda_app'@'%';

FLUSH PRIVILEGES;

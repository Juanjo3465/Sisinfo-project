-- Permisos de la bitácora para sgda_app [LT 9.1], [LT 9.3], [guía B1 T7].
--
-- Corre DESPUÉS de las migraciones (cuando la tabla `bitacora` ya existe), como
-- root, NO dentro de una migración. sgda_app tiene SELECT, INSERT, UPDATE sobre
-- `sgda.*` (nivel de base); aquí se le quita UPDATE sobre `bitacora` para que el
-- registro legal sea de solo inserción. DELETE nunca se le otorgó.
--
-- Requiere `partial_revokes=ON` en el servidor (se fija en el arranque de MySQL):
-- MySQL no puede revocar por tabla un privilegio dado a nivel de base sin esa
-- opción.

REVOKE UPDATE ON `sgda`.`bitacora` FROM 'sgda_app'@'%';
FLUSH PRIVILEGES;

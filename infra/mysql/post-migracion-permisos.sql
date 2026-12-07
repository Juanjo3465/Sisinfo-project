-- Permisos por tabla para sgda_app [LT 9.1], [LT 9.3], [guía B1 T7].
--
-- Corre DESPUÉS de las migraciones (cuando las 70 tablas ya existen), como root,
-- NO dentro de una migración. `sgda_app` recibe SELECT/INSERT a nivel de base,
-- UPDATE en todas las tablas EXCEPTO `bitacora`, y DELETE únicamente en las
-- 4 tablas técnicas (`sesion`, `clave_idempotencia`, `trabajo`, `evento_pendiente`).
--
-- Idempotente: puede re-ejecutarse tras añadir nuevas tablas en migraciones.

GRANT SELECT, INSERT ON `sgda`.* TO 'sgda_app'@'%';

DROP PROCEDURE IF EXISTS `_sgda_aplicar_permisos_app`;
DELIMITER $$
CREATE PROCEDURE `_sgda_aplicar_permisos_app`()
BEGIN
    DECLARE fin INT DEFAULT 0;
    DECLARE tbl VARCHAR(128);
    DECLARE tiene_update_db INT DEFAULT 0;
    DECLARE cur CURSOR FOR
        SELECT TABLE_NAME
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = 'sgda'
          AND TABLE_TYPE = 'BASE TABLE'
          AND TABLE_NAME <> 'bitacora';
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET fin = 1;

    -- En MySQL 8 no se puede revocar UPDATE de una sola tabla desde un GRANT ON db.*;
    -- por eso se quita el UPDATE global de `sgda.*` y se otorga tabla por tabla.
    SELECT COUNT(*) INTO tiene_update_db
    FROM information_schema.SCHEMA_PRIVILEGES
    WHERE GRANTEE = '''sgda_app''@''%'''
      AND TABLE_SCHEMA = 'sgda'
      AND PRIVILEGE_TYPE = 'UPDATE';

    IF tiene_update_db > 0 THEN
        REVOKE UPDATE ON `sgda`.* FROM 'sgda_app'@'%';
    END IF;

    OPEN cur;
    bucle: LOOP
        FETCH cur INTO tbl;
        IF fin = 1 THEN
            LEAVE bucle;
        END IF;
        SET @sql_upd = CONCAT('GRANT UPDATE ON `sgda`.`', tbl, '` TO ''sgda_app''@''%''');
        PREPARE stmt FROM @sql_upd;
        EXECUTE stmt;
        DEALLOCATE PREPARE stmt;
    END LOOP;
    CLOSE cur;
END$$
DELIMITER ;

CALL `_sgda_aplicar_permisos_app`();
DROP PROCEDURE `_sgda_aplicar_permisos_app`;

-- DELETE SOLO en tablas técnicas: lo usan `logout` (borra la sesión) y la tarea
-- `depurar_tecnicas` (sesiones vencidas, idempotencia vieja, trabajos y eventos
-- terminados de más de 30 días). Nunca en `bitacora` ni en tablas del negocio
-- [LT 9.1], [guía B1 T14].
GRANT DELETE ON `sgda`.`sesion` TO 'sgda_app'@'%';
GRANT DELETE ON `sgda`.`clave_idempotencia` TO 'sgda_app'@'%';
GRANT DELETE ON `sgda`.`trabajo` TO 'sgda_app'@'%';
GRANT DELETE ON `sgda`.`evento_pendiente` TO 'sgda_app'@'%';
-- Excepción P1: `usuario_permiso` es tabla pivote de permisos otorgables sin
-- borrado lógico; el historial completo queda en `cambio_usuario` y `bitacora`.
GRANT DELETE ON `sgda`.`usuario_permiso` TO 'sgda_app'@'%';
-- Excepción P6: `fecha_especial` es tabla pivote (convenio_id, fecha, franja_id)
-- sin borrado lógico; el historial completo queda en `cambio_convenio` y `bitacora`.
GRANT DELETE ON `sgda`.`fecha_especial` TO 'sgda_app'@'%';

FLUSH PRIVILEGES;

## Qué cambia
-

## Cómo probarlo
-

## Lista de revisión (LT §15)
- [ ] El código respeta las capas y solo importa servicios públicos de módulos inferiores (`lint-imports` en verde).
- [ ] Ninguna escritura en tablas de otro módulo.
- [ ] Todo caso de uso que escribe está marcado con `@caso_de_uso`, revisa permiso y alcance, y registra en la bitácora.
- [ ] Las acciones de cambio de estado bloquean, vuelven a validar y responden `409` con quién, qué y cuándo.
- [ ] Las acciones aceptan `Idempotency-Key`; las ediciones usan `version`.
- [ ] Nada pesado dentro de la petición; si tarda, es un trabajo con avance visible.
- [ ] Las listas tienen lista blanca de filtros, rango de fechas con tope, paginación e índices revisados con `EXPLAIN`.
- [ ] Sin datos personales en URL, registros, eventos ni trabajos.
- [ ] Textos de usuario exportados a Excel como texto.
- [ ] Pruebas de los casos nuevos, incluidos `400`, `403` y `409`.
- [ ] Migración con nombre del módulo y una sola cabeza (`alembic heads`).
- [ ] Sin secretos en el código ni en la configuración (`gitleaks`).
- [ ] La pantalla coincide con su ficha del prototipo en escritorio y móvil.

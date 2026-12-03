# Tareas técnicas pendientes · SGDA

Ubicación en el repositorio: `docs/tareas-pendientes.md`.

Lista de deuda técnica y mejoras diferidas del backend: trabajo que **no** es un
supuesto de negocio por confirmar (eso va en `docs/supuestos-por-confirmar.md`,
`S-nn`) ni una decisión de arquitectura (eso va en `docs/adr/`), sino un ajuste
técnico que se difirió a propósito y conviene no olvidar.

Estados: `Pendiente` (por hacer) · `En curso` · `Hecho`.

| ID | Tarea | Origen | Disparador (cuándo hacerla) | Estado |
|---|---|---|---|---|
| TP-01 | En `backend/.importlinter`, cambiar `unmatched_ignore_imports_alerting = none` a `warn` (o `error`) en los contratos `internos-<modulo>`. Hoy está en `none` porque la excepción de `servicio` (`... -> sgda.modulos.<modulo>.servicio`) apunta a un submódulo que aún no existe, y con `error` haría fallar `lint-imports`. Al subirlo a `warn`/`error` se detecta un `ignore_imports` mal escrito o que dejó de aplicar. | T1 (B1) | Cuando los 14 módulos tengan sus capas completas (todos con su `servicio.py`), es decir, al terminar la construcción de los módulos de negocio. | Pendiente |
| TP-02 | Acceso a las imágenes de MinIO (fin de MinIO CE en 2025). **Resuelto** en dev/CI con imágenes «sin distro» de Chainguard fijadas por digest y boto3 contra S3 ([ADR 007](adr/007-almacenamiento-objetos.md)). Queda la **pregunta para TI**: qué servidor S3 y qué provisión de credenciales usará producción. | T2 (B1) | Antes de la puesta en producción (lo define TI). | Hecho (dev/CI); pregunta a TI abierta en ADR 007 |
| TP-03 | Cablear el usuario `sgda_vigilancia` (D3) con su propio secreto y una URL de conexión propia (p. ej. `VIGILANCIA_BD_URL` en `config`), con privilegio de `KILL`/`PROCESS` y **sin** acceso a datos del negocio. Hoy `vigilar_transacciones` usa el motor de la aplicación (`sgda_app`, sin `KILL`): avisa, pero el corte se registra sin ejecutarse. También definir las conexiones autorizadas de largo aliento a excluir (`_EXCLUIDOS`). | T14 (B1) | Antes de confiar en el corte automático a 60 s en un entorno con carga real. | Pendiente |
| TP-04 | Registrar el gancho de depuración de exportaciones (`registrar_gancho_exportaciones`) cuando exista la función de B2/P11, y aportar las funciones de las tareas de otros paquetes (`marcar_versiones_definitivas`, `revisar_limites_envio`, `cerrar_periodos`). El despachador, las dos tareas de B1 (`depurar_tecnicas`, `vigilar_transacciones`) y las **semillas** de las 5 filas de `tarea_programada` (T20) ya están. | T14 (B1) | Cada paquete que aporte su tarea; B2/P11 para el gancho. | Pendiente (parcial: semillas hechas) |
| TP-05 | Añadir en CI una prueba de humo ejecutada con el usuario restringido `sgda_app` (sin `DELETE` en tablas de negocio ni de solo inserción) para detectar de forma temprana cualquier `DELETE`/`UPDATE` prohibido en código nuevo (p. ej. sobre `contrasena_anterior`, `usuario`, `cambio_usuario` o `bitacora`). | T0–T1 (P1) | Al habilitar pruebas de integración con roles MySQL separados en CI. | Pendiente |
| TP-06 | Evaluar si los registros vencidos de `enlace_recuperacion` (hoy sin `DELETE` como trazabilidad) se conservan indefinidamente para auditoría o se incorporan a `depurar_tecnicas` tras 30 días. | Cierre P1 | Antes de crecimiento sostenido en producción o auditoría de retención. | Pendiente |

## Detalle

### TP-01 · Subir el nivel de alerta de `ignore_imports` en los contratos `internos-<modulo>`

- **Qué pasa hoy:** import-linter 2.17 exige que todo módulo citado por nombre
  exacto exista en el grafo. Al arrancar B1, los módulos todavía no tienen sus
  capas, así que cada contrato `internos-<modulo>` prohíbe `sgda.modulos.<modulo>.**`
  (comodín tolerante) y exceptúa el `servicio` público con
  `ignore_imports = sgda.modulos.** -> sgda.modulos.<modulo>.servicio`. Como ese
  `servicio` aún no existe, `unmatched_ignore_imports_alerting = none` evita que
  `lint-imports` falle por una excepción que no encuentra su objetivo.
- **Riesgo que deja abierto:** con `none`, una excepción mal escrita (o que deje
  de corresponder a un import real) pasa en silencio; no protege de un
  `ignore_imports` obsoleto.
- **Acción:** cuando cada módulo tenga su `servicio.py`, cambiar `none` por `warn`
  y, si no hay ruido, por `error`. Verificar que `lint-imports` siga en verde.
- **Prueba:** correr `lint-imports` tras el cambio; ningún contrato `internos-*`
  debe reportar `unmatched ignore imports`.

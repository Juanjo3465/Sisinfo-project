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
| TP-03 | El usuario `sgda_vigilancia` (D3) ya está cableado en `infra/docker-compose.yml` (`BD_USUARIO_VIGILANCIA` + secreto `bd_vigilancia`) y `vigilar_transacciones` filtra `p.USER = 'sgda_app'` mediante `JOIN information_schema.processlist` para no cortar migraciones ni respaldos. Queda evaluar exclusiones (`_EXCLUIDOS`) si algún proceso autorizado supera 60 s bajo carga real. | T14 (B1) | Al probar con carga real en producción/staging. | Hecho (cableado y filtrado; `_EXCLUIDOS` opcional) |
| TP-04 | Registrar el gancho de depuración de exportaciones (`registrar_gancho_exportaciones`) cuando exista la función de B2/P11, y aportar las funciones de las tareas de otros paquetes (`marcar_versiones_definitivas`, `revisar_limites_envio`, `cerrar_periodos`). El gancho de depuración de exportaciones lo registra `archivos/manejadores.py` (B2 T2; función `depurar_exportaciones`). El despachador, las dos tareas de B1 (`depurar_tecnicas`, `vigilar_transacciones`) y las **semillas** de las 5 filas de `tarea_programada` (T20) ya están. | T14 (B1) | Cada paquete que aporte su tarea; B2/P11 para el gancho. | Pendiente (parcial: semillas, gancho de exportaciones, `marcar_versiones_definitivas` de P3 en `programacion/tareas.py` y `revisar_limites_envio` de P5 en `envios/tareas.py` hechos; falta `cerrar_periodos`) |
| TP-05 | Añadir en CI una prueba de humo ejecutada con el usuario restringido `sgda_app` (sin `DELETE` en tablas de negocio ni de solo inserción) para detectar de forma temprana cualquier `DELETE`/`UPDATE` prohibido en código nuevo (p. ej. sobre `contrasena_anterior`, `usuario`, `cambio_usuario` o `bitacora`). | T0–T1 (P1) | Al habilitar pruebas de integración con roles MySQL separados en CI. | Pendiente |
| TP-06 | Evaluar si los registros vencidos de `enlace_recuperacion` (hoy sin `DELETE` como trazabilidad) se conservan indefinidamente para auditoría o se incorporan a `depurar_tecnicas` tras 30 días. | Cierre P1 | Antes de crecimiento sostenido en producción o auditoría de retención. | Pendiente |
| TP-07 | Agregar un servicio MinIO al CI para que corran las pruebas de integración de `archivos` y `cargas` (hoy se omiten sin `SGDA_TEST_S3_*`). | B2 | Antes de fusionar B2 a `main`. | Pendiente |
| TP-08 | Recuperación cuando `validar_carga` o `aplicar_carga` agotan los reintentos (`al_fallar` en `core.trabajos`: `validando` → `rechazada`, `aplicando` → `lista` + bitácora). | B2 (T4, T7) | — | Hecho |
| TP-09 | Validar `periodo_aprobado` al aplicar (`POST /cargas/{id}/aplicar` → 409 `periodo_aprobado`). | B2 (T7) | — | Hecho |
| TP-10 | Índices de `archivo` (`ix_archivo_sha256`, `ix_archivo_clase_expira`) y `carga` (`ix_carga_cargada_en_id`); `EXPLAIN` documentado en PR #28. | B2 (T2, T5) | Con datos de volumen (`--volumen` de las semillas) si se requiere revalidar. | Hecho |
| TP-11 | Filtro `q` en `GET /cargas` (nombre de archivo o persona que cargó) en backend y `FiltrosCargas.jsx`. | T5, T9 (B2) | — | Hecho |
| TP-12 | Conectar el botón «Publicar» de Revisar carga: P3 pasa `slotPublicar` a `PanelRevisarCarga` con la acción de publicar (`marcar_publicadas`). Hoy va deshabilitado con la nota «La publicación se hace desde Programación de hoy». | T8 (B2), P3 | Cuando P3 tenga la pantalla Programación de hoy. | Pendiente |
| TP-13 | Reemplazar el `Selector` interno de `features/cargas` por el `Selector` compartido de `components/ui`. | T8, T9 (B2), F1 | — | Hecho |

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

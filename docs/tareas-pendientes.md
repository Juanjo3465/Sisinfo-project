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
| TP-04 | Registrar el gancho de depuración de exportaciones (`registrar_gancho_exportaciones`) cuando exista la función de B2/P11, y aportar las funciones de las tareas de otros paquetes (`marcar_versiones_definitivas`, `revisar_limites_envio`, `cerrar_periodos`). El gancho de depuración de exportaciones lo registra `archivos/manejadores.py` (B2 T2; función `depurar_exportaciones`). El despachador, las dos tareas de B1 (`depurar_tecnicas`, `vigilar_transacciones`) y las **semillas** de las 5 filas de `tarea_programada` (T20) ya están. | T14 (B1) | Cada paquete que aporte su tarea; B2/P11 para el gancho. | Pendiente (parcial: semillas y gancho de exportaciones hechos; falta la función de cada paquete) |
| TP-05 | Agregar un servicio MinIO al CI para que corran las pruebas de integración de `archivos` y `cargas` (hoy se omiten sin `SGDA_TEST_S3_*`). | B2 | Antes de fusionar B2 a `main`. | Pendiente |
| TP-06 | Una carga cuyo trabajo `validar_carga` o `aplicar_carga` agota los reintentos queda en `validando` / `aplicando` sin salida (y `hay_cargas_aplicando` impide cerrar el periodo). Definir cómo se recupera: estado de fallo, reintento manual o descarte por Administración TI. | B2 (T4, T7) | Antes de la puesta en producción o cuando P7/P8 conecten sus lectores. | Pendiente |
| TP-07 | `aplicar` no vuelve a revisar si el periodo de la carga se aprobó después de subirla. Decidir si debe responder 409 `periodo_aprobado`. | B2 (T7) | Con P9 (`cierre`). | Pendiente |
| TP-08 | Índices de `archivo` (`clase`, `expira_en`, `sha256`) para la depuración y la consulta de referencias; revisar con EXPLAIN cuando haya volumen. La depuración hoy se acota con una ventana de 30 días. | B2 (T2) | Cuando `archivo` supere decenas de miles de filas. | Pendiente |
| TP-09 | Revisar con EXPLAIN las consultas de `GET /cargas` y `GET /cargas/{id}/observaciones` (T5) contra datos de volumen. | B2 (T5) | Con la carga de volumen de pruebas (`--volumen` de las semillas). | Pendiente |
| TP-10 | Implementar el filtro `q` (nombre de archivo o persona que cargó) en `GET /cargas` con lista blanca y índice o `LIKE` acotado, o quitarlo de [API 5](api/mapa-api.md). Hoy el backend responde 400 y la pantalla Historial de cargas no lo ofrece. | T5, T9 (B2) | Antes de pedir la búsqueda por texto en el Historial de cargas. | Pendiente |
| TP-11 | Conectar el botón «Publicar» de Revisar carga: P3 pasa `slotPublicar` a `PanelRevisarCarga` con la acción de publicar (`marcar_publicadas`). Hoy va deshabilitado con la nota «La publicación se hace desde Programación de hoy». | T8 (B2), P3 | Cuando P3 tenga la pantalla Programación de hoy. | Pendiente |
| TP-12 | Reemplazar el `Selector` interno de `features/cargas` por el Select base del sistema de diseño (F1) y comparar con Figma los textos que no están en las fichas (filtros, «Sin cargas», nota de Publicar). | T8, T9 (B2), F1 | Cuando F1 publique el componente Select y haya revisión de diseño. | Pendiente |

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

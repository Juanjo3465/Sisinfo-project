# Sprint P9 — Cierre del periodo, novedades y ajustes

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.

## Objetivo

Construir en el módulo `cierre` (nivel 6) el flujo de cierre y aprobación del periodo, las 8 novedades con su ciclo completo, los ajustes con previsualización, la revisión de datos tardíos y los avisos en Inicio; más las pantallas de Hotelería y de la bandeja de novedades compartida por los 5 roles. Convive con P8 sin tocar `cierre/lector.py` ni `cierre/registros.py`.

## Decisiones acordadas (D1–D4)

- **D1 (puertos P3/P4/P5/P7):** `cierre/puertos.py` define protocolos pequeños (`PuertoMedicos`, `PuertoPacientes`) con registro inyectable; en producción se conectará el servicio real y en pruebas se inyecta un doble. P9 pasa `lint-imports` y toda su suite sin que esos paquetes estén integrados. **Aprobado / Implementado**.
- **D2 (ajuste obligatorio al resolver):** `se_paga` de `envio_sin_confirmar` y `diferencia_biometrico` exige `ajuste` (400 si falta); los demás tipos no. **Aprobado / Implementado**.
- **D3 (cargas tardías en el detalle):** `GET /periodos/{id}` agrupa conteos de novedades por `cerrada_por_carga_id` y `detectada_por_carga_id`. El nombre de archivo de cada carga lo aportará P8. **Aprobado / Implementado**.
- **D4 (hora del cierre automático):** la tarea `cerrar_periodos` compara `fecha_local(ahora) > periodo.hasta` (hora de Bogotá). **Aprobado / Implementado**.

## Entregables por tarea

| Tarea | Entregable | Estado |
|---|---|---|
| T1 | `cierre/dominio.py` (mapas de destinos/resultados por tipo, claves deterministas), `puertos.py`, `GET /periodos/{id}`, `POST /periodos/{id}/cerrar` (202), trabajo `cruzar_periodo` idempotente y tarea `cerrar_periodos` | Implementado |
| T2 | `GET /novedades` (bandeja filtrada por rol, CL-11), `GET /novedades/{id}`, `POST /novedades/{id}/seguimientos`, manejadores `PETICION_CANCELADA` (autocierre) y `DATOS_TARDIOS_INCLUIDOS` (encola revisión) | Implementado |
| T3 | `POST /novedades/{id}/cerrar` (muchas_peticiones), `POST /novedades/{id}/resolver` (matriz CL-03, ciclo FK novedad↔ajuste CL-05), trabajo `revisar_periodo` (no pisa resoluciones del líder, CL-09) | Implementado |
| T4 | `POST /ajustes/previsualizar`, `POST /ajustes` (S-26), `GET /periodos/{id}/ajustes`, `GET /ajustes/{id}`, `POST /periodos/{id}/aprobar` (CL-08), `cierre/resumen.py` (avisos) y `sgda/semillas/cierre.py` | Implementado |
| T5 | Frontend: `DetallePeriodoPage` (cierre, datos tardíos, estado en revisión) y `AprobacionCierrePage` | Implementado |
| T6 | Frontend: `BandejaNovedadesPage` (5 roles) y `DetalleResolverNovedadPage` (seguimientos, cerrar muchas_peticiones, resolver con ajuste) | Implementado |

## Ajustes de integración detectados

- **`parametros.servicio`:** se añadieron dos getters públicos aditivos (`obtener_periodo`, `periodos_en_estado`) para que `cierre` no importe `parametros.modelos` (regla de acoplamiento LT 5.3). **Implementado**.
- **CLI de semillas:** se registró el grupo `cierre` (`depende_de=("parametros",)`) en `semillas/__init__.py` y `__main__.py`; de paso se corrigió una inconsistencia heredada (faltaba `consumos_medicos` en los `choices`/`grupos` del CLI). **Implementado**.
- **`test_main.py`:** `/api/v1/ajustes/previsualizar` se registró en `_POST_SIN_EFECTOS` (no lleva idempotencia por diseño). **Implementado**.
- **Rutas P9 en `RutasSgda.jsx`:** rutas explícitas de detalle de periodo, aprobación y bandeja/detalle de novedades para los 5 roles.

## Verificación

- Backend: 73 pruebas verdes (`pruebas/modulos/cierre` + `test_main`), contra MySQL 8; `ruff` e `import-linter` (14 contratos KEPT, 0 rotos) limpios.
- Frontend: `npm run build`, `eslint` y `prettier` en verde; Vitest de `cierre` en verde (4 casos con MSW y auditoría `axe`): bandeja por rol, resolver visible solo con permiso, aislamiento de rol, detalle de periodo y aprobación.

## Completado también

- **Pantallas de ajustes:** `HistorialAjustesPage`, `DetalleAjustePage` y `NuevoAjustePage` (las 4 acciones `anadir`/`anular`/`modificar`/`valor` con previsualización), con sus rutas.
- **Concurrencia:** `test_dos_aprobaciones_concurrentes_una_sola_gana` (`dos_peticiones_a_la_vez`): una aprobación 200, la otra 409.

## Pendiente (dependencia externa, no de P9)

- **Conexión real de los puertos a P3/P4/P5:** esos módulos aún son esqueletos en `main` (solo `modelos.py`). P9 ya los consume por `cierre/puertos.py` con dobles; al integrarse cada paquete se registra su adaptador real sin tocar P9. P7 (médicos) ya está disponible.
- Las acciones de ajuste sobre registros (`anadir`/`anular`/`modificar`) aplican el cambio fino en los módulos dueños vía puertos; hoy registran el ajuste y su observación, y la previsualización estima con el costo que traiga el registro.

## Integración con P3, P4, P5, P7 y P8 (dic 2026)

`paquete/p9` trae `main` (P3, P4, P5) y `paquete/p8` fusionados. P8 entra antes que P9: `cierre/api.py` monta las rutas de `cierre/registros.py` y `features/cierre/index.js` exporta las pantallas de los dos paquetes.

### `p9/servicios-reales`

| Cambio | Estado |
|---|---|
| Los puertos tienen un adaptador real por defecto: el cruce lee `consumos_medicos.comidas_del_periodo_para_cruce` (P7) y la regla S-14 la da `peticiones.supera_umbral_muchas_peticiones` (P4, nueva). Las pruebas siguen pudiendo inyectar dobles; registrar `None` vuelve al real. Antes, en producción no había ningún puerto registrado y el cierre no creaba ninguna novedad | Implementado (`test_cruce_con_p7_real_crea_las_novedades_de_cierre`) |
| Novedades de cierre desde P7: `comida_sin_convenio` (`sin_convenio`), `comida_sobre_limite` (`sobre_limite`, `fuera_de_fecha`) y `diferencia_biometrico` (comidas `dentro` sin marcación). Las comidas anuladas no cuentan. `valor_en_juego` sale del costo vigente del menú | Implementado |
| **P9-D5 (decisión del supervisor, 9 dic 2026):** `muchas_peticiones` se cierra con «Cerrar» (Nutrición o Enfermería) o sola cuando las peticiones del paciente en la franja bajan del umbral S-14 | Aprobado / Implementado |

### `p9/manejadores-operativos`

| Cambio | Estado |
|---|---|
| Nuevos manejadores (`cierre/operativas.py`): `PETICION_REGISTRADA` → `cambio_dieta_enviada` y `muchas_peticiones`; `PETICION_MODIFICADA` → reevalúa S-14 en la franja nueva y la anterior; `ENTREGA_MARCADA` → `no_elaborada` / `no_entregada`; `LIMITE_ENVIO_PASADO` → `envio_sin_confirmar`. Antes 5 de los 8 tipos de novedad nunca se creaban | Implementado (`test_integracion_operativas_p9.py`) |
| Contrato de `ENTREGA_MARCADA` de P5 (guía §1.4) **aprobado sin cambios** por el supervisor (9 dic 2026) | Aprobado / Implementado |
| Cierre solo de una novedad (`cerrar_sola`): estado `cerrada`, observación y seguimiento; nunca toca una resuelta | Implementado |
| `valor_en_juego` de las novedades operativas: costo vigente del menú de cada elemento × cantidad | Implementado |
| Lecturas nuevas de solo lectura para P9: `programacion.servicio.datos_para_novedad` (P3) y `peticiones.servicio.datos_para_novedad` (P4) | Implementado |
| Una fecha sin periodo, o de un periodo aprobado, no crea novedad | Implementado |

### `p9/revisar-periodo`

| Cambio | Estado |
|---|---|
| `revisar_periodo` (`cierre/revision.py`) mira solo las fechas de la carga tardía (`cargas.rango_fechas_validas_carga`; el Excel de convenios, sin fecha por fila, revisa todo el periodo) y aplica la regla de su fuente: **médicos** (biométrico, `PC-03`, convenios) o **envíos** (`PC-02`). Antes nunca cerraba nada y solo miraba médicos | Implementado |
| Médicos: crea las novedades que aparecen (`detectada_por_carga_id`) y cierra solas las abiertas que ya no aplican (`cerrada_por_carga_id`, «Resuelta por la carga tardía #…») | Implementado |
| Envíos (CL-10): cierra sola `envio_sin_confirmar` cuando la sección ya no tiene nada pendiente, por ejemplo tras un `PC-02` tardío | Implementado (`test_revision_tardia_cierra_envio_sin_confirmar_cubierto_por_pc02`) |
| **CL-09 corregido:** antes se creaba la novedad `:tardia:` cuando la situación resuelta **seguía igual**. Ahora solo se crea cuando la carga tardía la **cambia** (una resuelta que dejó de aplicar, o un `envio_sin_confirmar` resuelto como «no se paga» que la contingencia cubrió). La resuelta nunca se toca | Implementado |

### `p9/resolver-aprobar`

| Cambio | Estado |
|---|---|
| **Orden de bloqueo** (`periodo -> registros`, [LT 7.4]): cerrar y aprobar bloquean el periodo con `FOR UPDATE` **antes** de comprobar (antes aprobar contaba las novedades abiertas sin bloqueo); resolver y registrar ajustes lo bloquean con `FOR SHARE` antes de la novedad. Nuevo `parametros.servicio.bloquear_periodo(db, id, compartido=…)` | Implementado |
| CL-04: el 409 `ya_enviado` nombra a **quien resolvió** la novedad y la hora (antes mostraba a quien volvía a intentarlo) | Implementado (`test_resolver_ya_resuelta_409_dice_quien_la_resolvio`) |
| Bitácora del cierre manual y de los seguimientos (antes no se registraban) | Implementado |
| `GET /periodos/{id}`: «fuentes con su última carga» y todas las cargas tardías con nombre de archivo y lo que cambiaron [API 12]. Nueva lectura `cargas.servicio.cargas_del_periodo` (B2) | Implementado |
| `GET /periodos/{id}` para otro rol: 403 (antes 404), igual que el resto de `cierre` | Implementado |


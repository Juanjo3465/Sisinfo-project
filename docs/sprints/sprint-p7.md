# Sprint P7 — Paquete P7 (Médicos en hotelería)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.
Requisitos trazados: `RF-10`, `RF-11`, `RF-12`, `RNF-07`, `RNF-11`.

## Objetivo

Construir el módulo `consumos_medicos` (nivel 4) del backend (reglas puras de dominio, endpoints de médicos/comidas/marcaciones, lector del biométrico registrado en B2, manejador `convenio_actualizado`, gancho de uso de comidas para P6, servicios públicos para P8/P9/P10 y semillas) y las pantallas de Hotelería + consulta de Docencia en el frontend (`frontend/src/features/consumos_medicos/`), siguiendo `docs/guias/paquetes/p7-medicos-hoteleria.md`.

## Decisiones acordadas (D1–D4)

- **D1 (`S-40` · menú obligatorio sin convenio):** si hotelería registra una comida de un médico sin convenio vigente (`sin_convenio`), debe indicar explícitamente `menu_dieta_id` (`400 datos_invalidos` si se omite). Parametrizado en `dominio.EXIGIR_MENU_SIN_CONVENIO` y documentado como `S-40` en [supuestos-por-confirmar.md](../supuestos-por-confirmar.md). **Aprobado / Implementado**.
- **D2 (`S-17` · lector del biométrico):** ubicar columnas por encabezado normalizado (`Documento`, `Fecha` / `Fecha y hora`, `Nombre` opcional) leyendo `Documento` como texto; documento inexistente en `medico` genera observación de fila para revisión sin crear médicos fantasma. **Aprobado**.
- **D3 (`S-41` · marcaciones fuera de franja y resolución 1-a-1 en P9):** `TOLERANCIA_MARCACION_MIN = 0` en `dominio.py`; marcaciones fuera de `[desde, hasta]` se guardan con `franja_id = NULL` sin rechazarse ni enlazarse automáticamente, pasando la comida sin marcación a novedad `diferencia_biometrico` en cierre (P9). En resolución `se_paga`, el líder elige explícitamente una marcación libre del mismo `(medico_id, fecha)` (relación 1-a-1 garantizada por `aplicar_ajuste_comida`) o usa ajuste de valor si no hay marcación. Documentado como `S-41` en [supuestos-por-confirmar.md](../supuestos-por-confirmar.md) y en `CL-12` de [p9-cierre-novedades-ajustes.md](../guias/paquetes/p9-cierre-novedades-ajustes.md). **Aprobado / Implementado (dominio)**.
- **D4 (catálogo único de médicos en P6):** `GET /medicos?q=` delega en `convenios.servicio` (añadiendo helpers públicos de solo lectura en P6) y enriquece en P7 con convenio y comidas usadas del mes. **Aprobado**.

## Entregables por tarea

| Tarea | Entregable | Estado |
|---|---|---|
| T0 | Orientación, lectura de contratos B1/B2/P2/P6, definición de D1–D4, documentación de `S-40`/`S-41` y `CL-12` en guía P9, y creación de rama `paquete/p7` | Implementado |
| T1 | Reglas puras en `consumos_medicos/dominio.py` (`evaluar_estado_convenio`, `resolver_menu_comida`, `franja_de_marcacion`, `recalcular_estados_mes`) y pruebas unitarias `test_dominio.py` (`test_s01`, `test_s02`, `test_s06`, `test_s07`, `test_s08`, `test_s40`, `test_s41`, `CL-01`, `CL-04`, `CL-05`, `CL-06`, `CL-07`) | Implementado |
| T2 | Endpoints y servicio de comidas, médicos y marcaciones (`POST/GET/PATCH /comidas-medicos`, `GET /medicos?q=`, `GET /medicos/{id}/comidas`, `GET /marcaciones`), helpers de lectura en P2/P6, pruebas MySQL 8 y `EXPLAIN` | Implementado |
| T3 | Lector del biométrico (`consumos_medicos/lector.py`, `test_s17`) registrado en B2 y manejador idempotente `CONVENIO_ACTUALIZADO` (`consumos_medicos/manejadores.py`) | Implementado |
| T4 | Gancho `registrar_proveedor_uso_comidas` en P6, contrato público para P8/P9/P10 (`crear_comida_contingencia`, `comidas_del_periodo_para_cruce`, `listar_marcaciones_libres_medico_fecha`, `aplicar_ajuste_comida`, `obtener_comida_para_liquidacion`), semillas y pruebas de concurrencia | Implementado |
| T5 | Frontend en `frontend/src/features/consumos_medicos/` (`ConsultaComidasMedicos`, `RegistrarComidaMedicoPage`, `DetalleEditarComidaMedicoPage`, `ComidasDelMedicoPage`, `ConsultaMarcaciones`), rutas Hotelería/Docencia y pruebas Vitest + MSW + `axe` | Implementado |

## Verificación acumulada

- **T1:** 14 pruebas unitarias puras en verde (`test_dominio.py`, 0.60 s), `ruff check`, `ruff format --check` y `lint-imports` (14 contratos KEPT, 0 rotos) en verde.
- **T2:** **22 pruebas en verde contra MySQL 8** (`test_comidas_consultas_t2.py` 4 passed incl. `EXPLAIN` sobre `fecha_franja`, `medico_fecha` y `fecha_medico`, `test_dominio.py` 14 passed, `test_esquema_consumos_medicos.py` 4 passed), más `test_main.py` (11 passed), `ruff check`, `ruff format --check` y `lint-imports` (14 contratos KEPT, 0 rotos) en verde.
- **T3:** **36 pruebas en verde contra MySQL 8** (`test_lector_manejadores_t3.py` 3 passed incl. `test_s17`, enlace retroactivo `CL-02`, múltiples marcaciones `CL-03`, fuera de franja `CL-04`/`S-41`, documento inexistente `CL-10`, carga tardía `en_revision` con `ya_registrado`, `fuera_del_periodo` en `aprobado`, y manejador idempotente `CONVENIO_ACTUALIZADO` con festivos sin tocar periodos aprobados `CL-05`; más T1+T2 y `test_main.py`), `ruff` y `lint-imports` (14 contratos KEPT) en verde.
- **T4:** **30 pruebas de `consumos_medicos` en verde contra MySQL 8** (`test_contratos_semillas_t4.py` 5 passed: gancho P6 `registrar_proveedor_uso_comidas` con conteos reales de días hábiles, contratos públicos P8/P9/P10 incl. enlace 1-a-1 de marcación fuera de franja `S-41`/`CL-12` y `409 ya_existe` al reutilizarla, semillas idempotentes `consumos_medicos` y pruebas de concurrencia con `dos_peticiones_a_la_vez` en POST y PATCH), `ruff` y `lint-imports` (14 contratos KEPT) en verde.
- **T5:** Pruebas Vitest + MSW + `axe` en `consumos-medicos.test.jsx` (5 passed: Comidas de médicos Hotelería, registro con aviso `S-40` y `409 periodo_en_revision`, detalle/edición con `version`/`motivo` e historial `cambio_comida`, Comidas del médico solo lectura en Docencia, y `ConsultaMarcaciones` con `S-41`), `sin-valores-sueltos.test.js`, `rutas.test.jsx` (7 passed), `prettier --check`, `eslint` y `vite build` en verde.
- **Endurecimiento T0–T1:** `dominio.py` endurecido (`FECHAS_ESPECIALES_SE_SUMAN_AL_CUPO=False`, validación de `mes` en `evaluar_estado_convenio`, `activa=True`/`activo=True`, conversión a `America/Bogota` para `datetime` aware en `franja_de_marcacion`, y `usadas_iniciales` en `recalcular_estados_mes`), `test_dominio.py` ampliado a 21 pruebas unitarias, `p7-medicos-hoteleria.md` (§2B y §3) y `modelo-datos.md` (§17 mejora `tipo_menu` en `menu_dieta`) actualizados.
- **Endurecimiento T2–T3:** `UNIQUE(comida_medico.marcacion_id)` (`uq_comida_medico_marcacion`, migración `f6a9d5e7b143`, 1 cabeza Alembic), `_obtener_franja_para_fecha` sin fallback a franjas inactivas, `editar_comida` sin doble `flush` y exigiendo `menu_dieta_id` si el menú digitado no aplica a la nueva franja, `_recalcular_mes_medico` excluyendo `cerrando` y respetando `ORDEN_BLOQUEO`, `FiltrosComidasMedico` sin `q` ignorado, `buscar_medicos(..., limite=None)` sin truncamiento, `lector.py` endurecido (rechazo `.xls`, captura opcional de `nombre` en `datos`, AM/PM 12 h y `datetime` aware, `periodo is None` → `fuera_del_periodo`, detección de mezcla/duplicados consultando filas en BD en vez de `db.info`, revalidación de periodo y `"hora" in fila.correcciones` en `aplicar`, evento `COMIDA_MODIFICADA` solo si cambia `liquidable`), y pruebas E2E sobre `POST /cargas` (B2) + CSV + migración `test_migracion.py` en verde contra MySQL 8.
- **Endurecimiento R2 (rendimiento, bloqueos y B2):** consultas $O(1)$ por fila en `lector.validar` (`rango_fechas_validas_carga` + `filas_de_carga_por_medico_fecha` en `cargas.servicio`, eliminando $O(N^2)$), recomposición `fecha + hora` cuando difiere de `fecha_hora` tras corrección de `hora` en B2, soporte AM/PM pegado al dígito (`12:30p.m.`, `08:00AM`), bloqueo real `FOR UPDATE` de `Periodo` en orden por ID (`parametros.servicio.bloquear_periodos_en_rango`) + cálculo de `usadas_iniciales` desde periodos congelados (`aprobado`/`cerrando`) en `_recalcular_mes_medico`, e inserción retroactiva en `registrar_comida` naciendo con `version = 1`.

## Siguiente acción recomendada

Paquete **P7** completo en la rama `paquete/p7`. Revisar y confirmar con supervisión la fusión de `paquete/p7` → `main`.

# Sprint P5 — Paquete P5 (Despacho y envíos)

Estados: **Implementado** (en código y pruebas) · **Aprobado** (decidido) · **Pendiente**.

Los conteos son de `pytest --collect-only` en `backend/pruebas/modulos/envios` (97 pruebas) y de la última corrida de `features/envios` en el frontend (20 pruebas).

## Decisiones

- **D1 (envío individual de dos pisos):** responde `400 datos_invalidos`. **Aprobado / Implementado** (`test_d1_…`).
- **D2 (lector PC-02):** P8 tiene el lector; P5 pone `crear_envio_contingencia` y la pantalla del contratista. **Aprobado / Implementado**.
- **D3 (vista de cocina):** se pide una vez por versión. **Aprobado / Implementado** (caché de consultas).
- **N1 (H-b):** gancho de P4 registrado por P5. **Aprobado / Implementado** (`test_h_b_t5.py`).
- **N2 (dependencia de P4):** P5 importa el `servicio` público de P4 (`9d4e568`). **Aprobado**.
- **N3 (orden con P8):** P5 entra a `main` antes que P8. **Aprobado**.
- **Permiso `envios.consultar`:** contratista y hotelería. **Implementado** (semillas de P1). Confirmación del dueño de P1: **Pendiente** (M-P5-1).
- **Ventana de la tarea `revisar_limites_envio`:** 2 h tras el límite, una vez por sección y franja. **Pendiente de confirmar con el cliente:** SUP S-45.
- **Periodo en la contingencia PC-02:** se acepta con `en_revision`; se rechaza con `aprobado` y con `cerrando`. **Implementado** (`test_f_p5_1_…`).

## Entregables por tarea

| Tarea | Entregable | Commit | Estado |
|---|---|---|---|
| T0 | Rama `paquete/p5` desde `origin/main` | — | Implementado |
| T1 | Dominio puro: límite tardío, oportunidad, versión definitiva, marcas | `ce7a247` | Implementado |
| T2a | `POST /envios` (sección e individual) | `c844544` | Implementado |
| T2b | `POST /marcas-entrega` | `a1aed52` | Implementado |
| T3a | `GET /envios`, `GET /envios/{id}`, contrato con P8 | `0315236` | Implementado |
| T3b | Tarea de límites, enriquecedor, liquidación, resumen, semillas | `30ea0a2` | Implementado |
| T3c | Semilla tardía y marca; PC-02 con peticiones | `4791969` | Implementado |
| T4a | Historial y detalle (frontend) | `0238f6c` | Implementado |
| T4b | Por despachar (frontend) | `b710049` | Implementado |
| T4c | Contingencia PC-02 (frontend) | `73de06c` | Implementado |
| T4d | Accesibilidad a 1440 y 390 px, marcas de Por despachar | `39a781c` | Implementado |
| T5 | H-b: 409 `ya_enviado` con quién y hora | `a9d31e9` | Implementado |
| Revisión 1 | F-1, F-2, M-1, H-1 | `ced8e3a` | Implementado |
| Revisión 2 | F-P5-1, F-P5-2, H-P5-1, H-P5-2, H-P5-4, M-P5-2, M-P5-3 | `b4a622b`, `9ded55a` | Implementado |
| Revisión 4 | H-P5-6, H-P5-7, H-P5-8, G-P5-4 a G-P5-6, V-P5-3, M-P5-4 | `e658bcc`, `594a461`, `4449efe` | Implementado |

## Pruebas (conteo de `pytest --collect-only`)

| Archivo | Pruebas | Qué cubre |
|---|---|---|
| `test_dominio.py` | 27 | **Solo reglas puras** (T1): S-15, CL-02, CL-03, CL-05, configuración incompleta. Sin base de datos. |
| `test_confirmar_t2a.py` | 22 | `POST /envios` contra MySQL: CL-01 a CL-09 (incl. periodo aprobado y en cierre), D1, F-1, CL-04 (concurrencia), S-30, S-33 |
| `test_marcas_t2b.py` | 14 | `POST /marcas-entrega`: CL-04, CL-05, CL-08, CL-09 (incl. periodo aprobado y en cierre) |
| `test_consultas_t3a.py` | 7 | `GET /envios` y `GET /envios/{id}`: filtros, rango, detalle, permisos |
| `test_contingencia_t3a.py` | 7 | Contrato con P8 y periodo de la contingencia (F-P5-1) |
| `test_tarea_y_registros_t3b.py` | 10 | Tarea de límites (F-P5-2: publicación única; H-P5-8: no lee el reloj), enriquecedor, liquidación, resumen, Inicio |
| `test_semillas_envios_t3c.py` | 2 | Semilla: envío a tiempo, tardío y marca; idempotencia |
| `test_h_b_t5.py` | 5 | H-b: cancelar, modificar, cancelar por novedad, y dieta enviada (`edicion_vencida`) |
| `test_explain_t3.py` | 2 | `EXPLAIN` de la lista con 3.000 filas y `FORCE INDEX` (`fecha_servicio`, `seccion_fecha`) |
| `test_esquema_envios.py` | 1 | Esquema de `envio` (de B1, ya existía) |

Frontend (`features/envios`, Vitest + MSW, 20 pruebas; incluye el cambio de versión en Por despachar): historial, detalle, Por despachar (incluida la vista única por versión), contingencia, accesibilidad a 1440 y 390 px, marcas.

## Desviaciones respecto de la guía

1. Gancho de H-b en `peticiones/servicio.py`, no en `peticiones/puertos.py` (regla de importación).
2. El 409 de cancelar dieta (P3) no cambió: el corte se comprueba antes que el estado, y una dieta enviada ya está en versión definitiva (`test_h_b_dieta_…`).
3. `POST /marcas-entrega` responde 200 (no crea recurso).
4. `GET /envios` se implementó en T3a, después de T2.
5. Las semillas siembran un envío a tiempo, un tardío y una marca (no uno por sección).
6. El payload de `ENTREGA_MARCADA` está propuesto en la guía de P9 (§1.4).

## Observaciones

- `EXPLAIN` de la lista con solo el rango de fechas usa `fecha_servicio`, pero deja un `filesort` por el orden `fecha DESC, id DESC`. Con filtro de sección no lo hace. Queda registrado; no bloquea la entrega.

## Pendiente

- **V-P5-2 (no verificado):** la suite con S3 no corrió. El MinIO local no arranca (`file access denied` en el volumen de datos de la imagen disponible) y el registro oficial rechazó la descarga. Sin S3, las pruebas de `archivos` y `cargas` se saltan (TP-07).

- H-2: dueño de las lecturas añadidas a P3 y P4 (decidido aparte).
- M-P5-1: confirmar con el dueño de B2 (`CargaConResultado`, prop `subtipos`) y de P1 (`envios.consultar`).
- H-P5-5: aprobación del contrato de `ENTREGA_MARCADA` por P9.
- S-45: confirmación de la ventana de 2 h con el cliente (SUP S-45).
- Merge de `paquete/p5` a `main`: lo decide quien supervisa.
- Integración de P8 (rama remota `paquete/p8`).
- Verificación de anchura real (1440 y 390 px) con navegador.
- Observación de `EXPLAIN`: el plan sin sección deja un `filesort` por el orden `fecha DESC, id DESC` (ver Observaciones).

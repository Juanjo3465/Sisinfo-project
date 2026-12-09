# Sprint P5 — Paquete P5 (Despacho y envíos)

Estados: **Implementado** (en código y pruebas) · **Aprobado** (decidido) · **Pendiente**.

Los conteos son de `pytest --collect-only` en `backend/pruebas/modulos/envios` (81 pruebas) y de la última corrida del subconjunto `features/envios` del frontend (18 pruebas). Lo que cuenta cada archivo está en la tabla de abajo.

## Decisiones

- **D1 (envío individual de dos pisos):** responde `400 datos_invalidos`. **Aprobado / Implementado** (`test_d1_…`).
- **D2 (lector PC-02):** P8 tiene el lector; P5 pone `crear_envio_contingencia` y la pantalla del contratista. **Aprobado / Implementado**.
- **D3 (vista de cocina):** se dispara una vez al cargar «Por despachar». **Aprobado / Implementado**.
- **N1 (H-b):** gancho de P4 registrado por P5. **Aprobado / Implementado** (`test_h_b_t5.py`).
- **N2 (dependencia de P4):** P5 importa el `servicio` público de P4 (`9d4e568`). **Aprobado**.
- **N3 (orden con P8):** P5 entra a `main` antes que P8. **Aprobado**.
- **Permiso `envios.consultar`:** contratista y hotelería. **Implementado** (semillas de P1).
- **Ventana de la tarea `revisar_limites_envio`:** 2 h tras el límite de cada franja. **Pendiente de confirmar con el cliente** (supuesto nuevo).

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
| Revisión | F-1, F-2, M-1, H-1 | `ced8e3a` | Implementado |

## Pruebas (conteo de `pytest --collect-only`)

| Archivo | Pruebas | Qué cubre |
|---|---|---|
| `test_dominio.py` | 27 | **Solo reglas puras** (T1): S-15, CL-02, CL-03, CL-05, configuración incompleta. No usa base de datos. |
| `test_confirmar_t2a.py` | 18 | `POST /envios` contra MySQL: CL-01, CL-02, CL-03, CL-06, CL-07, CL-08, CL-09, D1, F-1, CL-04 |
| `test_marcas_t2b.py` | 12 | `POST /marcas-entrega`: CL-04, CL-05, CL-08, CL-09 |
| `test_consultas_t3a.py` | 7 | `GET /envios` y `GET /envios/{id}`: filtros, rango, detalle, permisos |
| `test_contingencia_t3a.py` | 4 | Contrato con P8: `envio_registrado` y `crear_envio_contingencia` |
| `test_tarea_y_registros_t3b.py` | 8 | Tarea `revisar_limites_envio`, enriquecedor, liquidación, resumen, bloque de Inicio |
| `test_semillas_envios_t3c.py` | 2 | Semilla: envío a tiempo, tardío, marca; idempotencia |
| `test_h_b_t5.py` | 2 | H-b: 409 con quién y hora |
| `test_esquema_envios.py` | 1 | Esquema de `envio` (de B1, ya existía) |

Frontend (`features/envios`, Vitest + MSW): 18 pruebas en 3 archivos (historial, detalle, Por despachar, contingencia, accesibilidad a 1440 y 390 px, marcas).

## Desviaciones respecto de la guía

1. Gancho de H-b en `peticiones/servicio.py`, no en `peticiones/puertos.py` (regla de importación).
2. El 409 de cancelar dieta (P3) no cambió: el corte se comprueba antes que el estado, y una dieta enviada ya está en versión definitiva.
3. `POST /marcas-entrega` responde 200 (no crea recurso).
4. `GET /envios` se implementó en T3a, después de T2.
5. El gancho de peticiones y las lecturas nuevas de P3 y P4 están en sus guías (§6).

## Pendiente

- **H-2:** dueño de las lecturas añadidas a P3 y P4 (decidido aparte).
- **H-3:** confirmar el payload de `entrega_marcada` con la guía de P9.
- Merge de `paquete/p5` a `main`: lo decide quien supervisa.
- Integración de P8 (rama remota `paquete/p8`).
- Verificación de anchura real (1440 y 390 px) con navegador; las pruebas simulan la anchura.

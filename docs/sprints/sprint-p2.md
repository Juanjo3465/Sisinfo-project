# Sprint P2 — Paquete P2 (Parámetros del contrato y periodos)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.

## Objetivo

Construir el módulo `parametros` del backend sobre la base de B1 (contratos y sus vigencias anuales, catálogo de dietas/menús/adicionales con costos por franja, franjas horarias con sus intermedias automáticas, reglas de corte y ventana de dietas, impuestos, incrementos de precio y periodos de liquidación), sus semillas del contrato 2026-2030, y las pantallas de *Parámetros del contrato* (Hotelería) y *Reglas de franjas* (Nutrición) en el frontend. Nada de B1/F1/P1 se modifica en su comportamiento.

## Decisiones acordadas (D1–D4 y lecturas)

- **D1 (`copiar_de` al crear contrato):** Al crear un contrato con `copiar_de`, se copian los ítems vigentes, sus costos vigentes al fin del contrato origen, y las franjas/horarios/reglas/impuestos vigentes, todos con `vigente_desde = vigente_desde` del nuevo contrato. **Aprobado / Implementado**.
- **D2 (redondeo de incrementos):** El incremento aplica porcentaje con `ROUND_HALF_UP` a 5 decimales sobre `Decimal` (sin `float` en ningún punto). **Aprobado / Implementado**.
- **D3 (traslape de horarios):** Un horario de franja normal se valida contra el horario vigente de las demás franjas normales activas del mismo grupo (`aplica_a`) en su `vigente_desde`. **Aprobado / Implementado**.
- **D4 (semillas):** Precios sintéticos tomados del prototipo, pensados para reemplazarse; el grupo `parametros` es idempotente. **Aprobado / Implementado**.
- **Lecturas sin permiso nombrado:** `GET /periodos`, `/menus-dietas`, `/franjas`, `/contrato`, `/impuestos` no exigen un permiso nombrado (no existe `periodos.consultar` en el catálogo de B1); se controlan por sesión válida y alcance del rol. Escritura de parámetros exige `parametros.editar` (hotelería líder); reglas de franjas exigen `franjas.reglas_editar` (nutrición líder). **Aprobado / Implementado**.
- **Concurrencia de periodos:** La creación de periodo bloquea el contrato (`FOR UPDATE`) y lee el posible traslape también con `FOR UPDATE`, para evitar dos periodos solapados creados en paralelo. **Aprobado / Implementado**.

## Entregables por tarea

| Tarea | Entregable | Estado |
|---|---|---|
| T1 | `parametros/dominio.py` (reglas puras: traslape de rangos/horarios, validación de fechas y rangos, `aplicar_incremento` con `Decimal`, cálculo de franjas intermedias, `exigir_fecha_no_en_periodo_aprobado`) y endpoints de periodos | Implementado |
| T2 | Contratos y sus vigencias anuales; `POST /contratos` con `copiar_de` (D1) | Implementado |
| T3 | Catálogo de dietas/menús/adicionales y costos por franja (`test_s06`) | Implementado |
| T4 | Incrementos de precio (previsualizar/aplicar) e impuestos por concepto (`test_s23`) | Implementado |
| T5 | Franjas, horarios con sus intermedias automáticas y reglas de corte/ventana (`test_s08`, `test_s24`, `test_s27`) | Implementado |
| T6 | Semillas del contrato 2026-2030 (`sgda/semillas/parametros.py`), integración al CLI de semillas y pruebas de concurrencia | Implementado |
| T7 | Frontend: `ParametrosPage` (Dietas y menús, Franjas, Impuestos, Contrato), `NuevaEditarMenuPage`, `IncrementoPreciosPage`, `NuevoContratoPage`, `NuevoPeriodoDialogo` + rutas en `RutasSgda.jsx` | Implementado |
| T8 | Frontend: `ReglasFranjasPage` (corte y ventana de dietas, peticiones extra) para el líder de Nutrición (S-27) | Implementado |

## Ajustes de integración detectados

- **CLI de semillas:** se registró el grupo `parametros` (`registrar_grupo("parametros", sembrar, depende_de=("acceso",), ya_aplicado=…)`), añadiéndolo a `sgda/semillas/__init__.py` (`_TODOS`) y a las `choices` de `sgda/semillas/__main__.py`. Cambio aditivo autorizado por la guía T6. **Implementado**.
- **Rutas P2 en `RutasSgda.jsx`:** se enchufaron cinco rutas explícitas de P2 (parámetros, nuevo/editar menú, incremento, nuevo contrato, reglas de franjas) y se filtró `paquete !== 'P2'` del bloque genérico de rutas provisionales, igual que el patrón de P1. **Implementado**.
- **CSS solo con tokens:** los estilos de `Parametros.module.css` usan exclusivamente variables del sistema de diseño (sin hex ni px sueltos salvo `1px`/`0px`), para pasar la prueba `sin-valores-sueltos`. La tipografía de los encabezados de grupo usa la clase global `texto-titulo`. **Implementado**.
- **Pruebas frontend con router de datos:** las pantallas con `SalirSinGuardar` usan `useBlocker`, que exige un router de datos; las pruebas renderizan `RutasSgda` dentro de `createMemoryRouter` + `RouterProvider`. **Implementado**.

## Verificación

- Backend: 103 pruebas en verde contra MySQL 8 (incluyendo concurrencia y E2E con `cargas`); `ruff` e `import-linter` (14 contratos KEPT, 0 rotos) limpios.
- Frontend: 10 pruebas en `parametros.test.jsx` (MSW + `axe`) y 3 en `formato.test.js` en verde; `eslint` y `vite build` limpios.
- Frontend: `npm run build`, `eslint` y `prettier` en verde; Vitest de `parametros` en verde (6 casos con MSW y auditoría `axe`): catálogo con precios, ocultamiento de acciones sin permiso, previsualización del incremento, `409 periodo_aprobado` al aplicar, y separación S-27 en reglas de franjas.
- Nota: la prueba `src/__tests__/a11y/accesibilidad.test.jsx` (de P1, atajos y preferencias) falla por `localStorage` no disponible en el entorno de Node sin `--localstorage-file`; es preexistente e independiente de P2.

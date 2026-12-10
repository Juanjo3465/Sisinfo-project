# Sprint P11 — Paquete P11 (Reportes y exportación)

Estados: **Implementado** (en código/pruebas) · **Aprobado** (decidido) · **Pendiente**.
Requisitos trazados: `RF-27`, `RF-28`, `RNF-07`, `RNF-11`.

## Objetivo

Construir el servicio común de exportación (`…/exportar`, 200 o 202), los reportes de Desempeño, Consumo y Presupuesto, las fotos de `desempeno` por evento y las pantallas de Hotelería, siguiendo [la guía de P11](../guias/paquetes/p11-reportes-y-exportacion.md).

## Decisiones acordadas

| # | Decisión | Estado |
|---|---|---|
| D1 | `reportes` sube al nivel 8 ([ADR 015](../adr/015-reportes-nivel-8.md)) en `backend/.importlinter` | Aprobado · Implementado |
| D2 | `reportlab` para PDF en `backend/pyproject.toml` y `uv.lock` | Aprobado · Implementado |
| D3 | Oportunidad: `ahora` desde `registrada_en`; `franja`/`hora` desde `hora_entrega` | Aprobado |
| D4 | Umbral de 5.000 filas en `UMBRAL_EXPORTACION_SYNC` (las pruebas lo bajan); CSV solo interno | Aprobado · Implementado |
| D5 | Permiso `reportes.consultar` para `hoteleria` y `hoteleria_lider` en `semillas/acceso.py` | Aprobado · Implementado (T2) |
| D6 | P11 guarda solo fotos `desempeno`; la foto `liquidacion` y sus exportaciones son de P10; la foto vigente del periodo abierto se recalcula al consultar ([S-48](../supuestos-por-confirmar.md)) | Aprobado · Implementado (T3) |
| D7 | Rutas `…/exportar` sombreadas por `/{id}` de otros routers: no se editan routers ajenos; se documenta y se agrega una prueba que lo detecte (`test_rutas_exportar.py`) | Aprobado · Implementado (T3) |
| D8 | Índice no único `(periodo_id, tipo)` en `reporte`, con bloqueo al guardar; migración `d8e1a3c5b7f9` colgada del head de `main` (`a7b1c2d3e4f5`) | Aprobado · Implementado (T3) |
| — | PDF de Por despachar síncrono | Aprobado |

## Entregables por tarea

| Tarea | Entregable | Estado |
|---|---|---|
| T0 | Estado de dependencias (P4 en PR #43, P9 en rama sin PR, P5 y P10 sin código), rutas sombreadas comprobadas, contradicciones C1–C8 y decisiones D1–D8 | Implementado |
| T1 | `reportes/exportacion.py`, `reportes/trabajos.py` (`exportar_archivo`), `reportes/manejadores.py`, `reportes/puertos.py` con dobles en `pruebas/modulos/reportes/dobles.py` | Implementado · Aprobado (faltan D1 y D2 en archivos de configuración) |
| T2 | `reportes/dominio.py`, `esquemas.py`, `servicio.py`, `api.py`: `GET /reportes/desempeno`, `/consumo`, `/presupuesto` ([API 14](../api/mapa-api.md)); permiso `reportes.consultar` (D5); lectura `periodo` en el puerto de P2; supuestos [S-44 a S-47](../supuestos-por-confirmar.md) | Implementado · Aprobado |
| T4 | Frontend `frontend/src/features/reportes/`: `BotonExportar` común (200 directo, 202 con aviso + `useTrabajo` + descarga de `/archivos/{id}`), `ReportesPage` (Desempeño, Consumo, Presupuesto; periodo o rango), `HistorialReportesPage` y `DetalleReportePage`; rutas registradas en `rutasPorRol.js`, `vistas.js` y `rutas/README.md` con `reportes.consultar` | Implementado (pendiente de revisión) |
| T3b | PDF de Por despachar (`GET /programacion/exportar`, CL-08, permiso nuevo `programacion.descargar_lista`) y los 12 `…/exportar` de [API 16] sin liquidación (`reportes/listas.py`, espejos de filtros en `esquemas.py`); puertos con nombres de servicio, franja y producto y lecturas `pagina_*` para P4, P5 y P9; grupo `reportes` registrado en `semillas/__init__.py` y `__main__.py` | Implementado (pendiente de revisión) |
| Contrato | [Guía P11 §6B «Contrato esperado de las dependencias»](../guias/paquetes/p11-reportes-y-exportacion.md#6b-contrato-esperado-de-las-dependencias): por cada dependencia (P4, P5, P9, P10, P2, P3, P7, B1, B2, F1) la firma de `reportes/puertos.py` y su estado, datos y lo que no debe traer, comportamiento, eventos, permisos y rutas, y cómo se verifica; tabla resumen y decisiones abiertas. Guía corregida según D4 (umbral 5.000, CSV solo interno), D6 (solo fotos `desempeno`), la clave `racion_paciente_dia[].costo` y §1.3 (módulos en `main` sin las lecturas) | Implementado (solo documentación, pendiente de revisión) |
| T3 | Fotos de desempeño por evento y al consultar el periodo abierto (`manejadores.py`, `servicio.guardar_foto`, `dominio.accion_foto`); `repositorio.py` con `FOR UPDATE`; índice `ix_reporte_periodo_tipo` y su migración; `GET /reportes/desempeno/exportar`, `GET /reportes`, `GET /reportes/{id:int}`; `semillas/reportes.py`; prueba de rutas sombreadas (D7) | Implementado (pendiente de revisión) |

## Contrato de la exportación (T1)

Un endpoint `…/exportar` (lo monta `reportes/api.py`):

1. Comprueba el mismo permiso y alcance que su `GET` y declara `formato: Annotated[FormatoExportacion, Query()]` (`xlsx` o `pdf`; otro valor → 400).
2. Llama a `exportacion.exportar_o_encolar(db, usuario, fuente=…, formato=…, filtros=…)` y devuelve `exportacion.respuesta_http(resultado)`.
3. La fuente se registra una vez con `registrar_fuente(FuenteExportacion(nombre, nombre_archivo, contar, generar))`. `contar` y `generar` reciben `(db, Solicitante, filtros_json)`; `generar` devuelve una `Tabla`. El mismo `generar` sirve a los caminos 200 y 202.

Comportamiento:
- Hasta 5.000 filas: 200 con el archivo.
- Más filas en XLSX: 202 con el trabajo `exportar_archivo`. Guarda el archivo en `archivos` (`clase = "exportacion"`, `subido_por` = solicitante, vence a los 7 días) y el `archivo_id` queda en el resultado del trabajo.
- PDF de más filas que el umbral: 400.
- Las dos rutas dejan bitácora `exportar` con fuente, formato, filas, modo y filtros; `q` y demás filtros de texto libre se guardan como `[omitido]`.
- No se registra verificador para `"exportacion"`: solo descarga quien lo pidió.

## Supuestos registrados

En [supuestos por confirmar](../supuestos-por-confirmar.md), todos con dueño `reportes` (P11) y estado Pendiente de confirmar con el cliente:

| Supuesto | Tema | Dónde está en el código |
|---|---|---|
| S-44 | Oportunidad de peticiones extra: denominador sin las canceladas; plazo según D3 | `dominio.oportunidad_peticiones`, `ESTADOS_PETICION_EXCLUIDOS` |
| S-45 | Ración paciente-día: solo conceptos `dieta` y `adicional`; sin camas → `null` | `dominio.CONCEPTOS_PACIENTE` |
| S-46 | Proyección del mes: el «mes» es el rango pedido; promedio entre días transcurridos | `dominio.proyeccion_mes` |
| S-47 | Presupuesto: contrato vigente en `hasta`; cada vigencia con lo ejecutado en todo su año, sin doble conteo | `servicio.calcular_presupuesto`, `dominio.ejecutado_por_anio` |
| S-48 | Fotos solo de `desempeno` (D6): foto «actual» al consultar el periodo abierto; cierre una vez; aprobación inmutable | `dominio.accion_foto`, `servicio.guardar_foto` |

## Pruebas

- `pruebas/modulos/reportes/test_exportacion.py`, unitarias:
  - CL-02 con 9 cadenas maliciosas en XLSX y CSV.
  - Totales del sistema, incluida la tabla vacía.
  - `Decimal` exacto.
  - Escape de marcas de reportlab.
  - D4: formato y umbral.
  - Filtros sin texto libre y `Content-Disposition` sin inyección de cabeceras.
  - Registro de fuentes, del manejador y de los puertos.
- `pruebas/modulos/reportes/test_exportacion_bd.py`, contra MySQL y MinIO:
  - 200 con bitácora.
  - El umbral exacto da 200 y una fila más da 202.
  - PDF sobre el umbral → 400 sin trabajo ni bitácora; `csv` por la API → 400.
  - 202 → trabajador → `GET /archivos/{id}`: el solicitante recibe 200 y otro usuario 403.
  - Un trabajo retomado no duplica el archivo.
  - El alcance de Hotelería llega al trabajador.
  - Si la fuente falla, no queda archivo.
- Resultado sin S3: 42 en verde y 10 omitidas (9 por `SGDA_TEST_S3_*` y 1 por `reportlab`).
- `ruff` en verde; `lint-imports`: 14 contratos en verde. `test_main`, `test_trabajador` y `test_importlinter`: 19 en verde.
- **Pendiente:** correr las 9 pruebas con MinIO y las 2 de PDF cuando esté `reportlab`.

## Pruebas de T2

- `pruebas/modulos/reportes/test_dominio.py` (27, unitarias): división por cero (CL-01), redondeo mitad hacia arriba y suma exacta antes de redondear, rango de una sola fecha, D3/CL-04 con el borde del plazo incluido, `test_s16_…`, `test_s44_…` a `test_s46_…`, cumplimiento y tardanza de envíos, CL-05 (provisional y final del mismo periodo en cualquier orden, varias vigencias, saldo negativo, vigencia en 0).
- `pruebas/modulos/reportes/test_reportes_api_bd.py` (41, contra MySQL 8, puertos con dobles): 403 sin `reportes.consultar` (antes del 404), `hoteleria` y `hoteleria_lider` en 200, Hotelería ve todos los servicios, rango > 366 → 400 `rango_invalido` (366 exactos pasan), `periodo_id` + fecha → 400, filtro no declarado → 400, periodo inexistente → 404, periodo y rango de una sola fecha, periodo sin datos, puertos sin conectar, S-16 (cambiar el parámetro en la base se ve en la consulta siguiente), montos exactos como texto, `test_s47_…` y el orden de rutas en la app completa (D7).
- Suite `pruebas/modulos/reportes` con MinIO + `test_semillas` + `test_main` + `test_importlinter`: 139 en verde, 2 omitidas (`reportlab`) y 2 fallidas por el fallo de B2 descrito abajo. `ruff` y `lint-imports` (14 contratos) en verde.

## Pruebas de T3

- `test_dominio.py`: `accion_foto` en sus 10 combinaciones (CL-06, D6) → 38 en verde.
- `test_fotos_bd.py` (33, MySQL 8): cierre y aprobación con re-entregas (una sola vigente), foto aprobada inmutable aunque cambien los datos, de punta a punta por la cola de eventos, evento sin puerto de P2 o con periodo desconocido falla sin guardar, foto «actual» que se actualiza sin crecer, consulta tras el cierre que no toca fotos, periodo en revisión y consumo sin foto, rango libre sin foto (CL-07), periodo abierto sin datos, 403 sin foto, **dos guardados concurrentes serializados por `FOR UPDATE`** (D8), historial (filtros, paginación, 400), detalle (200, 404, `/reportes/texto` → 404), exportación XLSX con CL-02 y bitácora, validación de formato y filtros, 403 sin bitácora, semillas idempotentes, nada en producción ni sin periodo abierto.
- `test_rutas_exportar.py` (3, sin base): D7.
- Migración: `test_migracion.py` (incluye `alembic check`) en verde; ida y vuelta `upgrade`/`downgrade`/`upgrade` probada en una base temporal; `EXPLAIN` del bloqueo y del historial usa `ix_reporte_periodo_tipo`.
- Suite `pruebas/modulos/reportes` con MinIO + `test_semillas`, `test_main`, `test_importlinter`, `test_trabajador`: 191 en verde, 2 omitidas (`reportlab`) y **2 fallidas por el fallo de B2** (abajo; se dejan fallando a propósito). `ruff` y `lint-imports` (14 contratos) en verde.

## Pruebas de T3b

- `test_listas_exportar.py` (55, sin base): cada espejo de filtros igual a la clase del dueño (campos, tipos, valores por defecto, `extra="forbid"`, propiedades, tope y resultado por defecto; `cargas` valida y rechaza igual), `formato=csv` rechazado, catálogo completo sin liquidación, CL-08 (columnas clínicas solo con datos de salud), ninguna lista exporta historia clínica ni documento, celdas JSON, orden de Por despachar (grupo de P3 + prioridad estricta), permiso también en el trabajador, 503 sin puerto, `Solicitante` con `es_lider`.
- `test_listas_exportar_bd.py` (47 + 2 omitidas por `reportlab`, MySQL 8): **lista vacía** (200 solo con títulos y bitácora) con los servicios reales de P1, P3, P6, B2 y P11; **permisos** del `GET` del dueño (403 sin bitácora) y 404 del recurso de la ruta; **filtros inválidos** (formato, filtro no declarado, valor fuera de lista, `tipos`, rango > tope, `periodo_id` + fecha, `pagina=0`, Por despachar sin `franja_id` o en xlsx) → 400; **inyección de fórmulas** en un campo del dueño y en un producto de P4 → texto; CL-08 por la API; **más filas que el umbral** → 202 con trabajo sin datos personales, PDF → 400, y el trabajo recorre todas las páginas; P4, P5 y P9 por puerto (200, vacía, 403, 503); bitácora con `q` omitido e ids de ruta.
- `test_rutas_exportar.py`: toda lista de [API 16] tiene su `…/exportar`, ninguna de P10, y las no sombreadas llegan a su ruta.
- `test_fotos_bd.py`: el Excel de desempeño muestra nombres de servicio, franja y producto, no ids.
- Suite `pruebas/modulos/reportes` con MinIO + `test_semillas`, `test_main`, `test_importlinter`, `test_trabajador`: 295 en verde, 4 omitidas (`reportlab`) y las 2 fallidas de B2. `ruff` y `lint-imports` (14) en verde.

## Pruebas de T4

- `boton-exportar.test.jsx` (9, Vitest + MSW): 200 con descarga y botón deshabilitado mientras exporta; PDF; 202 con aviso, avance, pantalla usable y descarga al terminar; 202 fallido; 400 con mensaje del servidor; 403; 404 del archivo; error de red con «Reintentar»; sin filtros → deshabilitado.
- `reportes-pantallas.test.jsx` (24, con `axe` en 1440 y 390 px): vacío al inicio; Desempeño con nombres y porcentaje `null` → «sin datos»; Consumo con montos exactos, franjas por nombre y día sin camas; `racion_paciente_dia: null`; Presupuesto con monto de 13 cifras sin `float`; reporte vacío; fuentes pendientes; rango inválido (final anterior, más de 366 días) sin pedir al servidor; rango de un día; 400, 403, 404 y error de red; filtro y pestaña recordados; flechas entre pestañas; Historial (lista, enlace, filtro, «Descargar», vacío, 403); Detalle (200, 404, id no numérico, liquidación); rutas con permiso.
- Frontend completo: `npm test` 213 en verde (28 archivos), `npm run lint` y `npm run build` en verde.

## Riesgos y deuda

- `archivos` (B2) no guarda PDF: la liquidación en PDF por 202 (P10, [API 1.8]) no es posible sin cambiar B2.
- **Rutas sombreadas (D7):** en `main`, `/dietas-programadas/exportar`, `/versiones-programacion/exportar` y `/cargas/exportar` las tomaría la ruta `/{id}` (sin `:int`) de su dueño, que se registra antes que `reportes`; en su rama, P9 (`/novedades/exportar`) también. P4 no: su rama (`origin/paquete/p4`) ya declara `/{peticion_id:int}`, así que `/peticiones-extra/exportar` no queda sombreada. La corrección es de cada dueño (`/{id:int}` o declarar `/exportar` antes). `test_rutas_exportar.py` mantiene la lista y falla si aparece una nueva o si se corrige una. Pendiente (dueños).
- Fallo previo en `main`, ajeno a P11: `cargas/test_servicio.py::test_web_y_trabajador_cargan_sin_lectores_registrados`.
- **Fallo previo en `main` (B2):** `GET /archivos/{id}` responde 500 en toda descarga permitida. `verificar_descarga` lee y abre la transacción implícita, y `registrar_descarga` (`@caso_de_uso`) hace `db.begin()` sobre ella (`InvalidRequestError: A transaction is already begun`). Lo reproducen `archivos/test_api.py::test_descarga_los_bytes_exactos_y_deja_bitacora` (3 casos) y, en P11, `test_cl03_exportacion_grande_202_…` y `test_el_trabajo_respeta_el_alcance_…`. Corrección propuesta para B2: `cerrar_lectura(db)` antes de `registrar_descarga` en `archivos/api.py`. Escalado al senior; las 2 pruebas de P11 se dejan fallando a propósito (no se omiten) hasta que B2 lo corrija. Pendiente.
- **`fetch` fuera de `cliente.js` (T4, Pendiente F1):** `solicitarExportacion` usa `fetch` con la regla de lint desactivada en esa línea, porque `api()` no devuelve el binario del 200 y `apiDescargar()` guardaría el JSON del 202 como archivo. Hay que moverla a `src/api/cliente.js` como `apiExportar` (archivo de F1).
- **Descarga del 202 al salir de la pantalla (T4):** el seguimiento del trabajo vive en el botón; si la persona cambia de pantalla antes de que termine, no se descarga sola. Falta un aviso global (bandeja o `Campana`).
- **Espejos de filtros:** `reportes` no puede importar los `esquemas` ajenos, así que repite la lista blanca de cada `GET`. Si un dueño la cambia, `test_listas_exportar.py` falla y hay que actualizar el espejo. Las de P4 y P9 siguen sus ramas y las de P5 [API 9]: revisar al fusionar.
- **Permisos por confirmar:** P5 no define aún el permiso de su historial (el doble usa `envios.confirmar`); P9 decide el acceso a novedades y ajustes por rol, no por permiso (es del dueño). `programacion.descargar_lista` es nuevo (contratista, nutricion, hoteleria).
- **Datos personales en archivos:** las listas exportan el **nombre** del paciente o del médico cuando su `GET` lo muestra, pero nunca la historia clínica ni el documento. Pendiente de confirmar con el cliente.
- Sin adaptadores reales: en producción los puertos no están conectados, así que los reportes responden con `fuentes_pendientes` y secciones en `null`, y `periodo_id` da 404 hasta que exista el adaptador de P2. Pendiente.

## Integración con `main` (P4, P5, P8 y P9 · dic 2026)

| Cambio | Estado |
|---|---|
| Migración `d8e1a3c5b7f9` (`ix_reporte_periodo_tipo`) encadenada sobre `132f1cbdf436` (1 sola cabeza en `alembic heads`) | Implementado |
| **D1 y D2 aplicados:** `reportes` en nivel 8 de `backend/.importlinter` (14 contratos KEPT) y `reportlab>=4.2,<5.0` agregado a `pyproject.toml`/`uv.lock` (PDFs activos y probados) | Implementado |
| **Bug B2 corregido (`archivos/api.py`):** `db.rollback()` tras `verificar_descarga` evita el `InvalidRequestError` en `registrar_descarga` (`GET /archivos/{id}` en verde) | Implementado |
| **Rutas sombreadas eliminadas:** `:int` en `programacion/api.py`, `cargas/api.py` y `cierre/api.py` → `SOMBREADAS_CONOCIDAS = frozenset()` en `test_rutas_exportar.py` | Implementado |
| **Adaptadores reales por defecto (`reportes/adaptadores.py`):** P2, P3, P4, P5, P7 y P9 conectados al cargar `reportes/manejadores.py` (incluye `ajustes_de_periodo` paginado con P9 y `contingencias_por_tipo` desde B2). Solo P10 (`liquidacion`) queda pendiente | Implementado (`test_adaptadores_reales_bd.py`) |
| **Frontend (`cliente.js`):** `apiExportar` movida a `frontend/src/api/cliente.js` eliminando el `fetch` directo con `eslint-disable` en `features/reportes/api.js` | Implementado |

## Siguiente acción

Fusión de `paquete/p11` en `main` tras la aprobación del PR. Al integrarse P10 (`liquidacion`), conectar `AdaptadorLiquidacion` en `reportes/adaptadores.py`.

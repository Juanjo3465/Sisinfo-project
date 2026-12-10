# Módulo `reportes`

Paquete responsable: **P11**.

Las importaciones desde otros módulos deben pasar únicamente por `index.js`.

## Qué expone

- `BotonExportar`: botón común de exportación de las listas del SGDA (`…/exportar?formato=xlsx|pdf`, [API 1.8]).
  - **200:** descarga el archivo en el momento.
  - **202** (más de 5.000 filas): avisa que el archivo estará disponible, sigue el trabajo con `useTrabajo` y lo descarga de `/archivos/{id}` al terminar. La pantalla sigue usable.
  - Errores: 400 con el mensaje del servidor, 403, 503 (lista aún no conectada) y error de red con «Reintentar».
  - Queda deshabilitado mientras exporta y cuando `filtros` es `null`.
  - Uso: `<BotonExportar ruta="/cargas/exportar" filtros={{ tipo: 'biometrico' }} nombreArchivo="cargas" />`.
- `ReportesPage` (`/hoteleria/reportes`): pestañas Desempeño, Consumo y Presupuesto con filtro por periodo o rango.
- `HistorialReportesPage` (`/hoteleria/historiales/reportes`).
- `DetalleReportePage` (`/hoteleria/reportes/:id`).

## Reglas de presentación

- Montos y porcentajes llegan como texto decimal y se formatean sobre el texto (`formatoReportes.js`), sin `Number`: no se pierden centavos en montos grandes.
- `null` se muestra como «sin datos», nunca como «0 %». Un día sin camas ocupadas muestra «sin datos (sin camas)».
- Una sección cuya fuente aún no está conectada (`fuentes_pendientes`) muestra «Fuente pendiente · sin datos».
- El rango se valida antes de pedirlo (fecha final ≥ inicial, hasta 366 días); el servidor también lo valida.
- La pestaña y el filtro se recuerdan con `src/preferencias.js`.

## Pendiente

- `solicitarExportacion` (`api.js`) usa `fetch` directamente, con la regla de lint desactivada en esa línea: `api()` no devuelve el binario del 200 y `apiDescargar()` descargaría el JSON del 202 como archivo. Debe pasar a `src/api/cliente.js` (F1) como `apiExportar`.

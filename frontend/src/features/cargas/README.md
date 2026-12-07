# Módulo `cargas`

Paquete responsable: **B2**.

Las importaciones desde otros módulos deben pasar únicamente por `index.js`.

## Qué ofrece

- **Cliente de API** (`api.js`): `useCargas`, `useCarga` (sondea mientras la carga está `validando` o `aplicando`), `useObservacionesCarga`, `useSubirCarga`, `useCorregirObservacion`, `useAceptarSugerencias`, `useDescartarCarga`, `useAplicarCarga`, `useFranjas` y `descargarArchivo`. Las acciones llevan clave de idempotencia y siguen el trabajo asíncrono con `useTrabajo`.
- **Componentes reutilizables**: `FormularioCarga` (props `tipo`, `franjas`, `subtipos`, `alTerminar`, `alCancelar`) y `PanelRevisarCarga` (props `cargaId`, `puedeOperar`, `puedeDescartar`, `slotPublicar`, `alDescartada`, `alAplicada`).
- **Pantallas** (T9): `CargarArchivosPage`, `RevisarCargaPage`, `ArchivosCargadosPage`, `HistorialCargasPage`, `CargarBiometricoPage` y `CargarContingenciaPage`.
- **Constantes**: `TIPOS_CARGA`, `ESTADOS_CARGA` y `TIPOS_OBSERVACION`.

## Cómo la usan otros paquetes

- **Subir un archivo de su tipo** (P6 convenios, P5 contingencia de envíos): reutilizar `FormularioCarga` con `tipo` y `subtipos`, y llevar a `RevisarCargaPage` en su ruta (`/docencia/cargas/:id`).
- **Publicar** (P3): pasar `slotPublicar` a `PanelRevisarCarga` con el botón y la acción de publicar (TP-11).
- **Vista por ruta**: cada paquete agrega su línea en `src/rutas/vistas.js` y deja de usar `PaginaProvisional`.

## Reglas de la pantalla

- Quien tiene el permiso de cargar del tipo opera (corregir, aceptar, aplicar); quien solo consulta ve la revisión sin acciones.
- Fuera de alcance responde 404 y la pantalla muestra «no encontrada».
- Descartar solo existe en las listas sin «aplicar» (Dinámica y censo) y solo para Nutrición; las demás cargas se aplican.
- Las pruebas usan MSW (`src/pruebas/servidor.js`); no hay `fetch` directo, todo pasa por `api/cliente.js`.

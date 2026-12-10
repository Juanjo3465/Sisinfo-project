import { useQuery } from '@tanstack/react-query';
import { api, apiExportar } from '../../api/cliente.js';

/** `?clave=valor` sin vacíos, en el orden dado. */
export function construirQuery(parametros = {}) {
  const sp = new URLSearchParams();
  Object.entries(parametros).forEach(([clave, valor]) => {
    if (valor !== undefined && valor !== null && valor !== '') sp.set(clave, String(valor));
  });
  const cadena = sp.toString();
  return cadena ? `?${cadena}` : '';
}

/** Filtros de [API 14]: `periodo_id` **o** `desde`/`hasta`, nunca los dos. */
export function filtrosDeReporte({ modo, periodoId, desde, hasta } = {}) {
  if (modo === 'periodo') return periodoId ? { periodo_id: periodoId } : null;
  if (modo === 'rango') return desde && hasta ? { desde, hasta } : null;
  return null;
}

export const TIPOS_REPORTE = ['desempeno', 'consumo', 'presupuesto'];

export function useReporte(tipo, filtros) {
  return useQuery({
    queryKey: ['reportes', tipo, filtros],
    queryFn: () => api(`/reportes/${tipo}${construirQuery(filtros)}`),
    enabled: Boolean(filtros),
  });
}

export function useHistorialReportes(filtros) {
  return useQuery({
    queryKey: ['reportes', 'historial', filtros],
    queryFn: () => api(`/reportes${construirQuery(filtros)}`),
    placeholderData: (previos) => previos,
  });
}

export function useDetalleReporte(id) {
  return useQuery({
    queryKey: ['reportes', 'detalle', { id }],
    queryFn: () => api(`/reportes/${id}`),
    enabled: Boolean(id),
  });
}

/** Periodos para el selector [API 6]. Solo lectura de nombre, fechas y estado. */
export function usePeriodosReporte() {
  return useQuery({
    queryKey: ['reportes', 'periodos'],
    queryFn: () => api('/periodos'),
    staleTime: 60_000,
  });
}

/** Franjas para mostrar su nombre en Consumo (el reporte trae solo `franja_id`). */
export function useFranjasReporte() {
  return useQuery({
    queryKey: ['reportes', 'franjas'],
    queryFn: () => api('/franjas'),
    staleTime: 60_000,
  });
}

/**
 * `GET …/exportar` [API 1.8] vía `apiExportar` (`src/api/cliente.js`):
 * - 200 → descarga directa; devuelve `{ tipo: 'descargado', nombre }`.
 * - 202 → devuelve `{ tipo: 'trabajo', trabajoId }` para seguirlo con `useTrabajo`.
 */
export function solicitarExportacion(ruta, filtros, nombrePorDefecto = 'exportacion') {
  return apiExportar(`${ruta}${construirQuery(filtros)}`, nombrePorDefecto);
}

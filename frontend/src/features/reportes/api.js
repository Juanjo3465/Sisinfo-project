import { useQuery } from '@tanstack/react-query';
import { api, ErrorApi, EVENTO_NO_AUTORIZADO, extraerNombreDescarga } from '../../api/cliente.js';

const BASE = '/api/v1';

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

function descargarBlob(blob, nombre) {
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement('a');
  enlace.href = url;
  enlace.download = nombre;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  URL.revokeObjectURL(url);
}

/**
 * `GET …/exportar` [API 1.8]. `apiDescargar` de F1 trataría el 202 como un archivo,
 * así que aquí se distinguen las dos respuestas:
 * - 200 → descarga directa; devuelve `{ tipo: 'descargado', nombre }`.
 * - 202 → devuelve `{ tipo: 'trabajo', trabajoId }` para seguirlo con `useTrabajo`.
 * Errores como `api()`: `ErrorApi` (red con `esRed`, 401 avisa a la sesión).
 */
export async function solicitarExportacion(ruta, filtros, nombrePorDefecto = 'exportacion') {
  let respuesta;
  try {
    // Excepción a la regla «todo pasa por src/api/cliente.js» (pendiente de F1):
    // `api()` no devuelve el binario del 200 y `apiDescargar()` descargaría el JSON
    // del 202 como archivo. Mover a `cliente.js` como `apiExportar` cuando F1 lo apruebe.
    // eslint-disable-next-line no-restricted-globals
    respuesta = await fetch(`${BASE}${ruta}${construirQuery(filtros)}`, {
      method: 'GET',
      credentials: 'same-origin',
    });
  } catch {
    throw new ErrorApi(
      0,
      { error: { codigo: 'error_red', mensaje: 'No se pudo exportar · revisa tu conexión' } },
      { esRed: true }
    );
  }
  if (respuesta.status === 401) {
    const volver = `${window.location.pathname}${window.location.search}`;
    window.dispatchEvent(new CustomEvent(EVENTO_NO_AUTORIZADO, { detail: { volver } }));
  }
  if (!respuesta.ok) {
    throw new ErrorApi(respuesta.status, await respuesta.json().catch(() => null));
  }
  if (respuesta.status === 202) {
    const cuerpo = await respuesta.json();
    return { tipo: 'trabajo', trabajoId: cuerpo?.trabajo?.id };
  }
  const nombre = extraerNombreDescarga(
    respuesta.headers.get('Content-Disposition') ?? '',
    nombrePorDefecto
  );
  descargarBlob(await respuesta.blob(), nombre);
  return { tipo: 'descargado', nombre };
}

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';

// Contrato: [API 9] `GET /envios` y `GET /envios/{id}`. El backend acepta solo estos filtros
// (lista blanca de `FiltrosEnvios`); uno distinto responde 400 `filtro_no_permitido`.
export const FILTROS_PERMITIDOS = [
  'desde',
  'hasta',
  'franja_id',
  'servicio_id',
  'seccion_id',
  'modo',
  'origen',
  'tardio',
  'q',
  'pagina',
  'tamano',
];

export const MODOS_ENVIO = [
  { valor: 'seccion', etiqueta: 'Por sección' },
  { valor: 'individual', etiqueta: 'Elemento a elemento' },
];

export const ORIGENES_ENVIO = [
  { valor: 'sistema', etiqueta: 'Sistema' },
  { valor: 'contingencia', etiqueta: 'Contingencia' },
];

export const OPCIONES_TARDIO = [
  { valor: 'true', etiqueta: 'Sí' },
  { valor: 'false', etiqueta: 'No' },
];

export function etiquetaModo(modo) {
  return MODOS_ENVIO.find((m) => m.valor === modo)?.etiqueta ?? modo ?? '—';
}

export function etiquetaOrigen(origen) {
  return ORIGENES_ENVIO.find((o) => o.valor === origen)?.etiqueta ?? origen ?? '—';
}

/** Fecha de hoy en Bogotá (AAAA-MM-DD): los envíos se cuentan por fecha de servicio. */
export function hoyBogota(ahora = new Date()) {
  return new Intl.DateTimeFormat('fr-CA', {
    timeZone: 'America/Bogota',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(ahora);
}

export function construirConsulta(filtros = {}) {
  const sp = new URLSearchParams();
  FILTROS_PERMITIDOS.forEach((clave) => {
    const valor = filtros[clave];
    if (valor !== undefined && valor !== null && String(valor).trim() !== '') {
      sp.set(clave, String(valor).trim());
    }
  });
  const cadena = sp.toString();
  return cadena ? `?${cadena}` : '';
}

export function useEnvios(filtros) {
  return useQuery({
    queryKey: ['envios', 'lista', filtros],
    queryFn: () => api(`/envios${construirConsulta(filtros)}`),
  });
}

export function useEnvio(id) {
  return useQuery({
    queryKey: ['envios', 'detalle', Number(id)],
    queryFn: () => api(`/envios/${Number(id)}`),
    enabled: Boolean(id),
  });
}

/** Pisos para el filtro, del catálogo de P3 (`GET /servicios`). */
export function useServiciosFiltro() {
  return useQuery({
    queryKey: ['programacion', 'servicios'],
    queryFn: () => api('/servicios'),
    staleTime: 5 * 60 * 1000,
  });
}

export function aplanarServicios(respuesta) {
  return (respuesta?.areas ?? []).flatMap((area) => area.servicios ?? []);
}

/**
 * Lista de «Por despachar» [API 7]: `GET /programacion` de una fecha y franja, con dietas
 * (en orden de prioridad), observaciones y peticiones de cada una. Lo llama aquí con su
 * propio contrato; no importa el módulo de programación.
 */
export function useProgramacionPorDespachar({ fecha, franja_id }) {
  const sp = new URLSearchParams({ fecha: fecha ?? '', franja_id: String(franja_id ?? '') });
  return useQuery({
    queryKey: ['envios', 'por-despachar', fecha, franja_id],
    queryFn: () => api(`/programacion?${sp.toString()}`),
    enabled: Boolean(fecha && franja_id),
  });
}

function useInvalidarDespacho() {
  const qc = useQueryClient();
  return () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: ['envios'] }),
      qc.invalidateQueries({ queryKey: ['programacion'] }),
      qc.invalidateQueries({ queryKey: ['peticiones'] }),
      qc.invalidateQueries({ queryKey: ['inicio'] }),
    ]);
}

/** Confirma un envío: por sección (`modo: "seccion"`) o elemento a elemento [API 9]. */
export function useConfirmarEnvio() {
  const invalidar = useInvalidarDespacho();
  return useMutation({
    mutationFn: ({ cuerpo, claveIdempotencia }) =>
      api('/envios', { metodo: 'POST', cuerpo, claveIdempotencia }),
    onSuccess: invalidar,
  });
}

/** Marca un elemento como no elaborado (antes de enviar) o no entregado (después) [API 9]. */
export function useMarcarEntrega() {
  const invalidar = useInvalidarDespacho();
  return useMutation({
    mutationFn: ({ cuerpo, claveIdempotencia }) =>
      api('/marcas-entrega', { metodo: 'POST', cuerpo, claveIdempotencia }),
    onSuccess: invalidar,
  });
}

/** Marca que la cocina vio la versión (`vista_por_cocina_en`) [API 7]. */
export function useMarcarVistaVersion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ versionId, claveIdempotencia }) =>
      api(`/versiones-programacion/${Number(versionId)}/vista`, {
        metodo: 'POST',
        claveIdempotencia,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['envios', 'por-despachar'] }),
  });
}

/**
 * Clave de idempotencia por intento. `crypto.randomUUID` solo existe en contexto seguro
 * (HTTPS o localhost); en una red interna por HTTP se usa el mismo respaldo que convenios
 * y consumos médicos.
 */
export function claveIdempotenciaAleatoria(prefijo) {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefijo}-${crypto.randomUUID()}`;
  }
  return `${prefijo}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

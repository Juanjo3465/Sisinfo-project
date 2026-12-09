import { useQuery } from '@tanstack/react-query';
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

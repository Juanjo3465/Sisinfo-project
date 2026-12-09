import { useQuery } from '@tanstack/react-query';
import { api } from '../../../api/cliente.js';

export function hoyBogotaIso() {
  return new Intl.DateTimeFormat('fr-CA', {
    timeZone: 'America/Bogota',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
}

function cadena(filtros) {
  const params = new URLSearchParams();
  Object.entries(filtros).forEach(([clave, valor]) => {
    if (valor !== undefined && valor !== null && valor !== '') params.set(clave, String(valor));
  });
  return params.toString();
}

export function usePeriodoDeFecha(fecha) {
  return useQuery({
    queryKey: ['datos-periodo', 'periodo-de-fecha', fecha],
    queryFn: async () => {
      const respuesta = await api(`/periodos?${cadena({ desde: fecha, hasta: fecha, tamano: 1 })}`);
      return respuesta.elementos?.[0] ?? null;
    },
    enabled: Boolean(fecha),
  });
}

export function usePeriodo(periodoId) {
  return useQuery({
    queryKey: ['datos-periodo', 'periodo', periodoId],
    queryFn: async () => {
      let pagina = 1;
      for (;;) {
        const respuesta = await api(`/periodos?${cadena({ pagina, tamano: 200 })}`);
        const encontrado = respuesta.elementos.find((p) => String(p.id) === String(periodoId));
        if (encontrado) return encontrado;
        if (pagina * 200 >= respuesta.total) return null;
        pagina += 1;
      }
    },
    enabled: Boolean(periodoId),
  });
}

export function useRegistrosPeriodo(periodoId, filtros) {
  return useQuery({
    queryKey: ['datos-periodo', 'registros', periodoId, filtros],
    queryFn: () => api(`/periodos/${periodoId}/registros?${cadena(filtros)}`),
    enabled: Boolean(periodoId),
  });
}

export function useTrazabilidad(periodoId, fuente, registroId) {
  return useQuery({
    queryKey: ['datos-periodo', 'trazabilidad', periodoId, fuente, registroId],
    queryFn: () => api(`/periodos/${periodoId}/registros/${fuente}/${registroId}`),
    enabled: Boolean(periodoId && fuente && registroId),
  });
}

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';

const RAIZ = 'programacion';

export const clavesProgramacion = {
  todas: [RAIZ],
  dia: (filtros) => [RAIZ, 'dia', filtros],
  dietas: (filtros) => [RAIZ, 'dietas', filtros],
  versiones: (filtros) => [RAIZ, 'versiones', filtros],
  borrador: (filtros) => [RAIZ, 'borrador', filtros],
  franjas: (fecha) => [RAIZ, 'franjas', { fecha }],
};

export function consultaUrl(filtros = {}) {
  const parametros = new URLSearchParams();
  for (const [clave, valor] of Object.entries(filtros)) {
    if (valor !== undefined && valor !== null && valor !== '') parametros.set(clave, String(valor));
  }
  const texto = parametros.toString();
  return texto ? `?${texto}` : '';
}

export function hoyLocal() {
  return new Date().toLocaleDateString('en-CA', { timeZone: 'America/Bogota' });
}

export function useFranjasPacientes(fecha) {
  return useQuery({
    queryKey: clavesProgramacion.franjas(fecha),
    queryFn: () => api(`/franjas${consultaUrl({ fecha })}`),
    staleTime: 5 * 60_000,
    select: (datos) =>
      (Array.isArray(datos) ? datos : (datos?.elementos ?? []))
        .filter((f) => f.tipo === 'normal' && f.aplica_a !== 'medicos')
        .map((f) => ({ id: f.id, nombre: f.nombre, corte: f.corte ?? null })),
  });
}

export function useProgramacionDelDia(filtros, { habilitado = true } = {}) {
  return useQuery({
    queryKey: clavesProgramacion.dia(filtros),
    queryFn: () => api(`/programacion${consultaUrl(filtros)}`),
    enabled: habilitado && Boolean(filtros.fecha && filtros.franja_id),
  });
}

export function useDietas(filtros, { habilitado = true } = {}) {
  return useQuery({
    queryKey: clavesProgramacion.dietas(filtros),
    queryFn: () => api(`/dietas-programadas${consultaUrl(filtros)}`),
    enabled: habilitado,
    placeholderData: (anterior) => anterior,
  });
}

export function useVersiones(filtros, { habilitado = true } = {}) {
  return useQuery({
    queryKey: clavesProgramacion.versiones(filtros),
    queryFn: () => api(`/versiones-programacion${consultaUrl(filtros)}`),
    enabled: habilitado,
    placeholderData: (anterior) => anterior,
  });
}

export function useBorrador(filtros, { habilitado = true } = {}) {
  return useQuery({
    queryKey: clavesProgramacion.borrador(filtros),
    queryFn: () => api(`/versiones-programacion/borrador${consultaUrl(filtros)}`),
    enabled: habilitado && Boolean(filtros.fecha && filtros.franja_id),
  });
}

function useAccionVersion(accion) {
  const clienteConsultas = useQueryClient();
  return useMutation({
    mutationFn: ({ versionId, cuerpo, claveIdempotencia }) =>
      api(`/versiones-programacion/${versionId}/${accion}`, {
        metodo: 'POST',
        cuerpo,
        claveIdempotencia,
      }),
    onSuccess: () => clienteConsultas.invalidateQueries({ queryKey: clavesProgramacion.todas }),
  });
}

export function usePublicarVersion() {
  return useAccionVersion('publicar');
}

export function useRetirarVersion() {
  return useAccionVersion('retirar');
}

export function useCancelarDieta() {
  const clienteConsultas = useQueryClient();
  return useMutation({
    mutationFn: ({ dietaId, motivo, claveIdempotencia }) =>
      api(`/dietas-programadas/${dietaId}/cancelar`, {
        metodo: 'POST',
        cuerpo: { motivo },
        claveIdempotencia,
      }),
    onSuccess: () => clienteConsultas.invalidateQueries({ queryKey: clavesProgramacion.todas }),
  });
}

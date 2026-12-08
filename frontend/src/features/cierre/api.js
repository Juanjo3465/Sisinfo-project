// Hooks de datos de Cierre, novedades y ajustes (P9) con TanStack Query [API 12].
// Todo pasa por `api` de src/api/cliente.js; ningún componente usa `fetch`.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';

export function generarClaveIdempotencia() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) return crypto.randomUUID();
  return `sgda-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

// --- Periodo --------------------------------------------------------------------

export function usePeriodo(periodoId) {
  return useQuery({
    queryKey: ['cierre', 'periodo', periodoId],
    queryFn: () => api(`/periodos/${periodoId}`),
    enabled: periodoId != null,
  });
}

export function useCerrarPeriodo(periodoId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (justificacion) =>
      api(`/periodos/${periodoId}/cerrar`, {
        metodo: 'POST',
        cuerpo: { justificacion },
        claveIdempotencia: generarClaveIdempotencia(),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['cierre', 'periodo', periodoId] }),
  });
}

export function useAprobarPeriodo(periodoId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      api(`/periodos/${periodoId}/aprobar`, {
        metodo: 'POST',
        claveIdempotencia: generarClaveIdempotencia(),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['cierre', 'periodo', periodoId] }),
  });
}

// --- Novedades ------------------------------------------------------------------

export function useNovedades(filtros = {}) {
  const params = new URLSearchParams();
  for (const clave of [
    'periodo_id',
    'tipo',
    'momento',
    'estado',
    'servicio_id',
    'pagina',
    'tamano',
  ]) {
    const v = filtros[clave];
    if (v !== undefined && v !== null && v !== '') params.set(clave, String(v));
  }
  const qs = params.toString();
  return useQuery({
    queryKey: ['cierre', 'novedades', qs],
    queryFn: () => api(`/novedades${qs ? `?${qs}` : ''}`),
  });
}

export function useNovedad(novedadId) {
  return useQuery({
    queryKey: ['cierre', 'novedad', novedadId],
    queryFn: () => api(`/novedades/${novedadId}`),
    enabled: novedadId != null,
  });
}

export function useAgregarSeguimiento(novedadId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (descripcion) =>
      api(`/novedades/${novedadId}/seguimientos`, {
        metodo: 'POST',
        cuerpo: { descripcion },
        claveIdempotencia: generarClaveIdempotencia(),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['cierre', 'novedad', novedadId] }),
  });
}

export function useCerrarNovedad(novedadId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (observacion) =>
      api(`/novedades/${novedadId}/cerrar`, {
        metodo: 'POST',
        cuerpo: { observacion },
        claveIdempotencia: generarClaveIdempotencia(),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['cierre', 'novedad', novedadId] });
      qc.invalidateQueries({ queryKey: ['cierre', 'novedades'] });
    },
  });
}

export function useResolverNovedad(novedadId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (cuerpo) =>
      api(`/novedades/${novedadId}/resolver`, {
        metodo: 'POST',
        cuerpo,
        claveIdempotencia: generarClaveIdempotencia(),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['cierre', 'novedad', novedadId] });
      qc.invalidateQueries({ queryKey: ['cierre', 'novedades'] });
    },
  });
}

// --- Ajustes --------------------------------------------------------------------

export function usePrevisualizarAjuste() {
  return useMutation({
    mutationFn: (cuerpo) => api('/ajustes/previsualizar', { metodo: 'POST', cuerpo }),
  });
}

export function useRegistrarAjuste() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (cuerpo) =>
      api('/ajustes', { metodo: 'POST', cuerpo, claveIdempotencia: generarClaveIdempotencia() }),
    onSuccess: (_d, vars) =>
      qc.invalidateQueries({ queryKey: ['cierre', 'ajustes', vars?.periodo_id] }),
  });
}

export function useAjustesPeriodo(periodoId) {
  return useQuery({
    queryKey: ['cierre', 'ajustes', periodoId],
    queryFn: () => api(`/periodos/${periodoId}/ajustes`),
    enabled: periodoId != null,
  });
}

export function useAjuste(ajusteId) {
  return useQuery({
    queryKey: ['cierre', 'ajuste', ajusteId],
    queryFn: () => api(`/ajustes/${ajusteId}`),
    enabled: ajusteId != null,
  });
}

// Resultados permitidos por tipo (espejo del dominio backend, para filtrar la UI).
export const RESULTADOS_POR_TIPO = {
  cambio_dieta_enviada: ['se_paga', 'no_se_paga'],
  no_elaborada: ['informativa'],
  no_entregada: ['se_paga', 'no_se_paga'],
  envio_sin_confirmar: ['se_paga', 'no_se_paga'],
  comida_sin_convenio: ['informativa'],
  comida_sobre_limite: ['informativa'],
  diferencia_biometrico: ['se_paga', 'no_se_paga'],
};

export const ETIQUETA_TIPO = {
  muchas_peticiones: 'Muchas peticiones',
  cambio_dieta_enviada: 'Cambio de dieta ya enviada',
  no_elaborada: 'No elaborada',
  no_entregada: 'No entregada',
  envio_sin_confirmar: 'Envío sin confirmar',
  comida_sin_convenio: 'Comida sin convenio',
  comida_sobre_limite: 'Comida sobre el límite',
  diferencia_biometrico: 'Diferencia con el biométrico',
};

export const ETIQUETA_ESTADO = {
  abierta: 'Abierta',
  resuelta_se_paga: 'Resuelta · se paga',
  resuelta_no_se_paga: 'Resuelta · no se paga',
  cerrada: 'Cerrada',
};

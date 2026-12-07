// Hooks de datos de Parámetros del contrato (P2) con TanStack Query [LT 4.3], [API 6].
// Ningún componente usa `fetch`: todo pasa por `api` de src/api/cliente.js.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';

export function generarClaveIdempotencia() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) return crypto.randomUUID();
  return `sgda-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function separarClave(variables) {
  if (variables && typeof variables === 'object' && 'claveIdempotencia' in variables) {
    const { claveIdempotencia, ...cuerpo } = variables;
    return { cuerpo, clave: claveIdempotencia || generarClaveIdempotencia() };
  }
  return { cuerpo: variables, clave: generarClaveIdempotencia() };
}

// --- Catálogo: dietas, menús y adicionales --------------------------------------

export function useMenusDietas(filtros = {}) {
  const params = new URLSearchParams();
  if (filtros.categoria) params.set('categoria', filtros.categoria);
  if (filtros.franja_id) params.set('franja_id', String(filtros.franja_id));
  if (filtros.q) params.set('q', filtros.q);
  if (filtros.vigente !== undefined && filtros.vigente !== null) {
    params.set('vigente', String(filtros.vigente));
  }
  if (filtros.pagina) params.set('pagina', String(filtros.pagina));
  if (filtros.tamano) params.set('tamano', String(filtros.tamano));
  const cadena = params.toString();
  return useQuery({
    queryKey: ['parametros', 'menus-dietas', filtros],
    queryFn: () => api(`/menus-dietas${cadena ? `?${cadena}` : ''}`),
  });
}

export function useMenuDieta(id, habilitado = true) {
  return useQuery({
    queryKey: ['parametros', 'menu-dieta', id],
    queryFn: () => api(`/menus-dietas/${id}`),
    enabled: Boolean(id) && habilitado,
  });
}

export function useCrearMenuDieta() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (variables) => {
      const { cuerpo, clave } = separarClave(variables);
      return api('/menus-dietas', { metodo: 'POST', cuerpo, claveIdempotencia: clave });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['parametros', 'menus-dietas'] }),
  });
}

export function useEditarMenuDieta(id) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (cuerpo) => api(`/menus-dietas/${id}`, { metodo: 'PATCH', cuerpo }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['parametros', 'menus-dietas'] });
      qc.invalidateQueries({ queryKey: ['parametros', 'menu-dieta', String(id)] });
      qc.invalidateQueries({ queryKey: ['parametros', 'menu-dieta', Number(id)] });
    },
    onError: (err) => {
      if (err?.codigo === 'cambio_concurrente') {
        qc.invalidateQueries({ queryKey: ['parametros', 'menus-dietas'] });
        qc.invalidateQueries({ queryKey: ['parametros', 'menu-dieta', String(id)] });
        qc.invalidateQueries({ queryKey: ['parametros', 'menu-dieta', Number(id)] });
      }
    },
  });
}

export function useHistorialCostos(id, habilitado = true) {
  return useQuery({
    queryKey: ['parametros', 'costos', id],
    queryFn: () => api(`/menus-dietas/${id}/costos`),
    enabled: Boolean(id) && habilitado,
  });
}

export function useRegistrarCosto(id) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (variables) => {
      const { cuerpo, clave } = separarClave(variables);
      return api(`/menus-dietas/${id}/costos`, {
        metodo: 'POST',
        cuerpo,
        claveIdempotencia: clave,
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['parametros', 'costos', id] });
      qc.invalidateQueries({ queryKey: ['parametros', 'menus-dietas'] });
    },
  });
}

// --- Incrementos de precio ------------------------------------------------------

export function usePrevisualizarIncremento() {
  // POST de consulta (sin Idempotency-Key): se maneja como mutación por comodidad.
  return useMutation({
    mutationFn: (cuerpo) => api('/incrementos-precio/previsualizar', { metodo: 'POST', cuerpo }),
  });
}

export function useAplicarIncremento() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (variables) => {
      const { cuerpo, clave } = separarClave(variables);
      return api('/incrementos-precio', {
        metodo: 'POST',
        cuerpo,
        claveIdempotencia: clave,
      });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['parametros', 'menus-dietas'] }),
  });
}

// --- Impuestos ------------------------------------------------------------------

export function useImpuestos() {
  return useQuery({
    queryKey: ['parametros', 'impuestos'],
    queryFn: () => api('/impuestos'),
  });
}

export function useRegistrarImpuesto() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (variables) => {
      const { cuerpo, clave } = separarClave(variables);
      return api('/impuestos', { metodo: 'POST', cuerpo, claveIdempotencia: clave });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['parametros', 'impuestos'] }),
  });
}

// --- Contrato -------------------------------------------------------------------

export function useContrato() {
  return useQuery({
    queryKey: ['parametros', 'contrato'],
    queryFn: () => api('/contrato'),
  });
}

export function useContratos() {
  return useQuery({
    queryKey: ['parametros', 'contratos'],
    queryFn: () => api('/contratos'),
  });
}

export function useCrearContrato() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (variables) => {
      const { cuerpo, clave } = separarClave(variables);
      return api('/contratos', { metodo: 'POST', cuerpo, claveIdempotencia: clave });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['parametros', 'contratos'] });
      qc.invalidateQueries({ queryKey: ['parametros', 'contrato'] });
    },
  });
}

export function useEditarContrato() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (cuerpo) => api('/contrato', { metodo: 'PATCH', cuerpo }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['parametros', 'contrato'] });
      qc.invalidateQueries({ queryKey: ['parametros', 'contratos'] });
    },
    onError: (err) => {
      if (err?.codigo === 'cambio_concurrente') {
        qc.invalidateQueries({ queryKey: ['parametros', 'contrato'] });
        qc.invalidateQueries({ queryKey: ['parametros', 'contratos'] });
      }
    },
  });
}

// --- Franjas, horarios y reglas -------------------------------------------------

export function useFranjas(fecha, incluirInactivas = false) {
  const params = new URLSearchParams();
  if (fecha) params.set('fecha', fecha);
  if (incluirInactivas) params.set('incluir_inactivas', 'true');
  const cadena = params.toString();
  return useQuery({
    queryKey: ['parametros', 'franjas', fecha ?? 'hoy', Boolean(incluirInactivas)],
    queryFn: () => api(`/franjas${cadena ? `?${cadena}` : ''}`),
  });
}

export function useCrearFranja() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (variables) => {
      const { cuerpo, clave } = separarClave(variables);
      return api('/franjas', { metodo: 'POST', cuerpo, claveIdempotencia: clave });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['parametros', 'franjas'] }),
  });
}

export function useEditarFranja(id) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (cuerpo) => api(`/franjas/${id}`, { metodo: 'PATCH', cuerpo }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['parametros', 'franjas'] }),
    onError: (err) => {
      if (err?.codigo === 'cambio_concurrente') {
        qc.invalidateQueries({ queryKey: ['parametros', 'franjas'] });
      }
    },
  });
}

export function useRegistrarHorario(id) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (variables) => {
      const { cuerpo, clave } = separarClave(variables);
      return api(`/franjas/${id}/horarios`, {
        metodo: 'POST',
        cuerpo,
        claveIdempotencia: clave,
      });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['parametros', 'franjas'] }),
  });
}

export function useReglasFranja(id, habilitado = true) {
  return useQuery({
    queryKey: ['parametros', 'reglas', id],
    queryFn: () => api(`/franjas/${id}/reglas`),
    enabled: Boolean(id) && habilitado,
  });
}

export function useRegistrarRegla(id) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (variables) => {
      const { cuerpo, clave } = separarClave(variables);
      return api(`/franjas/${id}/reglas`, {
        metodo: 'POST',
        cuerpo,
        claveIdempotencia: clave,
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['parametros', 'reglas', id] });
      qc.invalidateQueries({ queryKey: ['parametros', 'franjas'] });
    },
  });
}

// --- Periodos (diálogo reutilizable para P9/P10) --------------------------------

export function usePeriodos(filtros = {}) {
  const params = new URLSearchParams();
  if (filtros.estado) params.set('estado', filtros.estado);
  if (filtros.desde) params.set('desde', filtros.desde);
  if (filtros.hasta) params.set('hasta', filtros.hasta);
  if (filtros.q) params.set('q', filtros.q);
  if (filtros.pagina) params.set('pagina', String(filtros.pagina));
  if (filtros.tamano) params.set('tamano', String(filtros.tamano));
  const cadena = params.toString();
  return useQuery({
    queryKey: ['parametros', 'periodos', filtros],
    queryFn: () => api(`/periodos${cadena ? `?${cadena}` : ''}`),
  });
}

export function useAbrirPeriodo() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (variables) => {
      const { cuerpo, clave } = separarClave(variables);
      return api('/periodos', { metodo: 'POST', cuerpo, claveIdempotencia: clave });
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['parametros', 'periodos'] }),
  });
}

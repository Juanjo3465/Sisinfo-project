import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';

export function mesActualIso() {
  const hoy = new Date();
  const anio = hoy.getFullYear();
  const mes = String(hoy.getMonth() + 1).padStart(2, '0');
  return `${anio}-${mes}`;
}

function construirQuery(parametros) {
  const sp = new URLSearchParams();
  Object.entries(parametros).forEach(([clave, valor]) => {
    if (valor !== undefined && valor !== null && valor !== '') {
      sp.set(clave, String(valor));
    }
  });
  const cadena = sp.toString();
  return cadena ? `?${cadena}` : '';
}

function claveIdempotenciaAleatoria(prefijo) {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefijo}-${crypto.randomUUID()}`;
  }
  return `${prefijo}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function useConvenios(filtros) {
  const qs = construirQuery({
    mes: filtros.mes,
    estado: filtros.estado,
    servicio_medico_id: filtros.servicio_medico_id,
    tipo_menu: filtros.tipo_menu,
    q: filtros.q,
    pagina: filtros.pagina ?? 1,
    tamano: filtros.tamano ?? 50,
  });
  return useQuery({
    queryKey: ['convenios', 'lista', filtros],
    queryFn: () => api(`/convenios${qs}`),
    enabled: Boolean(filtros.mes),
  });
}

export function useConvenio(id, { habilitado = true } = {}) {
  return useQuery({
    queryKey: ['convenios', 'detalle', String(id)],
    queryFn: () => api(`/convenios/${id}`),
    enabled: Boolean(id) && habilitado,
  });
}

export function useCambiosConvenios(filtros) {
  const qs = construirQuery({
    desde: filtros.desde,
    hasta: filtros.hasta,
    mes: filtros.mes,
    cambio: filtros.cambio,
    origen: filtros.origen,
    q: filtros.q,
    pagina: filtros.pagina ?? 1,
    tamano: filtros.tamano ?? 50,
  });
  return useQuery({
    queryKey: ['convenios', 'cambios', filtros],
    queryFn: () => api(`/convenios/cambios${qs}`),
  });
}

export function useServiciosMedicos() {
  return useQuery({
    queryKey: ['servicios-medicos'],
    queryFn: () => api('/servicios-medicos'),
  });
}

export function useFestivos(anio, incluirInactivos = false) {
  const qs = construirQuery({
    anio,
    incluir_inactivos: incluirInactivos ? 'true' : undefined,
  });
  return useQuery({
    queryKey: ['festivos', anio, incluirInactivos],
    queryFn: () => api(`/festivos${qs}`),
    enabled: Boolean(anio),
  });
}

export function useFranjasMedicos(mes) {
  const fecha = mes ? `${mes}-01` : undefined;
  const qs = construirQuery({ fecha });
  return useQuery({
    queryKey: ['franjas', 'medicos', fecha],
    queryFn: async () => {
      const resp = await api(`/franjas${qs}`);
      const todas = resp?.elementos ?? [];
      return todas.filter(
        (f) => f.tipo === 'normal' && (f.aplica_a === 'medicos' || f.aplica_a === 'ambos')
      );
    },
  });
}

export function useCrearConvenio() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ datos, claveIdempotencia }) =>
      api('/convenios', {
        metodo: 'POST',
        cuerpo: datos,
        claveIdempotencia: claveIdempotencia ?? claveIdempotenciaAleatoria('conv-crear'),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['convenios'] });
      qc.invalidateQueries({ queryKey: ['servicios-medicos'] });
    },
  });
}

export function useEditarConvenio(id) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (datos) =>
      api(`/convenios/${id}`, {
        metodo: 'PATCH',
        cuerpo: datos,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['convenios'] });
      qc.invalidateQueries({ queryKey: ['servicios-medicos'] });
    },
  });
}

export function useTerminarConvenio(id) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ motivo, claveIdempotencia }) =>
      api(`/convenios/${id}/terminar`, {
        metodo: 'POST',
        cuerpo: { motivo },
        claveIdempotencia: claveIdempotencia ?? claveIdempotenciaAleatoria('conv-term'),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['convenios'] });
    },
  });
}

export function useGuardarFestivo() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ datos, claveIdempotencia }) =>
      api('/festivos', {
        metodo: 'POST',
        cuerpo: datos,
        claveIdempotencia: claveIdempotencia ?? claveIdempotenciaAleatoria('fest-guardar'),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['festivos'] });
    },
  });
}

export function useDeshabilitarFestivo() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ fecha, motivo, claveIdempotencia }) =>
      api(`/festivos/${fecha}/deshabilitar`, {
        metodo: 'POST',
        cuerpo: { motivo },
        claveIdempotencia: claveIdempotencia ?? claveIdempotenciaAleatoria('fest-deshab'),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['festivos'] });
    },
  });
}

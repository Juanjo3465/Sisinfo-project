import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';

export function mesActualIso() {
  const hoyBogota = new Intl.DateTimeFormat('fr-CA', {
    timeZone: 'America/Bogota',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
  return hoyBogota.slice(0, 7);
}

export function anioActualBogota() {
  return Number(mesActualIso().slice(0, 4));
}

function ultimoDiaMesIso(mes) {
  if (!mes || !/^\d{4}-\d{2}$/.test(mes)) return undefined;
  const [anio, mesNum] = mes.split('-').map(Number);
  const ultimoDia = new Date(Date.UTC(anio, mesNum, 0)).getUTCDate();
  return `${mes}-${String(ultimoDia).padStart(2, '0')}`;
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

export function claveIdempotenciaAleatoria(prefijo) {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefijo}-${crypto.randomUUID()}`;
  }
  return `${prefijo}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function formatearErrorApi(err, respaldo = 'No se pudo completar la operación.') {
  const base = err?.message || respaldo;
  const campos = err?.campos && typeof err.campos === 'object' ? Object.entries(err.campos) : [];
  if (campos.length === 0) return base;
  const detalleCampos = campos.map(([campo, texto]) => `${campo}: ${texto}`).join(' · ');
  return `${base} (${detalleCampos})`;
}

const ETIQUETAS_CAMBIO = {
  creado: 'Creado',
  cupos: 'Cupos',
  fechas_especiales: 'Fechas especiales',
  tipo_menu: 'Tipo de menú',
  servicio: 'Especialidad',
  observaciones: 'Observaciones',
  terminado: 'Terminado',
};

const ETIQUETAS_ORIGEN = {
  formulario: 'Formulario',
  excel: 'Excel',
};

export function etiquetaCambio(codigo) {
  return ETIQUETAS_CAMBIO[codigo] ?? codigo ?? '—';
}

export function etiquetaOrigen(codigo) {
  return ETIQUETAS_ORIGEN[codigo] ?? codigo ?? '—';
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
  const fecha = ultimoDiaMesIso(mes);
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
    onError: (err) => {
      if (err?.codigo === 'cambio_concurrente') {
        qc.invalidateQueries({ queryKey: ['convenios'] });
      }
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

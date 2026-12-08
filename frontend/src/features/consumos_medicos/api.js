import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';

export function hoyBogotaIso() {
  return new Intl.DateTimeFormat('fr-CA', {
    timeZone: 'America/Bogota',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
}

export function haceDiasBogotaIso(dias) {
  const hoy = new Date(`${hoyBogotaIso()}T12:00:00Z`);
  hoy.setUTCDate(hoy.getUTCDate() - dias);
  return hoy.toISOString().slice(0, 10);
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

const ETIQUETAS_ESTADO_CONVENIO = {
  dentro: 'Dentro del convenio',
  sobre_limite: 'Sobre límite',
  fuera_de_fecha: 'Fuera de fecha',
  sin_convenio: 'Sin convenio',
};

const ETIQUETAS_ORIGEN = {
  sistema: 'Sistema',
  contingencia: 'Contingencia',
};

const ETIQUETAS_CAMPO = {
  medico_id: 'Médico',
  fecha: 'Fecha',
  franja_id: 'Franja',
  menu_dieta_id: 'Menú',
  menu_de_convenio: 'Menú del convenio',
  marcacion_id: 'Marcación biométrica',
  estado_convenio: 'Estado del convenio',
  convenio_id: 'Convenio',
};

export function etiquetaEstadoConvenio(codigo) {
  return ETIQUETAS_ESTADO_CONVENIO[codigo] ?? codigo ?? '—';
}

export function etiquetaOrigenComida(codigo) {
  return ETIQUETAS_ORIGEN[codigo] ?? codigo ?? '—';
}

export function etiquetaCampoCambio(campo) {
  return ETIQUETAS_CAMPO[campo] ?? campo ?? '—';
}

export function useBuscarMedicos({ q, mes, limite = 25, habilitado = true } = {}) {
  const qs = construirQuery({ q, mes, limite });
  return useQuery({
    queryKey: ['consumos_medicos', 'medicos', { q, mes, limite }],
    queryFn: () => api(`/medicos${qs}`),
    enabled: habilitado,
  });
}

export function useComidasMedicos(filtros = {}) {
  const qs = construirQuery({
    desde: filtros.desde,
    hasta: filtros.hasta,
    medico_id: filtros.medico_id,
    franja_id: filtros.franja_id,
    origen: filtros.origen,
    estado_convenio: filtros.estado_convenio,
    menu_de_convenio: filtros.menu_de_convenio,
    con_marcacion: filtros.con_marcacion,
    liquidable: filtros.liquidable,
    q: filtros.q,
    pagina: filtros.pagina ?? 1,
    tamano: filtros.tamano ?? 50,
  });
  return useQuery({
    queryKey: ['consumos_medicos', 'lista', filtros],
    queryFn: () => api(`/comidas-medicos${qs}`),
  });
}

export function useComidaMedico(comidaId) {
  return useQuery({
    queryKey: ['consumos_medicos', 'detalle', comidaId],
    queryFn: () => api(`/comidas-medicos/${comidaId}`),
    enabled: Boolean(comidaId),
  });
}

export function useComidasDeMedico(medicoId, filtros = {}) {
  const qs = construirQuery({
    desde: filtros.desde,
    hasta: filtros.hasta,
    origen: filtros.origen,
    pagina: filtros.pagina ?? 1,
    tamano: filtros.tamano ?? 50,
  });
  return useQuery({
    queryKey: ['consumos_medicos', 'por_medico', medicoId, filtros],
    queryFn: () => api(`/medicos/${medicoId}/comidas${qs}`),
    enabled: Boolean(medicoId),
  });
}

export function useMarcaciones(filtros = {}) {
  const qs = construirQuery({
    desde: filtros.desde,
    hasta: filtros.hasta,
    medico_id: filtros.medico_id,
    con_comida: filtros.con_comida,
    q: filtros.q,
    pagina: filtros.pagina ?? 1,
    tamano: filtros.tamano ?? 50,
  });
  return useQuery({
    queryKey: ['consumos_medicos', 'marcaciones', filtros],
    queryFn: () => api(`/marcaciones${qs}`),
  });
}

export function useFranjasMedicosDia(fecha) {
  const qs = construirQuery({ fecha });
  return useQuery({
    queryKey: ['consumos_medicos', 'franjas_medicos', fecha],
    queryFn: async () => {
      const resp = await api(`/franjas${qs}`);
      const lista = resp?.elementos ?? [];
      return lista.filter(
        (f) => f.tipo === 'normal' && (f.aplica_a === 'medicos' || f.aplica_a === 'ambos')
      );
    },
    enabled: Boolean(fecha),
  });
}

export function useMenusMedicosCatalogo(franjaId) {
  const qs = construirQuery({
    categoria: 'menu_medico',
    franja_id: franjaId,
    vigente: true,
    tamano: 100,
  });
  return useQuery({
    queryKey: ['consumos_medicos', 'menus_medicos', franjaId],
    queryFn: () => api(`/menus-dietas${qs}`),
    enabled: Boolean(franjaId),
  });
}

export function useFestivosAnio(anio) {
  const qs = construirQuery({ anio });
  return useQuery({
    queryKey: ['consumos_medicos', 'festivos', anio],
    queryFn: async () => {
      const resp = await api(`/festivos${qs}`);
      const lista = resp?.elementos ?? [];
      return new Set(lista.filter((f) => f.activo !== false).map((f) => f.fecha));
    },
    enabled: Boolean(anio),
    staleTime: 5 * 60 * 1000,
  });
}

export function useRegistrarComidaMedico() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ cuerpo, claveIdempotencia }) =>
      api('/comidas-medicos', {
        metodo: 'POST',
        cuerpo,
        claveIdempotencia,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['consumos_medicos'] });
      qc.invalidateQueries({ queryKey: ['convenios'] });
    },
  });
}

export function useEditarComidaMedico(comidaId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (cuerpo) =>
      api(`/comidas-medicos/${comidaId}`, {
        metodo: 'PATCH',
        cuerpo,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['consumos_medicos'] });
      qc.invalidateQueries({ queryKey: ['convenios'] });
    },
  });
}

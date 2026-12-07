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

export function useProgramacionHoy() {
  return useQuery({
    queryKey: [RAIZ, 'hoy'],
    queryFn: () => api('/programacion/hoy'),
  });
}

export function useDieta(dietaId) {
  return useQuery({
    queryKey: [RAIZ, 'dieta', String(dietaId)],
    queryFn: () => api(`/dietas-programadas/${dietaId}`),
    enabled: Boolean(dietaId),
  });
}

export function usePaciente(pacienteId) {
  return useQuery({
    queryKey: [RAIZ, 'paciente', String(pacienteId)],
    queryFn: () => api(`/pacientes/${pacienteId}`),
    enabled: Boolean(pacienteId),
  });
}

export function useConsumosPaciente(pacienteId, filtros, { habilitado = true } = {}) {
  return useQuery({
    queryKey: [RAIZ, 'consumos', String(pacienteId), filtros],
    queryFn: () => api(`/pacientes/${pacienteId}/consumos${consultaUrl(filtros)}`),
    enabled: habilitado && Boolean(pacienteId),
    placeholderData: (anterior) => anterior,
  });
}

export function useEquivalencias(filtros) {
  return useQuery({
    queryKey: [RAIZ, 'equivalencias', filtros],
    queryFn: () => api(`/equivalencias${consultaUrl(filtros)}`),
    placeholderData: (anterior) => anterior,
  });
}

export function useCatalogo() {
  return useQuery({
    queryKey: [RAIZ, 'catalogo'],
    queryFn: () => api('/menus-dietas?tamano=200'),
    staleTime: 5 * 60_000,
    select: (datos) =>
      (datos?.elementos ?? []).map((m) => ({ id: m.id, nombre: m.nombre, categoria: m.categoria })),
  });
}

function useEscritura(construir) {
  const clienteConsultas = useQueryClient();
  return useMutation({
    mutationFn: (variables) => {
      const { ruta, metodo, cuerpo, claveIdempotencia } = construir(variables);
      return api(ruta, { metodo, cuerpo, claveIdempotencia });
    },
    onSuccess: () => clienteConsultas.invalidateQueries({ queryKey: clavesProgramacion.todas }),
  });
}

export function useCrearEquivalencia() {
  return useEscritura(({ cuerpo, claveIdempotencia }) => ({
    ruta: '/equivalencias',
    metodo: 'POST',
    cuerpo,
    claveIdempotencia,
  }));
}

export function useEditarEquivalencia() {
  return useEscritura(({ id, cuerpo }) => ({
    ruta: `/equivalencias/${id}`,
    metodo: 'PATCH',
    cuerpo,
  }));
}

export function useCriterios() {
  return useQuery({
    queryKey: [RAIZ, 'criterios'],
    queryFn: () => api('/criterios-prioridad'),
  });
}

export function useServicios() {
  return useQuery({
    queryKey: [RAIZ, 'servicios'],
    queryFn: () => api('/servicios'),
  });
}

export function useCrearCriterio() {
  return useEscritura(({ cuerpo, claveIdempotencia }) => ({
    ruta: '/criterios-prioridad',
    metodo: 'POST',
    cuerpo,
    claveIdempotencia,
  }));
}

export function useOrdenarCriterios() {
  return useEscritura(({ cuerpo, claveIdempotencia }) => ({
    ruta: '/criterios-prioridad/orden',
    metodo: 'POST',
    cuerpo,
    claveIdempotencia,
  }));
}

export function useEditarCriterio() {
  return useEscritura(({ id, cuerpo }) => ({
    ruta: `/criterios-prioridad/${id}`,
    metodo: 'PATCH',
    cuerpo,
  }));
}

export function useEditarSeccion() {
  return useEscritura(({ id, cuerpo }) => ({
    ruta: `/secciones/${id}`,
    metodo: 'PATCH',
    cuerpo,
  }));
}

export function useVersion(versionId) {
  return useQuery({
    queryKey: [RAIZ, 'version', String(versionId)],
    queryFn: () => api(`/versiones-programacion/${versionId}`),
    enabled: Boolean(versionId),
  });
}

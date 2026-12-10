import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';

// Contrato: [API 8] `/peticiones-extra`. La ficha del prototipo dice `/peticiones (API 9)`:
// manda el mapa de API (ver «Diferencias con el prototipo» en el informe de T6).
const RUTA = '/peticiones-extra';

// Filtros que el backend acepta (lista blanca de `FiltrosPeticiones`); uno distinto da 400.
export const FILTROS_PERMITIDOS = [
  'desde',
  'hasta',
  'franja_id',
  'servicio_id',
  'seccion_id',
  'estado',
  'es_dieta',
  'entrega_tipo',
  'q',
  'pagina',
  'tamano',
];

export const ESTADOS_PETICION = [
  { valor: 'registrada', etiqueta: 'Registrada' },
  { valor: 'enviada', etiqueta: 'Enviada' },
  { valor: 'cancelada', etiqueta: 'Cancelada' },
  { valor: 'no_elaborada', etiqueta: 'No elaborada' },
  { valor: 'no_entregada', etiqueta: 'No entregada' },
];

export function etiquetaEstado(estado) {
  return ESTADOS_PETICION.find((e) => e.valor === estado)?.etiqueta ?? estado ?? '—';
}

/** Fecha de hoy en Bogotá (AAAA-MM-DD): las peticiones se cuentan por fecha local [CL-01]. */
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

const CLAVES = {
  todo: ['peticiones'],
  lista: (filtros) => ['peticiones', 'lista', filtros],
  detalle: (id) => ['peticiones', 'detalle', Number(id)],
};

function useInvalidarAfectadas() {
  const qc = useQueryClient();
  return () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: CLAVES.todo }),
      qc.invalidateQueries({ queryKey: ['programacion'] }),
      qc.invalidateQueries({ queryKey: ['inicio'] }),
    ]);
}

export function usePeticiones(filtros, { habilitado = true } = {}) {
  return useQuery({
    queryKey: CLAVES.lista(filtros),
    queryFn: () => api(`${RUTA}${construirConsulta(filtros)}`),
    enabled: habilitado,
    placeholderData: (anterior) => anterior,
  });
}

export function usePeticion(id) {
  return useQuery({
    queryKey: CLAVES.detalle(id),
    queryFn: () => api(`${RUTA}/${id}`),
    enabled: Boolean(id),
  });
}

/** `mutateAsync({ datos, claveIdempotencia, confirmar })`: encaja con `useAccionConConfirmacion`. */
export function useRegistrarPeticion() {
  const invalidar = useInvalidarAfectadas();
  return useMutation({
    mutationFn: ({ datos, claveIdempotencia, confirmar = false }) =>
      api(RUTA, { metodo: 'POST', cuerpo: { ...datos, confirmar }, claveIdempotencia }),
    onSuccess: invalidar,
  });
}

/** `mutateAsync({ id, version, cambios })`. PATCH sin idempotencia: lo protege `version`. */
export function useEditarPeticion() {
  const invalidar = useInvalidarAfectadas();
  return useMutation({
    mutationFn: ({ id, version, cambios }) =>
      api(`${RUTA}/${id}`, { metodo: 'PATCH', cuerpo: { version, ...cambios } }),
    onSuccess: invalidar,
  });
}

export function useCancelarPeticion() {
  const invalidar = useInvalidarAfectadas();
  return useMutation({
    mutationFn: ({ id, claveIdempotencia }) =>
      api(`${RUTA}/${id}/cancelar`, { metodo: 'POST', claveIdempotencia }),
    onSuccess: invalidar,
  });
}

export function useMarcarPeticionVista() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, claveIdempotencia }) =>
      api(`${RUTA}/${id}/vista`, { metodo: 'POST', claveIdempotencia }),
    // M-6: se escribe `vista_por_cocina_en` en la caché del detalle de inmediato para cerrar
    // la ventana en la que, al reabrir el detalle antes de que llegue el refetch, se volvería
    // a lanzar el POST. La invalidación del detalle sigue, para refrescar el seguimiento (que
    // arma el servidor); durante el refetch react-query conserva el dato ya parcheado.
    onSuccess: (respuesta, { id }) => {
      qc.setQueryData(CLAVES.detalle(id), (anterior) =>
        anterior
          ? {
              ...anterior,
              vista_por_cocina_en: respuesta?.vista_por_cocina_en ?? anterior.vista_por_cocina_en,
            }
          : anterior
      );
      return Promise.all([
        qc.invalidateQueries({ queryKey: CLAVES.detalle(id) }),
        qc.invalidateQueries({ queryKey: ['peticiones', 'lista'] }),
        qc.invalidateQueries({ queryKey: ['inicio'] }),
      ]);
    },
  });
}

/**
 * Pisos y secciones para los filtros: `GET /servicios` [API 6] es de P3 y su frontend aún no
 * publica un hook. Se usa la clave de P3 para compartir caché cuando exista.
 */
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
 * Búsqueda de pacientes en el último censo (`GET /pacientes?q=`, [API 6], P3). Desde 2
 * caracteres. La búsqueda va como query string y no se guarda en ningún lado.
 */
export function usePacientesBusqueda(q) {
  const texto = (q ?? '').trim();
  return useQuery({
    queryKey: ['programacion', 'pacientes', texto],
    queryFn: () => api(`/pacientes?${new URLSearchParams({ q: texto })}`),
    enabled: texto.length >= 2,
    staleTime: 30 * 1000,
  });
}

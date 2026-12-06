// Cliente de API de `cargas` y `archivos` [API 5], [LT 4.3]: ningún componente usa `fetch`.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, apiDescargar, apiSubirArchivo } from '../../api/cliente.js';

const RAIZ = 'cargas';

export const clavesCargas = {
  todas: [RAIZ],
  lista: (filtros) => [RAIZ, 'lista', filtros],
  detalle: (id) => [RAIZ, 'detalle', { id }],
  observaciones: (id, filtros) => [RAIZ, 'observaciones', { id, ...filtros }],
};

function consulta(filtros = {}) {
  const parametros = new URLSearchParams();
  for (const [clave, valor] of Object.entries(filtros)) {
    if (valor !== undefined && valor !== null && valor !== '') parametros.set(clave, String(valor));
  }
  const texto = parametros.toString();
  return texto ? `?${texto}` : '';
}

const ESTADOS_EN_CURSO = ['validando', 'aplicando'];

export function useCargas(filtros = {}, { habilitado = true } = {}) {
  return useQuery({
    queryKey: clavesCargas.lista(filtros),
    queryFn: () => api(`/cargas${consulta(filtros)}`),
    enabled: habilitado,
  });
}

// Mientras la carga se valida o se aplica, se consulta cada pocos segundos; luego se detiene.
export function useCarga(id, { habilitado = true, intervaloMs = 2500 } = {}) {
  return useQuery({
    queryKey: clavesCargas.detalle(id),
    queryFn: () => api(`/cargas/${id}`),
    enabled: Boolean(id) && habilitado,
    refetchInterval: (q) => (ESTADOS_EN_CURSO.includes(q.state.data?.estado) ? intervaloMs : false),
    refetchIntervalInBackground: false,
  });
}

export function useObservacionesCarga(id, filtros = {}, { habilitado = true } = {}) {
  return useQuery({
    queryKey: clavesCargas.observaciones(id, filtros),
    queryFn: () => api(`/cargas/${id}/observaciones${consulta(filtros)}`),
    enabled: Boolean(id) && habilitado,
    placeholderData: (anterior) => anterior,
  });
}

// `campos` lleva solo los campos del tipo (fecha_servicio, franja_id, mes, modo, subtipo, motivo).
export function useSubirCarga() {
  const clienteConsultas = useQueryClient();
  return useMutation({
    mutationFn: ({ tipo, archivo, campos = {}, claveIdempotencia }) => {
      const formulario = new FormData();
      formulario.append('tipo', tipo);
      for (const [clave, valor] of Object.entries(campos)) {
        if (valor !== undefined && valor !== null && valor !== '') {
          formulario.append(clave, String(valor));
        }
      }
      formulario.append('archivo', archivo, archivo.name);
      return apiSubirArchivo('/cargas', formulario, { claveIdempotencia });
    },
    onSuccess: () => clienteConsultas.invalidateQueries({ queryKey: [RAIZ, 'lista'] }),
  });
}

function invalidarCarga(clienteConsultas, cargaId) {
  return Promise.all([
    clienteConsultas.invalidateQueries({ queryKey: clavesCargas.detalle(cargaId) }),
    clienteConsultas.invalidateQueries({ queryKey: [RAIZ, 'observaciones', { id: cargaId }] }),
    clienteConsultas.invalidateQueries({ queryKey: [RAIZ, 'lista'] }),
  ]);
}

// Corrige una observación con un valor o la acepta con una nota.
export function useCorregirObservacion(cargaId) {
  const clienteConsultas = useQueryClient();
  return useMutation({
    mutationFn: ({ observacionId, accion, correccion, nota, guardarEquivalencia = false }) =>
      api(`/cargas/${cargaId}/observaciones/${observacionId}`, {
        metodo: 'PATCH',
        cuerpo: {
          accion,
          ...(correccion !== undefined ? { correccion } : {}),
          ...(nota !== undefined ? { nota } : {}),
          guardar_equivalencia: guardarEquivalencia,
        },
      }),
    onSettled: () => invalidarCarga(clienteConsultas, cargaId),
  });
}

// Las acciones POST llevan una clave de idempotencia nueva por cada decisión de la persona.
function accionPost(ruta, claveIdempotencia) {
  return api(ruta, { metodo: 'POST', claveIdempotencia: claveIdempotencia ?? crypto.randomUUID() });
}

export function useAceptarSugerencias(cargaId) {
  const clienteConsultas = useQueryClient();
  return useMutation({
    mutationFn: ({ claveIdempotencia } = {}) =>
      accionPost(`/cargas/${cargaId}/sugerencias`, claveIdempotencia),
    onSettled: () => invalidarCarga(clienteConsultas, cargaId),
  });
}

export function useDescartarCarga(cargaId) {
  const clienteConsultas = useQueryClient();
  return useMutation({
    mutationFn: ({ claveIdempotencia } = {}) =>
      accionPost(`/cargas/${cargaId}/descartar`, claveIdempotencia),
    onSettled: () => invalidarCarga(clienteConsultas, cargaId),
  });
}

// Responde 202 con `{ trabajo, recurso }`; la pantalla sigue el trabajo hasta que termina.
export function useAplicarCarga(cargaId) {
  const clienteConsultas = useQueryClient();
  return useMutation({
    mutationFn: ({ claveIdempotencia } = {}) =>
      accionPost(`/cargas/${cargaId}/aplicar`, claveIdempotencia),
    onSettled: () => invalidarCarga(clienteConsultas, cargaId),
  });
}

// Descarga el archivo tal como se subió (`GET /archivos/{id}`).
export function descargarArchivo(archivoId, nombre = 'archivo') {
  return apiDescargar(`/archivos/${archivoId}`, nombre);
}

// Franjas para los formularios que las piden (`GET /franjas`, de Parámetros). Acepta una lista
// o `{ elementos }`; devuelve `[{ id, nombre }]`.
export function useFranjas() {
  return useQuery({
    queryKey: ['parametros', 'franjas', {}],
    queryFn: () => api('/franjas'),
    staleTime: 5 * 60_000,
    select: (datos) => {
      const lista = Array.isArray(datos) ? datos : (datos?.elementos ?? []);
      return lista.map((f) => ({ id: f.id, nombre: f.nombre }));
    },
  });
}

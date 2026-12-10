// Hooks de datos de Liquidación (P10) con TanStack Query [API 13], [guía P10 T5].
// Ningún componente usa `fetch`: todo pasa por `api` de src/api/cliente.js.
import { useMutation, useQuery } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';

// --- Lista blanca de dimensiones y filtros [API 13] -----------------------------

export const DIMENSIONES = [
  { valor: 'concepto', etiqueta: 'Concepto' },
  { valor: 'subcategoria', etiqueta: 'Subcategoría' },
  { valor: 'area', etiqueta: 'Área' },
  { valor: 'servicio', etiqueta: 'Servicio' },
  { valor: 'seccion', etiqueta: 'Sección' },
  { valor: 'especialidad', etiqueta: 'Especialidad' },
  { valor: 'franja', etiqueta: 'Franja' },
  { valor: 'producto', etiqueta: 'Producto' },
  { valor: 'solicitante', etiqueta: 'Solicitante' },
  { valor: 'fecha', etiqueta: 'Fecha' },
];

export const CONCEPTOS = [
  { valor: 'dieta', etiqueta: 'Dieta' },
  { valor: 'adicional', etiqueta: 'Adicional' },
  { valor: 'menu_medico', etiqueta: 'Menú médico' },
];

export const SOLICITANTES = [
  { valor: 'dinamica', etiqueta: 'Dinámica' },
  { valor: 'nutricion', etiqueta: 'Nutrición' },
  { valor: 'enfermeria', etiqueta: 'Enfermería' },
  { valor: 'contingencia', etiqueta: 'Contingencia' },
  { valor: 'hoteleria', etiqueta: 'Hotelería' },
];

export const SUBCATEGORIAS = [
  { valor: 'hospitalizacion', etiqueta: 'Hospitalización' },
  { valor: 'urgencias', etiqueta: 'Urgencias' },
  { valor: 'observacion', etiqueta: 'Observación' },
  { valor: 'producto', etiqueta: 'Producto' },
  { valor: 'dieta_adicional', etiqueta: 'Dieta adicional' },
  { valor: 'comida_medico', etiqueta: 'Comida de médico' },
];

export const ESTADOS_PERIODO = [
  { valor: 'abierto', etiqueta: 'Abierto' },
  { valor: 'cerrando', etiqueta: 'Cerrando' },
  { valor: 'en_revision', etiqueta: 'En revisión' },
  { valor: 'aprobado', etiqueta: 'Aprobado' },
];

export const OPCIONES_LIQUIDABLE = [
  { valor: 'true', etiqueta: 'Solo liquidables' },
  { valor: 'false', etiqueta: 'Solo no liquidables' },
];

export const FILTROS_LIQUIDACION = [
  'desde',
  'hasta',
  'agrupar_por',
  'concepto',
  'area_id',
  'servicio_id',
  'franja_id',
  'solicitante',
  'incluir_no_liquidable',
];

export const FILTROS_SERVICIOS = [
  'desde',
  'hasta',
  'concepto',
  'subcategoria',
  'area_id',
  'servicio_id',
  'seccion_id',
  'especialidad_id',
  'franja_id',
  'solicitante',
  'liquidable',
  'origen',
  'pagina',
  'tamano',
];

export function etiquetaDimension(valor) {
  return DIMENSIONES.find((d) => d.valor === valor)?.etiqueta ?? valor ?? '—';
}

export function etiquetaConcepto(valor) {
  return CONCEPTOS.find((c) => c.valor === valor)?.etiqueta ?? valor ?? '—';
}

export function etiquetaSolicitante(valor) {
  return SOLICITANTES.find((s) => s.valor === valor)?.etiqueta ?? valor ?? '—';
}

export function etiquetaEstadoPeriodo(valor) {
  return ESTADOS_PERIODO.find((e) => e.valor === valor)?.etiqueta ?? valor ?? '—';
}

// --- Fechas ---------------------------------------------------------------------

/** Fecha de hoy en Bogotá (AAAA-MM-DD), igual que el resto de pantallas. */
export function hoyBogota(ahora = new Date()) {
  return new Intl.DateTimeFormat('fr-CA', {
    timeZone: 'America/Bogota',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(ahora);
}

export function sumarDias(fechaIso, dias) {
  const [anio, mes, dia] = fechaIso.split('-').map(Number);
  const fecha = new Date(Date.UTC(anio, mes - 1, dia + dias));
  return fecha.toISOString().slice(0, 10);
}

/** Rango por defecto: los últimos 15 días, el mismo que usa la API [API 1.5]. */
export function rangoPorDefecto() {
  const hasta = hoyBogota();
  return { desde: sumarDias(hasta, -14), hasta };
}

// --- Consultas ------------------------------------------------------------------

/** Arma `?clave=valor` solo con los filtros de la lista blanca y valores no vacíos. */
export function construirConsulta(filtros = {}, permitidos = []) {
  const params = new URLSearchParams();
  permitidos.forEach((clave) => {
    const valor = filtros[clave];
    if (valor === undefined || valor === null || valor === '') return;
    if (Array.isArray(valor)) {
      if (valor.length > 0) params.set(clave, valor.join(','));
      return;
    }
    params.set(clave, String(valor));
  });
  const cadena = params.toString();
  return cadena ? `?${cadena}` : '';
}

/** Periodo que contiene la fecha de hoy (o `null` si hoy no cae en ninguno). */
export function usePeriodoActual(habilitado = true) {
  const hoy = hoyBogota();
  return useQuery({
    queryKey: ['liquidacion', 'periodo-actual', hoy],
    queryFn: async () => {
      const consulta = construirConsulta({ desde: hoy, hasta: hoy, pagina: 1, tamano: 1 }, [
        'desde',
        'hasta',
        'pagina',
        'tamano',
      ]);
      const respuesta = await api(`/periodos${consulta}`);
      return respuesta.elementos?.[0] ?? null;
    },
    enabled: habilitado,
  });
}

export function useLiquidacionPeriodo(periodoId) {
  return useQuery({
    queryKey: ['liquidacion', 'periodo', Number(periodoId)],
    queryFn: () => api(`/periodos/${Number(periodoId)}/liquidacion`),
    enabled: Boolean(periodoId),
  });
}

export function useLiquidacionRango(filtros) {
  return useQuery({
    queryKey: ['liquidacion', 'rango', filtros],
    queryFn: () => api(`/liquidacion${construirConsulta(filtros, FILTROS_LIQUIDACION)}`),
    enabled: Boolean(filtros?.desde && filtros?.hasta),
  });
}

export function useServiciosPrestados(filtros) {
  return useQuery({
    queryKey: ['liquidacion', 'servicios-prestados', filtros],
    queryFn: () => api(`/servicios-prestados${construirConsulta(filtros, FILTROS_SERVICIOS)}`),
    enabled: Boolean(filtros?.desde && filtros?.hasta),
  });
}

/** Encola una exportación (202) y devuelve `{ trabajo: { id, tipo, estado } }`. */
export function useSolicitarExportacion() {
  return useMutation({ mutationFn: (ruta) => api(ruta) });
}

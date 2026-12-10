import { RUTAS_POR_ROL } from '../../../rutas/rutasPorRol.js';

import { formatearFechaLarga } from '../../../formato.js';

export const FUENTES = [
  { id: 'programacion', texto: 'Programación de dietas' },
  { id: 'peticiones', texto: 'Peticiones extra' },
  { id: 'envios', texto: 'Envíos del contratista' },
  { id: 'marcaciones', texto: 'Marcaciones del biométrico' },
  { id: 'comidas', texto: 'Comidas de médicos' },
];

export const ESTADOS_PERIODO = {
  abierto: 'Abierto',
  cerrando: 'Cerrando',
  en_revision: 'En revisión',
  aprobado: 'Aprobado',
};

export const SUBTIPOS_HOTELERIA = [
  { valor: 'pc01', etiqueta: 'Dietas' },
  { valor: 'pc03', etiqueta: 'Comidas de médicos' },
];

export const CODIGOS_CONTINGENCIA = { pc01: 'PC-01', pc02: 'PC-02', pc03: 'PC-03' };

export const ACCIONES_AJUSTE = {
  anadir: 'Añadir',
  anular: 'Anular',
  modificar: 'Modificar',
  valor: 'Ajuste de valor',
};

export const ESTADOS_NOVEDAD = {
  abierta: 'Abierta',
  resuelta_se_paga: 'Resuelta · se paga',
  resuelta_no_se_paga: 'Resuelta · no se paga',
  cerrada: 'Cerrada',
};

export function nombreFuente(fuente) {
  return FUENTES.find((f) => f.id === fuente)?.texto ?? fuente;
}

export function descripcionPeriodo(periodo) {
  if (!periodo) return undefined;
  const estado = ESTADOS_PERIODO[periodo.estado] ?? periodo.estado;
  return `${periodo.nombre} · del ${formatearFechaLarga(periodo.desde)} al ${formatearFechaLarga(periodo.hasta)} · ${estado}`;
}

export function rutaDatos(periodoId) {
  return `/hoteleria/periodos/${periodoId}/datos`;
}

export function rutaRegistros(periodoId) {
  return `/hoteleria/periodos/${periodoId}/registros`;
}

/**
 * ¿Hay una pantalla de Hotelería registrada con ese patrón? P8 entra antes que P9: los
 * enlaces a pantallas de P9 (detalle del periodo, detalle del ajuste) solo se muestran
 * cuando P9 registra su ruta, en vez de llevar a «Página no encontrada».
 */
export function hayRutaHoteleria(patron) {
  return RUTAS_POR_ROL.hoteleria.some((r) => r.ruta === patron);
}

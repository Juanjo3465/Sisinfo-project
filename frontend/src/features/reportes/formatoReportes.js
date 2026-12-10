// Formato de las cifras de [API 14]. Montos y porcentajes llegan como **texto decimal**
// ("1003.05"): se formatean sobre el texto, sin pasar por `Number`, para no perder
// precisión con montos grandes. `null` es «sin datos» (división por cero o fuente
// pendiente), nunca 0.

export const SIN_DATOS = 'sin datos';

const DECIMAL = /^(-?)(\d+)(?:\.(\d+))?$/;

function agrupar(entero) {
  return entero.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
}

/** "1234567.5" → "1.234.567,50" (siempre 2 decimales). Texto no decimal → «sin datos». */
export function textoDecimal(valor, decimales = 2) {
  if (valor === null || valor === undefined || valor === '') return SIN_DATOS;
  const coincide = DECIMAL.exec(String(valor).trim());
  if (!coincide) return SIN_DATOS;
  const [, signo, entero, fraccion = ''] = coincide;
  const parteEntera = agrupar(entero.replace(/^0+(?=\d)/, ''));
  if (decimales === 0) return `${signo}${parteEntera}`;
  const parteDecimal = fraccion.padEnd(decimales, '0').slice(0, decimales);
  return `${signo}${parteEntera},${parteDecimal}`;
}

/** Monto en pesos: "$ 1.234.567,50". */
export function textoMonto(valor) {
  const texto = textoDecimal(valor);
  if (texto === SIN_DATOS) return SIN_DATOS;
  return texto.startsWith('-') ? `-$ ${texto.slice(1)}` : `$ ${texto}`;
}

/** Porcentaje: "93.33" → "93,33 %"; `null` → «sin datos» (nunca «0 %»). */
export function textoPorcentaje(valor) {
  const texto = textoDecimal(valor);
  return texto === SIN_DATOS ? SIN_DATOS : `${texto} %`;
}

/** Entero de conteo: 1486 → "1.486". */
export function textoCantidad(valor) {
  if (valor === null || valor === undefined) return SIN_DATOS;
  return textoDecimal(String(valor), 0);
}

/**
 * Valor para la barra de `GraficaBarras` (solo dibujo; el texto mostrado sale de
 * `textoPorcentaje`/`textoCantidad`). `null` → 0 con la barra vacía.
 */
export function valorBarra(valor) {
  if (valor === null || valor === undefined) return 0;
  const n = Number.parseFloat(valor);
  return Number.isFinite(n) ? n : 0;
}

const MOMENTOS = { actual: 'Actual', cierre: 'Al cierre', aprobacion: 'Aprobado' };
const TIPOS = { desempeno: 'Desempeño', liquidacion: 'Liquidación' };
const FUENTES = {
  programacion: 'programación de dietas',
  envios: 'envíos',
  peticiones: 'peticiones extra',
  cierre: 'novedades y cierre',
  medicos: 'comidas de médicos',
  liquidacion: 'liquidación',
  parametros: 'parámetros del contrato',
};
const AREAS = { hospitalizacion: 'Hospitalización', urgencias: 'Urgencias' };
const CONCEPTOS = { residente: 'Residentes', interno: 'Internos' };
const ENTREGAS = { no_elaborada: 'No elaboradas', no_entregada: 'No entregadas' };

const etiquetaDe = (mapa) => (codigo) => mapa[codigo] ?? textoLegible(codigo);

/** "cambio_dieta_enviada" → "Cambio dieta enviada". */
export function textoLegible(codigo) {
  if (!codigo) return '—';
  const texto = String(codigo).replace(/_/g, ' ');
  return texto.charAt(0).toUpperCase() + texto.slice(1);
}

export const etiquetaMomento = etiquetaDe(MOMENTOS);
export const etiquetaTipo = etiquetaDe(TIPOS);
export const etiquetaFuente = (codigo) => FUENTES[codigo] ?? codigo;
export const etiquetaArea = etiquetaDe(AREAS);
export const etiquetaConcepto = etiquetaDe(CONCEPTOS);
export const etiquetaEntrega = etiquetaDe(ENTREGAS);

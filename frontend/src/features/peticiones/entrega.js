// Reglas de presentación de la entrega (el servidor manda: estas solo guían el formulario).

const ZONA = 'America/Bogota';
const DESFASE_BOGOTA = '-05:00'; // Colombia no tiene horario de verano.

/** Hora local de Bogotá «HH:MM». */
export function horaBogota(ahora = new Date()) {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: ZONA,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(ahora);
}

/** Instante ISO con zona de Bogotá para `fecha` (AAAA-MM-DD) y `hhmm`. */
export function instanteBogota(fecha, hhmm) {
  return `${fecha}T${hhmm}:00${DESFASE_BOGOTA}`;
}

const fin = (f) => (f.hasta === '23:59' ? '24:00' : f.hasta);

/** Franja del día que contiene `hhmm`, con franjas semiabiertas `[desde, hasta)` (D2). */
export function franjaQueContiene(franjas, hhmm) {
  return (franjas ?? []).find((f) => f.desde <= hhmm && hhmm < fin(f)) ?? null;
}

/**
 * D2: una dieta pedida «Ahora» toma la franja que contiene el instante. Si esa franja es
 * intermedia, no hay dieta que servir: la opción se deshabilita y se explica por qué.
 */
export function motivoSinAhoraParaDieta(franjas, hhmm) {
  const actual = franjaQueContiene(franjas, hhmm);
  if (actual && actual.tipo === 'intermedia') {
    return `Ahora es «${actual.nombre}», entre comidas: una dieta se pide para una franja de comida.`;
  }
  return null;
}

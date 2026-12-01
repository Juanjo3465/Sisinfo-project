const ZONA = 'America/Bogota';
const IDIOMA = 'es-CO';

const fmtFechaCorta = new Intl.DateTimeFormat(IDIOMA, {
  timeZone: ZONA,
  day: 'numeric',
  month: 'short',
});

const fmtFechaLarga = new Intl.DateTimeFormat(IDIOMA, {
  timeZone: ZONA,
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

const fmtHora = new Intl.DateTimeFormat(IDIOMA, {
  timeZone: ZONA,
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
});

const fmtPesos = new Intl.NumberFormat(IDIOMA, {
  style: 'currency',
  currency: 'COP',
  maximumFractionDigits: 0,
});

function aFecha(valor) {
  return valor instanceof Date ? valor : new Date(valor);
}

function partesFecha(formateador, valor) {
  const mapa = {};
  for (const { type, value } of formateador.formatToParts(aFecha(valor))) {
    mapa[type] = value.replace(/\./g, '');
  }
  return mapa;
}

export function formatearFechaCorta(valor) {
  const { day, month } = partesFecha(fmtFechaCorta, valor);
  return `${day} ${month}`;
}

export function formatearFechaLarga(valor) {
  const { day, month, year } = partesFecha(fmtFechaLarga, valor);
  return `${day} ${month} ${year}`;
}

export function formatearHora(valor) {
  return fmtHora.format(aFecha(valor));
}

export function formatearFechaHora(valor) {
  return `${formatearFechaCorta(valor)} · ${formatearHora(valor)}`;
}

export function formatearPesos(valor) {
  if (valor === null || valor === undefined || valor === '') return '—';
  const numero = Number(valor);
  if (Number.isNaN(numero)) return '—';
  return fmtPesos.format(numero);
}

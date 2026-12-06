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
  if (valor === null || valor === undefined || valor === '') return null;
  let fecha;
  if (valor instanceof Date) {
    fecha = valor;
  } else if (typeof valor === 'string') {
    const texto = valor.trim();
    if (!texto) return null;
    if (/^\d{4}-\d{2}-\d{2}$/.test(texto)) {
      fecha = new Date(`${texto}T12:00:00Z`);
    } else if (/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(texto)) {
      fecha = new Date(`${texto.replace(' ', 'T')}Z`);
    } else {
      fecha = new Date(texto);
    }
  } else {
    fecha = new Date(valor);
  }
  return Number.isNaN(fecha.getTime()) ? null : fecha;
}

function partesFecha(formateador, fecha) {
  const mapa = {};
  for (const { type, value } of formateador.formatToParts(fecha)) {
    mapa[type] = value.replace(/\./g, '');
  }
  return mapa;
}

export function formatearFechaCorta(valor) {
  const fecha = aFecha(valor);
  if (!fecha) return '—';
  const { day, month } = partesFecha(fmtFechaCorta, fecha);
  return `${day} ${month}`;
}

export function formatearFechaLarga(valor) {
  const fecha = aFecha(valor);
  if (!fecha) return '—';
  const { day, month, year } = partesFecha(fmtFechaLarga, fecha);
  return `${day} ${month} ${year}`;
}

export function formatearHora(valor) {
  const fecha = aFecha(valor);
  if (!fecha) return '—';
  return fmtHora.format(fecha);
}

export function formatearFechaHora(valor) {
  const fecha = aFecha(valor);
  if (!fecha) return '—';
  return `${formatearFechaCorta(fecha)} · ${formatearHora(fecha)}`;
}

export function formatearPesos(valor) {
  if (valor === null || valor === undefined || valor === '') return '—';
  const numero = Number(valor);
  if (Number.isNaN(numero)) return '—';
  return fmtPesos.format(numero);
}

const BASE = '/api/v1';
export const EVENTO_NO_AUTORIZADO = 'sgda:no-autorizado';

export class ErrorApi extends Error {
  constructor(estado, cuerpo, { esRed = false } = {}) {
    super(cuerpo?.error?.mensaje ?? 'No se pudo completar la acción');
    this.name = 'ErrorApi';
    this.estado = estado;
    this.esRed = esRed;
    this.codigo = cuerpo?.error?.codigo;
    this.campos = cuerpo?.error?.campos ?? {};
    this.efectos = cuerpo?.error?.efectos ?? cuerpo?.error?.detalles ?? null;
  }
}

export function leerCookie(nombre) {
  const prefijo = `${nombre}=`;
  const encontrada = document.cookie.split('; ').find((c) => c.startsWith(prefijo));
  if (!encontrada) return undefined;
  const valor = encontrada.slice(prefijo.length);
  try {
    return decodeURIComponent(valor);
  } catch {
    return valor;
  }
}

function emitirNoAutorizado() {
  const volver = `${window.location.pathname}${window.location.search}`;
  window.dispatchEvent(new CustomEvent(EVENTO_NO_AUTORIZADO, { detail: { volver } }));
}

async function ejecutarFetch(url, opciones) {
  try {
    return await fetch(url, opciones);
  } catch (err) {
    throw new ErrorApi(
      0,
      {
        error: {
          codigo: 'error_red',
          mensaje: 'No se pudo guardar · tus datos siguen aquí',
        },
      },
      { esRed: true, causa: err }
    );
  }
}

export function extraerNombreDescarga(disposicion = '', nombrePorDefecto = 'archivo') {
  const utf8 = disposicion.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
  if (utf8?.[1]) {
    try {
      return decodeURIComponent(utf8[1].trim().replace(/^"|"$/g, ''));
    } catch {
      return utf8[1].trim();
    }
  }
  const simple = disposicion.match(/filename\s*=\s*"?([^";]+)"?/i);
  return simple?.[1]?.trim() || nombrePorDefecto;
}

export async function api(
  ruta,
  { metodo = 'GET', cuerpo, claveIdempotencia, encabezadosExtra = {} } = {}
) {
  const encabezados = {
    Accept: 'application/json',
    ...encabezadosExtra,
  };
  const esFormData = typeof FormData !== 'undefined' && cuerpo instanceof FormData;

  if (cuerpo !== undefined && !esFormData) {
    encabezados['Content-Type'] = 'application/json';
  }
  if (metodo !== 'GET' && metodo !== 'HEAD') {
    const csrf = leerCookie('sgda_csrf');
    if (csrf) encabezados['X-CSRF-Token'] = csrf;
  }
  if (claveIdempotencia) {
    encabezados['Idempotency-Key'] = claveIdempotencia;
  }

  const respuesta = await ejecutarFetch(`${BASE}${ruta}`, {
    method: metodo,
    headers: encabezados,
    credentials: 'same-origin',
    body: cuerpo === undefined ? undefined : esFormData ? cuerpo : JSON.stringify(cuerpo),
  });

  if (respuesta.status === 401) {
    const datos401 = await respuesta.json().catch(() => null);
    if (ruta !== '/auth/login') {
      emitirNoAutorizado();
    }
    throw new ErrorApi(
      401,
      datos401 ?? { error: { codigo: 'no_autenticado', mensaje: 'Sesión expirada' } }
    );
  }
  if (respuesta.status === 204 || respuesta.status === 304) return null;

  const datos = await respuesta.json().catch(() => null);
  if (!respuesta.ok) throw new ErrorApi(respuesta.status, datos);
  return datos;
}

export function apiSubirArchivo(ruta, formData, opciones = {}) {
  return api(ruta, { ...opciones, metodo: 'POST', cuerpo: formData });
}

export async function apiDescargar(ruta, nombrePorDefecto = 'archivo') {
  const respuesta = await ejecutarFetch(`${BASE}${ruta}`, {
    method: 'GET',
    credentials: 'same-origin',
  });

  if (respuesta.status === 401) {
    const datos401 = await respuesta.json().catch(() => null);
    if (ruta !== '/auth/login') {
      emitirNoAutorizado();
    }
    throw new ErrorApi(
      401,
      datos401 ?? { error: { codigo: 'no_autenticado', mensaje: 'Sesión expirada' } }
    );
  }
  if (!respuesta.ok) {
    const datos = await respuesta.json().catch(() => null);
    throw new ErrorApi(respuesta.status, datos);
  }

  const disposicion = respuesta.headers.get('Content-Disposition') ?? '';
  const nombre = extraerNombreDescarga(disposicion, nombrePorDefecto);

  const blob = await respuesta.blob();
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement('a');
  enlace.href = url;
  enlace.download = nombre;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  URL.revokeObjectURL(url);
  return nombre;
}

/**
 * `GET …/exportar` [API 1.8]: maneja 200 (descarga directa) y 202 (trabajo asíncrono).
 */
export async function apiExportar(ruta, nombrePorDefecto = 'exportacion') {
  const respuesta = await ejecutarFetch(`${BASE}${ruta}`, {
    method: 'GET',
    credentials: 'same-origin',
  });

  if (respuesta.status === 401) {
    const datos401 = await respuesta.json().catch(() => null);
    if (ruta !== '/auth/login') {
      emitirNoAutorizado();
    }
    throw new ErrorApi(
      401,
      datos401 ?? { error: { codigo: 'no_autenticado', mensaje: 'Sesión expirada' } }
    );
  }
  if (!respuesta.ok) {
    const datos = await respuesta.json().catch(() => null);
    throw new ErrorApi(respuesta.status, datos);
  }
  if (respuesta.status === 202) {
    const cuerpo = await respuesta.json();
    return { tipo: 'trabajo', trabajoId: cuerpo?.trabajo?.id };
  }

  const disposicion = respuesta.headers.get('Content-Disposition') ?? '';
  const nombre = extraerNombreDescarga(disposicion, nombrePorDefecto);
  const blob = await respuesta.blob();
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement('a');
  enlace.href = url;
  enlace.download = nombre;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  URL.revokeObjectURL(url);
  return { tipo: 'descargado', nombre };
}

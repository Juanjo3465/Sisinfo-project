const BASE = '/api/v1';
export const EVENTO_NO_AUTORIZADO = 'sgda:no-autorizado';

export class ErrorApi extends Error {
  constructor(estado, cuerpo) {
    super(cuerpo?.error?.mensaje ?? 'No se pudo completar la acción');
    this.name = 'ErrorApi';
    this.estado = estado;
    this.codigo = cuerpo?.error?.codigo;
    this.campos = cuerpo?.error?.campos ?? {};
    this.efectos = cuerpo?.error?.efectos ?? cuerpo?.error?.detalles ?? null;
  }
}

export function leerCookie(nombre) {
  return document.cookie
    .split('; ')
    .find((c) => c.startsWith(`${nombre}=`))
    ?.split('=')[1];
}

function emitirNoAutorizado() {
  const volver = `${window.location.pathname}${window.location.search}`;
  window.dispatchEvent(new CustomEvent(EVENTO_NO_AUTORIZADO, { detail: { volver } }));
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

  const respuesta = await fetch(`${BASE}${ruta}`, {
    method: metodo,
    headers: encabezados,
    credentials: 'same-origin',
    body: cuerpo === undefined ? undefined : esFormData ? cuerpo : JSON.stringify(cuerpo),
  });

  if (respuesta.status === 401) {
    emitirNoAutorizado();
    throw new ErrorApi(401, { error: { codigo: 'no_autenticado', mensaje: 'Sesión expirada' } });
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
  const respuesta = await fetch(`${BASE}${ruta}`, {
    method: 'GET',
    credentials: 'same-origin',
  });

  if (respuesta.status === 401) {
    emitirNoAutorizado();
    throw new ErrorApi(401, { error: { codigo: 'no_autenticado', mensaje: 'Sesión expirada' } });
  }
  if (!respuesta.ok) {
    const datos = await respuesta.json().catch(() => null);
    throw new ErrorApi(respuesta.status, datos);
  }

  const disposicion = respuesta.headers.get('Content-Disposition') ?? '';
  const coincidencia = disposicion.match(/filename="?([^";]+)"?/i);
  const nombre = coincidencia?.[1] ?? nombrePorDefecto;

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

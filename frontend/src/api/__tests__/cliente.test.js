import { describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import { servidor } from '../../pruebas/servidor.js';
import {
  api,
  apiDescargar,
  apiSubirArchivo,
  ErrorApi,
  EVENTO_NO_AUTORIZADO,
  extraerNombreDescarga,
  leerCookie,
} from '../cliente.js';

describe('Cliente de la API (T6)', () => {
  it('envía X-CSRF-Token solo en métodos distintos de GET', async () => {
    document.cookie = 'sgda_csrf=token-123';
    let csrfGet = null;
    let csrfPost = null;

    servidor.use(
      http.get('/api/v1/prueba-csrf', ({ request }) => {
        csrfGet = request.headers.get('X-CSRF-Token');
        return HttpResponse.json({ ok: true });
      }),
      http.post('/api/v1/prueba-csrf', ({ request }) => {
        csrfPost = request.headers.get('X-CSRF-Token');
        return HttpResponse.json({ ok: true });
      })
    );

    await api('/prueba-csrf');
    await api('/prueba-csrf', { metodo: 'POST', cuerpo: { a: 1 } });

    expect(csrfGet).toBeNull();
    expect(csrfPost).toBe('token-123');
  });

  it('envía Idempotency-Key solo si se pasa', async () => {
    const llaves = [];
    servidor.use(
      http.post('/api/v1/idemp', ({ request }) => {
        llaves.push(request.headers.get('Idempotency-Key'));
        return HttpResponse.json({ ok: true });
      })
    );

    await api('/idemp', { metodo: 'POST', cuerpo: {} });
    await api('/idemp', { metodo: 'POST', cuerpo: {}, claveIdempotencia: 'clave-1' });

    expect(llaves).toEqual([null, 'clave-1']);
  });

  it('emite evento 401 con ruta volver, conserva campos en 400 y mensaje en 409', async () => {
    const receptor = vi.fn();
    window.addEventListener(EVENTO_NO_AUTORIZADO, receptor);

    servidor.use(
      http.get('/api/v1/privado', () => new HttpResponse(null, { status: 401 })),
      http.post('/api/v1/validar', () =>
        HttpResponse.json(
          {
            error: { codigo: 'datos_invalidos', mensaje: 'Revisa', campos: { cama: 'Requerida' } },
          },
          { status: 400 }
        )
      ),
      http.post('/api/v1/conflicto', () =>
        HttpResponse.json(
          { error: { codigo: 'ya_cerrado', mensaje: 'Cerrado por M. López a las 11:00' } },
          { status: 409 }
        )
      ),
      http.get('/api/v1/sin-cambios', () => new HttpResponse(null, { status: 304 }))
    );

    await expect(api('/privado')).rejects.toBeInstanceOf(ErrorApi);
    expect(receptor).toHaveBeenCalledTimes(1);
    window.removeEventListener(EVENTO_NO_AUTORIZADO, receptor);

    await expect(api('/validar', { metodo: 'POST', cuerpo: {} })).rejects.toMatchObject({
      estado: 400,
      campos: { cama: 'Requerida' },
    });

    await expect(api('/conflicto', { metodo: 'POST', cuerpo: {} })).rejects.toMatchObject({
      estado: 409,
      message: 'Cerrado por M. López a las 11:00',
    });

    expect(await api('/sin-cambios')).toBeNull();
  });

  it('leerCookie decodifica valores con "=" y apiSubirArchivo / apiDescargar / error de red funcionan', async () => {
    document.cookie = 'sgda_csrf=abc%3D123%3D';
    expect(leerCookie('sgda_csrf')).toBe('abc=123=');

    expect(
      extraerNombreDescarga("attachment; filename*=UTF-8''programaci%C3%B3n%20hoy.xlsx", 'def.xlsx')
    ).toBe('programación hoy.xlsx');

    let tipoContenido = null;
    servidor.use(
      http.post('/api/v1/cargas', ({ request }) => {
        tipoContenido = request.headers.get('Content-Type');
        return HttpResponse.json({ id: 'carga-1' }, { status: 202 });
      }),
      http.get(
        '/api/v1/exportar',
        () =>
          new HttpResponse('contenido', {
            status: 200,
            headers: { 'Content-Disposition': "attachment; filename*=UTF-8''reporte%20final.csv" },
          })
      ),
      http.get('/api/v1/caido', () => HttpResponse.error())
    );

    const fd = new FormData();
    fd.append('archivo', new Blob(['hola']), 'prueba.xls');
    const resSubida = await apiSubirArchivo('/cargas', fd);
    expect(resSubida.id).toBe('carga-1');
    expect(tipoContenido).toContain('multipart/form-data');

    const origCreate = URL.createObjectURL;
    const origRevoke = URL.revokeObjectURL;
    URL.createObjectURL = vi.fn(() => 'blob:mock');
    URL.revokeObjectURL = vi.fn();
    const nombreDescargado = await apiDescargar('/exportar');
    expect(nombreDescargado).toBe('reporte final.csv');
    URL.createObjectURL = origCreate;
    URL.revokeObjectURL = origRevoke;

    await expect(api('/caido')).rejects.toMatchObject({
      estado: 0,
      esRed: true,
      codigo: 'error_red',
      message: 'No se pudo guardar · tus datos siguen aquí',
    });
  });
});

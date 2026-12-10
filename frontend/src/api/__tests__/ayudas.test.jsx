import { describe, expect, it, vi } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { http, HttpResponse } from 'msw';
import { servidor } from '../../pruebas/servidor.js';
import { ErrorApi } from '../cliente.js';
import {
  erroresDeCampo,
  useAccionConConfirmacion,
  useClaveIdempotencia,
  useTrabajo,
} from '../ayudas.js';

function crearWrapper() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return function Wrapper({ children }) {
    return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
  };
}

describe('Ayudas de API (T6)', () => {
  it('useClaveIdempotencia mantiene la clave en reintentos y cambia al renovar', () => {
    const { result, rerender } = renderHook(() => useClaveIdempotencia());
    const inicial = result.current.clave;
    rerender();
    expect(result.current.clave).toBe(inicial);

    act(() => {
      result.current.renovar();
    });
    expect(result.current.clave).not.toBe(inicial);
  });

  it('useTrabajo deja de consultar cuando el estado es terminado o fallido', async () => {
    let llamadas = 0;
    servidor.use(
      http.get('/api/v1/trabajos/tr-1', () => {
        llamadas += 1;
        return HttpResponse.json({
          id: 'tr-1',
          estado: llamadas >= 2 ? 'terminado' : 'en_proceso',
          avance: 'Procesando...',
        });
      })
    );

    const { result } = renderHook(() => useTrabajo('tr-1', { intervaloMs: 30 }), {
      wrapper: crearWrapper(),
    });

    await waitFor(() => expect(result.current.data?.estado).toBe('terminado'));
    const conteoAlTerminar = llamadas;
    await new Promise((r) => setTimeout(r, 100));
    expect(llamadas).toBe(conteoAlTerminar);
  });

  it('useAccionConConfirmacion conserva clave y confirmación tras fallo y limpia al tener éxito', async () => {
    const claves = [];
    let intentosConfirmar = 0;
    const ejecutar = vi.fn(async (_datos, { claveIdempotencia, confirmar }) => {
      claves.push(claveIdempotencia);
      if (!confirmar) {
        throw new ErrorApi(409, {
          error: { codigo: 'requiere_confirmacion', mensaje: '¿Confirmar?' },
        });
      }
      intentosConfirmar += 1;
      if (intentosConfirmar === 1) {
        throw new ErrorApi(503, {
          error: { codigo: 'servicio_no_disponible', mensaje: 'Reintenta' },
        });
      }
      return { ok: true };
    });

    const { result } = renderHook(() => useAccionConConfirmacion(ejecutar));

    await act(async () => {
      await result.current.lanzar({ id: 1 });
    });
    expect(result.current.confirmacionPendiente).toEqual({
      mensaje: '¿Confirmar?',
      efectos: null,
    });

    await act(async () => {
      await expect(result.current.confirmar()).rejects.toMatchObject({ estado: 503 });
    });
    expect(claves[0]).toBe(claves[1]);
    expect(result.current.confirmacionPendiente).not.toBeNull();

    await act(async () => {
      await expect(result.current.confirmar()).resolves.toEqual({ ok: true });
    });
    expect(claves[0]).toBe(claves[2]);
    expect(result.current.confirmacionPendiente).toBeNull();
  });

  it('useAccionConConfirmacion fusiona los datos extra de confirmar(extra) sobre el último argumento (H-e/D6)', async () => {
    let datosConfirmados = null;
    const ejecutar = vi.fn(async (datos, { confirmar }) => {
      if (!confirmar) {
        throw new ErrorApi(409, { error: { codigo: 'requiere_confirmacion', mensaje: '¿?' } });
      }
      datosConfirmados = datos;
      return { ok: true };
    });

    const { result } = renderHook(() => useAccionConConfirmacion(ejecutar));
    await act(async () => {
      await result.current.lanzar({ id: 1, cantidad: 2 });
    });
    await act(async () => {
      await result.current.confirmar({ justificacion: 'La dieta ya se envió' });
    });
    expect(datosConfirmados).toEqual({ id: 1, cantidad: 2, justificacion: 'La dieta ya se envió' });
  });

  it('useAccionConConfirmacion fusiona también un objeto sin prototipo (Object.create(null))', async () => {
    let datosConfirmados = null;
    const ejecutar = vi.fn(async (datos, { confirmar }) => {
      if (!confirmar) {
        throw new ErrorApi(409, { error: { codigo: 'requiere_confirmacion', mensaje: '¿?' } });
      }
      datosConfirmados = datos;
      return { ok: true };
    });

    const { result } = renderHook(() => useAccionConConfirmacion(ejecutar));
    await act(async () => {
      await result.current.lanzar({ id: 1 });
    });
    const extra = Object.create(null);
    extra.justificacion = 'sin prototipo';
    await act(async () => {
      await result.current.confirmar(extra);
    });
    expect(datosConfirmados).toEqual({ id: 1, justificacion: 'sin prototipo' });
  });

  it('useAccionConConfirmacion ignora un evento pasado a confirmar (no lo fusiona en el cuerpo)', async () => {
    let datosConfirmados = null;
    const ejecutar = vi.fn(async (datos, { confirmar }) => {
      if (!confirmar) {
        throw new ErrorApi(409, { error: { codigo: 'requiere_confirmacion', mensaje: '¿?' } });
      }
      datosConfirmados = datos;
      return { ok: true };
    });

    const { result } = renderHook(() => useAccionConConfirmacion(ejecutar));
    await act(async () => {
      await result.current.lanzar({ id: 1 });
    });
    // onClick entregaría un SyntheticEvent: no debe mezclarse en el cuerpo.
    const eventoFalso = new Event('click');
    await act(async () => {
      await result.current.confirmar(eventoFalso);
    });
    expect(datosConfirmados).toEqual({ id: 1 });
  });

  it('erroresDeCampo enfoca el primer campo con error', () => {
    const focus = vi.fn();
    const res = erroresDeCampo(
      new ErrorApi(400, {
        error: { codigo: 'datos_invalidos', mensaje: 'Revisa', campos: { cama: 'Requerida' } },
      }),
      { cama: { current: { focus } } }
    );
    expect(focus).toHaveBeenCalledTimes(1);
    expect(res.campos).toEqual({ cama: 'Requerida' });
  });
});

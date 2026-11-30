import { describe, expect, it } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { http, HttpResponse } from 'msw';
import { servidor } from '../../pruebas/servidor.js';
import { useClaveIdempotencia, useTrabajo } from '../ayudas.js';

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
});

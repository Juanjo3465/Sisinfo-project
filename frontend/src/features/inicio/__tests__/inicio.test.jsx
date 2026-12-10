import { describe, expect, it } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import { servidor } from '../../../pruebas/servidor.js';
import { Campana, PanelDeInicio, useAvisos } from '../index.js';

function renderizar(ui) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe('Inicio: Campana y PanelDeInicio (T11)', () => {
  it('Campana cuenta avisos nuevos, los marca vistos al abrir y se oculta en admin_ti', async () => {
    const usuario = userEvent.setup();
    const { rerender } = renderizar(<Campana rolBase="nutricion" />);

    const btn = await screen.findByRole('button', { name: /Avisos \(1 nuevos\)/i });
    await usuario.click(btn);

    expect(screen.getByRole('dialog', { name: 'Avisos' })).toBeInTheDocument();
    expect(screen.getByText(/Cama 405 · Almuerzo/i)).toBeInTheDocument();

    await usuario.click(screen.getByRole('button', { name: 'Cerrar' }));
    expect(screen.getByRole('button', { name: 'Avisos' })).toBeInTheDocument();

    rerender(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <Campana rolBase="admin_ti" />
        </MemoryRouter>
      </QueryClientProvider>
    );
    expect(screen.queryByRole('button', { name: /Avisos/i })).not.toBeInTheDocument();
  });

  it('H-7: Campana avisa cuando el feed viene incompleto', async () => {
    const usuario = userEvent.setup();
    servidor.use(
      http.get('/api/v1/notificaciones', () =>
        HttpResponse.json({ marca: '2026-12-09T12:00:00Z', elementos: [], incompleto: true })
      )
    );
    renderizar(<Campana rolBase="nutricion" />);
    await usuario.click(await screen.findByRole('button', { name: /Avisos/i }));
    expect(await screen.findByText(/no se pudieron cargar/i)).toBeInTheDocument();
  });

  it('PanelDeInicio arma las tarjetas indicador desde GET /panel', async () => {
    renderizar(<PanelDeInicio />);
    await waitFor(() => expect(screen.getByText('Almuerzo')).toBeInTheDocument());
    expect(screen.getByText('3')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ver inconsistencias' })).toHaveAttribute(
      'href',
      '/nutricion/programacion/inconsistencias?franja=12'
    );
  });

  it('useAvisos conserva avisos ante 304 y acumula incrementales con ?desde=', async () => {
    let paso = 0;
    servidor.use(
      http.get('/api/v1/notificaciones', () => {
        paso += 1;
        if (paso === 1) {
          return HttpResponse.json({
            marca: '2026-11-30T12:00:00-05:00',
            elementos: [
              { tipo: 'novedad', id: 'n-1', texto: 'Aviso 1', en: '2026-11-30T12:00:00-05:00' },
            ],
          });
        }
        if (paso === 2) {
          return new HttpResponse(null, { status: 304 });
        }
        return HttpResponse.json({
          marca: '2026-11-30T12:05:00-05:00',
          elementos: [
            { tipo: 'novedad', id: 'n-2', texto: 'Aviso 2', en: '2026-11-30T12:05:00-05:00' },
          ],
        });
      })
    );

    function ListaPrueba() {
      const { elementos, refetch } = useAvisos({ intervaloMs: false });
      return (
        <div>
          <button type="button" onClick={() => refetch()}>
            Refrescar
          </button>
          {elementos.map((e) => (
            <span key={e.id}>{e.texto}</span>
          ))}
        </div>
      );
    }

    const usuario = userEvent.setup();
    renderizar(<ListaPrueba />);

    await waitFor(() => expect(screen.getByText('Aviso 1')).toBeInTheDocument());

    await usuario.click(screen.getByRole('button', { name: 'Refrescar' }));
    await waitFor(() => expect(paso).toBe(2));
    expect(screen.getByText('Aviso 1')).toBeInTheDocument();

    await usuario.click(screen.getByRole('button', { name: 'Refrescar' }));
    await waitFor(() => expect(screen.getByText('Aviso 2')).toBeInTheDocument());
    expect(screen.getByText('Aviso 1')).toBeInTheDocument();
  });

  it('F-7: useAvisos sondea con solapamiento (desde = marca − 30s) para no perder avisos', async () => {
    let desdeVisto = null;
    let paso = 0;
    servidor.use(
      http.get('/api/v1/notificaciones', ({ request }) => {
        const url = new URL(request.url);
        const desde = url.searchParams.get('desde');
        paso += 1;
        if (desde !== null) desdeVisto = desde;
        if (paso === 1) {
          return HttpResponse.json({
            marca: '2026-11-30T12:00:30.000Z',
            elementos: [
              { tipo: 'novedad', id: 'n-1', texto: 'Aviso 1', en: '2026-11-30T12:00:30.000Z' },
            ],
          });
        }
        return HttpResponse.json({ marca: '2026-11-30T12:00:30.000Z', elementos: [] });
      })
    );

    function ListaPrueba() {
      const { elementos, refetch } = useAvisos({ intervaloMs: false });
      return (
        <div>
          <button type="button" onClick={() => refetch()}>
            Refrescar
          </button>
          {elementos.map((e) => (
            <span key={e.id}>{e.texto}</span>
          ))}
        </div>
      );
    }

    const usuario = userEvent.setup();
    renderizar(<ListaPrueba />);
    await waitFor(() => expect(screen.getByText('Aviso 1')).toBeInTheDocument());

    await usuario.click(screen.getByRole('button', { name: 'Refrescar' }));
    await waitFor(() => expect(desdeVisto).not.toBeNull());
    // La marca más reciente es 12:00:30Z; el sondeo pide desde 30s antes (12:00:00Z).
    expect(desdeVisto).toBe('2026-11-30T12:00:00.000Z');
  });

  it('F-6: «Ver más» pide la página anterior con ?antes= y la agrega', async () => {
    let antesVisto = null;
    servidor.use(
      http.get('/api/v1/notificaciones', ({ request }) => {
        const url = new URL(request.url);
        const antes = url.searchParams.get('antes');
        if (antes !== null) {
          antesVisto = antes;
          return HttpResponse.json({
            marca: '2026-11-30T12:05:00.000Z',
            elementos: [
              {
                tipo: 'novedad',
                id: 'viejo-1',
                texto: 'Aviso viejo',
                en: '2026-11-30T11:50:00.000Z',
              },
            ],
            siguiente: null,
          });
        }
        return HttpResponse.json({
          marca: '2026-11-30T12:05:00.000Z',
          elementos: [
            {
              tipo: 'novedad',
              id: 'nuevo-1',
              texto: 'Aviso nuevo',
              en: '2026-11-30T12:05:00.000Z',
            },
          ],
          siguiente: '2026-11-30T12:05:00.000Z',
        });
      })
    );

    function ListaPrueba() {
      const { elementos, hayMas, cargarMas } = useAvisos({ intervaloMs: false });
      return (
        <div>
          {hayMas ? (
            <button type="button" onClick={() => cargarMas()}>
              Ver más
            </button>
          ) : null}
          {elementos.map((e) => (
            <span key={e.id}>{e.texto}</span>
          ))}
        </div>
      );
    }

    const usuario = userEvent.setup();
    renderizar(<ListaPrueba />);
    await waitFor(() => expect(screen.getByText('Aviso nuevo')).toBeInTheDocument());

    await usuario.click(await screen.findByRole('button', { name: 'Ver más' }));
    await waitFor(() => expect(screen.getByText('Aviso viejo')).toBeInTheDocument());
    expect(antesVisto).toBe('2026-11-30T12:05:00.000Z');
    // Sin más páginas (siguiente=null), el botón desaparece.
    await waitFor(() =>
      expect(screen.queryByRole('button', { name: 'Ver más' })).not.toBeInTheDocument()
    );
  });
});

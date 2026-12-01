import { useRef } from 'react';
import { describe, expect, it } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import { servidor } from '../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../pruebas/manejadores.js';
import { useAtajosPantalla } from '../../components/layout/useAtajosPantalla.js';
import {
  guardarFiltrosVista,
  leerPreferencias,
  restablecerFiltrosVista,
} from '../../preferencias.js';
import { PaginaComponentes } from '../../rutas/PaginaComponentes.jsx';
import { RutasSgda } from '../../rutas/RutasSgda.jsx';

function DemoAtajo() {
  const refBuscador = useRef(null);
  useAtajosPantalla({ refBuscador });
  return <input ref={refBuscador} aria-label="Buscar cama" type="search" />;
}

describe('Accesibilidad, atajos y preferencias (T12)', () => {
  it('/_componentes cumple estructura semántica, encabezados y etiquetas en inputs', () => {
    const { container } = render(
      <MemoryRouter>
        <PaginaComponentes />
      </MemoryRouter>
    );

    expect(screen.getByRole('banner')).toBeInTheDocument();
    expect(screen.getByRole('main')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument();

    const inputs = container.querySelectorAll('input:not([type="file"])');
    for (const input of inputs) {
      expect(input).toHaveAccessibleName();
    }
  });

  it('el esqueleto de cada uno de los 6 roles tiene main, banner y h1 único', async () => {
    for (const [rol, usuario] of Object.entries(USUARIOS_SEMILLA)) {
      servidor.use(http.get('/api/v1/auth/me', () => HttpResponse.json(usuario)));
      const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });

      const { unmount } = render(
        <QueryClientProvider client={qc}>
          <MemoryRouter initialEntries={[usuario.pantalla_inicio]}>
            <RutasSgda />
          </MemoryRouter>
        </QueryClientProvider>
      );

      await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument());
      expect(screen.getByRole('banner'), `Falta banner en ${rol}`).toBeInTheDocument();
      expect(screen.getByRole('main'), `Falta main en ${rol}`).toBeInTheDocument();
      unmount();
    }
  });

  it('atajo "/" enfoca el buscador y preferencias guarda/restablece filtros sin datos personales', async () => {
    const usuario = userEvent.setup();
    render(<DemoAtajo />);

    await usuario.keyboard('/');
    expect(screen.getByRole('searchbox', { name: 'Buscar cama' })).toHaveFocus();

    guardarFiltrosVista('programacion', { franja: 'almuerzo' });
    expect(leerPreferencias().filtrosPorVista.programacion).toEqual({ franja: 'almuerzo' });

    restablecerFiltrosVista('programacion');
    expect(leerPreferencias().filtrosPorVista.programacion).toBeUndefined();
  });
});

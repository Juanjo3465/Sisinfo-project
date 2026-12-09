import { useRef, useState } from 'react';
import axe from 'axe-core';
import { describe, expect, it, vi } from 'vitest';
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
import { ProveedorDialogos, ProveedorNotificaciones } from '../../components/ui/index.js';
import { RutasSgda } from '../../rutas/RutasSgda.jsx';

async function auditarAxe(contenedor) {
  const resultado = await axe.run(contenedor, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    rules: { 'color-contrast': { enabled: false } },
  });
  expect(resultado.violations).toEqual([]);
}

function DemoAtajo({ alAbrirFila }) {
  const refBuscador = useRef(null);
  const [indiceActivo, setIndiceActivo] = useState(-1);
  useAtajosPantalla({
    refBuscador,
    cantidadFilas: 3,
    indiceActivo,
    alNavegarFila: setIndiceActivo,
    alAbrirFila,
  });
  return (
    <div>
      <input ref={refBuscador} aria-label="Buscar cama" type="search" />
      <span data-testid="fila-activa">{indiceActivo}</span>
    </div>
  );
}

describe('Accesibilidad, atajos y preferencias (T12)', () => {
  it('/_componentes pasa auditoría axe WCAG A/AA y tiene etiquetas en todos los inputs', async () => {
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

    await auditarAxe(container);
  });

  it('el esqueleto de cada uno de los 6 roles pasa auditoría axe y tiene main, banner y h1', async () => {
    for (const [rol, usuario] of Object.entries(USUARIOS_SEMILLA)) {
      servidor.use(http.get('/api/v1/auth/me', () => HttpResponse.json(usuario)));
      const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });

      const { container, unmount } = render(
        <QueryClientProvider client={qc}>
          <ProveedorNotificaciones>
            <ProveedorDialogos>
              <MemoryRouter initialEntries={[usuario.pantalla_inicio]}>
                <RutasSgda />
              </MemoryRouter>
            </ProveedorDialogos>
          </ProveedorNotificaciones>
        </QueryClientProvider>
      );

      await waitFor(() => expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument());
      expect(screen.getByRole('banner'), `Falta banner en ${rol}`).toBeInTheDocument();
      expect(screen.getByRole('main'), `Falta main en ${rol}`).toBeInTheDocument();
      await auditarAxe(container);
      unmount();
    }
  });

  it('atajos "/", ↑/↓ y Enter funcionan y preferencias guarda/restablece filtros', async () => {
    const usuario = userEvent.setup();
    const alAbrirFila = vi.fn();
    render(<DemoAtajo alAbrirFila={alAbrirFila} />);

    await usuario.keyboard('{ArrowDown}');
    expect(screen.getByTestId('fila-activa')).toHaveTextContent('0');
    await usuario.keyboard('{Enter}');
    expect(alAbrirFila).toHaveBeenCalledWith(0);

    await usuario.keyboard('/');
    expect(screen.getByRole('searchbox', { name: 'Buscar cama' })).toHaveFocus();
    guardarFiltrosVista('programacion', { franja: 'almuerzo' });
    expect(leerPreferencias().filtrosPorVista.programacion).toEqual({ franja: 'almuerzo' });

    restablecerFiltrosVista('programacion');
    expect(leerPreferencias().filtrosPorVista.programacion).toBeUndefined();
  });
});

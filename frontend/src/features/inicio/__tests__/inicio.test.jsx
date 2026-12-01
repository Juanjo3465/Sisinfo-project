import { describe, expect, it } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { Campana, PanelDeInicio } from '../index.js';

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

  it('PanelDeInicio arma las tarjetas indicador desde GET /panel', async () => {
    renderizar(<PanelDeInicio />);
    await waitFor(() => expect(screen.getByText('Almuerzo')).toBeInTheDocument());
    expect(screen.getByText('3')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ver inconsistencias' })).toHaveAttribute(
      'href',
      '/nutricion/programacion/inconsistencias?franja=12'
    );
  });
});

import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { PanelAyuda } from '../PanelAyuda/PanelAyuda.jsx';

describe('Panel de Ayuda (T10)', () => {
  it('muestra las tres secciones en Nutrición y pone primero la guía de la pantalla actual', () => {
    render(
      <MemoryRouter>
        <PanelAyuda
          abierto
          rolBase="nutricion"
          rutaActual="/nutricion/peticiones"
          alCerrar={() => {}}
        />
      </MemoryRouter>
    );

    expect(screen.getByRole('heading', { name: 'Guías de tus tareas' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Qué significa cada estado' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Atajos de teclado' })).toBeInTheDocument();
    expect(screen.getByText(/Buscar/i)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Soporte' })).toBeInTheDocument();
    expect(screen.getByText(/extensión 2200/i)).toBeInTheDocument();

    const guias = screen.getAllByRole('heading', { level: 3 });
    expect(guias[0]).toHaveTextContent('Registrar una petición extra');
  });

  it('oculta Qué significa cada estado en Docencia y Administración TI', () => {
    const { rerender } = render(
      <MemoryRouter>
        <PanelAyuda
          abierto
          rolBase="docencia"
          rutaActual="/docencia/convenios"
          alCerrar={() => {}}
        />
      </MemoryRouter>
    );
    expect(
      screen.queryByRole('heading', { name: 'Qué significa cada estado' })
    ).not.toBeInTheDocument();

    rerender(
      <MemoryRouter>
        <PanelAyuda abierto rolBase="admin_ti" rutaActual="/admin/usuarios" alCerrar={() => {}} />
      </MemoryRouter>
    );
    expect(
      screen.queryByRole('heading', { name: 'Qué significa cada estado' })
    ).not.toBeInTheDocument();
  });

  it('se cierra con Cerrar y con Esc', async () => {
    const usuario = userEvent.setup();
    const alCerrar = vi.fn();
    render(
      <MemoryRouter>
        <PanelAyuda abierto rolBase="contratista" alCerrar={alCerrar} />
      </MemoryRouter>
    );

    await usuario.click(screen.getByRole('button', { name: 'Cerrar' }));
    expect(alCerrar).toHaveBeenCalledTimes(1);

    await usuario.keyboard('{Escape}');
    expect(alCerrar).toHaveBeenCalledTimes(2);
  });
});

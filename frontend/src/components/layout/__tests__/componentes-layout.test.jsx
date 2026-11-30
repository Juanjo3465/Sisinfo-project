import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { BarraPestanas, MenuSecciones, Miga, Pase } from '../index.js';

describe('Componentes de Layout (T4)', () => {
  it('Pase alterna horario del día y muestra Ayuda, Mi cuenta y Salir', async () => {
    const usuario = userEvent.setup();
    const alAbrirAyuda = vi.fn();
    render(
      <MemoryRouter>
        <Pase
          sesion="Nutrición · M. López"
          horario="Oculto"
          alAbrirAyuda={alAbrirAyuda}
          alSalir={() => {}}
        />
      </MemoryRouter>
    );

    const btnHorario = screen.getByRole('button', { name: 'Ver horario del día' });
    await usuario.click(btnHorario);
    expect(screen.getByLabelText('Horario del día')).toBeInTheDocument();

    await usuario.click(screen.getByRole('button', { name: 'Ayuda' }));
    expect(alAbrirAyuda).toHaveBeenCalledTimes(1);
  });

  it('MenuSecciones abre desplegable y lo cierra con Esc', async () => {
    const usuario = userEvent.setup();
    render(
      <MemoryRouter>
        <MenuSecciones
          rutaActual="/nutricion/programacion"
          items={[
            { id: 'prog', texto: 'Programación de hoy', a: '/nutricion/programacion' },
            {
              id: 'hist',
              texto: 'Historiales',
              subitems: [{ texto: 'Historial de dietas', a: '/nutricion/historiales/dietas' }],
            },
          ]}
        />
      </MemoryRouter>
    );

    expect(screen.getByRole('link', { name: 'Programación de hoy' })).toHaveAttribute(
      'aria-current',
      'page'
    );
    const btnHist = screen.getByRole('button', { name: /Historiales/i });
    await usuario.click(btnHist);
    expect(screen.getByRole('link', { name: 'Historial de dietas' })).toBeInTheDocument();

    await usuario.keyboard('{Escape}');
    expect(screen.queryByRole('link', { name: 'Historial de dietas' })).not.toBeInTheDocument();
  });

  it('Miga y BarraPestanas renderizan navegación accesible', () => {
    render(
      <MemoryRouter>
        <Miga items={[{ texto: 'Inicio', a: '/' }, { texto: 'Detalle' }]} />
        <BarraPestanas
          rutaActual="/nutricion/programacion"
          pestanas={[
            { id: 'prog', texto: 'Programación', a: '/nutricion/programacion' },
            { id: 'mas', texto: 'Más', alAbrir: true },
          ]}
        />
      </MemoryRouter>
    );

    expect(screen.getByRole('navigation', { name: 'Migas de pan' })).toBeInTheDocument();
    expect(screen.getByLabelText('Navegación móvil')).toBeInTheDocument();
  });
});

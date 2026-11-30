import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { MENUS_POR_ROL, obtenerMenuRol } from '../../../rutas/menus.js';
import { Pantalla } from '../index.js';

describe('Estructura de pantalla y menús por rol (T5)', () => {
  it('define los 6 roles exactos y filtra ítems con permiso', () => {
    expect(Object.keys(MENUS_POR_ROL)).toEqual([
      'nutricion',
      'enfermeria',
      'contratista',
      'hoteleria',
      'docencia',
      'admin_ti',
    ]);

    const sinPermiso = obtenerMenuRol('nutricion', () => false);
    expect(sinPermiso.secciones.some((s) => s.id === 'configuracion')).toBe(false);

    const conPermiso = obtenerMenuRol('nutricion', (p) => p === 'programacion.configurar');
    expect(conPermiso.secciones.some((s) => s.id === 'configuracion')).toBe(true);
  });

  it('Pantalla arma cabecera, menú, migas, titular y panel de Ayuda', async () => {
    const usuario = userEvent.setup();
    const menu = obtenerMenuRol('hoteleria');

    render(
      <MemoryRouter>
        <Pantalla
          sesion="Hotelería · C. Gómez"
          menu={menu}
          rutaActual="/hoteleria/periodo"
          horario="NoAplica"
          migas={[{ texto: 'Inicio', a: '/hoteleria/periodo' }, { texto: 'Periodo actual' }]}
          titulo="Periodo actual"
          subtitulo="1 al 30 nov 2026"
          accionPrimaria={{ texto: 'Cerrar periodo', alHacerClic: () => {} }}
        >
          <p>Contenido principal</p>
        </Pantalla>
      </MemoryRouter>
    );

    expect(screen.getByRole('heading', { name: 'Periodo actual' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Cerrar periodo' })).toBeInTheDocument();

    await usuario.click(screen.getByRole('button', { name: 'Ayuda' }));
    expect(screen.getByRole('dialog', { name: 'Ayuda' })).toBeInTheDocument();

    await usuario.keyboard('{Escape}');
    expect(screen.queryByRole('dialog', { name: 'Ayuda' })).not.toBeInTheDocument();
  });
});

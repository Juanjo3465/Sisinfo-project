import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { screen, within } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { renderizarConRouter } from '../../../pruebas/renderizarConRouter.jsx';
import { obtenerMenuRol } from '../../../rutas/menus.js';
import { ContingenciaEnviosPage } from '../ContingenciaEnviosPage.jsx';

/** Auditoría axe a una anchura dada (mismo criterio que P4: 1440 px escritorio, 390 px móvil). */
async function auditarAxe(contenedor, ancho) {
  window.innerWidth = ancho;
  const resultado = await axe.run(contenedor, { rules: { 'color-contrast': { enabled: false } } });
  expect(resultado.violations).toEqual([]);
}

const USUARIO = {
  id: 7,
  usuario: 'jrios.ext',
  nombre: 'Julián Ríos',
  rol: 'contratista',
  permisos: ['cargas.contingencia_envios', 'envios.consultar'],
};

beforeEach(() => {
  servidor.use(
    http.get('/api/v1/auth/me', () => HttpResponse.json(USUARIO)),
    http.get('/api/v1/notificaciones', () =>
      HttpResponse.json({ marca: '2026-12-09T12:00:00Z', elementos: [] })
    ),
    http.get('/api/v1/franjas', () => HttpResponse.json({ elementos: [] }))
  );
});

afterEach(() => servidor.resetHandlers());

function renderizar() {
  const propsPantalla = {
    sesion: `contratista · ${USUARIO.nombre}`,
    rolBase: 'contratista',
    menu: obtenerMenuRol('contratista', () => true),
    rutaActual: '/contratista/contingencia',
  };
  return renderizarConRouter(<ContingenciaEnviosPage propsPantalla={propsPantalla} />, {
    rutaInicial: '/contratista/contingencia',
  });
}

describe('Contingencia de envíos PC-02 (P5 T4b)', () => {
  it('ofrece solo el formato de envíos (PC-02), no los de Hotelería', async () => {
    const { container } = renderizar();

    expect(
      await screen.findByRole('heading', { name: 'Contingencia de envíos' })
    ).toBeInTheDocument();
    const selector = container.querySelector('select[name="subtipo"]');
    if (selector) {
      const opciones = within(selector)
        .queryAllByRole('option')
        .map((o) => o.textContent);
      expect(opciones).toEqual(['Envíos']);
    } else {
      expect(screen.queryByText('Comidas de médicos')).toBeNull();
      expect(screen.queryByText('Dietas')).toBeNull();
    }
  });

  it.each([1440, 390])('axe sin violaciones a %i px', async (ancho) => {
    const { container } = renderizar();
    await screen.findByRole('heading', { name: 'Contingencia de envíos' });
    await auditarAxe(container, ancho);
  });
});

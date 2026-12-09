import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { renderizarConRouter } from '../../../pruebas/renderizarConRouter.jsx';
import { obtenerMenuRol } from '../../../rutas/menus.js';
import { ProveedorDialogos, ProveedorNotificaciones } from '../../../components/ui/index.js';
import { DetalleEnvioPage } from '../DetalleEnvioPage.jsx';
import { HistorialEnviosPage } from '../HistorialEnviosPage.jsx';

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
  permisos: ['envios.consultar', 'envios.confirmar', 'entregas.marcar'],
};

const ENVIO = {
  id: 1204,
  fecha: '2026-12-09',
  franja_id: 3,
  franja: { id: 3, nombre: 'Almuerzo' },
  servicio_id: 12,
  servicio: { id: 12, nombre: 'Piso 12' },
  seccion_id: 41,
  seccion: { id: 41, codigo: '12S', nombre: 'DOCE SUR' },
  modo: 'seccion',
  origen: 'sistema',
  tardio: true,
  elementos: 3,
  confirmado_por: { id: 7, nombre: 'Julián Ríos' },
  confirmado_en: '2026-12-09T17:48:00Z',
};

const DETALLE = {
  ...ENVIO,
  version: { id: 77 },
  elementos: { dietas: [5821, 5822], observaciones: [3310], peticiones: [] },
  fila_carga_id: null,
};

let pedidas;
const escuchar = ({ request }) => {
  const url = new URL(request.url);
  if (url.pathname === '/api/v1/envios') pedidas.push(url.searchParams);
};

beforeEach(() => {
  pedidas = [];
  servidor.events.on('request:start', escuchar);
  servidor.use(
    http.get('/api/v1/auth/me', () => HttpResponse.json(USUARIO)),
    http.get('/api/v1/notificaciones', () =>
      HttpResponse.json({ marca: '2026-12-09T12:00:00Z', elementos: [] })
    ),
    http.get('/api/v1/servicios', () => HttpResponse.json({ areas: [] })),
    http.get('/api/v1/franjas', () => HttpResponse.json({ elementos: [] })),
    http.get('/api/v1/envios', () =>
      HttpResponse.json({ elementos: [ENVIO], total: 1, pagina: 1, tamano: 50 })
    ),
    http.get('/api/v1/envios/:id', () => HttpResponse.json(DETALLE))
  );
});

afterEach(() => servidor.events.removeListener('request:start', escuchar));

function propsPantalla(rolBase = 'contratista') {
  return {
    sesion: `${rolBase} · ${USUARIO.nombre}`,
    rolBase,
    menu: obtenerMenuRol(rolBase, () => true),
    rutaActual: `/${rolBase}/historial`,
  };
}

describe('Historial de envíos (P5 T4a)', () => {
  it('muestra los envíos con su franja, sección y quién los confirmó', async () => {
    renderizarConRouter(<HistorialEnviosPage propsPantalla={propsPantalla()} />, {
      rutaInicial: '/contratista/historial',
    });

    const tabla = await screen.findByRole('table');
    expect(within(tabla).getByText('Almuerzo')).toBeInTheDocument();
    expect(within(tabla).getByText(/DOCE SUR/)).toBeInTheDocument();
    expect(within(tabla).getByText(/Julián Ríos/)).toBeInTheDocument();
  });

  it('pide solo filtros de la lista blanca, con el filtro de tardío', async () => {
    const { container } = renderizarConRouter(
      <HistorialEnviosPage propsPantalla={propsPantalla()} />,
      { rutaInicial: '/contratista/historial' }
    );
    await screen.findByRole('table');
    const selector = container.querySelector('select[name="tardio"]');
    expect(selector).not.toBeNull();

    const { default: userEvent } = await import('@testing-library/user-event');
    await userEvent.selectOptions(selector, 'true');

    await waitFor(() => expect(pedidas.at(-1)?.get('tardio')).toBe('true'));
    expect(pedidas.at(-1).has('estado')).toBe(false);
  });

  it.each([1440, 390])('axe sin violaciones a %i px', async (ancho) => {
    const { container } = renderizarConRouter(
      <HistorialEnviosPage propsPantalla={propsPantalla()} />,
      {
        rutaInicial: '/contratista/historial',
      }
    );
    await screen.findByRole('table');
    await auditarAxe(container, ancho);
  });
});

describe('Detalle del envío a 1440 y 390 px (P5 T4a)', () => {
  it.each([1440, 390])('axe sin violaciones a %i px', async (ancho) => {
    const router = createMemoryRouter(
      [
        {
          path: '/hoteleria/envios/:id',
          element: <DetalleEnvioPage propsPantalla={propsPantalla('hoteleria')} />,
        },
      ],
      { initialEntries: ['/hoteleria/envios/1204'] }
    );
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { container } = render(
      <QueryClientProvider client={qc}>
        <ProveedorNotificaciones>
          <ProveedorDialogos>
            <RouterProvider router={router} />
          </ProveedorDialogos>
        </ProveedorNotificaciones>
      </QueryClientProvider>
    );
    await screen.findByText('Almuerzo');
    await auditarAxe(container, ancho);
  });
});

describe('Detalle del envío (P5 T4a)', () => {
  it('muestra qué incluye el envío y quién y cuándo lo confirmó', async () => {
    const router = createMemoryRouter(
      [
        {
          path: '/hoteleria/envios/:id',
          element: <DetalleEnvioPage propsPantalla={propsPantalla('hoteleria')} />,
        },
      ],
      { initialEntries: ['/hoteleria/envios/1204'] }
    );
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ProveedorNotificaciones>
          <ProveedorDialogos>
            <RouterProvider router={router} />
          </ProveedorDialogos>
        </ProveedorNotificaciones>
      </QueryClientProvider>
    );

    expect(await screen.findByText('Almuerzo')).toBeInTheDocument();
    const confirmado = screen.getByText('Confirmado por').closest('div');
    expect(within(confirmado).getByText(/Julián Ríos/)).toBeInTheDocument();
    const incluye = screen.getByText('Dietas').closest('div');
    expect(within(incluye).getByText('2')).toBeInTheDocument();
  });
});

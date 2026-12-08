import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../pruebas/manejadores.js';
import { RutasSgda } from '../../../rutas/RutasSgda.jsx';

async function auditarAxe(contenedor) {
  const resultado = await axe.run(contenedor, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    rules: { 'color-contrast': { enabled: false } },
  });
  expect(resultado.violations).toEqual([]);
}

function renderizarRuta(rutaInicial) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter([{ path: '*', element: <RutasSgda /> }], {
    initialEntries: [rutaInicial],
  });
  return render(
    <QueryClientProvider client={qc}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}

const HOTELERIA_LIDER = {
  ...USUARIOS_SEMILLA.hoteleria,
  permisos: ['periodos.cerrar', 'periodos.aprobar', 'novedades.resolver', 'ajustes.registrar'],
};
const NUTRICION = {
  ...USUARIOS_SEMILLA.nutricion,
  permisos: ['novedades.cerrar_muchas_peticiones'],
};

const NOVEDADES = {
  elementos: [
    {
      id: 5,
      periodo_id: 22,
      tipo: 'no_elaborada',
      momento: 'operativa',
      estado: 'abierta',
      fecha_servicio: '2026-10-10',
      que_paso: 'No se elaboró la dieta.',
      valor_en_juego: '18400.00',
    },
  ],
  total: 1,
  pagina: 1,
  tamano: 50,
};

describe('P9 · Bandeja de novedades (5 roles)', () => {
  it('Nutrición ve su bandeja y pasa axe', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(NUTRICION)),
      http.get('/api/v1/novedades', () => HttpResponse.json(NOVEDADES))
    );
    const { container } = renderizarRuta('/nutricion/novedades');
    expect(await screen.findByRole('heading', { name: 'Novedades' })).toBeTruthy();
    expect((await screen.findAllByText(/No elaborada/)).length).toBeGreaterThan(0);
    await auditarAxe(container);
  });
});

describe('P9 · Detalle y resolución', () => {
  const NOVEDAD_BIO = {
    id: 7,
    periodo_id: 22,
    tipo: 'diferencia_biometrico',
    momento: 'cierre',
    estado: 'abierta',
    fecha_servicio: '2026-10-10',
    que_paso: 'Comida sin marcación.',
    justificacion_origen: null,
    registros_afectados: 1,
    valor_en_juego: '7300.00',
    cerrada_por_carga_id: null,
    resolucion_observacion: null,
    seguimientos: [],
  };

  it('el líder de hotelería ve el formulario de resolver', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.get('/api/v1/novedades/7', () => HttpResponse.json(NOVEDAD_BIO))
    );
    renderizarRuta('/hoteleria/novedades/7');
    expect(await screen.findByRole('heading', { name: /Resolver novedad/ })).toBeTruthy();
  });

  it('Nutrición NO ve resolver en una novedad de cierre', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(NUTRICION)),
      http.get('/api/v1/novedades/7', () => HttpResponse.json(NOVEDAD_BIO))
    );
    renderizarRuta('/nutricion/novedades/7');
    expect(await screen.findByText(/Comida sin marcación/)).toBeTruthy();
    expect(screen.queryByRole('heading', { name: /Resolver novedad/ })).toBeNull();
  });
});

describe('P9 · Detalle del periodo', () => {
  const PERIODO = {
    id: 22,
    nombre: 'Octubre 2026',
    estado: 'en_revision',
    desde: '2026-10-01',
    hasta: '2026-10-31',
    cierre_forma: 'automatico',
    revision_en_curso: false,
    cargas_tardias: [],
    novedades_abiertas: { total: 0, por_tipo: {} },
    listo_para_aprobar: true,
  };

  it('muestra el periodo y permite ir a aprobar', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.get('/api/v1/periodos/22', () => HttpResponse.json(PERIODO))
    );
    const { container } = renderizarRuta('/hoteleria/periodos/22');
    expect(await screen.findByRole('heading', { name: 'Octubre 2026' })).toBeTruthy();
    expect(screen.getByRole('button', { name: /Aprobar el cierre/ })).toBeTruthy();
    await auditarAxe(container);
  });
});

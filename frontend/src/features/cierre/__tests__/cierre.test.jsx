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
    fuentes: [],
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

describe('P9 · Detalle del periodo integrado con P8 y B2', () => {
  const EN_REVISION = {
    id: 22,
    nombre: 'Octubre 2026',
    estado: 'en_revision',
    desde: '2026-10-01',
    hasta: '2026-10-31',
    cierre_forma: 'automatico',
    revision_en_curso: false,
    fuentes: [
      {
        carga_id: 40,
        tipo: 'contingencia',
        subtipo: 'pc02',
        estado: 'incluida',
        nombre_archivo: 'pc02-octubre.xlsx',
        cargada_en: '2026-11-02T15:00:00Z',
        tardia: true,
      },
    ],
    cargas_tardias: [
      {
        carga_id: 40,
        tipo: 'contingencia',
        subtipo: 'pc02',
        estado: 'incluida',
        nombre_archivo: 'pc02-octubre.xlsx',
        cargada_en: '2026-11-02T15:00:00Z',
        tardia: true,
        novedades_cerradas: 3,
        novedades_nuevas: 0,
      },
    ],
    novedades_abiertas: { total: 2, por_tipo: { envio_sin_confirmar: 2 } },
    listo_para_aprobar: false,
  };
  const LIDER_CON_CARGAS = {
    ...HOTELERIA_LIDER,
    permisos: [...HOTELERIA_LIDER.permisos, 'cargas.biometrico', 'cargas.contingencia_hoteleria'],
  };

  it('en revisión: fuentes, datos tardíos y accesos a cargar con el periodo', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(LIDER_CON_CARGAS)),
      http.get('/api/v1/periodos/22', () => HttpResponse.json(EN_REVISION))
    );
    const { container } = renderizarRuta('/hoteleria/periodos/22');
    expect(await screen.findByRole('heading', { name: 'Octubre 2026' })).toBeTruthy();
    expect(screen.getAllByText('pc02-octubre.xlsx').length).toBeGreaterThan(0);
    expect(screen.getAllByText(/PC-02 Envíos/).length).toBeGreaterThan(0);
    expect(screen.getByRole('button', { name: 'Cargar reporte del biométrico' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Cargar formato de contingencia' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Ver datos del periodo' })).toBeTruthy();
    // Con novedades abiertas no se puede aprobar.
    expect(screen.getByRole('button', { name: /Aprobar el cierre/ }).disabled).toBe(true);
    await auditarAxe(container);
  });

  it('abierto: el líder puede cerrar y no aprobar', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.get('/api/v1/periodos/22', () =>
        HttpResponse.json({ ...EN_REVISION, estado: 'abierto', cargas_tardias: [] })
      )
    );
    renderizarRuta('/hoteleria/periodos/22');
    expect(await screen.findByRole('button', { name: 'Cerrar periodo' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Aprobar el cierre/ })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Cargar formato de contingencia' })).toBeNull();
  });

  it('cerrando: muestra estado Cerrando y bloquea cerrar/aprobar', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.get('/api/v1/periodos/22', () =>
        HttpResponse.json({
          ...EN_REVISION,
          estado: 'cerrando',
          listo_para_aprobar: false,
        })
      )
    );
    renderizarRuta('/hoteleria/periodos/22');
    expect(await screen.findByText(/Estado: Cerrando/)).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Cerrar periodo' })).toBeNull();
    expect(screen.queryByRole('button', { name: /Aprobar el cierre/ })).toBeNull();
  });

  it('en revisión con revisión en curso: muestra aviso y deshabilita aprobar', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.get('/api/v1/periodos/22', () =>
        HttpResponse.json({
          ...EN_REVISION,
          revision_en_curso: true,
          novedades_abiertas: { total: 0, por_tipo: {} },
          listo_para_aprobar: false,
        })
      )
    );
    renderizarRuta('/hoteleria/periodos/22');
    expect(await screen.findByText('Revisando el periodo…')).toBeTruthy();
    expect(screen.getByRole('button', { name: /Aprobar el cierre/ }).disabled).toBe(true);
  });

  it('aprobado: ni cerrar ni aprobar', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.get('/api/v1/periodos/22', () =>
        HttpResponse.json({ ...EN_REVISION, estado: 'aprobado' })
      )
    );
    renderizarRuta('/hoteleria/periodos/22');
    expect(await screen.findByRole('heading', { name: 'Octubre 2026' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Cerrar periodo' })).toBeNull();
    expect(screen.queryByRole('button', { name: /Aprobar el cierre/ })).toBeNull();
  });

  it('Periodo actual: muestra el periodo de hoy', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.get('/api/v1/periodos', () =>
        HttpResponse.json({ elementos: [EN_REVISION], total: 1, pagina: 1, tamano: 1 })
      ),
      http.get('/api/v1/periodos/22', () => HttpResponse.json(EN_REVISION))
    );
    renderizarRuta('/hoteleria/periodo');
    expect(await screen.findByRole('heading', { name: 'Octubre 2026' })).toBeTruthy();
  });
});

describe('P9 · Rutas de novedades por rol', () => {
  for (const rol of ['enfermeria', 'contratista', 'docencia']) {
    it(`${rol} tiene su bandeja de novedades`, async () => {
      servidor.use(
        http.get('/api/v1/auth/me', () => HttpResponse.json(USUARIOS_SEMILLA[rol])),
        http.get('/api/v1/novedades', () => HttpResponse.json(NOVEDADES))
      );
      renderizarRuta(`/${rol}/novedades`);
      expect(await screen.findByRole('heading', { name: 'Novedades' })).toBeTruthy();
    });
  }
});

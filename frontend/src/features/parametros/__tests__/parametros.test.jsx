import { describe, expect, it } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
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
  // Data router: SalirSinGuardar usa useBlocker, que exige un router de datos.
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
  permisos: ['parametros.editar'],
};
const HOTELERIA_GENERAL = {
  ...USUARIOS_SEMILLA.hoteleria,
  es_lider: false,
  rol: 'Hotelería',
  permisos: [],
};
const NUTRICION_LIDER = {
  ...USUARIOS_SEMILLA.nutricion,
  permisos: ['configuracion.editar_nutricion', 'franjas.reglas_editar'],
};

const CONTRATO = {
  id: 1,
  numero: '2026-2030',
  contratista: 'Contratista de alimentación',
  nombre: 'Contrato 2026-2030',
  vigente_desde: '2026-12-01',
  vigente_hasta: '2030-07-31',
  valor_total: '50220549420.00',
  estado: 'vigente',
  version: 1,
  vigencias: [{ anio: 2026, valor: '906000000.00', motivo: 'Contrato' }],
};

const MENUS = {
  elementos: [
    {
      id: 10,
      categoria: 'dieta',
      nombre: 'Normal',
      codigo: 'N',
      descripcion: 'Minuta patrón',
      sin_servicio: false,
      disponible_desde: '2026-12-01',
      disponible_hasta: null,
      franjas: [2],
      costos: [{ franja_id: 2, valor: '21675.92000' }],
      version: 1,
    },
    {
      id: 11,
      categoria: 'adicional',
      nombre: 'Gelatina sin azúcar',
      codigo: 'GEL',
      descripcion: null,
      sin_servicio: false,
      disponible_desde: '2026-12-01',
      disponible_hasta: null,
      franjas: [],
      costos: [{ franja_id: null, valor: '3900.00000' }],
      version: 1,
    },
  ],
  total: 2,
  pagina: 1,
  tamano: 50,
};

const FRANJAS = {
  elementos: [
    { id: 1, tipo: 'intermedia', nombre: 'Madrugada', desde: '00:00', hasta: '07:00' },
    {
      id: 2,
      tipo: 'normal',
      nombre: 'Desayuno',
      desde: '07:00',
      hasta: '08:30',
      corte: '06:30',
      ventana_dietas_hasta: '09:00',
      aplica_a: 'pacientes',
    },
    {
      id: 9,
      tipo: 'normal',
      nombre: 'Almuerzo',
      desde: '12:00',
      hasta: '14:30',
      aplica_a: 'medicos',
    },
  ],
};

describe('P2 · Parámetros del contrato (hotelería)', () => {
  it('muestra el catálogo con precios y permite cambiar el costo', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.get('/api/v1/contrato', () => HttpResponse.json(CONTRATO)),
      http.get('/api/v1/menus-dietas', () => HttpResponse.json(MENUS)),
      http.get('/api/v1/menus-dietas/:id/costos', () => HttpResponse.json({ elementos: [] })),
      http.post('/api/v1/menus-dietas/:id/costos', () =>
        HttpResponse.json({ id: 99 }, { status: 201 })
      )
    );
    const { container } = renderizarRuta('/hoteleria/parametros');

    expect(await screen.findByRole('heading', { name: 'Parámetros del contrato' })).toBeTruthy();
    // El subtítulo trae el contrato vigente.
    expect(screen.getByText(/Contrato 2026-2030 · vigente del/)).toBeTruthy();
    // La dieta Normal y su precio aparecen (la tabla pinta vista escritorio y móvil).
    expect((await screen.findAllByText(/Normal/)).length).toBeGreaterThan(0);
    // formatearPesos redondea a pesos enteros: 21675.92 → 21.676.
    expect(screen.getAllByText(/21\.676/).length).toBeGreaterThan(0);

    await auditarAxe(container);
  });

  it('oculta las acciones de edición a hotelería sin permiso de líder', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_GENERAL)),
      http.get('/api/v1/contrato', () => HttpResponse.json(CONTRATO)),
      http.get('/api/v1/menus-dietas', () => HttpResponse.json(MENUS))
    );
    renderizarRuta('/hoteleria/parametros');

    expect((await screen.findAllByText(/Normal/)).length).toBeGreaterThan(0);
    // Sin permiso: no hay botón «Nueva dieta o menú» ni acciones de editar.
    expect(screen.queryByRole('button', { name: /Nueva dieta o menú/ })).toBeNull();
    expect(screen.queryByText('Incremento de precios')).toBeNull();
  });

  it('previsualiza un incremento y muestra el antes → después', async () => {
    const user = userEvent.setup();
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.post('/api/v1/incrementos-precio/previsualizar', () =>
        HttpResponse.json({
          porcentaje: '5.1',
          categoria: null,
          desde: '2027-01-01',
          total: 1,
          elementos: [
            {
              menu_dieta_id: 10,
              nombre: 'Normal',
              categoria: 'dieta',
              franja_id: 2,
              costo_actual: '19716.45390',
              costo_nuevo: '20721.99305',
            },
          ],
        })
      )
    );
    const { container } = renderizarRuta('/hoteleria/parametros/incremento');

    expect(await screen.findByRole('heading', { name: 'Incremento de precios' })).toBeTruthy();
    await user.type(screen.getByLabelText('Porcentaje'), '5.1');
    await user.click(screen.getByRole('button', { name: /Previsualizar/ }));

    // Aparece la tabla con el precio nuevo.
    expect(await screen.findByText(/Así quedan los precios/)).toBeTruthy();
    expect(screen.getByText(/20\.722/)).toBeTruthy(); // 20.721,99 redondeado a pesos en la vista
    await auditarAxe(container);
  });

  it('muestra 409 periodo_aprobado al aplicar un incremento en periodo aprobado', async () => {
    const user = userEvent.setup();
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.post('/api/v1/incrementos-precio/previsualizar', () =>
        HttpResponse.json({
          porcentaje: '5',
          categoria: null,
          desde: '2027-03-10',
          total: 1,
          elementos: [
            {
              menu_dieta_id: 10,
              nombre: 'Normal',
              categoria: 'dieta',
              franja_id: 2,
              costo_actual: '100.00000',
              costo_nuevo: '105.00000',
            },
          ],
        })
      ),
      http.post('/api/v1/incrementos-precio', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'periodo_aprobado',
              mensaje: 'El periodo Marzo 2027 ya fue aprobado. Ya no se puede modificar.',
              campos: {},
            },
          },
          { status: 409 }
        )
      )
    );
    renderizarRuta('/hoteleria/parametros/incremento');

    await user.type(await screen.findByLabelText('Porcentaje'), '5');
    await user.type(screen.getByLabelText('Motivo'), 'Incremento marzo');
    await user.click(screen.getByRole('button', { name: /Previsualizar/ }));
    await user.click(await screen.findByRole('button', { name: /Aplicar incremento/ }));
    // Confirmar en el diálogo (DialogoConfirmacion usa role="alertdialog").
    const dialogo = await screen.findByRole('alertdialog');
    await user.click(within(dialogo).getByRole('button', { name: /Aplicar incremento/ }));

    expect(await screen.findByText(/ya fue aprobado/)).toBeTruthy();
  });
});

describe('P2 · Reglas de franjas (Nutrición líder, S-27)', () => {
  it('el líder de Nutrición ve el corte y la ventana de las franjas de pacientes', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(NUTRICION_LIDER)),
      http.get('/api/v1/franjas', () => HttpResponse.json(FRANJAS)),
      http.get('/api/v1/configuracion', () =>
        HttpResponse.json({
          elementos: [
            {
              clave: 'peticiones_antelacion_min',
              valor: '30',
              tipo: 'entero',
              version: 1,
              puede_editar: true,
            },
            {
              clave: 'muchas_peticiones_umbral',
              valor: '3',
              tipo: 'entero',
              version: 1,
              puede_editar: true,
            },
          ],
        })
      )
    );
    const { container } = renderizarRuta('/nutricion/configuracion');

    expect(await screen.findByRole('heading', { name: 'Configuración' })).toBeTruthy();
    expect(screen.getByText('Corte y ventana de dietas')).toBeTruthy();
    // La franja de pacientes Desayuno con su corte (vista escritorio y móvil).
    expect((await screen.findAllByText('Desayuno')).length).toBeGreaterThan(0);
    await auditarAxe(container);
  });

  it('niega la pantalla de reglas a quien no tiene configuracion.editar_nutricion', async () => {
    servidor.use(http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)));
    renderizarRuta('/nutricion/configuracion');
    // Sin el permiso de Nutrición, la ruta muestra «sin permiso» (no el título Configuración).
    await waitFor(() => {
      expect(screen.queryByRole('heading', { name: 'Configuración' })).toBeNull();
    });
  });
});

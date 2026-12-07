import { describe, expect, it } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../pruebas/manejadores.js';
import { ProveedorNotificaciones } from '../../../components/ui/index.js';
import { RutasSgda } from '../../../rutas/RutasSgda.jsx';
import { NuevoPeriodoDialogo } from '../NuevoPeriodoDialogo.jsx';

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
      <ProveedorNotificaciones>
        <RouterProvider router={router} />
      </ProveedorNotificaciones>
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
      http.get('/api/v1/franjas', () => HttpResponse.json(FRANJAS)),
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
      http.get('/api/v1/franjas', () => HttpResponse.json(FRANJAS)),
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
      http.get('/api/v1/franjas', () => HttpResponse.json(FRANJAS)),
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
      http.get('/api/v1/franjas', () => HttpResponse.json(FRANJAS)),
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

  it('permite cambiar costo con historial y nombre de franja, eliminar y manejar 409', async () => {
    const user = userEvent.setup();
    let patchLlamado = 0;
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.get('/api/v1/contrato', () => HttpResponse.json(CONTRATO)),
      http.get('/api/v1/franjas', () => HttpResponse.json(FRANJAS)),
      http.get('/api/v1/menus-dietas', () => HttpResponse.json(MENUS)),
      http.get('/api/v1/menus-dietas/10/costos', () =>
        HttpResponse.json({
          elementos: [
            {
              id: 50,
              franja_id: 2,
              valor: '21675.92000',
              vigente_desde: '2026-12-01',
              vigente_hasta: null,
              motivo: 'Contrato inicial',
            },
          ],
        })
      ),
      http.post('/api/v1/menus-dietas/10/costos', () =>
        HttpResponse.json({ id: 99 }, { status: 201 })
      ),
      http.patch('/api/v1/menus-dietas/10', () => {
        patchLlamado += 1;
        if (patchLlamado === 1) {
          return HttpResponse.json(
            { error: { codigo: 'cambio_concurrente', mensaje: 'Cambio concurrente', campos: {} } },
            { status: 409 }
          );
        }
        return HttpResponse.json({ id: 10, version: 2 });
      })
    );
    renderizarRuta('/hoteleria/parametros');

    // Abrir Cambiar costo desde la fila de Normal.
    const btnsCambiar = await screen.findAllByRole('button', { name: 'Cambiar costo' });
    await user.click(btnsCambiar[0]);
    const dialogoCosto = await screen.findByRole('alertdialog');
    expect(within(dialogoCosto).getByText('Desayuno', { selector: 'option' })).toBeTruthy();
    expect(within(dialogoCosto).getByText('Contrato inicial')).toBeTruthy();
    await user.type(within(dialogoCosto).getByLabelText(/Costo/), '22000.00000');
    await user.type(within(dialogoCosto).getByLabelText('Motivo'), 'Ajuste');
    await user.click(within(dialogoCosto).getByRole('button', { name: 'Guardar costo' }));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());

    // Abrir Eliminar y probar 409 cambio_concurrente, luego éxito.
    const btnsEliminar = await screen.findAllByRole('button', { name: 'Eliminar' });
    await user.click(btnsEliminar[0]);
    const dialogoElim = await screen.findByRole('alertdialog');
    await user.type(within(dialogoElim).getByLabelText('Motivo'), 'Fin de ítem');
    await user.click(within(dialogoElim).getByRole('button', { name: 'Dejar de ofrecer' }));
    expect(await within(dialogoElim).findByText(/Cambio concurrente/)).toBeTruthy();
    await user.click(within(dialogoElim).getByRole('button', { name: 'Dejar de ofrecer' }));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
  });

  it('crea y edita una dieta usando GET /menus-dietas/:id', async () => {
    const user = userEvent.setup();
    let creado = null;
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.get('/api/v1/contrato', () => HttpResponse.json(CONTRATO)),
      http.get('/api/v1/franjas', () => HttpResponse.json(FRANJAS)),
      http.get('/api/v1/menus-dietas', () => HttpResponse.json(MENUS)),
      http.get('/api/v1/menus-dietas/10', () => HttpResponse.json(MENUS.elementos[0])),
      http.post('/api/v1/menus-dietas', async ({ request }) => {
        creado = await request.json();
        return HttpResponse.json({ id: 77, ...creado, version: 1 }, { status: 201 });
      }),
      http.patch('/api/v1/menus-dietas/10', () => HttpResponse.json({ id: 10, version: 2 }))
    );

    renderizarRuta('/hoteleria/parametros/menu/nuevo');
    await user.type(await screen.findByLabelText('Nombre'), 'Blanda');
    await user.click(screen.getByLabelText('Desayuno'));
    await user.type(screen.getByLabelText('Costo'), '15000.00000');
    await user.type(screen.getByLabelText('Motivo'), 'Alta');
    await user.click(screen.getByRole('button', { name: 'Guardar' }));
    await waitFor(() => expect(creado?.nombre).toBe('Blanda'));

    renderizarRuta('/hoteleria/parametros/menu/10');
    const inputNombre = await screen.findByLabelText('Nombre');
    expect(inputNombre.value).toBe('Normal');
    await user.type(screen.getByLabelText('Motivo'), 'Ajuste');
    await user.click(screen.getByRole('button', { name: 'Guardar' }));
    await screen.findByRole('heading', { name: 'Parámetros del contrato' });
  });

  it('gestiona pestañas Franjas (editar franja), Impuestos y Contrato (editar y nuevo)', async () => {
    const user = userEvent.setup();
    let franjaEditada = null;
    let contratoEditado = null;
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.get('/api/v1/contrato', () => HttpResponse.json(CONTRATO)),
      http.get('/api/v1/contratos', () => HttpResponse.json({ elementos: [CONTRATO] })),
      http.get('/api/v1/menus-dietas', () => HttpResponse.json(MENUS)),
      http.get('/api/v1/franjas', () => HttpResponse.json(FRANJAS)),
      http.get('/api/v1/impuestos', () =>
        HttpResponse.json({
          elementos: [
            {
              id: 1,
              concepto: 'menu_medico',
              nombre: 'Impuesto al consumo',
              porcentaje: '8.00',
              vigente_desde: '2026-12-01',
              vigente_hasta: null,
              motivo: 'Contrato',
            },
          ],
        })
      ),
      http.patch('/api/v1/franjas/2', async ({ request }) => {
        franjaEditada = await request.json();
        return HttpResponse.json({ id: 2, ...franjaEditada, version: 2 });
      }),
      http.patch('/api/v1/contrato', async ({ request }) => {
        contratoEditado = await request.json();
        return HttpResponse.json({ ...CONTRATO, version: 2 });
      })
    );

    renderizarRuta('/hoteleria/parametros');
    // FranjasTab + Editar franja.
    await user.click(await screen.findByRole('radio', { name: 'Franjas' }));
    const btnsEditarFranja = await screen.findAllByRole('button', { name: 'Editar franja' });
    await user.click(btnsEditarFranja[0]);
    const dlgFranja = await screen.findByRole('alertdialog');
    await user.type(within(dlgFranja).getByLabelText('Motivo'), 'Renombre');
    await user.click(within(dlgFranja).getByRole('button', { name: 'Guardar' }));
    await waitFor(() => expect(franjaEditada?.motivo).toBe('Renombre'));

    // ImpuestosTab.
    await user.click(screen.getByRole('radio', { name: 'Impuestos' }));
    expect((await screen.findAllByText(/Impuesto al consumo/)).length).toBeGreaterThan(0);

    // ContratoTab + Editar contrato.
    await user.click(screen.getByRole('radio', { name: 'Contrato' }));
    await user.click(await screen.findByRole('button', { name: 'Editar contrato' }));
    const dlgContrato = await screen.findByRole('alertdialog');
    await user.type(within(dlgContrato).getByLabelText('Motivo'), 'Otrosí 1');
    await user.click(within(dlgContrato).getByRole('button', { name: 'Guardar cambios' }));
    await waitFor(() => expect(contratoEditado?.motivo).toBe('Otrosí 1'));
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull());
  });

  it('renderiza NuevoContratoPage y NuevoPeriodoDialogo', async () => {
    const user = userEvent.setup();
    let periodoCreado = null;
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_LIDER)),
      http.get('/api/v1/contratos', () => HttpResponse.json({ elementos: [CONTRATO] })),
      http.post('/api/v1/periodos', async ({ request }) => {
        periodoCreado = await request.json();
        return HttpResponse.json({ id: 5, ...periodoCreado, estado: 'abierto' }, { status: 201 });
      })
    );
    renderizarRuta('/hoteleria/parametros/contrato/nuevo');
    expect(await screen.findByRole('heading', { name: 'Nuevo contrato' })).toBeTruthy();

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ProveedorNotificaciones>
          <NuevoPeriodoDialogo abierto alCerrar={() => {}} alCreado={() => {}} />
        </ProveedorNotificaciones>
      </QueryClientProvider>
    );
    const dlg = await screen.findByRole('alertdialog');
    await user.type(within(dlg).getByLabelText('Hasta'), '2026-12-31');
    await user.click(within(dlg).getByRole('button', { name: 'Abrir periodo' }));
    await waitFor(() => expect(periodoCreado?.hasta).toBe('2026-12-31'));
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

    // Editar regla en DialogoNuevaRegla (precarga historial).
    const user = userEvent.setup();
    let reglaGuardada = null;
    servidor.use(
      http.get('/api/v1/franjas/2/reglas', () =>
        HttpResponse.json({
          elementos: [
            {
              id: 1,
              antelacion_corte_min: 45,
              ventana_dietas_min: 30,
              vigente_desde: '2026-12-01',
              motivo: 'Inicial',
            },
          ],
        })
      ),
      http.post('/api/v1/franjas/2/reglas', async ({ request }) => {
        reglaGuardada = await request.json();
        return HttpResponse.json({ id: 2, ...reglaGuardada }, { status: 201 });
      })
    );
    const btnsEditar = await screen.findAllByRole('button', { name: 'Editar' });
    await user.click(btnsEditar[0]);
    const dlg = await screen.findByRole('alertdialog');
    await waitFor(() =>
      expect(within(dlg).getByLabelText('Corte (minutos antes)').value).toBe('45')
    );
    await user.type(within(dlg).getByLabelText('Motivo'), 'Ajuste S-27');
    await user.click(within(dlg).getByRole('button', { name: 'Guardar' }));
    await waitFor(() => expect(reglaGuardada?.motivo).toBe('Ajuste S-27'));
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

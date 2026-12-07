import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, useLocation } from 'react-router';
import { http, HttpResponse } from 'msw';
import { servidor } from '../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../pruebas/manejadores.js';
import { ProveedorDialogos, ProveedorNotificaciones } from '../../../components/ui/index.js';
import { RutasSgda } from '../../../rutas/RutasSgda.jsx';
import { RUTAS_POR_ROL } from '../../../rutas/rutasPorRol.js';

const NUTRICION = {
  ...USUARIOS_SEMILLA.nutricion,
  permisos: ['cargas.consultar', 'programacion.cargar'],
};
const HOTELERIA = {
  ...USUARIOS_SEMILLA.hoteleria,
  permisos: [
    'cargas.consultar',
    'cargas.consultar_todas',
    'cargas.biometrico',
    'cargas.contingencia_hoteleria',
  ],
};
const DOCENCIA = {
  ...USUARIOS_SEMILLA.docencia,
  permisos: ['cargas.consultar', 'convenios.cargar'],
};

function VisorRuta() {
  const ubicacion = useLocation();
  return <span data-testid="ruta-actual">{ubicacion.pathname}</span>;
}

function renderizarRuta(ruta, usuario) {
  servidor.use(http.get('/api/v1/auth/me', () => HttpResponse.json(usuario)));
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[ruta]}>
        <ProveedorNotificaciones>
          <ProveedorDialogos>
            <RutasSgda />
            <VisorRuta />
          </ProveedorDialogos>
        </ProveedorNotificaciones>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const ITEM = {
  id: 5,
  tipo: 'biometrico',
  subtipo: null,
  estado: 'lista',
  fecha_servicio: null,
  franja: null,
  archivo: { id: 3, nombre: 'marcaciones_nov.csv', filas: 10 },
  cargada_por: { id: 4, nombre: 'Hotelería de prueba' },
  cargada_en: '2026-12-05T15:00:00Z',
  tardia: false,
  periodo: null,
  filas_leidas: 10,
  filas_validas: 10,
  filas_con_error: 0,
  filas_novedad: 0,
  mensaje_rechazo: null,
};
const DETALLE = { ...ITEM, motivo: null, generado_en: null, secciones: [], resumen: {} };
const pagina = (...elementos) => ({ elementos, total: elementos.length, pagina: 1, tamano: 25 });

function archivoCsv(nombre = 'datos.csv') {
  return new File(['cama;dieta\r\n101;NORMAL\r\n'], nombre, { type: 'text/csv' });
}

function elegirArchivo() {
  const entrada = screen.getByLabelText(/Arrastra el archivo/);
  fireEvent.change(entrada, { target: { files: [archivoCsv()] } });
}

describe('Pantallas de B2 (T9)', () => {
  it('Archivos cargados: lista las cargas, filtra por tipo y enlaza a las cargas nuevas', async () => {
    const consultas = [];
    servidor.use(
      http.get('/api/v1/cargas', ({ request }) => {
        consultas.push(new URL(request.url).searchParams);
        return HttpResponse.json(pagina(ITEM));
      })
    );
    renderizarRuta('/hoteleria/archivos', HOTELERIA);

    expect(await screen.findByRole('heading', { name: 'Archivos cargados' })).toBeInTheDocument();
    expect(await screen.findAllByText('marcaciones_nov.csv')).not.toHaveLength(0);
    expect(
      screen.getAllByRole('link', { name: /Ver revisión de marcaciones_nov.csv/ })[0]
    ).toHaveAttribute('href', '/hoteleria/cargas/5');
    expect(
      screen.getByRole('button', { name: 'Cargar reporte del biométrico' })
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Cargar formato de contingencia' })
    ).toBeInTheDocument();

    await userEvent.click(screen.getByRole('radio', { name: 'Reporte del biométrico' }));
    await waitFor(() => expect(consultas.some((p) => p.get('tipo') === 'biometrico')).toBe(true));
  });

  it('Archivos cargados muestra vacío, error y sin permiso', async () => {
    servidor.use(http.get('/api/v1/cargas', () => HttpResponse.json(pagina())));
    const { unmount } = renderizarRuta('/hoteleria/archivos', HOTELERIA);
    expect(await screen.findByText('Sin cargas')).toBeInTheDocument();
    unmount();

    servidor.use(
      http.get('/api/v1/cargas', () =>
        HttpResponse.json({ error: { codigo: 'sin_permiso', mensaje: 'No' } }, { status: 403 })
      )
    );
    const segunda = renderizarRuta('/hoteleria/archivos', HOTELERIA);
    expect(
      await screen.findByText('No tienes permiso para ver esta información')
    ).toBeInTheDocument();
    segunda.unmount();

    servidor.use(
      http.get('/api/v1/cargas', () =>
        HttpResponse.json({ error: { codigo: 'error', mensaje: 'Falla' } }, { status: 500 })
      )
    );
    renderizarRuta('/hoteleria/archivos', HOTELERIA);
    expect(await screen.findByText(/No se pudo cargar la información/)).toBeInTheDocument();
  });

  it('Cargar biométrico: sube, valida y muestra el resultado con «Aplicar carga»', async () => {
    servidor.use(
      http.get('/api/v1/cargas', () => HttpResponse.json(pagina(ITEM))),
      http.get('/api/v1/franjas', () => HttpResponse.json({ elementos: [] })),
      http.post('/api/v1/cargas', () =>
        HttpResponse.json(
          {
            trabajo: { id: 7, tipo: 'validar_carga', estado: 'pendiente' },
            recurso: '/api/v1/cargas/5',
          },
          { status: 202 }
        )
      ),
      http.get('/api/v1/trabajos/7', () =>
        HttpResponse.json({ id: 7, tipo: 'validar_carga', estado: 'terminado', avance: null })
      ),
      http.get('/api/v1/cargas/5', () => HttpResponse.json(DETALLE)),
      http.get('/api/v1/cargas/5/observaciones', () => HttpResponse.json(pagina()))
    );
    renderizarRuta('/hoteleria/archivos', HOTELERIA);

    await userEvent.click(
      await screen.findByRole('button', { name: 'Cargar reporte del biométrico' })
    );
    expect(
      await screen.findByRole('heading', { name: 'Cargar reporte del biométrico' })
    ).toBeInTheDocument();
    expect(screen.getByTestId('ruta-actual')).toHaveTextContent('/hoteleria/archivos/biometrico');

    elegirArchivo();
    await userEvent.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    expect(
      await screen.findByRole('heading', { name: 'Resultado de validación' })
    ).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Aplicar carga' })).toBeInTheDocument();
  });

  it('Cargar biométrico exige el permiso cargas.biometrico', async () => {
    renderizarRuta('/hoteleria/archivos/biometrico', {
      ...HOTELERIA,
      permisos: ['cargas.consultar'],
    });

    expect(await screen.findByText('No tienes permiso para ver esta pantalla')).toBeInTheDocument();
  });

  it('Cargar contingencia ofrece solo las contingencias de Hotelería (sin envíos)', async () => {
    servidor.use(http.get('/api/v1/franjas', () => HttpResponse.json({ elementos: [] })));
    renderizarRuta('/hoteleria/archivos/contingencia', HOTELERIA);

    const selector = await screen.findByLabelText('Tipo de contingencia');
    const opciones = within(selector)
      .getAllByRole('option')
      .map((o) => o.textContent);
    expect(opciones).toEqual(['Elige una opción', 'Dietas', 'Comidas de médicos']);
  });

  it('Cargar archivos (Nutrición): sube una lista de urgencias y lleva a Revisar carga', async () => {
    let cuerpo = '';
    servidor.use(
      http.get('/api/v1/franjas', () =>
        HttpResponse.json({ elementos: [{ id: 2, nombre: 'Almuerzo' }] })
      ),
      http.post('/api/v1/cargas', async ({ request }) => {
        cuerpo = await request.clone().text();
        return HttpResponse.json(
          {
            trabajo: { id: 8, tipo: 'validar_carga', estado: 'pendiente' },
            recurso: '/api/v1/cargas/92',
          },
          { status: 202 }
        );
      }),
      http.get('/api/v1/trabajos/8', () =>
        HttpResponse.json({ id: 8, tipo: 'validar_carga', estado: 'terminado', avance: null })
      ),
      http.get('/api/v1/cargas/92', () =>
        HttpResponse.json({ ...DETALLE, id: 92, tipo: 'dinamica_urgencias', estado: 'lista' })
      ),
      http.get('/api/v1/cargas/92/observaciones', () => HttpResponse.json(pagina()))
    );
    renderizarRuta('/nutricion/cargas/nueva', NUTRICION);

    expect(await screen.findByRole('heading', { name: 'Cargar archivos' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('radio', { name: 'Lista de urgencias' }));
    fireEvent.change(screen.getByLabelText('Fecha de servicio'), {
      target: { value: '2026-12-10' },
    });
    await waitFor(() =>
      expect(within(screen.getByLabelText('Franja')).getByText('Almuerzo')).toBeInTheDocument()
    );
    await userEvent.selectOptions(screen.getByLabelText('Franja'), 'Almuerzo');
    elegirArchivo();
    await userEvent.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    await waitFor(() =>
      expect(screen.getByTestId('ruta-actual')).toHaveTextContent('/nutricion/cargas/92')
    );
    expect(await screen.findByRole('heading', { name: 'Revisar carga' })).toBeInTheDocument();
    expect(cuerpo).toContain('dinamica_urgencias');
    expect(cuerpo).toContain('2026-12-10');
    expect(await screen.findByRole('button', { name: 'Descartar carga' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Publicar' })).toBeDisabled();
  });

  it('Cargar archivos pide el permiso programacion.cargar', async () => {
    renderizarRuta('/nutricion/cargas/nueva', { ...NUTRICION, permisos: ['cargas.consultar'] });

    expect(await screen.findByText('No tienes permiso para ver esta pantalla')).toBeInTheDocument();
  });

  it('Historial de cargas: filtra por estado y abre la revisión en la ruta del rol', async () => {
    const consultas = [];
    servidor.use(
      http.get('/api/v1/cargas', ({ request }) => {
        consultas.push(new URL(request.url).searchParams);
        return HttpResponse.json(pagina({ ...ITEM, tipo: 'dinamica_hospitalizacion' }));
      })
    );
    renderizarRuta('/nutricion/historiales/cargas', NUTRICION);

    expect(await screen.findByRole('heading', { name: 'Historial de cargas' })).toBeInTheDocument();
    expect(
      (await screen.findAllByRole('link', { name: /Ver revisión de marcaciones_nov.csv/ }))[0]
    ).toHaveAttribute('href', '/nutricion/cargas/5');

    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'Lista');
    await waitFor(() => expect(consultas.some((p) => p.get('estado') === 'lista')).toBe(true));
    expect(consultas[0].get('tamano')).toBe('25');
  });

  it('Historial de Docencia solo trae convenios y revisa en /docencia/cargas', async () => {
    servidor.use(
      http.get('/api/v1/cargas', () => HttpResponse.json(pagina({ ...ITEM, tipo: 'convenios' })))
    );
    renderizarRuta('/docencia/historiales/cargas', DOCENCIA);

    expect(await screen.findByRole('heading', { name: 'Cargas del Excel' })).toBeInTheDocument();
    expect(
      (await screen.findAllByRole('link', { name: /Ver revisión de marcaciones_nov.csv/ }))[0]
    ).toHaveAttribute('href', '/docencia/cargas/5');
    expect(screen.queryByRole('radio', { name: 'Convenios' })).not.toBeInTheDocument();
  });

  it('Revisar carga: quien solo puede leer (Hotelería con lectura global) no ve acciones', async () => {
    servidor.use(
      http.get('/api/v1/cargas/92', () =>
        HttpResponse.json({ ...DETALLE, id: 92, tipo: 'convenios', estado: 'lista' })
      ),
      http.get('/api/v1/cargas/92/observaciones', () => HttpResponse.json(pagina()))
    );
    renderizarRuta('/hoteleria/cargas/92', {
      ...HOTELERIA,
      permisos: ['cargas.consultar', 'cargas.consultar_todas'],
    });

    expect(await screen.findByRole('button', { name: 'Descargar archivo' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Aplicar carga' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Descartar carga' })).not.toBeInTheDocument();
  });

  it('Revisar carga con un id que no es número muestra «Carga no encontrada»', async () => {
    renderizarRuta('/nutricion/cargas/abc', NUTRICION);

    expect(await screen.findByText('Carga no encontrada')).toBeInTheDocument();
  });

  it('Archivos cargados envía tipos=biometrico,contingencia cuando está en Todas', async () => {
    const consultas = [];
    servidor.use(
      http.get('/api/v1/cargas', ({ request }) => {
        consultas.push(new URL(request.url).searchParams);
        return HttpResponse.json(pagina(ITEM));
      })
    );
    renderizarRuta('/hoteleria/archivos', HOTELERIA);

    await screen.findByRole('heading', { name: 'Archivos cargados' });
    await waitFor(() => expect(consultas.length).toBeGreaterThan(0));
    expect(consultas[0].get('tipos')).toBe('biometrico,contingencia');
    expect(consultas[0].get('tipo')).toBeNull();
  });

  it('FiltrosCargas valida desde > hasta sin disparar consulta inválida', async () => {
    const consultas = [];
    servidor.use(
      http.get('/api/v1/cargas', ({ request }) => {
        consultas.push(new URL(request.url).searchParams);
        return HttpResponse.json(pagina(ITEM));
      })
    );
    renderizarRuta('/nutricion/historiales/cargas', NUTRICION);
    await screen.findByRole('heading', { name: 'Historial de cargas' });
    await waitFor(() => expect(consultas.length).toBe(1));

    fireEvent.change(screen.getByLabelText('Desde'), { target: { value: '2026-12-10' } });
    await waitFor(() => expect(consultas.length).toBe(2));
    fireEvent.change(screen.getByLabelText('Hasta'), { target: { value: '2026-12-01' } });

    expect(
      await screen.findByText('La fecha inicial no puede ser mayor que la final.')
    ).toBeInTheDocument();
    expect(consultas.length).toBe(2);
    expect(consultas.some((p) => p.get('hasta') === '2026-12-01')).toBe(false);
  });

  it('todas las rutas B2 en rutasPorRol declaran un permiso', () => {
    const rutasB2 = Object.values(RUTAS_POR_ROL)
      .flat()
      .filter((r) => r.paquete === 'B2');
    expect(rutasB2.length).toBeGreaterThan(0);
    for (const r of rutasB2) {
      expect(r.permiso).toBeTruthy();
    }
  });
});

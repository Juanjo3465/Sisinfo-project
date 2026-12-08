import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../pruebas/manejadores.js';
import { ProveedorNotificaciones } from '../../../components/ui/index.js';
import { RutasSgda } from '../../../rutas/RutasSgda.jsx';
import { ConsultaMarcaciones } from '../ConsultaMarcaciones.jsx';
import { manejadoresConsumosMedicos } from '../simulacion.js';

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
      <ProveedorNotificaciones>
        <RouterProvider router={router} />
      </ProveedorNotificaciones>
    </QueryClientProvider>
  );
}

const HOTELERIA_P7 = {
  ...USUARIOS_SEMILLA.hoteleria,
  permisos: ['cierre.ver', 'parametros.editar', 'comidas_medicos.registrar', 'cargas.biometrico'],
};

const DOCENCIA_P7 = {
  ...USUARIOS_SEMILLA.docencia,
  es_lider: false,
  rol: 'Docencia',
  rol_base: 'docencia',
  permisos: ['convenios.cargar'],
};

describe('P7 · Médicos en hotelería (consumos_medicos)', () => {
  it('renderiza Comidas de médicos para Hotelería y pasa auditoría axe', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_P7)),
      ...manejadoresConsumosMedicos
    );

    const { container } = renderizarRuta('/hoteleria/medicos/comidas');
    expect((await screen.findAllByText('CARLOS ALBERTO GÓMEZ')).length).toBeGreaterThan(0);
    expect(screen.getAllByText('DIEGO FERNANDO RUIZ').length).toBeGreaterThan(0);
    expect(screen.getByRole('button', { name: 'Nueva comida de médico' })).toBeInTheDocument();
    await auditarAxe(container);
  });

  it('muestra aviso S-40 sin convenio y maneja 409 periodo_en_revision al registrar', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_P7)),
      http.post('/api/v1/comidas-medicos', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'periodo_en_revision',
              mensaje: 'El periodo está en revisión.',
            },
          },
          { status: 409 }
        )
      ),
      ...manejadoresConsumosMedicos
    );

    const usuario = userEvent.setup();
    const { container } = renderizarRuta('/hoteleria/medicos/comidas/nueva');

    const opcionSinConvenio = await screen.findByText(/DIEGO FERNANDO RUIZ/);
    await usuario.click(opcionSinConvenio);

    expect(await screen.findByText('Médico sin convenio vigente en este mes')).toBeInTheDocument();

    // Seleccionar franja Almuerzo y guardar sin menú → exige menú explícito (S-40)
    await usuario.selectOptions(screen.getByLabelText('Franja'), '11');
    await usuario.click(screen.getByRole('button', { name: 'Guardar' }));
    expect(
      await screen.findByText(/Sin convenio vigente debes seleccionar explícitamente el menú/)
    ).toBeInTheDocument();

    // Elegir menú y enviar → 409 periodo_en_revision muestra aviso de contingencia PC-03
    const selMenu = await screen.findByLabelText(/Menú \(obligatorio\)/);
    await usuario.selectOptions(selMenu, '101');
    await usuario.click(screen.getByRole('button', { name: 'Guardar' }));
    expect(await screen.findByText('Periodo cerrado en revisión')).toBeInTheDocument();
    expect(screen.getByText(/contingencia \(PC-03\)/)).toBeInTheDocument();

    await auditarAxe(container);
  });

  it('muestra detalle, historial cambio_comida y edita con version y motivo', async () => {
    let payloadPatch = null;
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_P7)),
      http.patch('/api/v1/comidas-medicos/501', async ({ request }) => {
        payloadPatch = await request.json();
        return HttpResponse.json({
          id: 501,
          version: 2,
        });
      }),
      ...manejadoresConsumosMedicos
    );

    const usuario = userEvent.setup();
    const { container } = renderizarRuta('/hoteleria/medicos/comidas/501');

    expect(
      await screen.findByRole('heading', { name: 'Detalle de la comida de médico' })
    ).toBeInTheDocument();
    expect(screen.getAllByText('Ajuste según soporte físico').length).toBeGreaterThan(0);

    await usuario.type(screen.getByLabelText('Motivo del cambio'), 'Corrección verificada');
    await usuario.click(screen.getByRole('button', { name: 'Guardar cambios' }));

    expect(await screen.findByText('Comida de médico actualizada')).toBeInTheDocument();
    expect(payloadPatch).not.toBeNull();
    expect(payloadPatch.version).toBe(1);
    expect(payloadPatch.motivo).toBe('Corrección verificada');
    await auditarAxe(container);
  });

  it('permite a Docencia ver Comidas del médico en solo lectura (sin enlaces de edición)', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(DOCENCIA_P7)),
      ...manejadoresConsumosMedicos
    );

    const { container } = renderizarRuta('/docencia/medicos/1/comidas');
    expect(await screen.findByRole('heading', { name: 'Comidas del médico' })).toBeInTheDocument();
    expect(await screen.findByText('CARLOS ALBERTO GÓMEZ')).toBeInTheDocument();
    expect(screen.queryByText('Ver / editar')).not.toBeInTheDocument();
    await auditarAxe(container);
  });

  it('renderiza ConsultaMarcaciones reutilizable (incl. fuera de franja S-41) y pasa axe', async () => {
    servidor.use(...manejadoresConsumosMedicos);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const router = createMemoryRouter([{ path: '*', element: <ConsultaMarcaciones /> }], {
      initialEntries: ['/'],
    });
    const { container } = render(
      <QueryClientProvider client={qc}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    );

    expect(await screen.findByText('Fuera de franja')).toBeInTheDocument();
    expect(screen.getByText('Sin comida')).toBeInTheDocument();
    await auditarAxe(container);
  });

  it('filtra ConsultaComidasMedicos con ?documento= desde la URL (enlace P6)', async () => {
    let qEnviado = null;
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_P7)),
      http.get('/api/v1/comidas-medicos', ({ request }) => {
        qEnviado = new URL(request.url).searchParams.get('q');
        return HttpResponse.json({
          elementos: [],
          total: 0,
          pagina: 1,
          tamano: 50,
        });
      }),
      ...manejadoresConsumosMedicos
    );

    renderizarRuta('/hoteleria/medicos/comidas?documento=0010987654');
    expect(await screen.findByDisplayValue('0010987654')).toBeInTheDocument();
    expect(qEnviado).toBe('0010987654');
  });

  it('oculta edición y muestra aviso cuando comida.anulada es true', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA_P7)),
      http.get('/api/v1/comidas-medicos/501', () =>
        HttpResponse.json({
          id: 501,
          medico_id: 1,
          medico: { id: 1, documento: '0010987654', nombre_completo: 'CARLOS ALBERTO GÓMEZ' },
          fecha: '2026-12-07',
          franja_id: 2,
          franja_nombre: 'Almuerzo',
          menu_dieta_id: 101,
          menu_dieta_nombre: 'Almuerzo Médico',
          menu_de_convenio: true,
          origen: 'sistema',
          fila_carga_id: null,
          convenio_id: null,
          estado_convenio: 'sin_convenio',
          marcacion_id: null,
          con_marcacion: false,
          marcacion: null,
          anulada: true,
          liquidable: false,
          registrada_por: 1,
          registrada_por_nombre: 'Luis Martínez',
          registrada_en: '2026-12-07T17:00:00Z',
          version: 2,
          cambios: [],
        })
      ),
      ...manejadoresConsumosMedicos
    );

    const { container } = renderizarRuta('/hoteleria/medicos/comidas/501');
    expect(await screen.findByText('Registro anulado')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Guardar cambios' })).not.toBeInTheDocument();
    await auditarAxe(container);
  });
});

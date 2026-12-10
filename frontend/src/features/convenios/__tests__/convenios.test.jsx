import { describe, expect, it } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../pruebas/manejadores.js';
import { ProveedorNotificaciones } from '../../../components/ui/index.js';
import { RutasSgda } from '../../../rutas/RutasSgda.jsx';
import { crearManejadoresConvenios } from '../simulacion.js';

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

const DOCENCIA_GENERAL = {
  ...USUARIOS_SEMILLA.docencia,
  es_lider: false,
  rol: 'Docencia',
  rol_base: 'docencia',
  permisos: ['convenios.cargar'],
};

const DOCENCIA_LIDER = {
  ...USUARIOS_SEMILLA.docencia,
  es_lider: true,
  rol: 'Docencia · líder',
  rol_base: 'docencia',
  permisos: ['convenios.cargar', 'convenios.editar', 'festivos.editar'],
};

const HOTELERIA_GENERAL = {
  ...USUARIOS_SEMILLA.hoteleria,
  es_lider: false,
  rol: 'Hotelería',
  rol_base: 'hoteleria',
  permisos: [],
};

function configurarUsuario(usuario) {
  servidor.use(
    http.get('/api/v1/auth/me', () => HttpResponse.json(usuario)),
    http.get('/api/v1/panel', () => HttpResponse.json({ bloques: [] })),
    http.get('/api/v1/notificaciones', () =>
      HttpResponse.json({ marca: '2026-12-06T12:00:00Z', elementos: [] })
    ),
    ...crearManejadoresConvenios()
  );
}

describe('P6 T5 · Convenios del mes, Médicos y convenios y Detalle/Edición', () => {
  it('Docencia general ve Convenios del mes y Cargar Excel, pero no Nuevo convenio', async () => {
    configurarUsuario(DOCENCIA_GENERAL);
    const { container } = renderizarRuta('/docencia/convenios');

    expect((await screen.findAllByText('CARLOS ALBERTO GÓMEZ')).length).toBeGreaterThan(0);
    expect(screen.getAllByText('0010987654').length).toBeGreaterThan(0);
    expect(screen.getByRole('button', { name: 'Cargar Excel de convenios' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Nuevo convenio' })).not.toBeInTheDocument();

    await auditarAxe(container);
  });

  it('Docencia líder ve Nuevo convenio y Cargar Excel en Convenios del mes', async () => {
    configurarUsuario(DOCENCIA_LIDER);
    const { container } = renderizarRuta('/docencia/convenios');

    expect((await screen.findAllByText('CARLOS ALBERTO GÓMEZ')).length).toBeGreaterThan(0);
    expect(screen.getByRole('button', { name: 'Cargar Excel de convenios' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Nuevo convenio' })).toBeInTheDocument();

    await auditarAxe(container);
  });

  it('Hotelería consulta Médicos y convenios en solo lectura con enlace a comidas', async () => {
    configurarUsuario(HOTELERIA_GENERAL);
    const { container } = renderizarRuta('/hoteleria/medicos/convenios');

    expect((await screen.findAllByText('CARLOS ALBERTO GÓMEZ')).length).toBeGreaterThan(0);
    expect(screen.queryByRole('button', { name: 'Nuevo convenio' })).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'Cargar Excel de convenios' })
    ).not.toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: 'Ver comidas del médico' }).length).toBeGreaterThan(
      0
    );

    await auditarAxe(container);
  });

  it('Docencia general en detalle no ve Editar ni Terminar, y en /nuevo ve sin permiso', async () => {
    configurarUsuario(DOCENCIA_GENERAL);
    renderizarRuta('/docencia/convenios/101');

    expect(await screen.findByText('CARLOS ALBERTO GÓMEZ')).toBeInTheDocument();
    expect(screen.getByText('4 usadas de 20 hábiles')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Editar convenio' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Terminar convenio' })).not.toBeInTheDocument();

    renderizarRuta('/docencia/convenios/nuevo');
    expect(await screen.findByText(/no tienes permiso/i)).toBeInTheDocument();
  });

  it('Docencia líder puede editar y terminar un convenio con motivo', async () => {
    const usuario = userEvent.setup();
    configurarUsuario(DOCENCIA_LIDER);
    const { container } = renderizarRuta('/docencia/convenios/101');

    expect(await screen.findByText('CARLOS ALBERTO GÓMEZ')).toBeInTheDocument();
    await auditarAxe(container);

    // Abrir edición y guardar cambios con motivo
    await usuario.click(screen.getByRole('button', { name: 'Editar convenio' }));
    const campoMotivo = await screen.findByLabelText('Motivo del cambio');
    await usuario.type(campoMotivo, 'Ajuste de menú');
    await usuario.click(screen.getByRole('button', { name: 'Guardar cambios' }));

    expect(await screen.findByText('Convenio actualizado')).toBeInTheDocument();

    // Terminar convenio vía DialogoConfirmacion con motivo
    await usuario.click(screen.getByRole('button', { name: 'Terminar convenio' }));
    const motivoTerm = await screen.findByLabelText('Motivo');
    await usuario.type(motivoTerm, 'Retiro anticipado');
    await usuario.click(screen.getByRole('button', { name: 'Sí, terminar convenio' }));

    expect(await screen.findByText('Convenio terminado')).toBeInTheDocument();
  });

  it('Docencia líder puede crear un nuevo convenio por formulario', async () => {
    const usuario = userEvent.setup();
    configurarUsuario(DOCENCIA_LIDER);
    const { container } = renderizarRuta('/docencia/convenios/nuevo');

    const campoDoc = await screen.findByLabelText('Documento de identidad');
    await usuario.type(campoDoc, '0099887766');
    await usuario.type(screen.getByLabelText('Nombres y apellidos'), 'Elena Sofía Paredes');
    await usuario.type(screen.getByLabelText('Motivo del cambio'), 'Ingreso por formulario');
    await auditarAxe(container);

    await usuario.click(screen.getByRole('button', { name: 'Guardar convenio' }));
    expect(await screen.findByText('Convenio creado')).toBeInTheDocument();
  });

  it('muestra err.message en 409 periodo_aprobado y reutiliza claveIdempotencia al reintentar', async () => {
    const usuario = userEvent.setup();
    const clavesRecibidas = [];

    configurarUsuario(DOCENCIA_LIDER);
    servidor.use(
      http.post('/api/v1/convenios', ({ request }) => {
        clavesRecibidas.push(request.headers.get('Idempotency-Key'));
        return HttpResponse.json(
          {
            error: {
              codigo: 'periodo_aprobado',
              mensaje: 'El periodo de junio 2026 ya está aprobado.',
            },
          },
          { status: 409 }
        );
      })
    );

    renderizarRuta('/docencia/convenios/nuevo');
    await usuario.type(await screen.findByLabelText('Documento de identidad'), '0099887766');
    await usuario.type(screen.getByLabelText('Nombres y apellidos'), 'Elena Sofía Paredes');
    await usuario.type(screen.getByLabelText('Motivo del cambio'), 'Intento en periodo cerrado');
    await usuario.click(screen.getByRole('button', { name: 'Guardar convenio' }));
    expect(
      await screen.findByText('El periodo de junio 2026 ya está aprobado.')
    ).toBeInTheDocument();

    // Reintentar reutiliza la misma claveIdempotencia
    await usuario.click(screen.getByRole('button', { name: 'Guardar convenio' }));
    expect(clavesRecibidas.length).toBe(2);
    expect(clavesRecibidas[0]).toBeTruthy();
    expect(clavesRecibidas[1]).toBe(clavesRecibidas[0]);
  }, 15000);

  it('muestra err.message en 409 cambio_concurrente (invalida convenios) y error dentro del diálogo al terminar', async () => {
    const usuario = userEvent.setup();
    let recargasDetalle = 0;

    configurarUsuario(DOCENCIA_LIDER);
    servidor.use(
      http.get('/api/v1/convenios/101', () => {
        recargasDetalle += 1;
        return HttpResponse.json({
          id: 101,
          version: recargasDetalle,
          medico: { id: 1, documento: '0010987654', nombre_completo: 'CARLOS ALBERTO GÓMEZ' },
          mes: '2026-12',
          servicio_medico: { id: 1, nombre: 'ENDOCRINOLOGÍA' },
          tipo_menu: 'normal',
          observaciones: null,
          estado: 'vigente',
          cupos: [{ franja_id: 1, franja_nombre: 'Desayuno', cantidad: 20, usadas: 4 }],
          fechas_especiales: [],
          cambios: [],
        });
      }),
      http.patch('/api/v1/convenios/101', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'cambio_concurrente',
              mensaje: 'Otro usuario modificó este convenio.',
            },
          },
          { status: 409 }
        )
      ),
      http.post('/api/v1/convenios/101/terminar', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'periodo_aprobado',
              mensaje: 'No se puede terminar en periodo aprobado.',
            },
          },
          { status: 409 }
        )
      )
    );

    renderizarRuta('/docencia/convenios/101');
    expect(await screen.findByText('CARLOS ALBERTO GÓMEZ')).toBeInTheDocument();
    const recargasAntes = recargasDetalle;

    await usuario.click(screen.getByRole('button', { name: 'Editar convenio' }));
    await usuario.type(await screen.findByLabelText('Motivo del cambio'), 'Cambio simultáneo');
    await usuario.click(screen.getByRole('button', { name: 'Guardar cambios' }));
    expect(await screen.findByText('Otro usuario modificó este convenio.')).toBeInTheDocument();
    // La invalidación tras el 409 dispara un refetch asíncrono: el mensaje de error puede
    // pintarse antes de que la recarga termine. Esperamos a que ocurra en vez de leerla de una
    // vez (evita el fallo intermitente de este test).
    await waitFor(() => expect(recargasDetalle).toBeGreaterThan(recargasAntes));

    // Cancelar edición y probar error dentro del diálogo de terminar
    await usuario.click(screen.getByRole('button', { name: 'Cancelar' }));
    await usuario.click(screen.getByRole('button', { name: 'Terminar convenio' }));
    await usuario.type(await screen.findByLabelText('Motivo'), 'Retiro en mes cerrado');
    await usuario.click(screen.getByRole('button', { name: 'Sí, terminar convenio' }));
    expect(
      await screen.findByText('No se puede terminar en periodo aprobado.')
    ).toBeInTheDocument();
  }, 15000);
});

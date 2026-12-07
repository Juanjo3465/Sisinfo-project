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
});

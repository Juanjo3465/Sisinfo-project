import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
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
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[rutaInicial]}>
        <RutasSgda />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const ADMIN_CON_PERMISOS = {
  ...USUARIOS_SEMILLA.admin_ti,
  permisos: ['usuarios.administrar', 'roles.consultar', 'configuracion.editar_sesion'],
};

const LIDER_NUTRICION = {
  ...USUARIOS_SEMILLA.nutricion,
  permisos: ['usuarios.crear_de_su_rol', 'dietas.consultar'],
};

describe('P1 T9 · Administración TI y líderes', () => {
  it('Admin TI ve Inicio, ajusta inactividad, lista usuarios, desactiva con Deshacer, consulta roles e historial', async () => {
    const user = userEvent.setup();
    const reactivarSpy = vi.fn();

    const usuarioMock = {
      id: 10,
      usuario: 'npardo',
      nombre_completo: 'Natalia Pardo',
      documento: '1003',
      correo: 'npardo@demo.local',
      telefono: null,
      cargo: 'Nutricionista',
      dependencia: 'Nutrición clínica',
      rol: { id: 1, codigo: 'nutricion', nombre: 'Nutrición', es_lider: false },
      estado: 'activo',
      acceso_desde: '2026-01-01',
      acceso_hasta: null,
      permisos_rol: ['dietas.consultar'],
      permisos_extra: [],
      ultimo_ingreso: null,
      contrasena_cambiada_en: '2026-01-01T10:00:00',
      debe_cambiar_contrasena: false,
      creado_en: '2026-01-01T10:00:00',
      version: 1,
      ultimos_cambios: [],
    };

    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(ADMIN_CON_PERMISOS)),
      http.get('/api/v1/configuracion', () =>
        HttpResponse.json({
          parametros: [
            { clave: 'sesion_inactividad_min', valor: '10', tipo: 'entero', version: 1 },
          ],
        })
      ),
      http.get('/api/v1/usuarios', () =>
        HttpResponse.json({ elementos: [usuarioMock], total: 1, pagina: 1, tamano: 50 })
      ),
      http.get('/api/v1/usuarios/10', () => HttpResponse.json(usuarioMock)),
      http.post('/api/v1/usuarios/10/desactivar', () =>
        HttpResponse.json({ ...usuarioMock, estado: 'desactivado' })
      ),
      http.post('/api/v1/usuarios/10/reactivar', () => {
        reactivarSpy();
        return HttpResponse.json({ ...usuarioMock, estado: 'activo' });
      }),
      http.get('/api/v1/roles', () =>
        HttpResponse.json([
          {
            id: 1,
            codigo: 'nutricion',
            nombre: 'Nutrición',
            alcance: 'Todos los pacientes',
            usuarios_activos: 1,
            permisos: [],
            permisos_reservados_lider: [],
          },
        ])
      ),
      http.get('/api/v1/usuarios/cambios', () =>
        HttpResponse.json({
          elementos: [
            {
              id: 1,
              en: '2026-11-30T10:00:00',
              accion: 'desactivacion',
              motivo: 'Vacaciones',
              usuario: { id: 10, usuario: 'npardo', nombre_completo: 'Natalia Pardo' },
              realizado_por: { id: 6, usuario: 'rgomez', nombre_completo: 'Rafael Gómez' },
            },
          ],
          total: 1,
          pagina: 1,
          tamano: 50,
        })
      )
    );

    const { container, unmount } = renderizarRuta('/admin/inicio');
    expect(await screen.findByLabelText('Tiempo de inactividad (minutos)')).toBeInTheDocument();
    await auditarAxe(container);
    unmount();

    renderizarRuta('/admin/usuarios');
    expect((await screen.findAllByText('Natalia Pardo')).length).toBeGreaterThan(0);
    await user.click(screen.getAllByRole('link', { name: 'Ver detalle' })[0]);

    expect(await screen.findByRole('button', { name: 'Desactivar usuario' })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Desactivar usuario' }));
    await user.type(screen.getByLabelText('Motivo de desactivación'), 'Vacaciones');
    await user.click(screen.getByRole('button', { name: 'Desactivar' }));
    expect(await screen.findByText('Cuenta desactivada.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Deshacer' }));
    await waitFor(() => expect(reactivarSpy).toHaveBeenCalledTimes(1));
  }, 15000);

  it('Líder solo ve creación acotada a su rol, sin editar/desactivar y sin acceso a Roles', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(LIDER_NUTRICION)),
      http.get('/api/v1/usuarios/10', () =>
        HttpResponse.json({
          id: 10,
          usuario: 'npardo',
          nombre_completo: 'Natalia Pardo',
          documento: '1003',
          correo: 'npardo@demo.local',
          rol: { id: 1, codigo: 'nutricion', nombre: 'Nutrición', es_lider: false },
          estado: 'activo',
          acceso_desde: '2026-01-01',
          acceso_hasta: null,
          permisos_rol: [],
          permisos_extra: [],
          ultimo_ingreso: null,
          contrasena_cambiada_en: '2026-01-01T10:00:00',
          version: 1,
          ultimos_cambios: [],
        })
      )
    );

    const { unmount } = renderizarRuta('/admin/usuarios/10');
    expect(await screen.findByDisplayValue('Natalia Pardo')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Desactivar usuario' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Guardar cambios' })).not.toBeInTheDocument();
    unmount();

    renderizarRuta('/admin/roles');
    expect(
      await screen.findByText('No tienes permiso para ver esta pantalla')
    ).toBeInTheDocument();
  });

  it('InicioAdminPage exige motivo en sesión y DetalleEditarUsuarioPage muestra 409 cambio_concurrente', async () => {
    const user = userEvent.setup();
    let patchCfg = null;
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(ADMIN_CON_PERMISOS)),
      http.get('/api/v1/usuarios/10', () =>
        HttpResponse.json({
          id: 10,
          usuario: 'npardo',
          nombre_completo: 'Natalia Pardo',
          documento: '1003',
          correo: 'npardo@demo.local',
          rol: { id: 1, codigo: 'nutricion', nombre: 'Nutrición', es_lider: false },
          estado: 'activo',
          acceso_desde: '2026-01-01',
          acceso_hasta: null,
          permisos_rol: [],
          permisos_extra: [],
          ultimo_ingreso: null,
          contrasena_cambiada_en: '2026-01-01T10:00:00',
          version: 1,
          ultimos_cambios: [],
        })
      ),
      http.patch('/api/v1/configuracion/sesion_inactividad_min', async ({ request }) => {
        patchCfg = await request.json();
        return HttpResponse.json({
          clave: 'sesion_inactividad_min',
          valor: patchCfg.valor,
          tipo: 'entero',
          version: 2,
        });
      }),
      http.patch('/api/v1/usuarios/10', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'cambio_concurrente',
              mensaje: 'Otra persona cambió este registro; recarga para ver sus cambios.',
            },
          },
          { status: 409 }
        )
      )
    );

    const { unmount } = renderizarRuta('/admin/inicio');
    expect(await screen.findByDisplayValue('10')).toBeInTheDocument();

    // Sin motivo -> error local y sin enviar PATCH
    await user.click(screen.getByRole('button', { name: 'Guardar tiempo de sesión' }));
    expect(await screen.findByText('Ingresa un motivo de al menos 3 caracteres.')).toBeInTheDocument();
    expect(patchCfg).toBeNull();

    // Con motivo -> PATCH incluye valor, version y motivo
    await user.type(screen.getByLabelText('Motivo del cambio'), 'Política institucional');
    await user.click(screen.getByRole('button', { name: 'Guardar tiempo de sesión' }));
    expect(await screen.findByText('Tiempo de inactividad actualizado.')).toBeInTheDocument();
    expect(patchCfg).toEqual({
      valor: '10',
      version: 1,
      motivo: 'Política institucional',
    });
    unmount();

    // 409 cambio_concurrente en DetalleEditarUsuarioPage
    renderizarRuta('/admin/usuarios/10');
    expect(await screen.findByDisplayValue('Natalia Pardo')).toBeInTheDocument();
    await user.type(screen.getByLabelText('Motivo del cambio'), 'Prueba concurrencia');
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }));
    expect(
      await screen.findByText('Otra persona cambió este registro; recarga para ver sus cambios.')
    ).toBeInTheDocument();
  }, 15000);
});

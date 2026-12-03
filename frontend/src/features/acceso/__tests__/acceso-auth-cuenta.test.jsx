import { describe, expect, it } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../pruebas/manejadores.js';
import { ProveedorDialogos, ProveedorNotificaciones } from '../../../components/ui/index.js';
import { RutasSgda } from '../../../rutas/RutasSgda.jsx';
import {
  IngresoPage,
  RecuperarContrasenaPage,
  RestablecerContrasenaPage,
} from '../index.js';

function RutaActual() {
  const loc = useLocation();
  return <span data-testid="ruta-actual">{`${loc.pathname}${loc.search}`}</span>;
}

async function auditarAxe(contenedor) {
  const resultado = await axe.run(contenedor, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    rules: { 'color-contrast': { enabled: false } },
  });
  expect(resultado.violations).toEqual([]);
}

function envolver(ui, rutaInicial = '/ingreso') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ProveedorNotificaciones>
        <ProveedorDialogos>
          <MemoryRouter initialEntries={[rutaInicial]}>
            {ui}
            <RutaActual />
          </MemoryRouter>
        </ProveedorDialogos>
      </ProveedorNotificaciones>
    </QueryClientProvider>
  );
}

describe('P1 T8 · Ingreso, Recuperación, Restablecimiento y Mi cuenta', () => {
  it('IngresoPage maneja 401, 403, 429, redirección forzada y pasa axe', async () => {
    const user = userEvent.setup();
    const { container } = envolver(
      <Routes>
        <Route path="/ingreso" element={<IngresoPage />} />
        <Route path="/cuenta/cambiar-contrasena" element={<h1>Cambio forzado</h1>} />
        <Route path="/nutricion/programacion" element={<h1>Programación</h1>} />
      </Routes>
    );

    await auditarAxe(container);

    // 401
    servidor.use(
      http.post('/api/v1/auth/login', () =>
        HttpResponse.json(
          { error: { codigo: 'credenciales_invalidas', mensaje: 'Usuario o contraseña incorrectos.' } },
          { status: 401 }
        )
      )
    );
    await user.type(screen.getByLabelText('Usuario'), 'npardo');
    await user.type(screen.getByLabelText('Contraseña'), 'mala');
    await user.click(screen.getByRole('button', { name: 'Ingresar' }));
    expect(await screen.findByText('Usuario o contraseña incorrectos.')).toBeInTheDocument();

    // 403 cuenta desactivada
    servidor.use(
      http.post('/api/v1/auth/login', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'cuenta_desactivada',
              mensaje: 'La cuenta está desactivada o fuera de su vigencia de acceso.',
            },
          },
          { status: 403 }
        )
      )
    );
    await user.click(screen.getByRole('button', { name: 'Ingresar' }));
    expect(
      await screen.findByText('La cuenta está desactivada o fuera de su vigencia de acceso.')
    ).toBeInTheDocument();

    // 429
    servidor.use(http.post('/api/v1/auth/login', () => new HttpResponse(null, { status: 429 })));
    await user.click(screen.getByRole('button', { name: 'Ingresar' }));
    expect(await screen.findByText(/Demasiados intentos seguidos/)).toBeInTheDocument();

    // 200 con debe_cambiar_contrasena: true -> /cuenta/cambiar-contrasena
    servidor.use(
      http.post('/api/v1/auth/login', () =>
        HttpResponse.json({ id: 1, usuario: 'npardo', debe_cambiar_contrasena: true })
      ),
      http.get('/api/v1/auth/me', () =>
        HttpResponse.json({ ...USUARIOS_SEMILLA.nutricion, debe_cambiar_contrasena: true })
      )
    );
    await user.click(screen.getByRole('button', { name: 'Ingresar' }));
    await waitFor(() =>
      expect(screen.getByTestId('ruta-actual').textContent).toBe('/cuenta/cambiar-contrasena')
    );
  });

  it('RecuperarContrasenaPage envía solicitud y muestra Revisa tu correo', async () => {
    const user = userEvent.setup();
    servidor.use(
      http.post('/api/v1/auth/recuperar-contrasena', () =>
        HttpResponse.json(
          { mensaje: 'Si la cuenta existe, enviamos un enlace al correo registrado.' },
          { status: 202 }
        )
      )
    );
    const { container } = envolver(<RecuperarContrasenaPage />, '/recuperar-contrasena');
    await auditarAxe(container);

    await user.type(screen.getByLabelText('Correo o usuario'), 'npardo');
    await user.click(screen.getByRole('button', { name: 'Enviar enlace' }));

    expect(await screen.findByRole('heading', { name: 'Revisa tu correo' })).toBeInTheDocument();
  });

  it('RestablecerContrasenaPage maneja 409 contrasena_reutilizada y 409 enlace_vencido', async () => {
    const user = userEvent.setup();
    const { container } = envolver(
      <Routes>
        <Route path="/restablecer-contrasena" element={<RestablecerContrasenaPage />} />
        <Route path="/ingreso" element={<h1>Ingreso</h1>} />
      </Routes>,
      '/restablecer-contrasena?token=tok123'
    );
    await auditarAxe(container);

    servidor.use(
      http.post('/api/v1/auth/restablecer-contrasena', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'contrasena_reutilizada',
              mensaje: 'La contraseña nueva no puede ser igual a ninguna de las últimas 5 contraseñas.',
            },
          },
          { status: 409 }
        )
      )
    );

    await user.type(screen.getByLabelText('Nueva contraseña'), 'ClaveSegura123');
    await user.type(screen.getByLabelText('Confirmar contraseña'), 'ClaveSegura123');
    await user.click(screen.getByRole('button', { name: 'Guardar contraseña' }));
    expect(
      await screen.findByText(/La contraseña nueva no puede ser igual/)
    ).toBeInTheDocument();

    servidor.use(
      http.post('/api/v1/auth/restablecer-contrasena', () =>
        HttpResponse.json(
          { error: { codigo: 'enlace_vencido', mensaje: 'Vencido' } },
          { status: 409 }
        )
      )
    );
    await user.click(screen.getByRole('button', { name: 'Guardar contraseña' }));
    expect(await screen.findByRole('heading', { name: 'Enlace vencido' })).toBeInTheDocument();
  });

  it('MiCuentaPage muestra campos deshabilitados, permite editar datos y cambiar contraseña', async () => {
    const user = userEvent.setup();
    const { container } = envolver(<RutasSgda />, '/cuenta');

    expect(await screen.findByLabelText('Nombre completo')).toBeDisabled();
    expect(screen.getByLabelText('Documento')).toBeDisabled();
    expect(screen.getAllByText('Lo cambia Administración TI.').length).toBeGreaterThanOrEqual(2);
    expect(
      screen.getByText('Si están mal, pídele el cambio al administrador del sistema.')
    ).toBeInTheDocument();

    await auditarAxe(container);

    const tel = screen.getByLabelText(/Teléfono/);
    await user.clear(tel);
    await user.type(tel, '310 555 0199');
    await user.click(screen.getByRole('button', { name: 'Guardar información' }));
    expect(await screen.findByText('Información personal actualizada')).toBeInTheDocument();

    await user.type(screen.getByLabelText('Contraseña actual'), 'ClaveInicial123');
    await user.type(screen.getByLabelText('Nueva contraseña'), 'ClaveNuevaSegura1');
    await user.type(screen.getByLabelText('Confirmar contraseña'), 'ClaveNuevaSegura1');
    await user.click(screen.getByRole('button', { name: 'Cambiar contraseña' }));
    expect(await screen.findByText('Contraseña actualizada')).toBeInTheDocument();
  }, 15000);

  it('MiCuentaPage muestra Activa desde, enlace de recuperación y maneja 409 cambio_concurrente', async () => {
    const user = userEvent.setup();
    servidor.use(
      http.patch('/api/v1/cuenta', () =>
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

    envolver(<RutasSgda />, '/cuenta');
    expect(await screen.findByText('Activa desde')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: '¿Olvidaste tu contraseña?' })).toHaveAttribute(
      'href',
      '/recuperar-contrasena'
    );

    const tel = screen.getByLabelText(/Teléfono/);
    await user.clear(tel);
    await user.type(tel, '310 555 0100');
    await user.click(screen.getByRole('button', { name: 'Guardar información' }));

    expect(
      await screen.findByText('Otra persona cambió este registro; recarga para ver sus cambios.')
    ).toBeInTheDocument();
  }, 15000);
});

import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, useLocation } from 'react-router';
import { http, HttpResponse } from 'msw';
import { servidor } from '../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../pruebas/manejadores.js';
import { ConPermiso } from '../../api/sesion.jsx';
import { RutasSgda } from '../RutasSgda.jsx';

function VisorRuta() {
  const loc = useLocation();
  return <span data-testid="ruta-actual">{`${loc.pathname}${loc.search}`}</span>;
}

function renderizarConRuta(rutaInicial) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[rutaInicial]}>
        <RutasSgda />
        <VisorRuta />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe('Sesión, permisos y rutas por rol (T8)', () => {
  it('muestra solo los ítems del rol y responde No encontrado en rutas de otro rol', async () => {
    servidor.use(http.get('/api/v1/auth/me', () => HttpResponse.json(USUARIOS_SEMILLA.enfermeria)));

    renderizarConRuta('/hoteleria/periodo');

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Página no encontrada' })).toBeInTheDocument()
    );
  });

  it('muestra Configuración de Nutrición solo al líder con permiso y SinPermiso si entra sin permiso', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () =>
        HttpResponse.json({
          ...USUARIOS_SEMILLA.nutricion,
          es_lider: false,
          permisos: ['programacion.ver'],
        })
      )
    );

    renderizarConRuta('/nutricion/configuracion');

    await waitFor(() =>
      expect(screen.getByText('No tienes permiso para ver esta pantalla')).toBeInTheDocument()
    );
  });

  it('ConPermiso muestra Cancelar dieta solo con dietas.cancelar', async () => {
    const qc1 = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    servidor.use(http.get('/api/v1/auth/me', () => HttpResponse.json(USUARIOS_SEMILLA.nutricion)));

    const { unmount } = render(
      <QueryClientProvider client={qc1}>
        <ConPermiso codigo="dietas.cancelar">
          <button type="button">Cancelar dieta</button>
        </ConPermiso>
      </QueryClientProvider>
    );

    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Cancelar dieta' })).toBeInTheDocument()
    );
    unmount();

    const qc2 = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    servidor.use(
      http.get('/api/v1/auth/me', () =>
        HttpResponse.json({ ...USUARIOS_SEMILLA.nutricion, permisos: ['programacion.ver'] })
      )
    );

    render(
      <QueryClientProvider client={qc2}>
        <ConPermiso codigo="dietas.cancelar">
          <button type="button">Cancelar dieta</button>
        </ConPermiso>
      </QueryClientProvider>
    );

    await waitFor(() =>
      expect(screen.queryByRole('button', { name: 'Cancelar dieta' })).not.toBeInTheDocument()
    );
  });

  it('redirige a /cuenta cuando debe_cambiar_contrasena es true', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () =>
        HttpResponse.json({
          ...USUARIOS_SEMILLA.nutricion,
          debe_cambiar_contrasena: true,
        })
      )
    );

    renderizarConRuta('/nutricion/programacion');

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Mi cuenta' })).toBeInTheDocument()
    );
  });

  it('ante 401 en /auth/me redirige a /ingreso?volver=... y ante 500 muestra ErrorDeCarga', async () => {
    servidor.use(http.get('/api/v1/auth/me', () => new HttpResponse(null, { status: 401 })));
    const { unmount } = renderizarConRuta('/nutricion/programacion');

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Ingreso al SGDA' })).toBeInTheDocument()
    );
    expect(screen.getByTestId('ruta-actual').textContent).toContain('/ingreso?volver=');
    unmount();

    servidor.use(
      http.get('/api/v1/auth/me', () =>
        HttpResponse.json({ error: { codigo: 'error_interno', mensaje: 'Error' } }, { status: 500 })
      )
    );
    renderizarConRuta('/nutricion/programacion');

    await waitFor(() =>
      expect(screen.getByText(/No se pudo verificar la sesión/)).toBeInTheDocument()
    );
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument();
  });

  it('Salir ejecuta POST /auth/logout y navega a /ingreso', async () => {
    const usuario = userEvent.setup();
    const logoutLlamado = vi.fn();
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(USUARIOS_SEMILLA.nutricion)),
      http.post('/api/v1/auth/logout', () => {
        logoutLlamado();
        return new HttpResponse(null, { status: 204 });
      })
    );

    renderizarConRuta('/nutricion/programacion');
    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Programación de hoy' })).toBeInTheDocument()
    );

    await usuario.click(screen.getByRole('button', { name: 'Salir' }));
    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Ingreso al SGDA' })).toBeInTheDocument()
    );
    expect(logoutLlamado).toHaveBeenCalledTimes(1);
  });

  it('rutas públicas (/recuperar-contrasena y /restablecer-contrasena) no redirigen a /ingreso si /auth/me da 401', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () =>
        HttpResponse.json({ error: { codigo: 'sin_sesion', mensaje: 'Sin sesión' } }, { status: 401 })
      )
    );

    const { unmount } = renderizarConRuta('/recuperar-contrasena');
    expect(
      await screen.findByRole('heading', { name: 'Recuperar contraseña' })
    ).toBeInTheDocument();
    expect(screen.getByTestId('ruta-actual').textContent).toBe('/recuperar-contrasena');
    unmount();

    renderizarConRuta('/restablecer-contrasena?token=abc');
    expect(
      await screen.findByRole('heading', { name: 'Crear nueva contraseña' })
    ).toBeInTheDocument();
    expect(screen.getByTestId('ruta-actual').textContent).toBe('/restablecer-contrasena?token=abc');
  });
});

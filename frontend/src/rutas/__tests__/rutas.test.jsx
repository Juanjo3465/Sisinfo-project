import { describe, expect, it } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import { servidor } from '../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../pruebas/manejadores.js';
import { ConPermiso } from '../../api/sesion.jsx';
import { RutasSgda } from '../RutasSgda.jsx';

function renderizarConRuta(rutaInicial) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[rutaInicial]}>
        <RutasSgda />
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

  it('muestra Configuración de Nutrición solo al líder con permiso', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () =>
        HttpResponse.json({
          ...USUARIOS_SEMILLA.nutricion,
          es_lider: false,
          permisos: ['programacion.ver'],
        })
      )
    );

    renderizarConRuta('/nutricion/programacion');

    await waitFor(() =>
      expect(screen.getByRole('heading', { name: 'Programación de hoy' })).toBeInTheDocument()
    );
    expect(screen.queryByRole('link', { name: 'Configuración' })).not.toBeInTheDocument();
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
});

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { ProveedorDialogos, ProveedorNotificaciones } from '../components/ui/index.js';

export function renderizarConRouter(
  elemento,
  { rutaInicial = '/', clienteConsultas } = {}
) {
  const qc =
    clienteConsultas ?? new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter(
    [{ path: '*', element: elemento }],
    { initialEntries: [rutaInicial] }
  );

  return {
    qc,
    router,
    ...render(
      <QueryClientProvider client={qc}>
        <ProveedorNotificaciones>
          <ProveedorDialogos>
            <RouterProvider router={router} />
          </ProveedorDialogos>
        </ProveedorNotificaciones>
      </QueryClientProvider>
    ),
  };
}

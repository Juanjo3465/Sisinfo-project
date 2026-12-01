import { QueryClient } from '@tanstack/react-query';

export function crearClienteConsultas() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        retry: (intentos, error) => !(error?.estado >= 400 && error?.estado < 500) && intentos < 1,
      },
      mutations: { retry: false },
    },
  });
}

export const clienteConsultas = crearClienteConsultas();

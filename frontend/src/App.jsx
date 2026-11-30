import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter } from 'react-router';

const clienteConsultas = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: (intentos, error) => !(error?.estado >= 400 && error?.estado < 500) && intentos < 1,
    },
    mutations: { retry: false },
  },
});

export function App() {
  return (
    <QueryClientProvider client={clienteConsultas}>
      <BrowserRouter>
        <main>
          <h1>SGDA · Sistema de Gestión de Dietas y Alimentación</h1>
        </main>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

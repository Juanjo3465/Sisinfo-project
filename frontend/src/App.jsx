import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Route, Routes } from 'react-router';
import { PaginaComponentes } from './rutas/PaginaComponentes.jsx';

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
        <Routes>
          <Route
            path="/"
            element={
              <main>
                <h1>SGDA · Sistema de Gestión de Dietas y Alimentación</h1>
              </main>
            }
          />
          {import.meta.env.DEV ? (
            <Route path="/_componentes" element={<PaginaComponentes />} />
          ) : null}
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

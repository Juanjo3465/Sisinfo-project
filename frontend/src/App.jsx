import { QueryClientProvider } from '@tanstack/react-query';
import { createBrowserRouter, RouterProvider } from 'react-router';
import { clienteConsultas } from './api/consultas.js';
import { ProveedorDialogos } from './components/ui/DialogoConfirmacion/ProveedorDialogos.jsx';
import { ProveedorNotificaciones } from './components/ui/Notificacion/ProveedorNotificaciones.jsx';
import { ProveedorTema } from './ContextoTema.jsx';
import { RutasSgda } from './rutas/RutasSgda.jsx';

const enrutador = createBrowserRouter([
  {
    path: '*',
    element: <RutasSgda />,
  },
]);

export function App() {
  return (
    <QueryClientProvider client={clienteConsultas}>
      <ProveedorTema>
        <ProveedorNotificaciones>
          <ProveedorDialogos>
            <RouterProvider router={enrutador} />
          </ProveedorDialogos>
        </ProveedorNotificaciones>
      </ProveedorTema>
    </QueryClientProvider>
  );
}

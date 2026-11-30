import { useState } from 'react';
import { QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter } from 'react-router';
import { clienteConsultas } from './api/consultas.js';
import { ProveedorDialogos } from './components/ui/DialogoConfirmacion/ProveedorDialogos.jsx';
import { ProveedorNotificaciones } from './components/ui/Notificacion/ProveedorNotificaciones.jsx';
import { RutasSgda } from './rutas/RutasSgda.jsx';

export function App() {
  const [tema, setTema] = useState('claro');

  const alternarTema = () => {
    const siguiente = tema === 'claro' ? 'oscuro' : 'claro';
    setTema(siguiente);
    document.documentElement.setAttribute('data-tema', siguiente);
  };

  return (
    <QueryClientProvider client={clienteConsultas}>
      <ProveedorNotificaciones>
        <ProveedorDialogos>
          <BrowserRouter>
            <RutasSgda tema={tema} alCambiarTema={alternarTema} />
          </BrowserRouter>
        </ProveedorDialogos>
      </ProveedorNotificaciones>
    </QueryClientProvider>
  );
}

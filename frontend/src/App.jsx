import { useEffect, useState } from 'react';
import { QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter } from 'react-router';
import { clienteConsultas } from './api/consultas.js';
import { ProveedorDialogos } from './components/ui/DialogoConfirmacion/ProveedorDialogos.jsx';
import { ProveedorNotificaciones } from './components/ui/Notificacion/ProveedorNotificaciones.jsx';
import { guardarPreferencia, leerPreferencias } from './preferencias.js';
import { RutasSgda } from './rutas/RutasSgda.jsx';

export function App() {
  const [tema, setTema] = useState(() => leerPreferencias().tema);

  useEffect(() => {
    document.documentElement.setAttribute('data-tema', tema);
  }, [tema]);

  const alternarTema = () => {
    setTema((actual) => {
      const siguiente = actual === 'claro' ? 'oscuro' : 'claro';
      guardarPreferencia('tema', siguiente);
      return siguiente;
    });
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

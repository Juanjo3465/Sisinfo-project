import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './assets/fuentes/fuentes.css';
import './tokens/tokens.css';
import { registrarPeticiones } from './features/peticiones/index.js';
import { App } from './App.jsx';

async function iniciar() {
  // Registro explícito de los slots que aportan los módulos (M-5), antes de renderizar.
  registrarPeticiones();

  if (import.meta.env.DEV && import.meta.env.VITE_USAR_MSW === 'true') {
    const { trabajadorMsw } = await import('./pruebas/navegador.js');
    await trabajadorMsw.start({ onUnhandledRequest: 'bypass' });
  }

  createRoot(document.getElementById('root')).render(
    <StrictMode>
      <App />
    </StrictMode>
  );
}

iniciar();

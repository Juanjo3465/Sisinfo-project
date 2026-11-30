import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './assets/fuentes/fuentes.css';
import { App } from './App.jsx';

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>
);

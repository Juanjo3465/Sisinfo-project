import { setupWorker } from 'msw/browser';
// navegador.js es el worker MSW de desarrollo (se carga solo en dev); usa a propósito la
// simulación interna del feature, por eso se silencia la regla en esta línea.
// eslint-disable-next-line sgda/sin-import-interno-feature
import { crearManejadoresPeticiones } from '../features/peticiones/simulacion.js';
import { manejadoresBase } from './manejadores.js';

// En desarrollo, peticiones aporta su simulación completa (GET/POST/PATCH, catálogos y
// pacientes) para que el modo demo tenga datos reales de peticiones, no solo los stubs GET
// vacíos del conjunto base (H-6). Va primero para ganarles. El servidor de pruebas
// (`servidor.js`) sigue con `manejadoresBase` a secas: cada prueba decide su propio estado
// con `crearManejadoresPeticiones`.
export const trabajadorMsw = setupWorker(...crearManejadoresPeticiones(), ...manejadoresBase);

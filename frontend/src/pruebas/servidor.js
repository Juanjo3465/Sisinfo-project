import { setupServer } from 'msw/node';
import { manejadoresBase } from './manejadores.js';

export const servidor = setupServer(...manejadoresBase);

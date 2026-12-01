import { setupWorker } from 'msw/browser';
import { manejadoresBase } from './manejadores.js';

export const trabajadorMsw = setupWorker(...manejadoresBase);

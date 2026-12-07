
import '@testing-library/jest-dom/vitest';
import { afterAll, afterEach, beforeAll } from 'vitest';
import { cleanup } from '@testing-library/react';
import { servidor } from './servidor.js';

// Almacenamiento local simulado para las pruebas.
const almacenamiento = new Map();

const localStorageMock = {
  getItem(clave) {
    return almacenamiento.has(clave) ? almacenamiento.get(clave) : null;
  },
  setItem(clave, valor) {
    almacenamiento.set(String(clave), String(valor));
  },
  removeItem(clave) {
    almacenamiento.delete(clave);
  },
  clear() {
    almacenamiento.clear();
  },
  key(indice) {
    return [...almacenamiento.keys()][indice] ?? null;
  },
  get length() {
    return almacenamiento.size;
  },
};

Object.defineProperty(globalThis, 'localStorage', {
  configurable: true,
  value: localStorageMock,
});

if (typeof window !== 'undefined') {
  Object.defineProperty(window, 'localStorage', {
    configurable: true,
    value: localStorageMock,
  });
}

beforeAll(() => servidor.listen({ onUnhandledRequest: 'error' }));

afterEach(() => {
  servidor.resetHandlers();
  cleanup();
  localStorageMock.clear();
});

afterAll(() => servidor.close());

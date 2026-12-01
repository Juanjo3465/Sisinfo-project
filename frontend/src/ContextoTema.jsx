import { createContext, useContext, useEffect, useState } from 'react';
import { guardarPreferencia, leerPreferencias } from './preferencias.js';

const ContextoTema = createContext({ tema: 'claro', alternarTema: () => {} });

export function ProveedorTema({ children }) {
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

  return <ContextoTema.Provider value={{ tema, alternarTema }}>{children}</ContextoTema.Provider>;
}

export function useTema() {
  return useContext(ContextoTema);
}

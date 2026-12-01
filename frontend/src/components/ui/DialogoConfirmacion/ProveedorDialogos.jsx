import { createContext, useCallback, useContext, useState } from 'react';
import { DialogoConfirmacion } from './DialogoConfirmacion.jsx';

const ContextoDialogos = createContext(null);

export function ProveedorDialogos({ children }) {
  const [cola, setCola] = useState([]);

  const confirmar = useCallback((opciones) => {
    return new Promise((resolve) => {
      setCola((prev) => [...prev, { opciones, resolve }]);
    });
  }, []);

  const actual = cola[0] ?? null;

  const responder = (aceptado) => {
    if (!actual) return;
    actual.resolve(aceptado);
    setCola((prev) => prev.slice(1));
  };

  return (
    <ContextoDialogos.Provider value={{ confirmar }}>
      {children}
      <DialogoConfirmacion
        abierto={Boolean(actual)}
        titulo={actual?.opciones?.titulo ?? ''}
        mensaje={actual?.opciones?.mensaje ?? ''}
        textoConfirmar={actual?.opciones?.textoConfirmar ?? 'Sí, confirmar'}
        textoCancelar={actual?.opciones?.textoCancelar ?? 'Cancelar'}
        tipoConfirmar={actual?.opciones?.tipoConfirmar ?? 'Primario'}
        alConfirmar={() => responder(true)}
        alCancelar={() => responder(false)}
      >
        {actual?.opciones?.resumen ?? null}
      </DialogoConfirmacion>
    </ContextoDialogos.Provider>
  );
}

export function useDialogos() {
  const ctx = useContext(ContextoDialogos);
  if (!ctx) {
    throw new Error('useDialogos debe usarse dentro de ProveedorDialogos');
  }
  return ctx;
}

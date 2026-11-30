import { createContext, useCallback, useContext, useRef, useState } from 'react';
import { DialogoConfirmacion } from './DialogoConfirmacion.jsx';

const ContextoDialogos = createContext(null);

export function ProveedorDialogos({ children }) {
  const [solicitud, setSolicitud] = useState(null);
  const resolvedorRef = useRef(null);

  const confirmar = useCallback((opciones) => {
    return new Promise((resolve) => {
      resolvedorRef.current = resolve;
      setSolicitud(opciones);
    });
  }, []);

  const responder = (aceptado) => {
    setSolicitud(null);
    resolvedorRef.current?.(aceptado);
    resolvedorRef.current = null;
  };

  return (
    <ContextoDialogos.Provider value={{ confirmar }}>
      {children}
      <DialogoConfirmacion
        abierto={Boolean(solicitud)}
        titulo={solicitud?.titulo ?? ''}
        mensaje={solicitud?.mensaje ?? ''}
        textoConfirmar={solicitud?.textoConfirmar ?? 'Sí, confirmar'}
        textoCancelar={solicitud?.textoCancelar ?? 'Cancelar'}
        tipoConfirmar={solicitud?.tipoConfirmar ?? 'Primario'}
        alConfirmar={() => responder(true)}
        alCancelar={() => responder(false)}
      >
        {solicitud?.resumen ?? null}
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

import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { Notificacion } from './Notificacion.jsx';
import estilos from './ProveedorNotificaciones.module.css';

const ContextoNotificaciones = createContext(null);

export function ProveedorNotificaciones({ children }) {
  const [actual, setActual] = useState(null);
  const temporizadorRef = useRef(null);

  const cerrar = useCallback(() => {
    clearTimeout(temporizadorRef.current);
    setActual(null);
  }, []);

  const notificar = useCallback(
    ({ mensaje, accion, alHacer, esError = false, deshacer = false }) => {
      clearTimeout(temporizadorRef.current);

      const textoAccion =
        accion ?? (deshacer ? 'Deshacer' : esError && alHacer ? 'Reintentar' : undefined);
      const duracion = esError ? null : textoAccion === 'Deshacer' ? 5000 : 2500;

      setActual({
        id: Date.now(),
        mensaje,
        esError,
        accionObj:
          textoAccion && alHacer ? { texto: textoAccion, alHacerClic: alHacer } : undefined,
      });

      if (duracion !== null) {
        temporizadorRef.current = setTimeout(() => {
          setActual(null);
        }, duracion);
      }
    },
    []
  );

  const notificarDescarga = useCallback(() => {
    notificar({ mensaje: 'Archivo descargado · revisa tu carpeta de descargas' });
  }, [notificar]);

  useEffect(() => () => clearTimeout(temporizadorRef.current), []);

  return (
    <ContextoNotificaciones.Provider value={{ notificar, notificarDescarga, cerrar }}>
      {children}
      {actual ? (
        <div className={estilos.contenedor}>
          <Notificacion
            mensaje={actual.mensaje}
            esError={actual.esError}
            mostrarAccion={Boolean(actual.accionObj)}
            accion={actual.accionObj}
            alCerrar={cerrar}
          />
        </div>
      ) : null}
    </ContextoNotificaciones.Provider>
  );
}

export function useNotificaciones() {
  const ctx = useContext(ContextoNotificaciones);
  if (!ctx) {
    throw new Error('useNotificaciones debe usarse dentro de ProveedorNotificaciones');
  }
  return ctx;
}

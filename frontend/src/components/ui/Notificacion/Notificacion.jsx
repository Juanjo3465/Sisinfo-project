import { useEffect } from 'react';
import estilos from './Notificacion.module.css';

export function Notificacion({
  mensaje,
  accion,
  mostrarAccion = false,
  esError = false,
  alCerrar,
  className = '',
}) {
  useEffect(() => {
    if (!alCerrar) return undefined;
    const alPresionarTecla = (e) => {
      if (e.key === 'Escape') alCerrar();
    };
    window.addEventListener('keydown', alPresionarTecla);
    return () => window.removeEventListener('keydown', alPresionarTecla);
  }, [alCerrar]);

  return (
    <div
      role="status"
      aria-live={esError ? 'assertive' : 'polite'}
      className={`${estilos.notificacion} ${esError ? estilos.error : ''} ${className}`.trim()}
    >
      <span className={`${estilos.mensaje} texto-secundario`}>{mensaje}</span>
      <div className={estilos.acciones}>
        {mostrarAccion && accion ? (
          <button
            type="button"
            onClick={accion.alHacerClic}
            className={`${estilos.accion} texto-secundario-fuerte`}
          >
            {accion.texto}
          </button>
        ) : null}
        {alCerrar ? (
          <button
            type="button"
            onClick={alCerrar}
            aria-label="Cerrar notificación"
            className={`${estilos.cerrar} texto-leyenda-fuerte`}
          >
            Cerrar
          </button>
        ) : null}
      </div>
    </div>
  );
}

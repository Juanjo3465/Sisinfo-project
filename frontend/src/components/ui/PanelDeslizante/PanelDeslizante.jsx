import { useEffect, useId, useRef } from 'react';
import { Boton } from '../Boton/Boton.jsx';
import estilos from './PanelDeslizante.module.css';

export function PanelDeslizante({ abierto, titulo, alCerrar, children }) {
  const idTitulo = useId();
  const refPanel = useRef(null);
  const refOrigen = useRef(null);

  useEffect(() => {
    if (!abierto) return undefined;
    refOrigen.current = document.activeElement;
    refPanel.current?.querySelector('button, [href], input')?.focus();

    const alPresionar = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        alCerrar?.();
      }
    };
    window.addEventListener('keydown', alPresionar);
    return () => {
      window.removeEventListener('keydown', alPresionar);
      if (refOrigen.current && typeof refOrigen.current.focus === 'function') {
        refOrigen.current.focus();
      }
    };
  }, [abierto, alCerrar]);

  if (!abierto) return null;

  return (
    <div
      className={estilos.velo}
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) alCerrar?.();
      }}
    >
      <div
        ref={refPanel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={idTitulo}
        className={estilos.panel}
      >
        <div className={estilos.cabecera}>
          <h2 id={idTitulo} className={`${estilos.titulo} texto-titulo`}>
            {titulo}
          </h2>
          <Boton tipo="Secundario" texto="Cerrar" alHacerClic={alCerrar} />
        </div>
        <div className={estilos.cuerpo}>{children}</div>
      </div>
    </div>
  );
}

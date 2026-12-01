import { useEffect, useId, useRef } from 'react';
import { Boton } from '../Boton/Boton.jsx';
import estilos from './PanelDeslizante.module.css';

const SELECTOR_ENFOCABLES =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function PanelDeslizante({ abierto, titulo, alCerrar, children }) {
  const idTitulo = useId();
  const refPanel = useRef(null);
  const refOrigen = useRef(null);

  useEffect(() => {
    if (!abierto) return undefined;
    refOrigen.current = document.activeElement;
    refPanel.current?.querySelector(SELECTOR_ENFOCABLES)?.focus();

    const alPresionar = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        alCerrar?.();
        return;
      }
      if (e.key === 'Tab' && refPanel.current) {
        const enfocables = Array.from(refPanel.current.querySelectorAll(SELECTOR_ENFOCABLES));
        if (enfocables.length === 0) return;
        const primero = enfocables[0];
        const ultimo = enfocables[enfocables.length - 1];
        if (e.shiftKey && document.activeElement === primero) {
          e.preventDefault();
          ultimo.focus();
        } else if (!e.shiftKey && document.activeElement === ultimo) {
          e.preventDefault();
          primero.focus();
        }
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

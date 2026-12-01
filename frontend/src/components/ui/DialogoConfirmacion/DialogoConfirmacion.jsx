import { useEffect, useId, useRef } from 'react';
import { Boton } from '../Boton/Boton.jsx';
import estilos from './DialogoConfirmacion.module.css';

const SELECTOR_ENFOCABLES =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function DialogoConfirmacion({
  abierto,
  titulo,
  mensaje,
  textoConfirmar = 'Sí, confirmar',
  textoCancelar = 'Cancelar',
  tipoConfirmar = 'Primario',
  alConfirmar,
  alCancelar,
  children,
}) {
  const idTitulo = useId();
  const idMensaje = useId();
  const refDialogo = useRef(null);
  const refOrigen = useRef(null);

  useEffect(() => {
    if (!abierto) return undefined;
    refOrigen.current = document.activeElement;
    refDialogo.current?.querySelector(SELECTOR_ENFOCABLES)?.focus();

    const alPresionar = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        alCancelar?.();
        return;
      }
      if (e.key === 'Tab' && refDialogo.current) {
        const enfocables = Array.from(refDialogo.current.querySelectorAll(SELECTOR_ENFOCABLES));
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
  }, [abierto, alCancelar]);

  if (!abierto) return null;

  return (
    <div className={estilos.velo} role="presentation">
      <div
        ref={refDialogo}
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={idTitulo}
        aria-describedby={idMensaje}
        className={estilos.dialogo}
      >
        <h2 id={idTitulo} className={`${estilos.titulo} texto-titulo`}>
          {titulo}
        </h2>
        <p id={idMensaje} className={`${estilos.mensaje} texto-cuerpo`}>
          {mensaje}
        </p>
        {children ? <div className={estilos.extra}>{children}</div> : null}
        <div className={estilos.botones}>
          <Boton tipo="Secundario" texto={textoCancelar} alHacerClic={alCancelar} />
          <Boton tipo={tipoConfirmar} texto={textoConfirmar} alHacerClic={alConfirmar} />
        </div>
      </div>
    </div>
  );
}

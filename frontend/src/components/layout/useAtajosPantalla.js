import { useEffect } from 'react';

export function useAtajosPantalla({
  refBuscador,
  alNavegarFila,
  cantidadFilas = 0,
  indiceActivo = -1,
}) {
  useEffect(() => {
    const alPresionar = (e) => {
      const etiqueta = e.target?.tagName?.toLowerCase();
      const escribiendo =
        etiqueta === 'input' ||
        etiqueta === 'textarea' ||
        etiqueta === 'select' ||
        e.target?.isContentEditable;

      if (e.key === '/' && !escribiendo && refBuscador?.current) {
        e.preventDefault();
        refBuscador.current.focus();
        return;
      }

      if (!escribiendo && cantidadFilas > 0 && alNavegarFila) {
        if (e.key === 'ArrowDown') {
          e.preventDefault();
          alNavegarFila(Math.min(cantidadFilas - 1, indiceActivo + 1));
        } else if (e.key === 'ArrowUp') {
          e.preventDefault();
          alNavegarFila(Math.max(0, indiceActivo - 1));
        }
      }
    };

    window.addEventListener('keydown', alPresionar);
    return () => window.removeEventListener('keydown', alPresionar);
  }, [refBuscador, alNavegarFila, cantidadFilas, indiceActivo]);
}

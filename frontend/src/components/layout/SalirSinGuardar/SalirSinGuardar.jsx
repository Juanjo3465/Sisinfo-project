import { useEffect } from 'react';
import { useBlocker } from 'react-router';
import { DialogoConfirmacion } from '../../ui/DialogoConfirmacion/DialogoConfirmacion.jsx';

export function SalirSinGuardar({ hayCambios = false }) {
  const bloqueador = useBlocker(
    ({ currentLocation, nextLocation }) =>
      hayCambios && currentLocation.pathname !== nextLocation.pathname
  );

  useEffect(() => {
    if (!hayCambios) return undefined;
    const antesDeSalir = (e) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', antesDeSalir);
    return () => window.removeEventListener('beforeunload', antesDeSalir);
  }, [hayCambios]);

  return (
    <DialogoConfirmacion
      abierto={bloqueador.state === 'blocked'}
      titulo="¿Salir sin guardar?"
      mensaje="Tienes cambios sin guardar. Si sales ahora, se perderán."
      textoCancelar="Seguir editando"
      textoConfirmar="Sí, salir sin guardar"
      tipoConfirmar="Alerta"
      alCancelar={() => bloqueador.reset?.()}
      alConfirmar={() => bloqueador.proceed?.()}
    />
  );
}

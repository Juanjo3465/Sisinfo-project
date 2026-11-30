import { useEffect, useState } from 'react';
import { useLocation } from 'react-router';

export function useResaltarAlVolver(idExplicito, duracionMs = 4000) {
  const ubicacion = useLocation();
  const idObjetivo = idExplicito ?? ubicacion.state?.resaltadoId ?? null;
  const [idExpirado, setIdExpirado] = useState(null);

  useEffect(() => {
    if (!idObjetivo) return undefined;
    const t = setTimeout(() => setIdExpirado(idObjetivo), duracionMs);
    return () => clearTimeout(t);
  }, [idObjetivo, duracionMs]);

  const idResaltado = idObjetivo && idObjetivo !== idExpirado ? idObjetivo : null;

  return {
    idResaltado,
    esResaltado: (id) => idResaltado !== null && id === idResaltado,
  };
}

import { useEffect, useState } from 'react';
import { useLocation } from 'react-router';

export function useResaltarAlVolver(idExplicito, duracionMs = 4000) {
  const ubicacion = useLocation();
  const idObjetivo = idExplicito ?? ubicacion.state?.resaltadoId ?? null;
  const llaveVisita = idObjetivo ? `${ubicacion.key}:${idObjetivo}` : null;
  const [llaveExpirada, setLlaveExpirada] = useState(null);

  useEffect(() => {
    if (!llaveVisita) return undefined;
    const t = setTimeout(() => setLlaveExpirada(llaveVisita), duracionMs);
    return () => clearTimeout(t);
  }, [llaveVisita, duracionMs]);

  const idResaltado = llaveVisita && llaveVisita !== llaveExpirada ? idObjetivo : null;

  return {
    idResaltado,
    esResaltado: (id) => idResaltado !== null && id === idResaltado,
  };
}

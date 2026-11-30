import { useQuery } from '@tanstack/react-query';
import { api } from './cliente.js';

export const CLAVE_SESION = ['acceso', 'yo'];

export function useSesion() {
  const consulta = useQuery({
    queryKey: CLAVE_SESION,
    queryFn: () => api('/auth/me'),
    retry: false,
  });

  const usuario = consulta.data ?? null;
  const permisos = new Set(usuario?.permisos ?? []);

  const puede = (codigo) => {
    if (!codigo) return true;
    return permisos.has(codigo);
  };

  return {
    ...consulta,
    usuario,
    puede,
  };
}

export function ConPermiso({ codigo, children, alternativa = null }) {
  const { puede } = useSesion();
  return puede(codigo) ? children : alternativa;
}

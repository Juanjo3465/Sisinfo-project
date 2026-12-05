import { useCallback, useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from './cliente.js';

export const CLAVE_SESION = ['acceso', 'yo'];

export function useSesion({ habilitado = true } = {}) {
  const consulta = useQuery({
    queryKey: CLAVE_SESION,
    queryFn: () => api('/auth/me'),
    enabled: habilitado,
    retry: false,
  });

  const usuario = consulta.data ?? null;
  const listaPermisos = usuario?.permisos;
  const permisos = useMemo(() => new Set(listaPermisos ?? []), [listaPermisos]);

  const puede = useCallback(
    (codigo) => {
      if (!codigo) return true;
      return permisos.has(codigo);
    },
    [permisos]
  );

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

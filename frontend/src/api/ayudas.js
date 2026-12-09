import { useCallback, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from './cliente.js';

export function useClaveIdempotencia() {
  const [clave, setClave] = useState(() => crypto.randomUUID());
  const renovar = useCallback(() => {
    const nueva = crypto.randomUUID();
    setClave(nueva);
    return nueva;
  }, []);
  return { clave, renovar };
}

export function useTrabajo(trabajoId, { rutaBase = '/trabajos', intervaloMs = 2500 } = {}) {
  return useQuery({
    queryKey: ['trabajos', 'detalle', { trabajoId }],
    queryFn: () => api(`${rutaBase}/${trabajoId}`),
    enabled: Boolean(trabajoId),
    refetchInterval: (consulta) => {
      const estado = consulta.state.data?.estado;
      if (!estado || estado === 'pendiente' || estado === 'en_proceso') {
        return intervaloMs;
      }
      return false;
    },
    refetchIntervalInBackground: false,
  });
}

export function useAccionConConfirmacion(ejecutar) {
  const { clave, renovar } = useClaveIdempotencia();
  const [confirmacionPendiente, setConfirmacionPendiente] = useState(null);
  const [ultimoArgumento, setUltimoArgumento] = useState(undefined);
  const [cargando, setCargando] = useState(false);

  const lanzar = useCallback(
    async (datos) => {
      setCargando(true);
      try {
        const res = await ejecutar(datos, { claveIdempotencia: clave, confirmar: false });
        setConfirmacionPendiente(null);
        renovar();
        return res;
      } catch (err) {
        if (err?.estado === 409 && err?.codigo === 'requiere_confirmacion') {
          setUltimoArgumento(datos);
          setConfirmacionPendiente({
            mensaje: err.message,
            efectos: err.efectos,
          });
          return null;
        }
        throw err;
      } finally {
        setCargando(false);
      }
    },
    [ejecutar, clave, renovar]
  );

  // H-e/D6: `confirmar(extra)` fusiona campos extra (p. ej. `justificacion`) sobre el último
  // argumento. Solo se fusiona un objeto plano (incluido `Object.create(null)`): así un evento
  // de onClick —cuyo prototipo no es `Object.prototype`— no contamina el cuerpo.
  const confirmar = useCallback(
    async (extra) => {
      setCargando(true);
      try {
        const esObjetoPlano =
          extra !== null &&
          typeof extra === 'object' &&
          (Object.getPrototypeOf(extra) === Object.prototype ||
            Object.getPrototypeOf(extra) === null);
        const argumento = esObjetoPlano ? { ...ultimoArgumento, ...extra } : ultimoArgumento;
        const res = await ejecutar(argumento, { claveIdempotencia: clave, confirmar: true });
        setConfirmacionPendiente(null);
        renovar();
        return res;
      } finally {
        setCargando(false);
      }
    },
    [ejecutar, ultimoArgumento, clave, renovar]
  );

  const cancelar = useCallback(() => {
    setConfirmacionPendiente(null);
    renovar();
  }, [renovar]);

  return {
    lanzar,
    confirmar,
    cancelar,
    confirmacionPendiente,
    cargando,
  };
}

export function erroresDeCampo(error, refsCampos = {}) {
  const campos = error?.campos ?? {};
  const claves = Object.keys(campos);
  if (claves.length > 0) {
    const primeraRef = refsCampos[claves[0]]?.current;
    if (primeraRef && typeof primeraRef.focus === 'function') {
      primeraRef.focus();
    }
  }
  return {
    campos,
    resumen: claves.length > 0 ? (error?.message ?? 'Revisa los campos marcados.') : error?.message,
  };
}

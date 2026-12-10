import { useCallback, useEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';

// F-7: el feed de inicio es una lista compartida ordenada por marca de tiempo (la dueña es
// F1). Si una transacción se confirma justo después de que el cliente leyó una `marca` más
// reciente, su aviso quedaría por detrás del cursor y no se volvería a pedir nunca. Para
// cubrir esa carrera pedimos cada sondeo con un solapamiento hacia atrás: `desde = marca − N`.
// Repedir unos segundos ya vistos es barato y la deduplicación por `id` descarta lo repetido.
const SOLAPAMIENTO_MS = 30_000;

function restarMs(marcaIso, ms) {
  const t = Date.parse(marcaIso);
  if (Number.isNaN(t)) return marcaIso;
  return new Date(t - ms).toISOString();
}

export function useAvisos({ usuarioId = null, habilitado = true, intervaloMs = 25_000 } = {}) {
  const qc = useQueryClient();
  const marcaRef = useRef(null);
  const acumuladosRef = useRef([]);
  const incompletoRef = useRef(false);
  // F-6: cursor hacia el pasado. `siguiente` del servidor apunta al aviso más viejo que sí
  // entró; mientras no sea null hay página anterior que pedir con `?antes=`.
  const cursorRef = useRef(null);
  const primeraCargaRef = useRef(false);
  // `hayMas` se guarda atado al usuario (como `vistosEstado`) para que al cambiar de usuario
  // vuelva a `false` en el render sin tener que llamar a setState dentro del efecto de reinicio.
  const [masEstado, setMasEstado] = useState(() => ({ uid: usuarioId, hay: false }));
  const [cargandoMas, setCargandoMas] = useState(false);
  const [vistosEstado, setVistosEstado] = useState(() => ({ uid: usuarioId, ids: new Set() }));

  useEffect(() => {
    marcaRef.current = null;
    acumuladosRef.current = [];
    incompletoRef.current = false;
    cursorRef.current = null;
    primeraCargaRef.current = false;
  }, [usuarioId]);

  const hayMas = masEstado.uid === usuarioId ? masEstado.hay : false;
  const vistos = vistosEstado.uid === usuarioId ? vistosEstado.ids : new Set();

  const fusionar = useCallback((nuevos) => {
    const porId = new Map(acumuladosRef.current.map((el) => [el.id, el]));
    for (const nuevo of nuevos ?? []) {
      porId.set(nuevo.id, nuevo);
    }
    const combinados = Array.from(porId.values()).sort(
      (a, b) => new Date(b.en).getTime() - new Date(a.en).getTime()
    );
    acumuladosRef.current = combinados;
    return combinados;
  }, []);

  const consulta = useQuery({
    queryKey: ['inicio', 'notificaciones', usuarioId],
    enabled: habilitado,
    queryFn: async () => {
      const ruta = marcaRef.current
        ? `/notificaciones?desde=${encodeURIComponent(restarMs(marcaRef.current, SOLAPAMIENTO_MS))}`
        : '/notificaciones';
      const datos = await api(ruta);
      if (datos === null) {
        return {
          marca: marcaRef.current,
          elementos: acumuladosRef.current,
          incompleto: incompletoRef.current,
        };
      }
      if (datos.marca) {
        marcaRef.current = datos.marca;
      }
      // H-7: el backend marca `incompleto` cuando algún proveedor de avisos falló.
      incompletoRef.current = Boolean(datos.incompleto);
      // El cursor hacia el pasado se fija solo en la primera carga; los sondeos con `desde`
      // traen únicamente lo nuevo y su `siguiente` no describe la cola de atrás.
      if (!primeraCargaRef.current) {
        primeraCargaRef.current = true;
        cursorRef.current = datos.siguiente ?? null;
        setMasEstado({ uid: usuarioId, hay: datos.siguiente != null });
      }
      const combinados = fusionar(datos.elementos);
      return { marca: marcaRef.current, elementos: combinados, incompleto: incompletoRef.current };
    },
    refetchInterval: intervaloMs,
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
  });

  const elementos = consulta.data?.elementos ?? [];
  const nuevos = elementos.filter((el) => !vistos.has(el.id));

  // F-6: «Ver más» pide la página anterior con el cursor `antes` y la fusiona (sin `desde`,
  // el servidor acota a las últimas 24 h). Avanza el cursor con el nuevo `siguiente`.
  const cargarMas = useCallback(async () => {
    if (!cursorRef.current || cargandoMas) return;
    setCargandoMas(true);
    try {
      const datos = await api(`/notificaciones?antes=${encodeURIComponent(cursorRef.current)}`);
      if (datos) {
        const combinados = fusionar(datos.elementos);
        cursorRef.current = datos.siguiente ?? null;
        setMasEstado({ uid: usuarioId, hay: datos.siguiente != null });
        qc.setQueryData(['inicio', 'notificaciones', usuarioId], {
          marca: marcaRef.current,
          elementos: combinados,
          incompleto: incompletoRef.current,
        });
      }
    } finally {
      setCargandoMas(false);
    }
  }, [cargandoMas, fusionar, qc, usuarioId]);

  const marcarTodosVistos = () => {
    setVistosEstado((prev) => {
      const base = prev.uid === usuarioId ? prev.ids : new Set();
      const siguiente = new Set(base);
      for (const el of elementos) siguiente.add(el.id);
      return { uid: usuarioId, ids: siguiente };
    });
  };

  return {
    ...consulta,
    elementos,
    incompleto: consulta.data?.incompleto ?? false,
    cantidadNuevos: nuevos.length,
    hayMas,
    cargandoMas,
    cargarMas,
    marcarTodosVistos,
  };
}

import { useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';

export function useAvisos({ habilitado = true, intervaloMs = 25_000 } = {}) {
  const marcaRef = useRef(null);
  const acumuladosRef = useRef([]);
  const [vistos, setVistos] = useState(() => new Set());

  const consulta = useQuery({
    queryKey: ['inicio', 'notificaciones'],
    enabled: habilitado,
    queryFn: async () => {
      const ruta = marcaRef.current
        ? `/notificaciones?desde=${encodeURIComponent(marcaRef.current)}`
        : '/notificaciones';
      const datos = await api(ruta);
      if (datos === null) {
        return { marca: marcaRef.current, elementos: acumuladosRef.current };
      }
      if (datos.marca) {
        marcaRef.current = datos.marca;
      }
      const porId = new Map(acumuladosRef.current.map((el) => [el.id, el]));
      for (const nuevo of datos.elementos ?? []) {
        porId.set(nuevo.id, nuevo);
      }
      const combinados = Array.from(porId.values()).sort(
        (a, b) => new Date(b.en).getTime() - new Date(a.en).getTime()
      );
      acumuladosRef.current = combinados;
      return { marca: marcaRef.current, elementos: combinados };
    },
    refetchInterval: intervaloMs,
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
  });

  const elementos = consulta.data?.elementos ?? [];
  const nuevos = elementos.filter((el) => !vistos.has(el.id));

  const marcarTodosVistos = () => {
    setVistos((prev) => {
      const siguiente = new Set(prev);
      for (const el of elementos) siguiente.add(el.id);
      return siguiente;
    });
  };

  return {
    ...consulta,
    elementos,
    cantidadNuevos: nuevos.length,
    marcarTodosVistos,
  };
}

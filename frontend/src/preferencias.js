const CLAVE_PREFERENCIAS = 'sgda_preferencias_v1';

const VALORES_POR_DEFECTO = {
  tema: 'claro',
  tamanoPagina: 50,
  filtrosPorVista: {},
};

export function leerPreferencias() {
  try {
    const bruto = localStorage.getItem(CLAVE_PREFERENCIAS);
    if (!bruto) return { ...VALORES_POR_DEFECTO };
    const parsed = JSON.parse(bruto);
    return {
      ...VALORES_POR_DEFECTO,
      ...parsed,
      filtrosPorVista: parsed?.filtrosPorVista ?? {},
    };
  } catch {
    return { ...VALORES_POR_DEFECTO };
  }
}

export function guardarPreferencia(clave, valor) {
  const actual = leerPreferencias();
  const siguiente = { ...actual, [clave]: valor };
  localStorage.setItem(CLAVE_PREFERENCIAS, JSON.stringify(siguiente));
  return siguiente;
}

export function guardarFiltrosVista(vistaId, filtros) {
  const actual = leerPreferencias();
  const filtrosPorVista = { ...actual.filtrosPorVista, [vistaId]: filtros };
  return guardarPreferencia('filtrosPorVista', filtrosPorVista);
}

export function restablecerFiltrosVista(vistaId) {
  const actual = leerPreferencias();
  const filtrosPorVista = { ...actual.filtrosPorVista };
  delete filtrosPorVista[vistaId];
  return guardarPreferencia('filtrosPorVista', filtrosPorVista);
}

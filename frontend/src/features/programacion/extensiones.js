const ACCIONES_DIETA = [];

export function registrarAccionDieta(Componente) {
  if (!ACCIONES_DIETA.includes(Componente)) ACCIONES_DIETA.push(Componente);
}

export function accionesDieta() {
  return [...ACCIONES_DIETA];
}

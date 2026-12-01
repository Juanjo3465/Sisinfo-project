import { AYUDA_ADMIN_TI } from './admin_ti.js';
import { AYUDA_CONTRATISTA } from './contratista.js';
import { AYUDA_DOCENCIA } from './docencia.js';
import { AYUDA_ENFERMERIA } from './enfermeria.js';
import { AYUDA_HOTELERIA } from './hoteleria.js';
import { AYUDA_NUTRICION } from './nutricion.js';

export const AYUDA_POR_ROL = {
  nutricion: AYUDA_NUTRICION,
  enfermeria: AYUDA_ENFERMERIA,
  contratista: AYUDA_CONTRATISTA,
  hoteleria: AYUDA_HOTELERIA,
  docencia: AYUDA_DOCENCIA,
  admin_ti: AYUDA_ADMIN_TI,
};

export function obtenerAyudaRol(rolBase, rutaActual = '') {
  const cfg = AYUDA_POR_ROL[rolBase] ?? AYUDA_NUTRICION;
  const guias = [...cfg.guias].sort((a, b) => {
    const aCoincide = rutaActual.startsWith(a.ruta) ? -1 : 0;
    const bCoincide = rutaActual.startsWith(b.ruta) ? -1 : 0;
    return aCoincide - bCoincide;
  });

  return {
    mostrarEstados: cfg.mostrarEstados,
    guias,
  };
}

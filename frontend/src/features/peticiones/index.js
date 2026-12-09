import { registrarAccionDieta } from '../programacion/index.js';
import { AccionNuevaPeticionDieta } from './AccionNuevaPeticionDieta.jsx';

/**
 * Registra la acción «Nueva petición extra» en el slot de `DetalleDieta` (P3). Se llama en
 * el arranque de la app (`main.jsx`), no como efecto de importar este módulo (M-5): así el
 * registro es explícito y no depende de que alguien importe el barril. Es idempotente.
 */
export function registrarPeticiones() {
  registrarAccionDieta(AccionNuevaPeticionDieta);
}

export {
  etiquetaEstado,
  usePeticion,
  usePeticiones,
  useCancelarPeticion,
  useEditarPeticion,
  useMarcarPeticionVista,
  useRegistrarPeticion,
} from './api.js';
export { AccionNuevaPeticionDieta } from './AccionNuevaPeticionDieta.jsx';
export { ConsultaPeticiones } from './ConsultaPeticiones.jsx';
export { DetallePeticionExtraPage } from './DetallePeticionExtraPage.jsx';
export { HistorialPeticionesExtraPage } from './HistorialPeticionesExtraPage.jsx';
export { NuevaPeticionExtraPage } from './NuevaPeticionExtraPage.jsx';
export { PeticionesExtraPage } from './PeticionesExtraPage.jsx';

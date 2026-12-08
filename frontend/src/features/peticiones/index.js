import { registrarAccionDieta } from '../programacion/index.js';
import { AccionNuevaPeticionDieta } from './AccionNuevaPeticionDieta.jsx';

// Slot de acciones de `DetalleDieta` (P3): se registra al importar el módulo.
registrarAccionDieta(AccionNuevaPeticionDieta);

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

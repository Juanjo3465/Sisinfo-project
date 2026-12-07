// Vistas reales por ruta. Cada paquete agrega aquí las suyas (una línea por ruta) y deja de
// usar `PaginaProvisional`. Se importa solo por el `index.js` de cada módulo [LT 4.1].
// Cada vista recibe `propsPantalla` (sesión, menú, ruta activa, horario, salir, tema).
import {
  ArchivosCargadosPage,
  CargarArchivosPage,
  CargarBiometricoPage,
  CargarContingenciaPage,
  HistorialCargasPage,
  RevisarCargaPage,
} from '../features/cargas/index.js';
import {
  DietasDelDiaPage,
  HistorialDietasPage,
  HistorialVersionesPage,
  ProgramacionPage,
} from '../features/programacion/index.js';

export const VISTAS_POR_RUTA = {
  // B2 · archivos y cargas
  '/nutricion/cargas/nueva': CargarArchivosPage,
  '/nutricion/cargas/:id': RevisarCargaPage,
  '/nutricion/historiales/cargas': HistorialCargasPage,
  '/hoteleria/archivos': ArchivosCargadosPage,
  '/hoteleria/archivos/biometrico': CargarBiometricoPage,
  '/hoteleria/archivos/contingencia': CargarContingenciaPage,
  '/hoteleria/cargas/:id': RevisarCargaPage,
  '/hoteleria/historiales/cargas': HistorialCargasPage,
  '/docencia/cargas/:id': RevisarCargaPage,
  '/docencia/historiales/cargas': HistorialCargasPage,
  '/nutricion/programacion': ProgramacionPage,
  '/nutricion/historiales/dietas': HistorialDietasPage,
  '/nutricion/historiales/versiones': HistorialVersionesPage,
  '/enfermeria/dietas': DietasDelDiaPage,
  '/enfermeria/historiales/dietas': HistorialDietasPage,
  '/hoteleria/historiales/dietas': HistorialDietasPage,
};

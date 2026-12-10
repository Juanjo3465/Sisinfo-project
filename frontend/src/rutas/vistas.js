// Vistas reales por ruta. Cada paquete agrega aquí las suyas (una línea por ruta) y deja de
// usar `PaginaProvisional`. Se importa solo por el `index.js` de cada módulo [LT 4.1].
// Cada vista recibe `propsPantalla` (sesión, menú, ruta activa, horario, salir, tema).
import {
  ArchivosCargadosPage,
  CargarArchivosPage,
  CargarBiometricoPage,
  HistorialCargasPage,
  RevisarCargaPage,
} from '../features/cargas/index.js';
import {
  DetalleDietaPage,
  DietasDelDiaPage,
  EquivalenciasPage,
  FichaPacientePage,
  HistorialDietasPage,
  HistorialVersionesPage,
  PrioridadPage,
  ProgramacionPage,
  VersionPublicadaPage,
} from '../features/programacion/index.js';
import {
  CalendarioFestivosPage,
  ConveniosMesPage,
  HistorialConveniosPage,
  MedicosConveniosPage,
} from '../features/convenios/index.js';
import { ComidasMedicosPage } from '../features/consumos_medicos/index.js';
import {
  AprobacionCierrePage,
  BandejaNovedadesPage,
  CargarContingenciaHoteleriaPage,
  DatosDelPeriodoPage,
  DetalleAjustePage,
  DetallePeriodoPage,
  DetalleResolverNovedadPage,
  HistorialAjustesPage,
  NuevoAjustePage,
  TrazabilidadRegistroPage,
} from '../features/cierre/index.js';
import {
  DetallePeticionExtraPage,
  HistorialPeticionesExtraPage,
  NuevaPeticionExtraPage,
  PeticionesExtraPage,
} from '../features/peticiones/index.js';
import {
  DetalleEnvioPage,
  HistorialEnviosPage,
  ContingenciaEnviosPage,
  PorDespacharPage,
} from '../features/envios/index.js';
import {
  DetalleLiquidacionPage,
  PeriodosLiquidacionPage,
} from '../features/liquidacion/index.js';
import {
  DetalleReportePage,
  HistorialReportesPage,
  ReportesPage,
} from '../features/reportes/index.js';

export const VISTAS_POR_RUTA = {
  // B2 · archivos y cargas
  '/nutricion/cargas/nueva': CargarArchivosPage,
  '/nutricion/cargas/:id': RevisarCargaPage,
  '/nutricion/historiales/cargas': HistorialCargasPage,
  '/hoteleria/archivos': ArchivosCargadosPage,
  '/hoteleria/archivos/biometrico': CargarBiometricoPage,
  '/hoteleria/archivos/contingencia': CargarContingenciaHoteleriaPage,
  '/hoteleria/cargas/:id': RevisarCargaPage,
  '/hoteleria/historiales/cargas': HistorialCargasPage,
  '/docencia/cargas/:id': RevisarCargaPage,
  '/docencia/historiales/cargas': HistorialCargasPage,
  // P3 · programación de dietas
  '/nutricion/programacion': ProgramacionPage,
  '/nutricion/historiales/dietas': HistorialDietasPage,
  '/nutricion/historiales/versiones': HistorialVersionesPage,
  '/enfermeria/dietas': DietasDelDiaPage,
  '/enfermeria/historiales/dietas': HistorialDietasPage,
  '/hoteleria/historiales/dietas': HistorialDietasPage,
  '/nutricion/dietas/:id': DetalleDietaPage,
  '/enfermeria/dietas/:id': DetalleDietaPage,
  '/hoteleria/dietas/:id': DetalleDietaPage,
  '/nutricion/pacientes/:id': FichaPacientePage,
  '/enfermeria/pacientes/:id': FichaPacientePage,
  '/nutricion/configuracion/equivalencias': EquivalenciasPage,
  '/nutricion/configuracion/prioridad': PrioridadPage,
  '/nutricion/programacion/versiones/:id': VersionPublicadaPage,
  // P4 · peticiones extra (T6–T8)
  '/nutricion/peticiones': PeticionesExtraPage,
  '/contratista/despacho': PorDespacharPage,
  '/contratista/contingencia': ContingenciaEnviosPage,
  '/contratista/historial': HistorialEnviosPage,
  '/hoteleria/historiales/envios': HistorialEnviosPage,
  '/contratista/envios/:id': DetalleEnvioPage,
  '/hoteleria/envios/:id': DetalleEnvioPage,
  '/nutricion/peticiones/nueva': NuevaPeticionExtraPage,
  '/nutricion/peticiones/:id': DetallePeticionExtraPage,
  '/nutricion/historiales/peticiones': HistorialPeticionesExtraPage,
  '/enfermeria/peticiones': PeticionesExtraPage,
  '/enfermeria/peticiones/nueva': NuevaPeticionExtraPage,
  '/enfermeria/peticiones/:id': DetallePeticionExtraPage,
  '/enfermeria/historiales/peticiones': HistorialPeticionesExtraPage,
  '/contratista/peticiones/:id': DetallePeticionExtraPage,
  '/hoteleria/peticiones/:id': DetallePeticionExtraPage,
  '/hoteleria/historiales/peticiones': HistorialPeticionesExtraPage,
  // P6 · convenios de médicos (T5 y T6)
  '/docencia/convenios': ConveniosMesPage,
  '/docencia/festivos': CalendarioFestivosPage,
  '/docencia/historiales/convenios': HistorialConveniosPage,
  '/hoteleria/medicos/convenios': MedicosConveniosPage,
  // P7 · médicos en hotelería
  '/hoteleria/medicos/comidas': ComidasMedicosPage,
  // P8 · contingencia y datos del periodo
  '/hoteleria/periodo/datos': DatosDelPeriodoPage,
  '/hoteleria/periodos/:id/datos': DatosDelPeriodoPage,
  '/hoteleria/periodos/:id/registros/:fuente/:registroId': TrazabilidadRegistroPage,
  // P9 · cierre, novedades y ajustes
  '/hoteleria/periodo': DetallePeriodoPage,
  '/hoteleria/periodos/:id': DetallePeriodoPage,
  '/hoteleria/periodos/:id/aprobar': AprobacionCierrePage,
  '/hoteleria/historiales/ajustes': HistorialAjustesPage,
  '/hoteleria/ajustes/nuevo': NuevoAjustePage,
  '/hoteleria/ajustes/:id': DetalleAjustePage,
  '/hoteleria/novedades': BandejaNovedadesPage,
  '/hoteleria/novedades/:id': DetalleResolverNovedadPage,
  '/nutricion/novedades': BandejaNovedadesPage,
  '/nutricion/novedades/:id': DetalleResolverNovedadPage,
  '/enfermeria/novedades': BandejaNovedadesPage,
  '/enfermeria/novedades/:id': DetalleResolverNovedadPage,
  '/contratista/novedades': BandejaNovedadesPage,
  '/contratista/novedades/:id': DetalleResolverNovedadPage,
  '/docencia/novedades': BandejaNovedadesPage,
  '/docencia/novedades/:id': DetalleResolverNovedadPage,
  // P10 · liquidación
  '/hoteleria/periodos': PeriodosLiquidacionPage,
  '/hoteleria/periodos/:id/liquidacion': DetalleLiquidacionPage,
  '/hoteleria/liquidacion': DetalleLiquidacionPage,
  // P11 · reportes
  '/hoteleria/reportes': ReportesPage,
  '/hoteleria/reportes/:id': DetalleReportePage,
  '/hoteleria/historiales/reportes': HistorialReportesPage,
};

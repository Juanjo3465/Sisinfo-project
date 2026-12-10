import { formatearFechaCorta } from '../../formato.js';

export const ESTADOS_DIETA = {
  programada: 'Programada',
  reemplazada: 'Reemplazada',
  cancelada: 'Cancelada',
  enviada: 'Enviada',
  no_elaborada: 'No elaborada',
  no_entregada: 'No entregada',
};

export const ESTADOS_VERSION = {
  vigente: 'Vigente',
  definitiva: 'Definitiva',
  reemplazada: 'Reemplazada',
  retirada: 'Retirada',
};

export const CAMBIOS = { ingreso: 'Nuevo', cambio: 'Cambió', sin_cambios: '', alta: 'Alta' };

function textoDieta(dieta) {
  if (dieta.sin_dieta) return 'Solo adicionales';
  if (!dieta.dieta) return '—';
  return dieta.dieta.sin_servicio ? 'NVO' : dieta.dieta.nombre;
}

function textoAdicionales(dieta) {
  return dieta.adicionales
    .filter((a) => a.estado !== 'cancelada')
    .map((a) => `${a.cantidad} ${a.producto?.nombre ?? ''}`.trim())
    .join(', ');
}

export function filaDieta(dieta, { conFecha = false } = {}) {
  return {
    id: dieta.id,
    fecha: conFecha ? formatearFechaCorta(dieta.fecha) : undefined,
    cama: dieta.cama ?? '—',
    paciente: dieta.paciente.nombre,
    seccion: dieta.seccion.codigo,
    dieta: textoDieta(dieta),
    prioridad: dieta.prioridad ? dieta.prioridad.criterio : '',
    adicionales: textoAdicionales(dieta),
    observaciones: dieta.observaciones ?? '',
    restricciones: dieta.restricciones ?? '',
    cambio: CAMBIOS[dieta.cambio] ?? '',
    estado: ESTADOS_DIETA[dieta.estado] ?? dieta.estado,
  };
}

export const RUTAS_DETALLE = {
  nutricion: '/nutricion/dietas',
  enfermeria: '/enfermeria/dietas',
  hoteleria: '/hoteleria/dietas',
};

export const RUTAS_FICHA = {
  nutricion: '/nutricion/pacientes',
  enfermeria: '/enfermeria/pacientes',
};

export function rutaDetalleDe(rolBase) {
  const base = RUTAS_DETALLE[rolBase];
  return base ? (id) => `${base}/${id}` : undefined;
}

export const ESTADOS_TABLERO = {
  sin_listas: { texto: 'Sin listas', tono: 'Neutro' },
  por_corregir: { texto: 'Por corregir', tono: 'Atencion' },
  lista_para_publicar: { texto: 'Lista para publicar', tono: 'Atencion' },
  publicada: { texto: 'Publicada', tono: 'Exito' },
  definitiva: { texto: 'Definitiva', tono: 'Exito' },
  corte_pasado: { texto: 'Corte pasado sin publicar', tono: 'Error' },
};

export const TIPOS_EQUIVALENCIA = {
  dieta: 'Dieta',
  derivacion: 'Derivación',
  adicional: 'Adicional',
  franja: 'Franja',
};

export function opcionesPisos(serviciosData) {
  return (serviciosData?.areas ?? []).flatMap((area) =>
    area.servicios.map((servicio) => ({
      valor: String(servicio.id),
      etiqueta: `Piso ${servicio.piso} · ${servicio.nombre}`,
    }))
  );
}

export function opcionesSecciones(serviciosData, servicioId) {
  return (serviciosData?.areas ?? []).flatMap((area) =>
    area.servicios
      .filter((servicio) => !servicioId || String(servicio.id) === String(servicioId))
      .flatMap((servicio) =>
        servicio.secciones.map((seccion) => ({
          valor: String(seccion.id),
          etiqueta: `${seccion.codigo} · ${seccion.nombre}`,
        }))
      )
  );
}

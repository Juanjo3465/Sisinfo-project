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

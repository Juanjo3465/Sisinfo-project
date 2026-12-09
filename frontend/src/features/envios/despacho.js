/** Lógica pura de «Por despachar»: sin componentes, para poder probarla y compartirla. */

const ETIQUETAS = {
  programada: 'Por enviar',
  registrada: 'Por enviar',
  enviada: 'Enviada',
  no_elaborada: 'No elaborada',
  no_entregada: 'No entregada',
  cancelada: 'Cancelada',
  reemplazada: 'Reemplazada',
};

export function etiquetaEstadoElemento(estado) {
  return ETIQUETAS[estado] ?? estado ?? '—';
}

/** Filas de una sección: una por dieta y una por adicional o petición pendiente. */
export function filasDeSeccion(dietas) {
  return dietas.flatMap((dieta) => {
    const paciente = dieta.paciente?.nombre ?? `Paciente #${dieta.paciente?.id ?? '—'}`;
    const cama = dieta.cama ? `Cama ${dieta.cama}` : '—';
    const principal = {
      clave: claveElemento('dieta', dieta.id),
      clase: 'dieta',
      id: dieta.id,
      paciente,
      cama,
      prioridad: dieta.prioridad?.criterio ?? '—',
      elemento: dieta.dieta?.nombre ?? 'Sin dieta',
      estado: dieta.estado,
      nvo: Boolean(dieta.dieta?.sin_servicio),
      pendiente: pendientesDeDieta(dieta).some((e) => e.clase === 'dieta'),
    };
    const extras = [
      ...(dieta.adicionales ?? []).map((o) => ({
        clave: claveElemento('observacion', o.id),
        clase: 'observacion',
        id: o.id,
        paciente,
        cama,
        prioridad: principal.prioridad,
        elemento: o.producto?.nombre ?? 'Adicional',
        estado: o.estado,
        nvo: false,
        pendiente: o.estado === 'programada',
      })),
      ...(dieta.peticiones ?? []).map((p) => ({
        clave: claveElemento('peticion', p.id),
        clase: 'peticion',
        id: p.id,
        paciente,
        cama,
        prioridad: principal.prioridad,
        elemento: `${p.producto ?? 'Petición extra'} ×${p.cantidad ?? 1}`,
        estado: p.estado,
        nvo: false,
        pendiente: p.estado === 'registrada',
      })),
    ];
    return [principal, ...extras];
  });
}

/** Clave de selección de un elemento en el envío individual. */
export const claveElemento = (clase, id) => `${clase}:${id}`;

/** Elementos que todavía se pueden enviar de una dieta (S-33: nada vía oral no entra). */
export function pendientesDeDieta(dieta) {
  const elementos = [];
  if (dieta.estado === 'programada' && !dieta.dieta?.sin_servicio) {
    elementos.push({ clase: 'dieta', id: dieta.id });
  }
  (dieta.adicionales ?? [])
    .filter((o) => o.estado === 'programada')
    .forEach((o) => elementos.push({ clase: 'observacion', id: o.id }));
  (dieta.peticiones ?? [])
    .filter((p) => p.estado === 'registrada')
    .forEach((p) => elementos.push({ clase: 'peticion', id: p.id }));
  return elementos;
}

/** Recorre servicios → secciones y devuelve todas las secciones con sus dietas. */
export function seccionesDeLaLista(datos) {
  return (datos?.servicios ?? []).flatMap((servicio) =>
    servicio.secciones.map((seccion) => ({ ...seccion, servicio: servicio.nombre }))
  );
}

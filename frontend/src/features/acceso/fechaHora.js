export function formatearFechaHora(iso) {
  if (!iso) return 'Sin registro';
  try {
    const tieneZona = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(iso);
    const fecha = new Date(tieneZona ? iso : `${iso}Z`);
    if (Number.isNaN(fecha.getTime())) return iso;
    return fecha.toLocaleString('es-CO', {
      dateStyle: 'medium',
      timeStyle: 'short',
      timeZone: 'America/Bogota',
    });
  } catch {
    return iso;
  }
}

export function fechaHoyBogota() {
  return new Date().toLocaleDateString('en-CA', { timeZone: 'America/Bogota' });
}

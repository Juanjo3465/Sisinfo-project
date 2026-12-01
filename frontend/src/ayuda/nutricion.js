export const AYUDA_NUTRICION = {
  mostrarEstados: true,
  guias: [
    {
      id: 'programacion',
      ruta: '/nutricion/programacion',
      titulo: 'Publicar programación de hoy',
      pasos: [
        'Carga las listas de Dinámica y los censos del día.',
        'Revisa y corrige las inconsistencias abiertas.',
        'Pulsa Publicar antes del corte de la franja.',
      ],
      destino: '/nutricion/programacion',
    },
    {
      id: 'peticiones',
      ruta: '/nutricion/peticiones',
      titulo: 'Registrar una petición extra',
      pasos: [
        'Busca la cama del paciente.',
        'Elige el producto adicional o cambio de dieta.',
        'Confirma la hora de entrega y guarda.',
      ],
      destino: '/nutricion/peticiones',
    },
  ],
};

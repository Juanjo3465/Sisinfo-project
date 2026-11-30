export const AYUDA_CONTRATISTA = {
  mostrarEstados: true,
  guias: [
    {
      id: 'despacho',
      ruta: '/contratista/despacho',
      titulo: 'Confirmar envíos por despachar',
      pasos: [
        'Revisa las secciones ordenadas por prioridad.',
        'Confirma las dietas enviadas por sección o una a una.',
        'Marca como no elaborada o no entregada si ocurrió novedad.',
      ],
      destino: '/contratista/despacho',
    },
    {
      id: 'contingencia',
      ruta: '/contratista/contingencia',
      titulo: 'Cargar contingencia de envíos (PC-02)',
      pasos: [
        'Descarga o prepara el formato PC-02.',
        'Selecciona la fecha de servicio y adjunta el archivo.',
        'Revisa el resultado de la carga.',
      ],
      destino: '/contratista/contingencia',
    },
  ],
};

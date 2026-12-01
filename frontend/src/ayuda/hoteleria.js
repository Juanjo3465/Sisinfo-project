export const AYUDA_HOTELERIA = {
  mostrarEstados: true,
  guias: [
    {
      id: 'periodo',
      ruta: '/hoteleria/periodo',
      titulo: 'Cerrar y aprobar el periodo',
      pasos: [
        'Verifica que las cargas tardías estén procesadas.',
        'Resuelve las novedades pendientes en la bandeja.',
        'Registra ajustes si aplican y aprueba el periodo.',
      ],
      destino: '/hoteleria/periodo',
    },
    {
      id: 'medicos',
      ruta: '/hoteleria/medicos/comidas',
      titulo: 'Registrar comidas de médicos',
      pasos: [
        'Elige el médico con convenio vigente.',
        'Selecciona la franja y el tipo de menú.',
        'Guarda el consumo.',
      ],
      destino: '/hoteleria/medicos/comidas',
    },
  ],
};

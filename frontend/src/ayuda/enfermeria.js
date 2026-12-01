export const AYUDA_ENFERMERIA = {
  mostrarEstados: true,
  guias: [
    {
      id: 'dietas',
      ruta: '/enfermeria/dietas',
      titulo: 'Consultar dietas del piso',
      pasos: [
        'Filtra por piso o busca por número de cama.',
        'Revisa las restricciones y observaciones de la franja.',
        'Abre el detalle para ver la ficha del paciente.',
      ],
      destino: '/enfermeria/dietas',
    },
    {
      id: 'peticiones',
      ruta: '/enfermeria/peticiones',
      titulo: 'Solicitar petición extra',
      pasos: [
        'Selecciona la cama y la franja actual.',
        'Indica el producto adicional o cambio requerido.',
        'Guarda y verifica la confirmación.',
      ],
      destino: '/enfermeria/peticiones',
    },
  ],
};

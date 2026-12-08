import { http, HttpResponse } from 'msw';

export const MEDICOS_EJEMPLO = [
  {
    id: 1,
    documento: '0010987654',
    nombre_completo: 'CARLOS ALBERTO GÓMEZ',
    convenio: {
      id: 10,
      mes: '2026-12',
      estado: 'vigente',
      tipo_menu: 'normal',
      servicio_medico_nombre: 'MEDICINA INTERNA',
      cupos: [
        { franja_id: 10, franja_nombre: 'Desayuno', cantidad: 10, usadas: 2, restantes: 8 },
        { franja_id: 11, franja_nombre: 'Almuerzo', cantidad: 2, usadas: 1, restantes: 1 },
        { franja_id: 13, franja_nombre: 'Refrigerio', cantidad: 5, usadas: 0, restantes: 5 },
      ],
      fechas_especiales: [{ fecha: '2026-12-05', franja_id: 11, franja_nombre: 'Almuerzo' }],
    },
  },
  {
    id: 2,
    documento: '1050607080',
    nombre_completo: 'DIEGO FERNANDO RUIZ',
    convenio: null,
  },
];

export const FRANJAS_MEDICOS_EJEMPLO = [
  {
    id: 10,
    tipo: 'normal',
    nombre: 'Desayuno',
    desde: '06:00',
    hasta: '08:30',
    aplica_a: 'medicos',
    orden: 1,
    activa: true,
  },
  {
    id: 11,
    tipo: 'normal',
    nombre: 'Almuerzo',
    desde: '12:00',
    hasta: '14:30',
    aplica_a: 'medicos',
    orden: 2,
    activa: true,
  },
  {
    id: 12,
    tipo: 'normal',
    nombre: 'Comida',
    desde: '17:30',
    hasta: '19:30',
    aplica_a: 'medicos',
    orden: 3,
    activa: true,
  },
  {
    id: 13,
    tipo: 'normal',
    nombre: 'Refrigerio',
    desde: '20:00',
    hasta: '21:00',
    aplica_a: 'medicos',
    orden: 4,
    activa: true,
  },
];

export const MENUS_MEDICOS_EJEMPLO = [
  { id: 100, categoria: 'menu_medico', nombre: 'Desayuno de médicos', franjas: [10] },
  { id: 101, categoria: 'menu_medico', nombre: 'Almuerzo de médicos', franjas: [11] },
  {
    id: 102,
    categoria: 'menu_medico',
    nombre: 'Almuerzo de médicos vegetariano',
    franjas: [11],
  },
  { id: 103, categoria: 'menu_medico', nombre: 'Refrigerio de médicos', franjas: [13] },
];

export const COMIDAS_EJEMPLO = [
  {
    id: 501,
    medico_id: 1,
    medico: { id: 1, documento: '0010987654', nombre_completo: 'CARLOS ALBERTO GÓMEZ' },
    fecha: '2026-12-07',
    franja_id: 11,
    franja_nombre: 'Almuerzo',
    menu_dieta_id: 101,
    menu_dieta_nombre: 'Almuerzo de médicos',
    menu_de_convenio: true,
    origen: 'sistema',
    fila_carga_id: null,
    convenio_id: 10,
    estado_convenio: 'dentro',
    marcacion_id: 9001,
    con_marcacion: true,
    marcacion: {
      id: 9001,
      marcada_en: '2026-12-07T17:25:00Z',
      fecha: '2026-12-07',
      franja_id: 11,
    },
    liquidable: true,
    registrada_por: 4,
    registrada_por_nombre: 'C. Gómez',
    registrada_en: '2026-12-07T18:00:00Z',
    version: 1,
    cambios: [
      {
        id: 1,
        en: '2026-12-07T18:30:00Z',
        campo: 'menu_dieta_id',
        valor_anterior: '102',
        valor_nuevo: '101',
        motivo: 'Ajuste según soporte físico',
        usuario_id: 4,
        usuario_nombre: 'C. Gómez',
      },
    ],
  },
  {
    id: 502,
    medico_id: 2,
    medico: { id: 2, documento: '1050607080', nombre_completo: 'DIEGO FERNANDO RUIZ' },
    fecha: '2026-12-07',
    franja_id: 11,
    franja_nombre: 'Almuerzo',
    menu_dieta_id: 101,
    menu_dieta_nombre: 'Almuerzo de médicos',
    menu_de_convenio: false,
    origen: 'sistema',
    fila_carga_id: null,
    convenio_id: null,
    estado_convenio: 'sin_convenio',
    marcacion_id: null,
    con_marcacion: false,
    marcacion: null,
    liquidable: false,
    registrada_por: 4,
    registrada_por_nombre: 'C. Gómez',
    registrada_en: '2026-12-07T18:05:00Z',
    version: 1,
    cambios: [],
  },
];

export const MARCACIONES_EJEMPLO = [
  {
    id: 9001,
    medico_id: 1,
    medico: { id: 1, documento: '0010987654', nombre_completo: 'CARLOS ALBERTO GÓMEZ' },
    marcada_en: '2026-12-07T17:25:00Z',
    fecha: '2026-12-07',
    franja_id: 11,
    franja_nombre: 'Almuerzo',
    fila_carga_id: 1,
    con_comida: true,
    comida_medico_id: 501,
  },
  {
    id: 9002,
    medico_id: 1,
    medico: { id: 1, documento: '0010987654', nombre_completo: 'CARLOS ALBERTO GÓMEZ' },
    marcada_en: '2026-12-07T16:45:00Z',
    fecha: '2026-12-07',
    franja_id: null,
    franja_nombre: null,
    fila_carga_id: 2,
    con_comida: false,
    comida_medico_id: null,
  },
];

export const manejadoresConsumosMedicos = [
  http.get('/api/v1/medicos', ({ request }) => {
    const url = new URL(request.url);
    const q = (url.searchParams.get('q') ?? '').trim().toLowerCase();
    const elementos = q
      ? MEDICOS_EJEMPLO.filter(
          (m) => m.nombre_completo.toLowerCase().includes(q) || m.documento.includes(q)
        )
      : MEDICOS_EJEMPLO;
    return HttpResponse.json({ mes: url.searchParams.get('mes') ?? '2026-12', elementos });
  }),

  http.get('/api/v1/comidas-medicos', () =>
    HttpResponse.json({
      elementos: COMIDAS_EJEMPLO,
      total: COMIDAS_EJEMPLO.length,
      pagina: 1,
      tamano: 50,
    })
  ),

  http.get('/api/v1/comidas-medicos/:id', ({ params }) => {
    const item = COMIDAS_EJEMPLO.find((c) => String(c.id) === String(params.id));
    if (!item) {
      return HttpResponse.json(
        { error: { codigo: 'no_encontrado', mensaje: 'La comida de médico no existe.' } },
        { status: 404 }
      );
    }
    return HttpResponse.json(item);
  }),

  http.post('/api/v1/comidas-medicos', async ({ request }) => {
    const cuerpo = await request.json();
    return HttpResponse.json(
      {
        ...COMIDAS_EJEMPLO[0],
        id: 599,
        medico_id: cuerpo.medico_id,
        fecha: cuerpo.fecha,
        franja_id: cuerpo.franja_id,
        menu_dieta_id: cuerpo.menu_dieta_id ?? 101,
        menu_de_convenio: !cuerpo.menu_dieta_id,
      },
      { status: 201 }
    );
  }),

  http.patch('/api/v1/comidas-medicos/:id', async ({ params, request }) => {
    const cuerpo = await request.json();
    const base =
      COMIDAS_EJEMPLO.find((c) => String(c.id) === String(params.id)) ?? COMIDAS_EJEMPLO[0];
    return HttpResponse.json({
      ...base,
      ...cuerpo,
      version: base.version + 1,
    });
  }),

  http.get('/api/v1/medicos/:id/comidas', ({ params }) => {
    const med =
      MEDICOS_EJEMPLO.find((m) => String(m.id) === String(params.id)) ?? MEDICOS_EJEMPLO[0];
    const filtradas = COMIDAS_EJEMPLO.filter((c) => String(c.medico_id) === String(med.id));
    return HttpResponse.json({
      medico: { id: med.id, documento: med.documento, nombre_completo: med.nombre_completo },
      convenio: med.convenio,
      elementos: filtradas,
      total: filtradas.length,
      pagina: 1,
      tamano: 50,
    });
  }),

  http.get('/api/v1/marcaciones', () =>
    HttpResponse.json({
      elementos: MARCACIONES_EJEMPLO,
      total: MARCACIONES_EJEMPLO.length,
      pagina: 1,
      tamano: 50,
    })
  ),

  http.get('/api/v1/franjas', () => HttpResponse.json({ elementos: FRANJAS_MEDICOS_EJEMPLO })),

  http.get('/api/v1/festivos', () =>
    HttpResponse.json({
      elementos: [{ fecha: '2026-12-08', nombre: 'Inmaculada Concepción', activo: true }],
    })
  ),

  http.get('/api/v1/menus-dietas', ({ request }) => {
    const url = new URL(request.url);
    const fid = url.searchParams.get('franja_id');
    const elementos = fid
      ? MENUS_MEDICOS_EJEMPLO.filter((m) => m.franjas.includes(Number(fid)))
      : MENUS_MEDICOS_EJEMPLO;
    return HttpResponse.json({ elementos, total: elementos.length, pagina: 1, tamano: 100 });
  }),
];

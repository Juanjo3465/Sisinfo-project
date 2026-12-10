// Datos sintéticos y manejadores MSW de P11 [API 14], [API 1.7], [API 1.8]. La forma de
// las respuestas es la que devuelve el backend (`reportes/servicio.py`): montos y
// porcentajes como texto decimal, `null` cuando no hay denominador o fuente.
import { http, HttpResponse } from 'msw';

const CABECERA = {
  periodo_id: 11,
  periodo_estado: 'abierto',
  desde: '2026-11-01',
  hasta: '2026-11-30',
  dias: 30,
  fuentes_pendientes: [],
};

export const PERIODOS_MOCK = [
  { id: 11, nombre: 'Noviembre 2026', desde: '2026-11-01', hasta: '2026-11-30', estado: 'abierto' },
  { id: 10, nombre: 'Octubre 2026', desde: '2026-10-01', hasta: '2026-10-31', estado: 'aprobado' },
];

export const FRANJAS_MOCK = [
  { id: 1, nombre: 'Desayuno' },
  { id: 3, nombre: 'Almuerzo' },
];

export const DESEMPENO_MOCK = {
  ...CABECERA,
  dietas_por_especialidad: [
    { especialidad: 'Medicina interna', cantidad: 412 },
    { especialidad: 'Cirugía', cantidad: 198 },
  ],
  envios: [
    {
      servicio_id: 4,
      servicio: 'Piso 4 Sintético',
      franja_id: 3,
      franja: 'Almuerzo',
      total: 30,
      a_tiempo: 28,
      tarde: 2,
      sin_confirmar: 0,
      porcentaje_cumplimiento: '93.33',
      tardanza_promedio_min: 12,
    },
    {
      servicio_id: 5,
      servicio: 'Piso 5 Sintético',
      franja_id: 1,
      franja: 'Desayuno',
      total: 0,
      a_tiempo: 0,
      tarde: 0,
      sin_confirmar: 0,
      porcentaje_cumplimiento: null,
      tardanza_promedio_min: null,
    },
  ],
  entregas_fallidas: { no_elaborada: 1, no_entregada: 2 },
  oportunidad_peticiones: {
    plazo_min: 30,
    registradas: 0,
    enviadas: 0,
    a_tiempo: 0,
    fuera_de_plazo: 0,
    sin_enviar: 0,
    porcentaje: null,
  },
  peticiones_por_servicio_y_producto: [
    {
      servicio_id: 4,
      servicio: 'Piso 4 Sintético',
      menu_dieta_id: 7,
      producto: 'Jugo sintético',
      cantidad: 5,
    },
  ],
  novedades_por_tipo: { no_entregada: 2 },
  contingencias_por_tipo: { envio: 1 },
  comidas_medicos: { dentro_convenio: 40, fuera_convenio: 3, sin_marcacion: 1 },
};

export const CONSUMO_MOCK = {
  ...CABECERA,
  totales_diarios: [
    {
      fecha: '2026-11-01',
      por_franja: [
        { franja_id: 3, cantidad: 10, valor: '119000.00' },
        { franja_id: null, cantidad: 2, valor: '20000.00' },
      ],
      valor: '139000.00',
    },
  ],
  promedio_diario_por_franja: [
    { franja_id: 3, cantidad_promedio: '5.00', valor_promedio: '59500.00' },
    { franja_id: null, cantidad_promedio: '1.00', valor_promedio: '10000.00' },
  ],
  por_servicio: [
    { servicio_id: 4, cantidad: 10, valor: '119000.00', servicio: 'Piso 4 Sintético' },
  ],
  por_area: [
    { area: 'hospitalizacion', cantidad: 10, valor: '119000.00' },
    { area: 'urgencias', cantidad: 2, valor: '20000.00' },
  ],
  residentes_internos: [
    {
      fecha: '2026-11-01',
      franja_id: null,
      concepto: 'residente',
      cantidad: 2,
      subtotal: '20000.00',
      impuesto: '0.00',
      valor: '20000.00',
    },
  ],
  proyeccion_mes: {
    total_a_la_fecha: '139000.00',
    dias_transcurridos: 2,
    dias_del_mes: 30,
    promedio_por_dia: '69500.00',
    proyeccion_mes: '2085000.00',
  },
  racion_paciente_dia: [
    { fecha: '2026-11-01', valor: '119000.00', camas_ocupadas: 100, costo: '1190.00' },
    { fecha: '2026-11-02', valor: '0.00', camas_ocupadas: 0, costo: null },
  ],
};

export const PRESUPUESTO_MOCK = {
  ...CABECERA,
  contrato: { contrato_id: 1, valor_total: '9876543210987.45' },
  vigencias: [
    {
      anio: 2026,
      valor: '9876543210987.45',
      ejecutado: '139000.00',
      saldo: '9876543071987.45',
      porcentaje_ejecutado: '0.00',
    },
  ],
};

/** Periodo sin datos: todas las secciones vacías (no `null`). */
export const DESEMPENO_VACIO = {
  ...CABECERA,
  dietas_por_especialidad: [],
  envios: [],
  entregas_fallidas: { no_elaborada: 0, no_entregada: 0 },
  oportunidad_peticiones: { ...DESEMPENO_MOCK.oportunidad_peticiones },
  peticiones_por_servicio_y_producto: [],
  novedades_por_tipo: {},
  contingencias_por_tipo: {},
  comidas_medicos: { dentro_convenio: 0, fuera_convenio: 0, sin_marcacion: 0 },
};

export const HISTORIAL_MOCK = [
  {
    id: 21,
    tipo: 'desempeno',
    periodo_id: 10,
    desde: '2026-10-01',
    hasta: '2026-10-31',
    momento: 'aprobacion',
    generado_por: null,
    generado_en: '2026-11-05T15:00:00',
    vigente: true,
  },
  {
    id: 20,
    tipo: 'desempeno',
    periodo_id: 10,
    desde: '2026-10-01',
    hasta: '2026-10-31',
    momento: 'cierre',
    generado_por: null,
    generado_en: '2026-11-01T15:00:00',
    vigente: false,
  },
];

export const errorApi = (estado, codigo, mensaje, campos = {}) =>
  HttpResponse.json({ error: { codigo, mensaje, campos } }, { status: estado });

/** Archivo de una exportación síncrona (200). */
export const archivoExportado = (nombre = 'reporte-desempeno.xlsx') =>
  new HttpResponse(new Blob(['PK sintético']), {
    status: 200,
    headers: {
      'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      'Content-Disposition': `attachment; filename="${nombre}"`,
    },
  });

/** Cuerpo del 202 [API 1.7]. */
export const trabajoAceptado = (id = 812) =>
  HttpResponse.json({ trabajo: { id, tipo: 'exportar', estado: 'pendiente' } }, { status: 202 });

/**
 * Manejadores base de P11. `reportes` permite sustituir la respuesta de cada tipo
 * (objeto o función `(url) => HttpResponse`).
 */
export function crearManejadoresReportes({
  reportes = {},
  historial = HISTORIAL_MOCK,
  detalle = {},
  periodos = PERIODOS_MOCK,
} = {}) {
  const base = {
    desempeno: DESEMPENO_MOCK,
    consumo: CONSUMO_MOCK,
    presupuesto: PRESUPUESTO_MOCK,
    ...reportes,
  };
  return [
    http.get('/api/v1/periodos', () =>
      HttpResponse.json({ elementos: periodos, total: periodos.length, pagina: 1, tamano: 50 })
    ),
    http.get('/api/v1/franjas', () => HttpResponse.json(FRANJAS_MOCK)),
    ...['desempeno', 'consumo', 'presupuesto'].map((tipo) =>
      http.get(`/api/v1/reportes/${tipo}`, ({ request }) => {
        const respuesta = base[tipo];
        return typeof respuesta === 'function'
          ? respuesta(new URL(request.url))
          : HttpResponse.json(respuesta);
      })
    ),
    http.get('/api/v1/reportes', ({ request }) => {
      const url = new URL(request.url);
      const tipo = url.searchParams.get('tipo');
      const elementos = historial.filter((r) => !tipo || r.tipo === tipo);
      return HttpResponse.json({
        elementos,
        total: elementos.length,
        pagina: Number(url.searchParams.get('pagina') ?? 1),
        tamano: Number(url.searchParams.get('tamano') ?? 25),
      });
    }),
    http.get('/api/v1/reportes/:id', ({ params }) => {
      const encontrado = detalle[params.id];
      if (!encontrado) return errorApi(404, 'no_encontrado', 'No encontrado');
      return HttpResponse.json(encontrado);
    }),
  ];
}

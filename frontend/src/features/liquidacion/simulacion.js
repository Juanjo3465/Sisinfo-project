// Datos y manejadores MSW de Liquidación (P10) para desarrollo sin backend y pruebas.
// Todo es sintético (Ley 1581 de 2012): ningún nombre, documento ni historia real.
import { http, HttpResponse } from 'msw';

const BASE = '/api/v1';

export const USUARIO_HOTELERIA_MOCK = {
  id: 4,
  usuario: 'c.gomez',
  nombre: 'C. Gómez',
  rol: 'Hotelería (líder)',
  rol_base: 'hoteleria',
  es_lider: true,
  debe_cambiar_contrasena: false,
  pantalla_inicio: '/hoteleria/periodo',
  permisos: ['cierre.ver', 'cierre.aprobar', 'parametros.editar'],
};

export const PERIODOS_MOCK = [
  {
    id: 5,
    contrato_id: 1,
    nombre: 'Noviembre 2026',
    tipo: 'mensual',
    desde: '2026-11-01',
    hasta: '2026-11-30',
    observacion: null,
    estado: 'en_revision',
    cierre_forma: null,
    cerrado_en: null,
    cerrado_por: null,
    aprobado_en: null,
    aprobado_por: null,
    version: 1,
  },
  {
    id: 4,
    contrato_id: 1,
    nombre: 'Octubre 2026',
    tipo: 'mensual',
    desde: '2026-10-01',
    hasta: '2026-10-31',
    observacion: null,
    estado: 'aprobado',
    cierre_forma: 'normal',
    cerrado_en: '2026-11-01T14:00:00Z',
    cerrado_por: 9,
    aprobado_en: '2026-11-02T15:00:00Z',
    aprobado_por: 4,
    version: 3,
  },
];

const GRUPOS_BASE = [
  {
    concepto: 'dieta',
    subcategoria: 'hospitalizacion',
    area: 'Hospitalización',
    servicio: 'Piso 12',
    seccion: 'DOCE SUR',
    especialidad: 'Medicina interna',
    franja: 'Almuerzo',
    producto: 'Dieta blanda',
    solicitante: 'nutricion',
    fecha: '2026-11-05',
    registros: 1652,
    valor: '30396800.00000',
    impuestos: '0.00000',
    valor_no_liquidable: '0.00000',
  },
  {
    concepto: 'adicional',
    subcategoria: 'producto',
    area: 'Hospitalización',
    servicio: 'Piso 10',
    seccion: 'DIEZ NORTE',
    especialidad: 'Cirugía',
    franja: 'Entre almuerzo y onces',
    producto: 'Jugo de fruta',
    solicitante: 'enfermeria',
    fecha: '2026-11-06',
    registros: 214,
    valor: '963000.00000',
    impuestos: '77040.00000',
    valor_no_liquidable: '48150.00000',
  },
];

export function liquidacionRangoMock({
  desde = '2026-11-01',
  hasta = '2026-11-07',
  agrupar_por = [],
  incluir_no_liquidable = false,
  pendientes = false,
} = {}) {
  const grupos = agrupar_por.length
    ? GRUPOS_BASE.map((base) => {
        const grupo = {};
        agrupar_por.forEach((dimension) => {
          grupo[dimension] = base[dimension];
        });
        grupo.registros = base.registros;
        grupo.valor = base.valor;
        grupo.impuestos = base.impuestos;
        if (incluir_no_liquidable) grupo.valor_no_liquidable = base.valor_no_liquidable;
        return grupo;
      })
    : undefined;

  return {
    desde,
    hasta,
    subtotal: '31359800.00000',
    impuestos: '77040.00000',
    valor_ajustes: '-120.50000',
    total: '31436719.00',
    registros: 1866,
    ajustes_incluidos: 1,
    pendientes,
    ...(incluir_no_liquidable
      ? { registros_no_liquidables: 2, valor_no_liquidable: '48150.00000' }
      : {}),
    ...(grupos ? { agrupar_por, grupos } : {}),
  };
}

export function liquidacionPeriodoMock(overrides = {}) {
  return {
    periodo: {
      id: 5,
      nombre: 'Noviembre 2026',
      desde: '2026-11-01',
      hasta: '2026-11-30',
      estado: 'en_revision',
    },
    estado: 'provisional',
    calculada_en: '2026-12-09T15:00:00Z',
    subtotal: '44812450.12345',
    impuestos: '375849.87655',
    valor_ajustes: '0.00000',
    total: '45188300.00',
    registros: 9214,
    ajustes_incluidos: 0,
    pendientes: false,
    resumen: {
      concepto: [
        { valor: 'dieta', nombre: null, registros: 1652, total: '30396800.00000' },
        { valor: 'adicional', nombre: null, registros: 214, total: '963000.00000' },
      ],
      franja: [{ valor: '2', nombre: 'Almuerzo', registros: 1652, total: '30396800.00000' }],
    },
    ...overrides,
  };
}

export function serviciosPrestadosMock({ liquidable = true, pagina = 1, tamano = 25 } = {}) {
  const filas = [
    {
      id: 901,
      fecha: '2026-11-05',
      periodo_id: 5,
      franja_id: 2,
      franja: 'Almuerzo',
      area_id: 1,
      area: 'Hospitalización',
      servicio_id: 12,
      servicio: 'Piso 12',
      seccion_id: 41,
      seccion: 'DOCE SUR',
      especialidad_id: 3,
      especialidad: 'Medicina interna',
      concepto: 'dieta',
      subcategoria: 'hospitalizacion',
      producto_id: 21,
      producto: 'Dieta blanda',
      solicitante: 'nutricion',
      origen: 'sistema',
      cantidad: 1,
      valor_unitario: '11899.44333',
      valor: '11899.44333',
      impuesto_porcentaje: '0.00000',
      valor_impuesto: '0.00000',
      liquidable: true,
      motivo_no_liquidable: null,
      tardio: false,
      prioridad_orden: 2,
      estado: 'vigente',
    },
    {
      id: 902,
      fecha: '2026-11-06',
      periodo_id: 5,
      franja_id: 6,
      franja: 'Entre almuerzo y onces',
      area_id: 1,
      area: 'Hospitalización',
      servicio_id: 10,
      servicio: 'Piso 10',
      seccion_id: 39,
      seccion: 'DIEZ NORTE',
      especialidad_id: 4,
      especialidad: 'Cirugía',
      concepto: 'adicional',
      subcategoria: 'producto',
      producto_id: 44,
      producto: 'Jugo de fruta',
      solicitante: 'enfermeria',
      origen: 'sistema',
      cantidad: 2,
      valor_unitario: '4500.00000',
      valor: '9000.00000',
      impuesto_porcentaje: '8.00000',
      valor_impuesto: '720.00000',
      liquidable: true,
      motivo_no_liquidable: null,
      tardio: false,
      prioridad_orden: null,
      estado: 'vigente',
    },
    {
      id: 903,
      fecha: '2026-11-07',
      periodo_id: 5,
      franja_id: 2,
      franja: 'Almuerzo',
      area_id: 1,
      area: 'Hospitalización',
      servicio_id: 12,
      servicio: 'Piso 12',
      seccion_id: 41,
      seccion: 'DOCE SUR',
      especialidad_id: 3,
      especialidad: 'Medicina interna',
      concepto: 'dieta',
      subcategoria: 'hospitalizacion',
      producto_id: 21,
      producto: 'Dieta blanda',
      solicitante: 'nutricion',
      origen: 'sistema',
      cantidad: 1,
      valor_unitario: '11899.44333',
      valor: '11899.44333',
      impuesto_porcentaje: '0.00000',
      valor_impuesto: '0.00000',
      liquidable: false,
      motivo_no_liquidable: 'no_entregada',
      tardio: false,
      prioridad_orden: 2,
      estado: 'vigente',
    },
  ];
  const filtradas = liquidable
    ? filas.filter((fila) => fila.liquidable)
    : filas.filter((f) => !f.liquidable);
  return {
    elementos: filtradas.slice((pagina - 1) * tamano, pagina * tamano),
    total: filtradas.length,
    pagina,
    tamano,
  };
}

/**
 * Manejadores MSW del módulo. Los parámetros permiten que una prueba cambie el escenario
 * (provisional/final, pendientes, exportación lenta) sin reescribir todo.
 */
export function crearManejadoresLiquidacion(opciones = {}) {
  const {
    periodos = PERIODOS_MOCK,
    periodo = liquidacionPeriodoMock(),
    rango = liquidacionRangoMock(),
    trabajo = {
      id: 202,
      tipo: 'exportar_liquidacion',
      estado: 'terminado',
      avance: { hechas: 1, total: 1 },
      resultado: { archivo_id: 77, plantilla: 'factura' },
      mensaje: null,
    },
  } = opciones;

  return [
    http.get(`${BASE}/auth/me`, () => HttpResponse.json(USUARIO_HOTELERIA_MOCK)),
    http.get(`${BASE}/notificaciones`, () =>
      HttpResponse.json({ marca: '2026-12-09T12:00:00Z', elementos: [] })
    ),
    http.get(`${BASE}/periodos/:id/liquidacion`, () => HttpResponse.json(periodo)),
    http.get(`${BASE}/periodos`, ({ request }) => {
      const url = new URL(request.url);
      const estado = url.searchParams.get('estado');
      const elementos = estado ? periodos.filter((p) => p.estado === estado) : periodos;
      return HttpResponse.json({
        elementos,
        total: elementos.length,
        pagina: Number(url.searchParams.get('pagina') ?? 1),
        tamano: Number(url.searchParams.get('tamano') ?? 50),
      });
    }),
    http.get(`${BASE}/liquidacion/exportar`, () =>
      HttpResponse.json(
        { trabajo: { id: trabajo.id, tipo: trabajo.tipo, estado: 'pendiente' } },
        { status: 202 }
      )
    ),
    http.get(`${BASE}/periodos/:id/liquidacion/exportar`, () =>
      HttpResponse.json(
        { trabajo: { id: trabajo.id, tipo: trabajo.tipo, estado: 'pendiente' } },
        { status: 202 }
      )
    ),
    http.get(`${BASE}/liquidacion`, ({ request }) => {
      const url = new URL(request.url);
      const agrupar = (url.searchParams.get('agrupar_por') ?? '').split(',').filter(Boolean);
      return HttpResponse.json(
        liquidacionRangoMock({
          desde: url.searchParams.get('desde') ?? rango.desde,
          hasta: url.searchParams.get('hasta') ?? rango.hasta,
          agrupar_por: agrupar,
          incluir_no_liquidable: url.searchParams.get('incluir_no_liquidable') === 'true',
          pendientes: rango.pendientes,
        })
      );
    }),
    http.get(`${BASE}/servicios-prestados`, ({ request }) => {
      const url = new URL(request.url);
      return HttpResponse.json(
        serviciosPrestadosMock({
          liquidable: url.searchParams.get('liquidable') !== 'false',
          pagina: Number(url.searchParams.get('pagina') ?? 1),
          tamano: Number(url.searchParams.get('tamano') ?? 25),
        })
      );
    }),
    http.get(`${BASE}/trabajos/:id`, () => HttpResponse.json(trabajo)),
    http.get(
      `${BASE}/archivos/:id`,
      () =>
        new HttpResponse(new Blob(['xlsx sintético']), {
          status: 200,
          headers: { 'Content-Disposition': 'attachment; filename="liquidacion.xlsx"' },
        })
    ),
  ];
}

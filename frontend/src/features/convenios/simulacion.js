import { http, HttpResponse } from 'msw';

export const SERVICIOS_MEDICOS_MOCK = [
  { id: 1, nombre: 'ENDOCRINOLOGÍA' },
  { id: 2, nombre: 'PEDIATRÍA' },
  { id: 3, nombre: 'MEDICINA INTERNA' },
];

export const FRANJAS_MEDICOS_MOCK = [
  { id: 1, tipo: 'normal', nombre: 'Desayuno', aplica_a: 'ambos', orden: 1, activa: true },
  { id: 2, tipo: 'normal', nombre: 'Almuerzo', aplica_a: 'ambos', orden: 2, activa: true },
  { id: 3, tipo: 'normal', nombre: 'Cena', aplica_a: 'ambos', orden: 3, activa: true },
  { id: 4, tipo: 'normal', nombre: 'Refrigerio', aplica_a: 'medicos', orden: 4, activa: true },
];

export const CONVENIOS_MOCK = [
  {
    id: 101,
    mes: '2026-12',
    estado: 'vigente',
    tipo_menu: 'normal',
    observaciones: 'Turno diurno con festivo',
    version: 1,
    medico: {
      id: 1,
      documento: '0010987654',
      nombre_completo: 'CARLOS ALBERTO GÓMEZ',
    },
    servicio_medico: { id: 1, nombre: 'ENDOCRINOLOGÍA' },
    cupos: [
      { franja_id: 1, franja_nombre: 'Desayuno', cantidad: 20, usadas: 4 },
      { franja_id: 2, franja_nombre: 'Almuerzo', cantidad: 20, usadas: 6 },
    ],
    fechas_especiales: [
      { fecha: '2026-12-05', franja_id: 2, franja_nombre: 'Almuerzo' },
      { fecha: '2026-12-08', franja_id: 2, franja_nombre: 'Almuerzo' },
    ],
    cambios: [
      {
        id: 1,
        convenio_id: 101,
        en: '2026-12-01T14:00:00Z',
        cambio: 'creado',
        antes: null,
        despues: { estado: 'vigente', tipo_menu: 'normal' },
        origen: 'excel',
        fila_carga_id: 10,
        usuario_id: 6,
        usuario_nombre: 'Carlos Méndez',
        motivo: null,
      },
    ],
  },
  {
    id: 102,
    mes: '2026-12',
    estado: 'terminado',
    tipo_menu: 'vegetariano',
    observaciones: 'Finalizó rotación',
    version: 2,
    medico: {
      id: 2,
      documento: '1020304050',
      nombre_completo: 'LAURA PATRICIA DÍAZ',
    },
    servicio_medico: { id: 2, nombre: 'PEDIATRÍA' },
    cupos: [{ franja_id: 2, franja_nombre: 'Almuerzo', cantidad: 15, usadas: 10 }],
    fechas_especiales: [],
    cambios: [
      {
        id: 2,
        convenio_id: 102,
        en: '2026-12-04T16:30:00Z',
        cambio: 'terminado',
        antes: { estado: 'vigente' },
        despues: { estado: 'terminado' },
        origen: 'formulario',
        fila_carga_id: null,
        usuario_id: 9,
        usuario_nombre: 'Andrea Ramírez',
        motivo: 'Finalizó rotación',
      },
    ],
  },
];

export const FESTIVOS_MOCK = [
  {
    fecha: '2026-12-08',
    nombre: 'Inmaculada Concepción',
    activo: true,
    registrado_por: 1,
    registrado_en: '2026-01-01T05:00:00Z',
  },
  {
    fecha: '2026-12-25',
    nombre: 'Navidad',
    activo: true,
    registrado_por: 1,
    registrado_en: '2026-01-01T05:00:00Z',
  },
];

export function crearManejadoresConvenios() {
  const convenios = CONVENIOS_MOCK.map((c) => structuredClone(c));
  const festivos = FESTIVOS_MOCK.map((f) => structuredClone(f));

  return [
    http.get('/api/v1/servicios-medicos', () =>
      HttpResponse.json({ elementos: SERVICIOS_MEDICOS_MOCK })
    ),
    http.get('/api/v1/franjas', () => HttpResponse.json({ elementos: FRANJAS_MEDICOS_MOCK })),
    http.get('/api/v1/convenios', ({ request }) => {
      const url = new URL(request.url);
      const estado = url.searchParams.get('estado');
      const tipoMenu = url.searchParams.get('tipo_menu');
      const srvId = url.searchParams.get('servicio_medico_id');
      const q = (url.searchParams.get('q') ?? '').trim().toLowerCase();

      const filtrados = convenios.filter((c) => {
        if (estado && c.estado !== estado) return false;
        if (tipoMenu && c.tipo_menu !== tipoMenu) return false;
        if (srvId && String(c.servicio_medico?.id ?? '') !== srvId) return false;
        if (
          q &&
          !c.medico.nombre_completo.toLowerCase().includes(q) &&
          !c.medico.documento.toLowerCase().includes(q)
        ) {
          return false;
        }
        return true;
      });
      return HttpResponse.json({
        elementos: filtrados,
        total: filtrados.length,
        pagina: 1,
        tamano: 50,
      });
    }),
    http.get('/api/v1/convenios/cambios', () => {
      const todos = convenios.flatMap((c) =>
        (c.cambios ?? []).map((ch) => ({
          ...ch,
          mes: c.mes,
          medico: c.medico,
        }))
      );
      return HttpResponse.json({
        elementos: todos,
        total: todos.length,
        pagina: 1,
        tamano: 50,
      });
    }),
    http.get('/api/v1/convenios/:id', ({ params }) => {
      const encontrado = convenios.find((c) => String(c.id) === String(params.id));
      if (!encontrado) {
        return HttpResponse.json(
          { error: { codigo: 'no_encontrado', mensaje: 'El convenio no existe.', campos: {} } },
          { status: 404 }
        );
      }
      return HttpResponse.json(encontrado);
    }),
    http.post('/api/v1/convenios', async ({ request }) => {
      const cuerpo = await request.json();
      const nuevo = {
        id: 200 + convenios.length,
        mes: cuerpo.mes,
        estado: 'vigente',
        tipo_menu: cuerpo.tipo_menu ?? 'normal',
        observaciones: cuerpo.observaciones ?? null,
        version: 1,
        medico: {
          id: 50 + convenios.length,
          documento: cuerpo.documento,
          nombre_completo: String(cuerpo.nombre_completo ?? '').toUpperCase(),
        },
        servicio_medico: cuerpo.servicio_medico
          ? { id: 99, nombre: cuerpo.servicio_medico }
          : null,
        cupos: (cuerpo.cupos ?? []).map((cp) => ({
          franja_id: cp.franja_id,
          franja_nombre:
            FRANJAS_MEDICOS_MOCK.find((f) => f.id === cp.franja_id)?.nombre ?? String(cp.franja_id),
          cantidad: cp.cantidad,
          usadas: 0,
        })),
        fechas_especiales: (cuerpo.fechas_especiales ?? []).map((fe) => ({
          fecha: fe.fecha,
          franja_id: fe.franja_id ?? 2,
          franja_nombre: 'Almuerzo',
        })),
        cambios: [
          {
            id: 500,
            convenio_id: 200 + convenios.length,
            en: '2026-12-06T15:00:00Z',
            cambio: 'creado',
            antes: null,
            despues: { estado: 'vigente' },
            origen: 'formulario',
            fila_carga_id: null,
            usuario_id: 9,
            usuario_nombre: 'Andrea Ramírez',
            motivo: cuerpo.motivo,
          },
        ],
      };
      convenios.push(nuevo);
      return HttpResponse.json(nuevo, { status: 201 });
    }),
    http.patch('/api/v1/convenios/:id', async ({ params, request }) => {
      const cuerpo = await request.json();
      const encontrado = convenios.find((c) => String(c.id) === String(params.id));
      if (!encontrado) {
        return HttpResponse.json(
          { error: { codigo: 'no_encontrado', mensaje: 'El convenio no existe.', campos: {} } },
          { status: 404 }
        );
      }
      if (cuerpo.version !== encontrado.version) {
        return HttpResponse.json(
          {
            error: {
              codigo: 'cambio_concurrente',
              mensaje: 'El convenio fue modificado por otra persona.',
              campos: {},
            },
          },
          { status: 409 }
        );
      }
      if (cuerpo.tipo_menu) encontrado.tipo_menu = cuerpo.tipo_menu;
      if ('observaciones' in cuerpo) encontrado.observaciones = cuerpo.observaciones;
      encontrado.version += 1;
      return HttpResponse.json(encontrado);
    }),
    http.post('/api/v1/convenios/:id/terminar', async ({ params, request }) => {
      const cuerpo = await request.json();
      const encontrado = convenios.find((c) => String(c.id) === String(params.id));
      if (!encontrado) {
        return HttpResponse.json(
          { error: { codigo: 'no_encontrado', mensaje: 'El convenio no existe.', campos: {} } },
          { status: 404 }
        );
      }
      encontrado.estado = 'terminado';
      encontrado.cambios.unshift({
        id: 999,
        convenio_id: encontrado.id,
        en: '2026-12-06T16:00:00Z',
        cambio: 'terminado',
        antes: { estado: 'vigente' },
        despues: { estado: 'terminado' },
        origen: 'formulario',
        fila_carga_id: null,
        usuario_id: 9,
        usuario_nombre: 'Andrea Ramírez',
        motivo: cuerpo.motivo,
      });
      return HttpResponse.json(encontrado);
    }),
    http.get('/api/v1/festivos', ({ request }) => {
      const url = new URL(request.url);
      const anio = Number(url.searchParams.get('anio') ?? 2026);
      const incluir = url.searchParams.get('incluir_inactivos') === 'true';
      const lista = festivos.filter(
        (f) => f.fecha.startsWith(`${anio}-`) && (incluir || f.activo)
      );
      return HttpResponse.json({ anio, elementos: lista });
    }),
    http.post('/api/v1/festivos', async ({ request }) => {
      const cuerpo = await request.json();
      const existente = festivos.find((f) => f.fecha === cuerpo.fecha);
      if (existente) {
        existente.nombre = cuerpo.nombre;
        existente.activo = true;
        return HttpResponse.json(existente, { status: 201 });
      }
      const nuevo = {
        fecha: cuerpo.fecha,
        nombre: cuerpo.nombre,
        activo: true,
        registrado_por: 9,
        registrado_en: '2026-12-06T16:00:00Z',
      };
      festivos.push(nuevo);
      return HttpResponse.json(nuevo, { status: 201 });
    }),
    http.post('/api/v1/festivos/:fecha/deshabilitar', ({ params }) => {
      const existente = festivos.find((f) => f.fecha === params.fecha);
      if (!existente) {
        return HttpResponse.json(
          { error: { codigo: 'no_encontrado', mensaje: 'El festivo no existe.', campos: {} } },
          { status: 404 }
        );
      }
      existente.activo = false;
      return HttpResponse.json(existente);
    }),
  ];
}

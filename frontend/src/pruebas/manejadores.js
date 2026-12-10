import { http, HttpResponse } from 'msw';

export const USUARIOS_SEMILLA = {
  nutricion: {
    id: 1,
    usuario: 'm.lopez',
    nombre: 'M. López',
    rol: 'Nutrición clínica (líder)',
    rol_base: 'nutricion',
    es_lider: true,
    debe_cambiar_contrasena: false,
    pantalla_inicio: '/nutricion/programacion',
    permisos: ['programacion.ver', 'configuracion.editar_nutricion', 'dietas.cancelar'],
  },
  enfermeria: {
    id: 2,
    usuario: 'd.suarez',
    nombre: 'D. Suárez',
    rol: 'Enfermería y Urgencias',
    rol_base: 'enfermeria',
    es_lider: false,
    debe_cambiar_contrasena: false,
    pantalla_inicio: '/enfermeria/dietas',
    permisos: ['dietas.ver', 'peticiones.crear'],
  },
  contratista: {
    id: 3,
    usuario: 'l.mendoza',
    nombre: 'L. Mendoza',
    rol: 'Contratista',
    rol_base: 'contratista',
    es_lider: false,
    debe_cambiar_contrasena: false,
    pantalla_inicio: '/contratista/despacho',
    permisos: ['envios.ver', 'envios.confirmar'],
  },
  hoteleria: {
    id: 4,
    usuario: 'c.gomez',
    nombre: 'C. Gómez',
    rol: 'Hotelería (líder)',
    rol_base: 'hoteleria',
    es_lider: true,
    debe_cambiar_contrasena: false,
    pantalla_inicio: '/hoteleria/periodo',
    permisos: ['cierre.ver', 'cierre.aprobar', 'parametros.editar'],
  },
  docencia: {
    id: 5,
    usuario: 'a.ramirez',
    nombre: 'A. Ramírez',
    rol: 'Docencia (líder)',
    rol_base: 'docencia',
    es_lider: true,
    debe_cambiar_contrasena: false,
    pantalla_inicio: '/docencia/convenios',
    permisos: ['convenios.ver', 'festivos.editar'],
  },
  admin_ti: {
    id: 6,
    usuario: 'j.torres',
    nombre: 'J. Torres',
    rol: 'Administración TI',
    rol_base: 'admin_ti',
    es_lider: false,
    debe_cambiar_contrasena: false,
    pantalla_inicio: '/admin/inicio',
    permisos: ['usuarios.gestionar', 'roles.gestionar'],
  },
};

export const manejadoresBase = [
  http.get('/api/v1/auth/me', () => HttpResponse.json(USUARIOS_SEMILLA.nutricion)),

  http.get('/api/v1/cuenta', () =>
    HttpResponse.json({
      id: 1,
      usuario: 'npardo',
      nombre_completo: 'Natalia Pardo',
      documento: 'D-1003',
      correo: 'npardo@demo.local',
      telefono: '310 555 0142',
      cargo: 'Nutricionista clínica',
      dependencia: 'Nutrición clínica',
      rol: { codigo: 'nutricion_lider', nombre: 'Nutrición · líder' },
      permisos: USUARIOS_SEMILLA.nutricion.permisos,
      ultimo_ingreso: '2026-11-30T14:00:00',
      contrasena_cambiada_en: '2026-11-01T10:00:00',
      debe_cambiar_contrasena: false,
      version: 1,
    })
  ),

  http.patch('/api/v1/cuenta', async ({ request }) => {
    const cuerpo = await request.json();
    return HttpResponse.json({
      id: 1,
      usuario: 'npardo',
      nombre_completo: 'Natalia Pardo',
      documento: 'D-1003',
      correo: cuerpo.correo,
      telefono: cuerpo.telefono,
      cargo: cuerpo.cargo,
      dependencia: 'Nutrición clínica',
      rol: { codigo: 'nutricion_lider', nombre: 'Nutrición · líder' },
      permisos: USUARIOS_SEMILLA.nutricion.permisos,
      ultimo_ingreso: '2026-11-30T14:00:00',
      contrasena_cambiada_en: '2026-11-01T10:00:00',
      debe_cambiar_contrasena: false,
      version: (cuerpo.version ?? 1) + 1,
    });
  }),

  http.patch('/api/v1/cuenta/contrasena', () => HttpResponse.json({ ok: true })),

  http.get('/api/v1/configuracion', () =>
    HttpResponse.json({
      elementos: [{ clave: 'sesion_inactividad_min', valor: '10', tipo: 'entero', version: 1 }],
    })
  ),

  http.get('/api/v1/servicios', () => HttpResponse.json({ areas: [] })),

  http.patch('/api/v1/configuracion/:clave', async ({ request, params }) => {
    const cuerpo = await request.json();
    const motivo = String(cuerpo?.motivo ?? '').trim();
    if (motivo.length < 3) {
      return HttpResponse.json(
        {
          error: {
            codigo: 'datos_invalidos',
            mensaje: 'Ingresa un motivo de al menos 3 caracteres.',
            campos: { motivo: 'Ingresa un motivo de al menos 3 caracteres.' },
          },
        },
        { status: 400 }
      );
    }
    return HttpResponse.json({
      clave: params.clave,
      valor: String(cuerpo?.valor ?? '10'),
      tipo: 'entero',
      version: Number(cuerpo?.version ?? 1) + 1,
    });
  }),

  http.get('/api/v1/panel', () =>
    HttpResponse.json({
      bloques: [
        {
          id: 'programacion.almuerzo_hoy',
          titulo: 'Almuerzo',
          valor: '3',
          detalle: 'inconsistencias por corregir · corte 11:00',
          tono: 'atencion',
          accion: {
            texto: 'Ver inconsistencias',
            ruta: '/nutricion/programacion/inconsistencias?franja=12',
          },
        },
      ],
    })
  ),

  http.get('/api/v1/notificaciones', () =>
    HttpResponse.json({
      marca: '2026-11-30T12:41:00-05:00',
      elementos: [
        {
          tipo: 'novedad',
          id: 'nov-101',
          texto: 'Cama 405 · Almuerzo · Hiposódica sin confirmar',
          en: '2026-11-30T12:41:00-05:00',
          ruta: '/nutricion/programacion',
        },
      ],
    })
  ),

  // Peticiones extra [API 8]: stubs vacíos para que el trabajador de desarrollo y las pruebas
  // que no los sustituyen no choquen con peticiones sin manejar. Las pruebas de P4 traen su
  // propio estado con `crearManejadoresPeticiones` (features/peticiones/simulacion.js).
  http.get('/api/v1/peticiones-extra', () =>
    HttpResponse.json({ elementos: [], total: 0, pagina: 1, tamano: 50 })
  ),

  http.get('/api/v1/peticiones-extra/:id', () =>
    HttpResponse.json(
      { error: { codigo: 'no_encontrado', mensaje: 'La petición no existe.', campos: {} } },
      { status: 404 }
    )
  ),

  http.get('/api/v1/servicios-medicos', () => HttpResponse.json({ elementos: [] })),

  http.get('/api/v1/convenios', () =>
    HttpResponse.json({ elementos: [], total: 0, pagina: 1, tamano: 50 })
  ),

  http.get('/api/v1/comidas-medicos', () =>
    HttpResponse.json({ elementos: [], total: 0, pagina: 1, tamano: 50 })
  ),

  http.get('/api/v1/marcaciones', () =>
    HttpResponse.json({ elementos: [], total: 0, pagina: 1, tamano: 50 })
  ),

  http.get('/api/v1/medicos', () => HttpResponse.json({ mes: '2026-12', elementos: [] })),

  http.get('/api/v1/periodos/:id/liquidacion', ({ params }) =>
    HttpResponse.json({
      periodo: {
        id: Number(params.id) || 1,
        codigo: '2026-12-Q1',
        estado: 'abierto',
        inicio: '2026-12-01',
        fin: '2026-12-15',
      },
      estado: 'provisional',
      pendientes: false,
      registros: 0,
      subtotal: '0',
      ajustes_valor: '0',
      total: '0',
      actualizado_en: '2026-12-10T10:00:00-05:00',
      vigencias: [],
    })
  ),

  http.get('/api/v1/trabajos/:id', ({ params }) =>
    HttpResponse.json({
      id: Number(params.id) || params.id,
      tipo: 'muestra_contar',
      estado: 'terminado',
      avance: { hechas: 1486, total: 1486 },
      resultado: null,
      mensaje: null,
    })
  ),
];

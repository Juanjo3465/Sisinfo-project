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

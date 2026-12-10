export const MENUS_POR_ROL = {
  nutricion: {
    nombreRol: 'Nutrición clínica',
    inicio: '/nutricion/programacion',
    secciones: [
      { id: 'programacion', texto: 'Programación de hoy', a: '/nutricion/programacion' },
      { id: 'peticiones', texto: 'Peticiones extra', a: '/nutricion/peticiones' },
      { id: 'novedades', texto: 'Novedades', a: '/nutricion/novedades' },
      {
        id: 'configuracion',
        texto: 'Configuración',
        a: '/nutricion/configuracion',
        permiso: 'configuracion.editar_nutricion',
      },
      {
        id: 'usuarios',
        texto: 'Usuarios',
        a: '/admin/usuarios',
        permiso: 'usuarios.crear_de_su_rol',
      },
      {
        id: 'historiales',
        texto: 'Historiales',
        subitems: [
          { texto: 'Historial de dietas', a: '/nutricion/historiales/dietas' },
          { texto: 'Historial de peticiones extra', a: '/nutricion/historiales/peticiones' },
          { texto: 'Versiones publicadas', a: '/nutricion/historiales/versiones' },
          { texto: 'Historial de cargas', a: '/nutricion/historiales/cargas' },
        ],
      },
    ],
    pestanasMovil: [
      { id: 'programacion', texto: 'Programación', a: '/nutricion/programacion' },
      { id: 'peticiones', texto: 'Peticiones', a: '/nutricion/peticiones' },
      { id: 'historiales', texto: 'Historiales', alAbrir: true },
      { id: 'mas', texto: 'Más', alAbrir: true },
    ],
    masMovil: [
      { id: 'novedades', texto: 'Novedades', a: '/nutricion/novedades' },
      {
        id: 'configuracion',
        texto: 'Configuración',
        a: '/nutricion/configuracion',
        permiso: 'configuracion.editar_nutricion',
      },
      {
        id: 'usuarios',
        texto: 'Usuarios',
        a: '/admin/usuarios',
        permiso: 'usuarios.crear_de_su_rol',
      },
    ],
  },
  enfermeria: {
    nombreRol: 'Enfermería y Urgencias',
    inicio: '/enfermeria/dietas',
    secciones: [
      { id: 'dietas', texto: 'Dietas del piso', a: '/enfermeria/dietas' },
      { id: 'peticiones', texto: 'Peticiones extra', a: '/enfermeria/peticiones' },
      { id: 'novedades', texto: 'Novedades', a: '/enfermeria/novedades' },
      {
        id: 'usuarios',
        texto: 'Usuarios',
        a: '/admin/usuarios',
        permiso: 'usuarios.crear_de_su_rol',
      },
      {
        id: 'historiales',
        texto: 'Historiales',
        subitems: [
          { texto: 'Historial de dietas', a: '/enfermeria/historiales/dietas' },
          { texto: 'Historial de peticiones extra', a: '/enfermeria/historiales/peticiones' },
        ],
      },
    ],
    pestanasMovil: [
      { id: 'dietas', texto: 'Dietas', a: '/enfermeria/dietas' },
      { id: 'peticiones', texto: 'Peticiones', a: '/enfermeria/peticiones' },
      { id: 'historiales', texto: 'Historiales', alAbrir: true },
      { id: 'mas', texto: 'Más', alAbrir: true },
    ],
    masMovil: [
      {
        id: 'usuarios',
        texto: 'Usuarios',
        a: '/admin/usuarios',
        permiso: 'usuarios.crear_de_su_rol',
      },
    ],
  },
  contratista: {
    nombreRol: 'Contratista',
    inicio: '/contratista/despacho',
    secciones: [
      { id: 'despacho', texto: 'Por despachar', a: '/contratista/despacho' },
      { id: 'historial', texto: 'Historial de envíos', a: '/contratista/historial' },
      { id: 'contingencia', texto: 'Contingencia de envíos', a: '/contratista/contingencia' },
      { id: 'novedades', texto: 'Novedades', a: '/contratista/novedades' },
      {
        id: 'usuarios',
        texto: 'Usuarios',
        a: '/admin/usuarios',
        permiso: 'usuarios.crear_de_su_rol',
      },
    ],
    pestanasMovil: [
      { id: 'despacho', texto: 'Por despachar', a: '/contratista/despacho' },
      { id: 'historial', texto: 'Historial', a: '/contratista/historial' },
      { id: 'mas', texto: 'Más', alAbrir: true },
    ],
    masMovil: [
      { id: 'contingencia', texto: 'Contingencia de envíos', a: '/contratista/contingencia' },
      {
        id: 'usuarios',
        texto: 'Usuarios',
        a: '/admin/usuarios',
        permiso: 'usuarios.crear_de_su_rol',
      },
    ],
  },
  hoteleria: {
    nombreRol: 'Hotelería',
    inicio: '/hoteleria/periodo',
    secciones: [
      { id: 'periodo', texto: 'Periodo actual', a: '/hoteleria/periodo' },
      { id: 'novedades', texto: 'Novedades', a: '/hoteleria/novedades' },
      {
        id: 'medicos',
        texto: 'Médicos',
        subitems: [
          { texto: 'Comidas de médicos', a: '/hoteleria/medicos/comidas' },
          { texto: 'Médicos y convenios', a: '/hoteleria/medicos/convenios' },
        ],
      },
      { id: 'archivos', texto: 'Archivos cargados', a: '/hoteleria/archivos' },
      { id: 'periodos', texto: 'Periodos de liquidación', a: '/hoteleria/periodos' },
      { id: 'reportes', texto: 'Reportes', a: '/hoteleria/reportes' },
      { id: 'parametros', texto: 'Parámetros del contrato', a: '/hoteleria/parametros' },
      {
        id: 'usuarios',
        texto: 'Usuarios',
        a: '/admin/usuarios',
        permiso: 'usuarios.crear_de_su_rol',
      },
      {
        id: 'historiales',
        texto: 'Historiales',
        subitems: [
          { texto: 'Historial de dietas', a: '/hoteleria/historiales/dietas' },
          { texto: 'Historial de peticiones extra', a: '/hoteleria/historiales/peticiones' },
          { texto: 'Historial de envíos', a: '/hoteleria/historiales/envios' },
          { texto: 'Historial de cargas', a: '/hoteleria/historiales/cargas' },
          { texto: 'Historial de ajustes', a: '/hoteleria/historiales/ajustes' },
          { texto: 'Historial de reportes', a: '/hoteleria/historiales/reportes' },
        ],
      },
    ],
    pestanasMovil: [
      { id: 'periodo', texto: 'Periodo', a: '/hoteleria/periodo' },
      { id: 'medicos', texto: 'Médicos', alAbrir: true },
      { id: 'archivos', texto: 'Archivos', a: '/hoteleria/archivos' },
      { id: 'mas', texto: 'Más', alAbrir: true },
    ],
    masMovil: [
      { id: 'periodos', texto: 'Periodos de liquidación', a: '/hoteleria/periodos' },
      { id: 'reportes', texto: 'Reportes', a: '/hoteleria/reportes' },
      { id: 'parametros', texto: 'Parámetros del contrato', a: '/hoteleria/parametros' },
      { id: 'historiales', texto: 'Historiales', alAbrir: true },
      {
        id: 'usuarios',
        texto: 'Usuarios',
        a: '/admin/usuarios',
        permiso: 'usuarios.crear_de_su_rol',
      },
    ],
  },
  docencia: {
    nombreRol: 'Docencia',
    inicio: '/docencia/convenios',
    secciones: [
      { id: 'convenios', texto: 'Convenios del mes', a: '/docencia/convenios' },
      { id: 'novedades', texto: 'Novedades', a: '/docencia/novedades' },
      {
        id: 'festivos',
        texto: 'Festivos',
        a: '/docencia/festivos',
      },
      {
        id: 'usuarios',
        texto: 'Usuarios',
        a: '/admin/usuarios',
        permiso: 'usuarios.crear_de_su_rol',
      },
      {
        id: 'historiales',
        texto: 'Historiales',
        subitems: [
          { texto: 'Historial de convenios', a: '/docencia/historiales/convenios' },
          { texto: 'Cargas del Excel', a: '/docencia/historiales/cargas' },
        ],
      },
    ],
    pestanasMovil: [
      { id: 'convenios', texto: 'Convenios', a: '/docencia/convenios' },
      { id: 'historiales', texto: 'Historiales', alAbrir: true },
      { id: 'mas', texto: 'Más', alAbrir: true },
    ],
    masMovil: [
      {
        id: 'festivos',
        texto: 'Festivos',
        a: '/docencia/festivos',
      },
      {
        id: 'usuarios',
        texto: 'Usuarios',
        a: '/admin/usuarios',
        permiso: 'usuarios.crear_de_su_rol',
      },
    ],
  },
  admin_ti: {
    nombreRol: 'Administración TI',
    inicio: '/admin/inicio',
    secciones: [
      { id: 'inicio', texto: 'Inicio', a: '/admin/inicio' },
      { id: 'usuarios', texto: 'Usuarios', a: '/admin/usuarios' },
      { id: 'roles', texto: 'Roles y permisos', a: '/admin/roles' },
      {
        id: 'historiales',
        texto: 'Historiales',
        subitems: [{ texto: 'Usuarios y permisos', a: '/admin/historiales/usuarios' }],
      },
    ],
    pestanasMovil: [
      { id: 'inicio', texto: 'Inicio', a: '/admin/inicio' },
      { id: 'usuarios', texto: 'Usuarios', a: '/admin/usuarios' },
      { id: 'roles', texto: 'Roles', a: '/admin/roles' },
      { id: 'mas', texto: 'Más', alAbrir: true },
    ],
    masMovil: [{ id: 'historiales', texto: 'Historiales', alAbrir: true }],
  },
};

export function obtenerMenuRol(rolBase, puede = () => true) {
  const cfg = MENUS_POR_ROL[rolBase] ?? MENUS_POR_ROL.nutricion;
  const permitido = (item) => !item.permiso || puede(item.permiso);

  const secciones = cfg.secciones
    .filter(permitido)
    .map((item) => {
      if (!Array.isArray(item.subitems)) return item;
      return { ...item, subitems: item.subitems.filter(permitido) };
    })
    .filter((item) => !Array.isArray(item.subitems) || item.subitems.length > 0);

  return {
    ...cfg,
    secciones,
    pestanasMovil: cfg.pestanasMovil.filter(permitido),
    masMovil: cfg.masMovil.filter(permitido),
  };
}

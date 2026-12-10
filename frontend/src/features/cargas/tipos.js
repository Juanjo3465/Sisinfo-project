// Catálogo de tipos, estados y observaciones de las cargas [API 5].
// Los textos son los del prototipo y el glosario; las claves, las del servidor.

export const TAMANO_MAXIMO_BYTES = 20 * 1024 * 1024; // 20 MB [API 5]
export const FORMATOS_PERMITIDOS = ['xls', 'xlsx', 'csv'];

export const SUBTIPOS_CONTINGENCIA = [
  { valor: 'pc01', etiqueta: 'Dietas' },
  { valor: 'pc02', etiqueta: 'Envíos' },
  { valor: 'pc03', etiqueta: 'Comidas de médicos' },
];

/** «Contingencia · PC-01 Dietas»: el tipo de una carga con su formato, si lo tiene. */
export function etiquetaTipoCarga(tipo, subtipo) {
  const base = TIPOS_CARGA[tipo]?.etiqueta ?? tipo;
  const formato = SUBTIPOS_CONTINGENCIA.find((s) => s.valor === subtipo);
  if (!formato) return base;
  return `${base} · ${subtipo.toUpperCase().replace('PC', 'PC-')} ${formato.etiqueta}`;
}

export const MODOS_CONVENIOS = [
  { valor: 'novedades', etiqueta: 'Solo novedades' },
  { valor: 'reemplazar', etiqueta: 'Reemplazar el mes' },
];

// `campos`: los que pide el formulario de cada tipo. `seAplica`: los tipos que se aplican con
// `POST /cargas/{id}/aplicar`; Dinámica y censo se publican con su versión.
export const TIPOS_CARGA = {
  dinamica_hospitalizacion: {
    etiqueta: 'Lista de hospitalización',
    campos: ['fecha_servicio', 'franja_id'],
    seAplica: false,
  },
  dinamica_urgencias: {
    etiqueta: 'Lista de urgencias',
    campos: ['fecha_servicio', 'franja_id'],
    seAplica: false,
  },
  censo_hospitalizacion: { etiqueta: 'Censo de hospitalización', campos: [], seAplica: false },
  censo_urgencias: { etiqueta: 'Censo de urgencias', campos: [], seAplica: false },
  convenios: { etiqueta: 'Convenios', campos: ['mes', 'modo'], seAplica: true },
  biometrico: { etiqueta: 'Reporte del biométrico', campos: [], seAplica: true },
  contingencia: {
    etiqueta: 'Formato de contingencia',
    campos: ['subtipo', 'fecha_servicio', 'franja_id', 'motivo'],
    seAplica: true,
  },
};

export function seAplica(tipo) {
  return TIPOS_CARGA[tipo]?.seAplica === true;
}

export function seDescarta(tipo) {
  return tipo in TIPOS_CARGA && !TIPOS_CARGA[tipo].seAplica;
}

export const ESTADOS_CARGA = {
  validando: 'Validando',
  rechazada: 'Rechazada',
  por_corregir: 'Por corregir',
  lista: 'Lista',
  aplicando: 'Aplicando',
  incluida: 'Incluida',
  publicada: 'Publicada',
  descartada: 'Descartada',
};

export const TIPOS_OBSERVACION = {
  error: 'Error',
  inconsistencia: 'Inconsistencia',
  diferencia_censo: 'Diferencia con el censo',
  dieta_no_reconocida: 'Dieta no reconocida',
  aviso_nada_via_oral: 'Aviso: nada vía oral',
  fuera_del_periodo: 'Fuera del periodo',
  seccion_ya_enviada: 'Sección ya enviada',
  ya_registrado: 'Ya registrado',
};

// Observaciones de datos tardíos: no se corrigen, se aceptan con una nota [API 12.1].
export const TIPOS_SOLO_ACEPTAR = ['fuera_del_periodo', 'seccion_ya_enviada', 'ya_registrado'];
export const TIPOS_CON_EQUIVALENCIA = ['dieta_no_reconocida'];

export const ESTADOS_OBSERVACION = {
  por_corregir: 'Pendiente',
  corregida: 'Corregida',
  aceptada: 'Aceptada',
};

// Validación de cliente del archivo: extensión y tamaño. El servidor revisa el contenido real.
export function validarArchivo(archivo) {
  if (!archivo) return 'Elige un archivo.';
  const extension = String(archivo.name ?? '')
    .split('.')
    .pop()
    .toLowerCase();
  if (!FORMATOS_PERMITIDOS.includes(extension)) {
    return 'El archivo debe ser Excel (.xls, .xlsx) o CSV.';
  }
  if (archivo.size > TAMANO_MAXIMO_BYTES) {
    return 'El archivo pesa más de 20 MB.';
  }
  if (archivo.size === 0) {
    return 'El archivo está vacío.';
  }
  return null;
}

// Errores por campo del formulario antes de enviarlo.
export function validarCampos(tipo, valores) {
  const errores = {};
  const campos = TIPOS_CARGA[tipo]?.campos ?? [];
  const pide = (c) => campos.includes(c);
  if (pide('fecha_servicio') && !valores.fecha_servicio) {
    errores.fecha_servicio = 'Elige la fecha de servicio.';
  }
  if (pide('franja_id') && !valores.franja_id) errores.franja_id = 'Elige la franja.';
  if (pide('mes') && !valores.mes) errores.mes = 'Elige el mes.';
  if (pide('modo') && !valores.modo) errores.modo = 'Elige el modo.';
  if (pide('subtipo') && !valores.subtipo) errores.subtipo = 'Elige el tipo de contingencia.';
  if (pide('motivo') && !String(valores.motivo ?? '').trim()) {
    errores.motivo = 'Escribe el motivo.';
  }
  return errores;
}

export function cargaIdDeRecurso(recurso) {
  const id = Number(
    String(recurso ?? '')
      .split('/')
      .filter(Boolean)
      .pop()
  );
  return Number.isInteger(id) && id > 0 ? id : null;
}

// Permiso que da operar (cargar, corregir, aplicar) una carga: el mismo que el servidor
// pide en `permiso_cargar` de su lector [D3].
export function permisoDeCarga(tipo, subtipo) {
  if (tipo === 'convenios') return 'convenios.cargar';
  if (tipo === 'biometrico') return 'cargas.biometrico';
  if (tipo === 'contingencia') {
    return subtipo === 'pc02' ? 'cargas.contingencia_envios' : 'cargas.contingencia_hoteleria';
  }
  return 'programacion.cargar'; // listas de Dinámica y censo
}

// Tipos que ve cada rol en sus historiales y de dónde se abre su revisión.
export const HISTORIAL_POR_ROL = {
  nutricion: {
    tipos: [
      'dinamica_hospitalizacion',
      'dinamica_urgencias',
      'censo_hospitalizacion',
      'censo_urgencias',
    ],
    rutaRevision: '/nutricion/cargas',
  },
  hoteleria: { tipos: Object.keys(TIPOS_CARGA), rutaRevision: '/hoteleria/cargas' },
  docencia: { tipos: ['convenios'], rutaRevision: '/docencia/cargas' },
};

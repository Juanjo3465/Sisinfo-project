import { http, HttpResponse } from 'msw';
import { FILTROS_PERMITIDOS } from './api.js';
import { horaBogota } from './entrega.js';

// Datos 100 % sintéticos (Ley 1581 de 2012): ningún nombre, documento ni historia es real.
const BASE = '/api/v1';
export const FECHA_SIMULADA = '2026-12-09';

// Forma de `GET /franjas` (P2): `corte` y `ventana_dietas_hasta` en hora local (S-24).
export const FRANJAS_MOCK = [
  {
    id: 2,
    tipo: 'normal',
    nombre: 'Desayuno',
    desde: '07:00',
    hasta: '08:30',
    corte: '06:30',
    ventana_dietas_hasta: '09:00',
  },
  {
    id: 5,
    tipo: 'normal',
    nombre: 'Almuerzo',
    desde: '12:00',
    hasta: '13:30',
    corte: '11:30',
    ventana_dietas_hasta: '15:00',
  },
  { id: 6, tipo: 'intermedia', nombre: 'Entre almuerzo y onces', desde: '13:30', hasta: '15:00' },
  {
    id: 9,
    tipo: 'normal',
    nombre: 'Comida',
    desde: '17:30',
    hasta: '19:00',
    corte: '17:00',
    ventana_dietas_hasta: '19:00',
  },
];

// Textos reales del backend (`peticiones/dominio.py` y `core/errores.py`).
export const MENSAJES_API = {
  datosInvalidos: 'Hay datos que no pasan la validación.',
  justificacionDietaEnviada: 'La dieta de la lista ya se envió: escribe la justificación.',
  antesDelCorte: 'Antes del corte el cambio se hace en la lista.',
  fueraDeVentana: (franja) =>
    `${franja.nombre} admite cambios de dieta hasta las ${franja.ventana_dietas_hasta}.`,
  cambioDietaRepetido: 'Ya hay un cambio de dieta para el paciente en esa franja.',
  requiereConfirmacion: (dieta, franja) =>
    `Pedir ${dieta} para ${franja.toLowerCase()} reemplaza la dieta de la lista y cancela lo siguiente.`,
  yaEnviada: 'La petición ya fue enviada.',
  estadoFinal: {
    cancelada: 'La petición ya está cancelada.',
    no_elaborada: 'La petición está marcada como no elaborada.',
    no_entregada: 'La petición está marcada como no entregada.',
  },
  ahoraNoSeModifica: 'Una petición «Ahora» no se modifica.',
  vencidaModificar: 'Ya pasó la hora límite para modificar la petición.',
  vencidaCancelar: 'Ya pasó la hora límite para cancelar la petición.',
  noExiste: 'La petición no existe.',
};

export const SERVICIOS_MOCK = {
  areas: [
    {
      id: 1,
      codigo: 'HOSP',
      nombre: 'Hospitalización',
      servicios: [
        {
          id: 12,
          piso: 12,
          nombre: 'Piso 12',
          secciones: [
            { id: 41, codigo: '12S', nombre: 'Doce sur', prioridad: null },
            { id: 42, codigo: '12N', nombre: 'Doce norte', prioridad: null },
          ],
        },
        {
          id: 7,
          piso: 7,
          nombre: 'Piso 7',
          secciones: [{ id: 71, codigo: '7P', nombre: 'Pediatría', prioridad: null }],
        },
      ],
    },
  ],
};

// Catálogo (`GET /menus-dietas`, P2): `franjas` vacío en adicionales (S-43).
export const MENUS_MOCK = [
  {
    id: 31,
    categoria: 'adicional',
    nombre: 'Gelatina sin azúcar',
    codigo: 'GEL',
    cantidad_maxima: 2,
    sin_servicio: false,
    franjas: [],
  },
  {
    id: 32,
    categoria: 'adicional',
    nombre: 'Yogur natural',
    codigo: 'YOG',
    cantidad_maxima: 1,
    sin_servicio: false,
    franjas: [],
  },
  {
    id: 50,
    categoria: 'dieta',
    nombre: 'Dieta blanda',
    codigo: 'BL',
    cantidad_maxima: null,
    sin_servicio: false,
    franjas: [2, 5, 9],
  },
  {
    id: 51,
    categoria: 'dieta',
    nombre: 'Hiposódica',
    codigo: 'HS',
    cantidad_maxima: null,
    sin_servicio: false,
    franjas: [5],
  },
];

// Búsqueda de pacientes (`GET /pacientes?q=`, P3): forma de `_paciente_desde_ubicacion`.
export const PACIENTES_MOCK = [
  {
    id: 901,
    nombre: 'Paciente Sintético Uno',
    historia_clinica: 'HC-S-901',
    activo_en_censo: true,
    edad: 40,
    prioridad: null,
    area: 'HOSP',
    servicio: { id: 12, piso: 12 },
    seccion: { id: 41, codigo: '12S', nombre: 'Doce sur' },
    cama: '1201',
  },
  {
    id: 902,
    nombre: 'Paciente Sintético Dos',
    historia_clinica: 'HC-S-902',
    activo_en_censo: true,
    edad: 7,
    prioridad: { orden: 1, criterio: 'Niños' },
    area: 'HOSP',
    servicio: { id: 7, piso: 7 },
    seccion: { id: 71, codigo: '7P', nombre: 'Pediatría' },
    cama: '702',
  },
];

// `efectos` del 409 `requiere_confirmacion` tal como lo arma el backend (§7.6): dietas con
// `{id, dieta, registro}`; observaciones y peticiones con `{id, producto}`. Dos registros (S-30).
export const EFECTOS_DIETA_MOCK = {
  dietas_reemplazadas: [
    { id: 501, dieta: 'Normal', registro: 1 },
    { id: 502, dieta: 'Normal', registro: 2 },
  ],
  observaciones_canceladas: [{ id: 801, producto: 'Jugo de guayaba' }],
  peticiones_canceladas: [{ id: 3, producto: 'Caldo de verduras' }],
  dieta_ya_enviada: false,
};

function peticion(id, extra) {
  return {
    id,
    estado: 'registrada',
    paciente: { id: 900 + id, nombre: `Paciente Sintético ${id}`, historia_clinica: `HC-S-${id}` },
    cama: { id: 300 + id, codigo: `12${String(id).padStart(2, '0')}` },
    servicio: { id: 12, nombre: 'Piso 12' },
    seccion: { id: 41, codigo: '12S', nombre: 'Doce sur' },
    producto: { id: 31, nombre: 'Gelatina sin azúcar', categoria: 'adicional' },
    es_dieta: false,
    cantidad: 1,
    fecha: FECHA_SIMULADA,
    entrega_tipo: 'franja',
    hora_entrega: '2026-12-09T17:00:00Z',
    franja: { id: 5, nombre: 'Almuerzo', tipo: 'normal' },
    editable_hasta: '2026-12-09T16:30:00Z',
    justificacion: null,
    prioridad: null,
    registrada_por: { id: 2, nombre: 'D. Suárez' },
    registrada_en: '2026-12-09T14:05:00Z',
    vista_por_cocina_en: null,
    novedad_creada: false,
    version: 1,
    ...extra,
  };
}

export const PETICIONES_MOCK = [
  peticion(1, {}),
  peticion(2, {
    producto: { id: 32, nombre: 'Yogur natural', categoria: 'adicional' },
    cantidad: 2,
    estado: 'enviada',
    vista_por_cocina_en: '2026-12-09T14:20:00Z',
    prioridad: { orden: 1, criterio_id: 1, criterio: 'Niños' },
    servicio: { id: 7, nombre: 'Piso 7' },
    seccion: { id: 71, codigo: '7P', nombre: 'Pediatría' },
  }),
  peticion(3, {
    producto: { id: 50, nombre: 'Dieta blanda', categoria: 'dieta' },
    es_dieta: true,
    estado: 'cancelada',
    seccion: { id: 42, codigo: '12N', nombre: 'Doce norte' },
  }),
  peticion(4, {
    producto: { id: 33, nombre: 'Caldo de verduras', categoria: 'adicional' },
    entrega_tipo: 'ahora',
    hora_entrega: '2026-12-09T14:30:00Z',
    editable_hasta: null,
    franja: { id: 6, nombre: 'Entre almuerzo y onces', tipo: 'intermedia' },
    registrada_por: { id: 1, nombre: 'M. López' },
  }),
];

// Cuerpo único de error [API 1.9]: `campos` siempre presente; `efectos` solo si hay.
function error(estado, codigo, mensaje, extra = {}) {
  return HttpResponse.json(
    { error: { codigo, mensaje, campos: {}, ...extra } },
    { status: estado }
  );
}

function filtrar(elementos, sp) {
  const igual = (clave, valor) => (p) => !sp.has(clave) || String(valor(p)) === sp.get(clave);
  const q = sp.get('q')?.toLowerCase();
  return elementos
    .filter((p) => !sp.has('desde') || p.fecha >= sp.get('desde'))
    .filter((p) => !sp.has('hasta') || p.fecha <= sp.get('hasta'))
    .filter(igual('franja_id', (p) => p.franja.id))
    .filter(igual('servicio_id', (p) => p.servicio.id))
    .filter(igual('seccion_id', (p) => p.seccion.id))
    .filter(igual('estado', (p) => p.estado))
    .filter(igual('es_dieta', (p) => p.es_dieta))
    .filter(igual('entrega_tipo', (p) => p.entrega_tipo))
    .filter(
      (p) =>
        !q ||
        [p.paciente.nombre, p.paciente.historia_clinica, p.cama?.codigo]
          .filter(Boolean)
          .some((t) => t.toLowerCase().includes(q))
    )
    .sort((a, b) => b.fecha.localeCompare(a.fecha) || b.id - a.id);
}

// Igual que `servicio._seguimiento` del backend: hitos con hora en orden cronológico;
// `enviada` sin hora (la tiene el envío, P5); `modificada` solo si hubo edición (D7).
function seguimiento(p) {
  const conHora = [{ hito: 'registrada', en: p.registrada_en, por: p.registrada_por }];
  if (p.modificada_en)
    conHora.push({ hito: 'modificada', en: p.modificada_en, por: p.modificada_por ?? null });
  if (p.vista_por_cocina_en) conHora.push({ hito: 'vista_por_cocina', en: p.vista_por_cocina_en });
  conHora.sort((a, b) => a.en.localeCompare(b.en));
  const hitos = [...conHora];
  if (p.estado === 'enviada' || p.envio_id)
    hitos.push({ hito: 'enviada', en: null, detalle: `Envío ${p.envio_id ?? 1}` });
  if (p.estado === 'cancelada')
    hitos.push({
      hito: 'cancelada',
      en: p.cancelada_en ?? null,
      por: p.cancelada_por ?? null,
      detalle: p.motivo_cancelacion ?? 'usuario',
    });
  return hitos;
}

/**
 * Manejadores MSW de `/peticiones-extra` (+ `/franjas` y `/servicios` para los filtros).
 * Cada llamada crea su propio estado en memoria: las pruebas no se contaminan entre sí.
 */
export function crearManejadoresPeticiones({
  peticiones = PETICIONES_MOCK,
  ahora,
  efectosDieta = EFECTOS_DIETA_MOCK,
  novedadAlRegistrar = false,
  usuario = { id: 2, nombre: 'D. Suárez' },
} = {}) {
  const datos = structuredClone(peticiones);
  let siguienteId = Math.max(0, ...datos.map((p) => p.id)) + 1;
  const instante = () => ahora ?? new Date().toISOString();
  const buscar = (id) => datos.find((p) => p.id === Number(id));
  const editable = (p) =>
    p.estado === 'registrada' && p.editable_hasta && p.editable_hasta >= instante();
  const verificarEstado = (p) => {
    if (p.estado === 'enviada') return error(409, 'ya_enviado', MENSAJES_API.yaEnviada);
    if (p.estado !== 'registrada')
      return error(409, 'operacion_no_permitida', MENSAJES_API.estadoFinal[p.estado]);
    return null;
  };
  // Ventana de la dieta (CL-08). Solo con `ahora` fijo, para que las pruebas sean estables.
  const rechazoPorVentana = (franja) => {
    if (!ahora || !franja?.corte) return null;
    const hora = horaBogota(new Date(ahora));
    if (hora < franja.corte) return error(409, 'antes_del_corte', MENSAJES_API.antesDelCorte);
    if (hora > franja.ventana_dietas_hasta)
      return error(409, 'fuera_de_ventana', MENSAJES_API.fueraDeVentana(franja));
    return null;
  };

  return [
    http.get(`${BASE}/franjas`, () => HttpResponse.json({ elementos: FRANJAS_MOCK })),
    http.get(`${BASE}/servicios`, () => HttpResponse.json(SERVICIOS_MOCK)),
    http.get(`${BASE}/menus-dietas`, () =>
      HttpResponse.json({ elementos: MENUS_MOCK, total: MENUS_MOCK.length, pagina: 1, tamano: 100 })
    ),
    http.get(`${BASE}/pacientes`, ({ request }) => {
      const q = (new URL(request.url).searchParams.get('q') ?? '').toLowerCase();
      return HttpResponse.json({
        elementos: q
          ? PACIENTES_MOCK.filter((p) =>
              [p.nombre, p.historia_clinica, p.cama].some((t) => t.toLowerCase().includes(q))
            )
          : [],
      });
    }),

    http.get(`${BASE}/peticiones-extra`, ({ request }) => {
      const sp = new URL(request.url).searchParams;
      const desconocido = [...sp.keys()].find((k) => !FILTROS_PERMITIDOS.includes(k));
      if (desconocido)
        return error(400, 'filtro_no_permitido', `Filtro no permitido: ${desconocido}.`);
      const pagina = Number(sp.get('pagina') ?? 1);
      const tamano = Number(sp.get('tamano') ?? 50);
      const todos = filtrar(datos, sp);
      return HttpResponse.json({
        elementos: todos.slice((pagina - 1) * tamano, pagina * tamano),
        total: todos.length,
        pagina,
        tamano,
      });
    }),

    http.get(`${BASE}/peticiones-extra/:id`, ({ params }) => {
      const p = buscar(params.id);
      if (!p) return error(404, 'no_encontrado', MENSAJES_API.noExiste);
      // M-4/F-4: el servidor decide editable/cancelable (igual que `peticiones.dominio`).
      const registrada = p.estado === 'registrada';
      const puedeEditar = registrada && p.entrega_tipo !== 'ahora' && editable(p);
      const puedeCancelar =
        registrada && !p.es_dieta && (p.entrega_tipo === 'ahora' || editable(p));
      return HttpResponse.json({
        ...p,
        motivo_cancelacion: p.estado === 'cancelada' ? (p.motivo_cancelacion ?? 'usuario') : null,
        justificacion_marca: null,
        seguimiento: seguimiento(p),
        puede_editar: puedeEditar,
        puede_cancelar: puedeCancelar,
        ahora_servidor: instante(), // M-8: reloj del servidor para el formulario de edición
      });
    }),

    http.post(`${BASE}/peticiones-extra`, async ({ request }) => {
      const cuerpo = await request.json();
      if (!request.headers.get('Idempotency-Key'))
        return error(400, 'datos_invalidos', 'Falta Idempotency-Key.');
      if (!cuerpo.paciente_id || !cuerpo.menu_dieta_id)
        return error(400, 'datos_invalidos', MENSAJES_API.datosInvalidos, {
          campos: {
            ...(cuerpo.paciente_id ? {} : { paciente_id: 'Elige el paciente.' }),
            ...(cuerpo.menu_dieta_id ? {} : { menu_dieta_id: 'Elige el producto.' }),
          },
        });
      const item = MENUS_MOCK.find((m) => m.id === Number(cuerpo.menu_dieta_id));
      if (!item)
        return error(400, 'datos_invalidos', MENSAJES_API.datosInvalidos, {
          campos: { menu_dieta_id: 'El producto no existe.' },
        });
      const esDieta = item.categoria === 'dieta';
      const franja = FRANJAS_MOCK.find((f) => f.id === Number(cuerpo.franja_id)) ?? FRANJAS_MOCK[1];
      if (esDieta) {
        // Mismo orden que el backend: ventana → cambio repetido → confirmación → justificación.
        const porVentana = rechazoPorVentana(franja);
        if (porVentana) return porVentana;
        const repetido = datos.some(
          (p) =>
            p.es_dieta &&
            p.estado !== 'cancelada' &&
            p.paciente.id === Number(cuerpo.paciente_id) &&
            p.franja.id === franja.id &&
            p.fecha === FECHA_SIMULADA
        );
        if (repetido) return error(409, 'cambio_dieta_repetido', MENSAJES_API.cambioDietaRepetido);
        if (!cuerpo.confirmar)
          return error(
            409,
            'requiere_confirmacion',
            MENSAJES_API.requiereConfirmacion(item.nombre, franja.nombre),
            { efectos: efectosDieta }
          );
        if (efectosDieta.dieta_ya_enviada && !cuerpo.justificacion?.trim())
          return error(400, 'datos_invalidos', MENSAJES_API.datosInvalidos, {
            campos: { justificacion: MENSAJES_API.justificacionDietaEnviada },
          });
        // Confirmada: cancela las demás peticiones de la franja (motivo cambio_de_dieta).
        for (const { id } of efectosDieta.peticiones_canceladas) {
          const otra = buscar(id);
          if (otra?.estado === 'registrada')
            Object.assign(otra, { estado: 'cancelada', motivo_cancelacion: 'cambio_de_dieta' });
        }
      }
      const nueva = peticion(siguienteId++, {
        paciente: { id: Number(cuerpo.paciente_id), nombre: null, historia_clinica: null },
        franja: { id: franja.id, nombre: franja.nombre, tipo: franja.tipo },
        producto: { id: item.id, nombre: item.nombre, categoria: item.categoria },
        es_dieta: esDieta,
        cantidad: cuerpo.cantidad ?? 1,
        entrega_tipo: cuerpo.entrega_tipo ?? 'franja',
        justificacion: cuerpo.justificacion ?? null,
        registrada_en: instante(),
        novedad_creada: Boolean(novedadAlRegistrar),
      });
      datos.push(nueva);
      return HttpResponse.json(nueva, { status: 201 });
    }),

    http.patch(`${BASE}/peticiones-extra/:id`, async ({ params, request }) => {
      const p = buscar(params.id);
      if (!p) return error(404, 'no_encontrado', MENSAJES_API.noExiste);
      const cuerpo = await request.json();
      // Mismo orden que el backend: primero el estado, después la versión.
      const porEstado = verificarEstado(p);
      if (porEstado) return porEstado;
      if (!editable(p))
        return error(
          409,
          'edicion_vencida',
          p.entrega_tipo === 'ahora'
            ? MENSAJES_API.ahoraNoSeModifica
            : MENSAJES_API.vencidaModificar
        );
      if (cuerpo.version !== p.version)
        return error(409, 'cambio_concurrente', 'La petición cambió; vuelve a cargarla.');
      if (cuerpo.cantidad != null) p.cantidad = cuerpo.cantidad;
      if (cuerpo.entrega_tipo === 'franja') {
        const franja = FRANJAS_MOCK.find((f) => f.id === Number(cuerpo.franja_id));
        if (!franja)
          return error(400, 'datos_invalidos', MENSAJES_API.datosInvalidos, {
            campos: { franja_id: 'La franja no existe para ese día.' },
          });
        Object.assign(p, {
          entrega_tipo: 'franja',
          franja: { id: franja.id, nombre: franja.nombre, tipo: franja.tipo },
          hora_entrega: new Date(`${p.fecha}T${franja.desde}:00-05:00`).toISOString(),
        });
      } else if (cuerpo.entrega_tipo === 'hora') {
        Object.assign(p, { entrega_tipo: 'hora', hora_entrega: cuerpo.hora_entrega });
      }
      Object.assign(p, {
        modificada_en: instante(),
        modificada_por: usuario,
        version: p.version + 1,
      });
      return HttpResponse.json(p);
    }),

    http.post(`${BASE}/peticiones-extra/:id/cancelar`, ({ params }) => {
      const p = buscar(params.id);
      if (!p) return error(404, 'no_encontrado', MENSAJES_API.noExiste);
      const porEstado = verificarEstado(p);
      if (porEstado) return porEstado;
      if (p.entrega_tipo !== 'ahora' && !editable(p))
        return error(409, 'edicion_vencida', MENSAJES_API.vencidaCancelar);
      Object.assign(p, {
        estado: 'cancelada',
        motivo_cancelacion: 'usuario',
        cancelada_en: instante(),
        cancelada_por: usuario,
        version: p.version + 1,
      });
      return HttpResponse.json(p);
    }),

    http.post(`${BASE}/peticiones-extra/:id/vista`, ({ params }) => {
      const p = buscar(params.id);
      if (!p) return error(404, 'no_encontrado', MENSAJES_API.noExiste);
      p.vista_por_cocina_en ??= instante();
      return HttpResponse.json({ id: p.id, vista_por_cocina_en: p.vista_por_cocina_en });
    }),
  ];
}

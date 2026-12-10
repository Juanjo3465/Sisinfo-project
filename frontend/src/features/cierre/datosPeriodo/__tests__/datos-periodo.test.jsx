import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../../pruebas/manejadores.js';
import { renderizarConRouter } from '../../../../pruebas/renderizarConRouter.jsx';
import { RutasSgda } from '../../../../rutas/RutasSgda.jsx';
import { RUTAS_POR_ROL } from '../../../../rutas/rutasPorRol.js';

const HOTELERIA = {
  ...USUARIOS_SEMILLA.hoteleria,
  permisos: [
    'dietas.consultar',
    'comidas_medicos.registrar',
    'cargas.consultar',
    'cargas.contingencia_hoteleria',
  ],
};

const DICIEMBRE = {
  id: 5,
  contrato_id: 1,
  nombre: 'Diciembre 2026',
  tipo: 'mensual',
  desde: '2026-12-01',
  hasta: '2026-12-31',
  observacion: null,
  estado: 'abierto',
};
const NOVIEMBRE = {
  ...DICIEMBRE,
  id: 4,
  nombre: 'Noviembre 2026',
  desde: '2026-11-01',
  hasta: '2026-11-30',
  estado: 'en_revision',
};

const PETICION = {
  id: 61,
  estado: 'registrada',
  paciente: { id: 11, nombre: 'Rosa Elena Pardo', historia_clinica: '52147896' },
  cama: { id: 3, codigo: '512' },
  servicio: { id: 1, nombre: 'Piso 5' },
  seccion: { id: 4, codigo: '5A', nombre: 'Medicina interna' },
  producto: { id: 9, nombre: 'Gelatina', codigo: 'GEL' },
  es_dieta: false,
  cantidad: 1,
  fecha: '2026-12-07',
  entrega_tipo: 'franja',
  hora_entrega: '2026-12-07T17:00:00Z',
  franja: { id: 2, nombre: 'Almuerzo' },
  editable_hasta: null,
  justificacion: null,
  prioridad: null,
  registrada_por: { id: 2, nombre: 'Enfermería de prueba' },
  registrada_en: '2026-12-07T13:00:00Z',
  vista_por_cocina_en: null,
  novedad_creada: false,
  version: 1,
};

const ENVIO = {
  id: 9,
  fecha: '2026-12-07',
  franja_id: 2,
  franja: { id: 2, nombre: 'Almuerzo' },
  servicio_id: 1,
  servicio: { id: 1, nombre: 'Piso 5' },
  seccion_id: 4,
  seccion: { id: 4, codigo: '5A', nombre: 'Medicina interna' },
  modo: 'seccion',
  origen: 'contingencia',
  tardio: true,
  elementos: 3,
  confirmado_por: { id: 7, nombre: 'Julián Ríos' },
  confirmado_en: '2026-12-07T17:40:00Z',
};

const DIETA = {
  id: 31,
  version_id: 7,
  fecha: '2026-12-07',
  franja_id: 2,
  registro: 1,
  paciente: { id: 11, nombre: 'Rosa Elena Pardo', historia_clinica: '52147896' },
  servicio: { id: 1, piso: 5 },
  seccion: { id: 4, codigo: '5A', nombre: 'Medicina interna' },
  cama: '512',
  dieta: { id: 20, nombre: 'Hiposódica', sin_servicio: false },
  sin_dieta: false,
  prioridad: null,
  cambio: null,
  dieta_anterior: null,
  estado: 'programada',
  envio_id: null,
  envio: null,
  adicionales: [],
  peticiones: [],
  cancelacion: null,
  version: { id: 7, numero: 2, estado: 'vigente' },
};

const COMIDA = {
  id: 77,
  medico_id: 3,
  medico: { id: 3, nombre_completo: 'Laura Gómez', documento: '80123' },
  fecha: '2026-12-20',
  franja_id: 2,
  franja_nombre: 'Almuerzo',
  menu_dieta_id: 9,
  menu_nombre: 'Menú del día',
  menu_de_convenio: false,
  origen: 'contingencia',
  estado_convenio: 'sin_convenio',
  liquidable: true,
  con_marcacion: true,
  marcacion_id: 15,
  registrada_en: '2026-12-20T20:00:00Z',
  registrada_por_nombre: 'Hotel',
};

const MARCACION = {
  id: 15,
  medico_id: 3,
  medico: { id: 3, nombre_completo: 'Laura Gómez', documento: '80123' },
  marcada_en: '2026-12-20T17:05:00Z',
  fecha: '2026-12-20',
  franja_id: 2,
  franja_nombre: 'Almuerzo',
  fila_carga_id: 40,
  con_comida: true,
  comida_medico_id: 77,
};

const TRAZA_DIETA = {
  fuente: 'programacion',
  periodo: DICIEMBRE,
  registro: DIETA,
  cargas: [
    {
      id: 21,
      tipo: 'dinamica_hospitalizacion',
      subtipo: null,
      estado: 'publicada',
      fecha_servicio: '2026-12-07',
      franja: { id: 2, nombre: 'Almuerzo' },
      archivo: { id: 8, nombre: 'dinamica-7dic.xlsx', filas: 120 },
      cargada_por: { id: 2, nombre: 'Nutri' },
      cargada_en: '2026-12-07T12:00:00Z',
      tardia: false,
      periodo: { id: 5, nombre: 'Diciembre 2026' },
      numero_fila: null,
    },
  ],
  envio: null,
  version: {
    id: 7,
    numero: 2,
    estado: 'vigente',
    tardia: false,
    publicada_por: 2,
    publicada_en: '2026-12-07T12:30:00Z',
  },
  marca: null,
  novedades: [
    {
      id: 6,
      tipo: 'cambio_dieta_enviada',
      estado: 'resuelta_se_paga',
      que_paso: 'Cambio de dieta después del envío',
      fecha_servicio: '2026-12-07',
      detectada_en: '2026-12-07T15:00:00Z',
      resuelta_por: 2,
      resuelta_en: '2026-12-08T15:00:00Z',
      ajuste_id: 3,
    },
  ],
  ajustes: [
    {
      id: 3,
      accion: 'modificar',
      concepto: 'dieta',
      observacion: 'Se corrige la dieta',
      registrado_por: 2,
      registrado_en: '2026-12-08T15:00:00Z',
      novedad_id: 6,
      antes: { estado: 'programada' },
      despues: { estado: 'programada' },
    },
  ],
  usuarios: [{ id: 2, nombre: 'Nutri' }],
};

const TRAZA_COMIDA = {
  fuente: 'comidas',
  periodo: DICIEMBRE,
  registro: COMIDA,
  cargas: [
    {
      id: 30,
      tipo: 'contingencia',
      subtipo: 'pc03',
      estado: 'incluida',
      fecha_servicio: '2026-12-20',
      franja: { id: 2, nombre: 'Almuerzo' },
      archivo: { id: 12, nombre: 'contingencia-medicos.xlsx', filas: 4 },
      cargada_por: { id: 9, nombre: 'Hotel' },
      cargada_en: '2026-12-20T21:00:00Z',
      tardia: true,
      periodo: { id: 5, nombre: 'Diciembre 2026' },
      numero_fila: 4,
    },
  ],
  envio: null,
  marcacion: { id: 15, marcada_en: '2026-12-20T17:05:00Z', fecha: '2026-12-20', franja_id: 2 },
  novedades: [],
  ajustes: [],
  usuarios: [],
};

const TRAZA_PETICION = {
  fuente: 'peticiones',
  periodo: DICIEMBRE,
  registro: PETICION,
  cargas: [],
  envio: { id: 9 },
  seguimiento: [],
  novedades: [],
  ajustes: [],
  usuarios: [],
};

const pedidas = [];

function pagina(elementos) {
  return { elementos, total: elementos.length, pagina: 1, tamano: 25 };
}

function manejadoresBase() {
  servidor.use(
    http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA)),
    http.get('/api/v1/periodos', ({ request }) => {
      const url = new URL(request.url);
      const fecha = url.searchParams.get('desde');
      if (!fecha) return HttpResponse.json(pagina([DICIEMBRE, NOVIEMBRE]));
      const periodos = [DICIEMBRE, NOVIEMBRE].filter((p) => p.desde <= fecha && fecha <= p.hasta);
      return HttpResponse.json(pagina(periodos));
    }),
    http.get('/api/v1/franjas', () =>
      HttpResponse.json({
        elementos: [{ id: 2, nombre: 'Almuerzo', tipo: 'normal', aplica_a: 'ambos' }],
      })
    ),
    http.get('/api/v1/dietas-programadas', ({ request }) => {
      pedidas.push(request.url);
      return HttpResponse.json(pagina([DIETA]));
    }),
    http.get('/api/v1/comidas-medicos', ({ request }) => {
      pedidas.push(request.url);
      return HttpResponse.json(pagina([COMIDA]));
    }),
    http.get('/api/v1/marcaciones', ({ request }) => {
      pedidas.push(request.url);
      return HttpResponse.json({ ...pagina([MARCACION]), tamano: 50 });
    }),
    http.get('/api/v1/peticiones-extra', ({ request }) => {
      pedidas.push(request.url);
      return HttpResponse.json({ ...pagina([PETICION]), tamano: 50 });
    }),
    http.get('/api/v1/envios', ({ request }) => {
      pedidas.push(request.url);
      return HttpResponse.json({ ...pagina([ENVIO]), tamano: 50 });
    }),
    http.get('/api/v1/periodos/5/registros/programacion/31', () => HttpResponse.json(TRAZA_DIETA)),
    http.get('/api/v1/periodos/5/registros/comidas/77', () => HttpResponse.json(TRAZA_COMIDA)),
    http.get('/api/v1/periodos/5/registros/peticiones/61', () => HttpResponse.json(TRAZA_PETICION)),
    http.get('/api/v1/periodos/5/registros/comidas/999', () =>
      HttpResponse.json(
        { error: { codigo: 'no_encontrado', mensaje: 'El registro no pertenece a este periodo.' } },
        { status: 404 }
      )
    )
  );
}

function abrir(ruta) {
  manejadoresBase();
  return renderizarConRouter(<RutasSgda />, { rutaInicial: ruta });
}

async function auditarAxe(contenedor) {
  const resultado = await axe.run(contenedor, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    rules: { 'color-contrast': { enabled: false } },
  });
  expect(resultado.violations).toEqual([]);
}

const ANCHO_ORIGINAL = window.innerWidth;

function anchoDePantalla(ancho) {
  window.innerWidth = ancho;
  window.dispatchEvent(new Event('resize'));
}

afterEach(() => {
  vi.useRealTimers();
  anchoDePantalla(ANCHO_ORIGINAL);
  pedidas.length = 0;
});

describe('Datos del periodo', () => {
  it('muestra el periodo de hoy con sus 5 pestañas y la programación del rango', async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(new Date('2026-12-15T15:00:00Z'));
    abrir('/hoteleria/periodo/datos');
    // La primera carga monta rutas, sesión y periodo: con la suite completa en paralelo
    // tarda más que el segundo por defecto de `findBy*`.
    expect(
      await screen.findByText(/Diciembre 2026 · del/, undefined, { timeout: 5000 })
    ).toBeInTheDocument();
    const grupo = screen.getByRole('radiogroup', { name: 'Fuente de los datos' });
    expect(
      within(grupo)
        .getAllByRole('radio')
        .map((r) => r.textContent)
    ).toEqual([
      'Programación de dietas',
      'Peticiones extra',
      'Envíos del contratista',
      'Marcaciones del biométrico',
      'Comidas de médicos',
    ]);
    expect(await screen.findAllByText('Rosa Elena Pardo')).not.toHaveLength(0);
    await waitFor(() =>
      expect(
        pedidas.some((u) => u.includes('desde=2026-12-01') && u.includes('hasta=2026-12-31'))
      ).toBe(true)
    );
    const enlaces = screen
      .getAllByRole('link')
      .map((a) => a.getAttribute('href'))
      .filter((h) => h.includes('/registros/'));
    expect(enlaces).toContain('/hoteleria/periodos/5/registros/programacion/31');
  });

  it('peticiones y envíos montan las consultas de P4 y P5 en el rango del periodo', async () => {
    const usuario = userEvent.setup();
    abrir('/hoteleria/periodos/5/datos');
    await usuario.click(await screen.findByRole('radio', { name: 'Peticiones extra' }));
    expect(await screen.findAllByText(/Gelatina/)).not.toHaveLength(0);
    await waitFor(() =>
      expect(
        pedidas.some(
          (u) =>
            u.includes('/peticiones-extra') &&
            u.includes('desde=2026-12-01') &&
            u.includes('hasta=2026-12-31')
        )
      ).toBe(true)
    );
    const aPeticion = screen
      .getAllByRole('link')
      .map((a) => a.getAttribute('href'))
      .filter((h) => h.includes('/registros/peticiones/'));
    expect(aPeticion).toContain('/hoteleria/periodos/5/registros/peticiones/61');

    await usuario.click(screen.getByRole('radio', { name: 'Envíos del contratista' }));
    expect(await screen.findAllByText('Julián Ríos', { exact: false })).not.toHaveLength(0);
    expect(
      pedidas.some(
        (u) =>
          u.includes('/envios') && u.includes('desde=2026-12-01') && u.includes('hasta=2026-12-31')
      )
    ).toBe(true);
    const aEnvio = screen
      .getAllByRole('link')
      .map((a) => a.getAttribute('href'))
      .filter((h) => h.includes('/registros/envios/'));
    expect(aEnvio).toContain('/hoteleria/periodos/5/registros/envios/9');
    const desde = screen.getByLabelText('Desde');
    expect(desde).toHaveAttribute('min', '2026-12-01');
    expect(desde).toHaveAttribute('max', '2026-12-31');
    // Borrar la fecha no deja la consulta sin rango (el dueño usaría los últimos días).
    fireEvent.change(desde, { target: { value: '' } });
    expect(desde).toHaveValue('2026-12-01');
    fireEvent.change(desde, { target: { value: '2026-10-05' } });
    expect(desde).toHaveValue('2026-12-01');
  });

  it('marcaciones y comidas de médicos usan el rango del periodo', async () => {
    const usuario = userEvent.setup();
    abrir('/hoteleria/periodos/5/datos?fuente=marcaciones');
    expect(await screen.findAllByText('Laura Gómez')).not.toHaveLength(0);
    expect(pedidas.some((u) => u.includes('/marcaciones') && u.includes('desde=2026-12-01'))).toBe(
      true
    );
    const aMarcacion = screen
      .getAllByRole('link')
      .map((l) => l.getAttribute('href'))
      .filter((h) => h.includes('/registros/marcaciones/'));
    expect(aMarcacion).toContain('/hoteleria/periodos/5/registros/marcaciones/15');
    await usuario.click(screen.getByRole('radio', { name: 'Comidas de médicos' }));
    await waitFor(() =>
      expect(
        pedidas.some((u) => u.includes('/comidas-medicos') && u.includes('hasta=2026-12-31'))
      ).toBe(true)
    );
    const enlaces = (await screen.findAllByRole('link'))
      .map((a) => a.getAttribute('href'))
      .filter((h) => h.includes('/registros/comidas/'));
    expect(enlaces).toContain('/hoteleria/periodos/5/registros/comidas/77');
    expect(screen.queryByRole('button', { name: /Registrar comida/ })).toBeNull();
  });

  it('un periodo que no existe muestra el estado vacío', async () => {
    abrir('/hoteleria/periodos/999/datos');
    expect(await screen.findByText('Periodo no encontrado')).toBeInTheDocument();
  });

  it('pasa axe en 1440 y 390 px', async () => {
    anchoDePantalla(1440);
    const { container, unmount } = abrir('/hoteleria/periodos/5/datos');
    await screen.findAllByText('Rosa Elena Pardo');
    await auditarAxe(container);
    unmount();
    anchoDePantalla(390);
    const movil = abrir('/hoteleria/periodos/5/datos');
    await screen.findAllByText('Rosa Elena Pardo');
    await auditarAxe(movil.container);
  });
});

describe('Trazabilidad del registro', () => {
  it('registro de una carga de la dinámica: archivo, versión, novedad y ajuste', async () => {
    abrir('/hoteleria/periodos/5/registros/programacion/31');
    expect(await screen.findByText('Carga de archivo')).toBeInTheDocument();
    expect(screen.getByText('Lista de hospitalización')).toBeInTheDocument();
    expect(screen.getByText('dinamica-7dic.xlsx')).toBeInTheDocument();
    expect(screen.getByText('N.º 2')).toBeInTheDocument();
    expect(screen.getByText('Cambio de dieta después del envío')).toBeInTheDocument();
    // El detalle del ajuste es de P9: sin su ruta registrada no se enlaza (no lleva a 404).
    expect(screen.queryByRole('link', { name: 'Ver ajuste #3' })).toBeNull();
    expect(
      screen.getByRole('link', { name: 'Ver el registro completo' }).getAttribute('href')
    ).toBe('/hoteleria/dietas/31');
    expect(screen.queryByText(/PDF/i)).toBeNull();
  });

  it('registro de contingencia: archivo, fila y marcación', async () => {
    abrir('/hoteleria/periodos/5/registros/comidas/77');
    expect(await screen.findByText('Contingencia')).toBeInTheDocument();
    expect(screen.getByText('Formato de contingencia PC-03')).toBeInTheDocument();
    expect(screen.getByText('contingencia-medicos.xlsx')).toBeInTheDocument();
    expect(screen.getByText('4')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Descargar archivo' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ver carga #30' }).getAttribute('href')).toBe(
      '/hoteleria/cargas/30'
    );
    expect(screen.getByText('#15')).toBeInTheDocument();
    expect(screen.queryByText(/PDF/i)).toBeNull();
  });

  it('petición: enlaza a su detalle y al detalle del envío que la llevó', async () => {
    abrir('/hoteleria/periodos/5/registros/peticiones/61');
    const registro = await screen.findByRole('link', { name: 'Ver el registro completo' });
    expect(registro.getAttribute('href')).toBe('/hoteleria/peticiones/61');
    const envio = screen.getByRole('link', { name: 'Ver detalle del envío' });
    expect(envio.getAttribute('href')).toBe('/hoteleria/envios/9');
    // Sin carga de origen: la petición se digitó en el sistema.
    expect(screen.getByText('Sistema')).toBeInTheDocument();
  });

  it('un registro fuera del periodo muestra no encontrado', async () => {
    abrir('/hoteleria/periodos/5/registros/comidas/999');
    expect(await screen.findByText('Registro no encontrado')).toBeInTheDocument();
  });

  it('pasa axe en 1440 y 390 px', async () => {
    anchoDePantalla(1440);
    const { container, unmount } = abrir('/hoteleria/periodos/5/registros/comidas/77');
    await screen.findByText('Contingencia');
    await auditarAxe(container);
    unmount();
    anchoDePantalla(390);
    const movil = abrir('/hoteleria/periodos/5/registros/programacion/31');
    await screen.findByText('Carga de archivo');
    await auditarAxe(movil.container);
  });
});

describe('Cargar formato de contingencia (Hotelería)', () => {
  it('solo ofrece PC-01 y PC-03, sin PC-02 ni soportes PDF', async () => {
    const { container } = abrir('/hoteleria/archivos/contingencia');
    const selector = await screen.findByLabelText('Tipo de contingencia');
    const opciones = within(selector)
      .getAllByRole('option')
      .map((o) => o.textContent);
    expect(opciones).toEqual(['Elige una opción', 'Dietas', 'Comidas de médicos']);
    expect(within(selector).getByRole('option', { name: 'Dietas' }).value).toBe('pc01');
    expect(within(selector).getByRole('option', { name: 'Comidas de médicos' }).value).toBe('pc03');
    expect(screen.queryByText(/PDF/i)).toBeNull();
    expect(
      screen.getByText('Elige la fecha del servicio para ver a qué periodo pertenece.')
    ).toBeInTheDocument();
    await auditarAxe(container);
  });

  it('el subtítulo sigue la fecha y avisa la carga tardía en un periodo en revisión', async () => {
    abrir('/hoteleria/archivos/contingencia');
    const fecha = await screen.findByLabelText('Fecha de servicio');
    fireEvent.change(fecha, { target: { value: '2026-11-20' } });
    expect(await screen.findByText(/Periodo Noviembre 2026/)).toBeInTheDocument();
    expect(screen.getByText('Carga tardía')).toBeInTheDocument();
    fireEvent.change(fecha, { target: { value: '2026-12-20' } });
    expect(await screen.findByText(/Periodo Diciembre 2026/)).toBeInTheDocument();
    expect(screen.queryByText('Carga tardía')).toBeNull();
    fireEvent.change(fecha, { target: { value: '2027-02-01' } });
    expect(await screen.findByText('Fecha fuera de los periodos')).toBeInTheDocument();
  });

  it('con ?periodo= y sin la ruta de P9: muestra el periodo y vuelve a Archivos cargados', async () => {
    abrir('/hoteleria/archivos/contingencia?periodo=4');
    expect(await screen.findByText(/Periodo Noviembre 2026/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Volver/ }).getAttribute('href')).toBe(
      '/hoteleria/archivos'
    );
  });

  it('desde Detalle del periodo (P9 registrado): avisa otra fecha y vuelve a su detalle', async () => {
    const rutaP9 = {
      ruta: '/hoteleria/periodos/:id',
      titulo: 'Detalle del periodo',
      paquete: 'P9',
    };
    RUTAS_POR_ROL.hoteleria.push(rutaP9);
    try {
      abrir('/hoteleria/archivos/contingencia?periodo=4');
      expect(await screen.findByText(/Periodo Noviembre 2026/)).toBeInTheDocument();
      await waitFor(() =>
        expect(screen.getByRole('link', { name: /Volver/ }).getAttribute('href')).toBe(
          '/hoteleria/periodos/4'
        )
      );
    } finally {
      RUTAS_POR_ROL.hoteleria.splice(RUTAS_POR_ROL.hoteleria.indexOf(rutaP9), 1);
    }
  });

  it('con ?periodo=: avisa si la fecha elegida es de otro periodo', async () => {
    abrir('/hoteleria/archivos/contingencia?periodo=4');
    expect(await screen.findByText(/Periodo Noviembre 2026/)).toBeInTheDocument();
    const fecha = screen.getByLabelText('Fecha de servicio');
    fireEvent.change(fecha, { target: { value: '2026-12-20' } });
    expect(
      await screen.findByText('La fecha no es del periodo Noviembre 2026')
    ).toBeInTheDocument();
    fireEvent.change(fecha, { target: { value: '2026-11-20' } });
    expect(await screen.findByText('Carga tardía')).toBeInTheDocument();
    expect(screen.queryByText('La fecha no es del periodo Noviembre 2026')).toBeNull();
  });

  it('pasa axe en 390 px', async () => {
    anchoDePantalla(390);
    const { container } = abrir('/hoteleria/archivos/contingencia');
    await screen.findByLabelText('Tipo de contingencia');
    await auditarAxe(container);
  });
});

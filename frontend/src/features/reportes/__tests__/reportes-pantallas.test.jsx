import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Route, Routes } from 'react-router';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../pruebas/manejadores.js';
import { renderizarConRouter } from '../../../pruebas/renderizarConRouter.jsx';
import { obtenerMenuRol } from '../../../rutas/menus.js';
import { RUTAS_POR_ROL } from '../../../rutas/rutasPorRol.js';
import { VISTAS_POR_RUTA } from '../../../rutas/vistas.js';
import { guardarFiltrosVista } from '../../../preferencias.js';
import { DetalleReportePage, HistorialReportesPage, ReportesPage } from '../index.js';
import {
  archivoExportado,
  crearManejadoresReportes,
  DESEMPENO_MOCK,
  DESEMPENO_VACIO,
  errorApi,
  HISTORIAL_MOCK,
} from '../simulacion.js';
import { textoMonto, textoPorcentaje } from '../formatoReportes.js';

const HOTELERIA = { ...USUARIOS_SEMILLA.hoteleria, permisos: ['reportes.consultar'] };
let pedidas;

beforeEach(() => {
  pedidas = [];
  servidor.events.on('request:start', ({ request }) => pedidas.push(new URL(request.url)));
});
afterEach(() => {
  servidor.events.removeAllListeners('request:start');
  vi.restoreAllMocks();
});

function configurar(opciones = {}, ...extra) {
  servidor.use(
    ...extra,
    http.get('/api/v1/auth/me', () => HttpResponse.json(HOTELERIA)),
    http.get('/api/v1/notificaciones', () =>
      HttpResponse.json({ marca: '2026-12-08T12:00:00Z', elementos: [] })
    ),
    ...crearManejadoresReportes(opciones)
  );
}

const propsPantalla = (rutaActual) => ({
  sesion: 'hoteleria · C. Gómez',
  rolBase: 'hoteleria',
  menu: obtenerMenuRol('hoteleria', () => true),
  rutaActual,
});

const abrirReportes = () =>
  renderizarConRouter(<ReportesPage propsPantalla={propsPantalla('/hoteleria/reportes')} />, {
    rutaInicial: '/hoteleria/reportes',
  });
const abrirHistorial = () =>
  renderizarConRouter(
    <HistorialReportesPage propsPantalla={propsPantalla('/hoteleria/historiales/reportes')} />,
    { rutaInicial: '/hoteleria/historiales/reportes' }
  );
const abrirDetalle = (id) =>
  renderizarConRouter(
    <Routes>
      <Route
        path="/hoteleria/reportes/:id"
        element={
          <DetalleReportePage propsPantalla={propsPantalla('/hoteleria/historiales/reportes')} />
        }
      />
    </Routes>,
    { rutaInicial: `/hoteleria/reportes/${id}` }
  );

const pedidasA = (ruta) => pedidas.filter((u) => u.pathname === `/api/v1${ruta}`);

async function elegirPeriodo(usuario, nombre = /Noviembre 2026/) {
  const selector = await screen.findByLabelText('Periodo');
  await waitFor(() =>
    expect(within(selector).getByRole('option', { name: nombre })).toBeInTheDocument()
  );
  await usuario.selectOptions(selector, within(selector).getByRole('option', { name: nombre }));
  await usuario.click(screen.getByRole('button', { name: 'Ver reporte' }));
}

async function auditarAxe(contenedor, ancho) {
  await act(async () => {
    window.innerWidth = ancho;
    window.dispatchEvent(new Event('resize'));
  });
  const resultado = await axe.run(contenedor, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    rules: { 'color-contrast': { enabled: false } },
  });
  expect(resultado.violations).toEqual([]);
}

describe('Formato de cifras (sin float)', () => {
  it('montos sobre el texto, sin perder centavos en montos grandes', () => {
    expect(textoMonto('9876543210987.45')).toBe('$ 9.876.543.210.987,45');
    expect(textoMonto('0.5')).toBe('$ 0,50');
    expect(textoMonto('-1500.00')).toBe('-$ 1.500,00');
    expect(textoMonto(null)).toBe('sin datos');
  });
  it('porcentaje null es «sin datos», nunca 0 %', () => {
    expect(textoPorcentaje(null)).toBe('sin datos');
    expect(textoPorcentaje('0.00')).toBe('0,00 %');
    expect(textoPorcentaje('93.33')).toBe('93,33 %');
  });
});

describe('Reportes (P11 T4)', () => {
  it('vacío al inicio: no pide reportes hasta elegir periodo o rango', async () => {
    configurar();
    const { container } = abrirReportes();
    expect(await screen.findByText('Elige un periodo o un rango')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Export/ })).toBeDisabled();
    expect(pedidasA('/reportes/desempeno')).toHaveLength(0);
    await auditarAxe(container, 1440);
  });

  it('Desempeño: nombres, porcentajes en texto y null como «sin datos»; exporta con el filtro', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:sintetico');
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    configurar(
      {},
      http.get('/api/v1/reportes/desempeno/exportar', () => archivoExportado())
    );
    const { container } = abrirReportes();
    const usuario = userEvent.setup();
    await elegirPeriodo(usuario);

    expect((await screen.findAllByText('Piso 4 Sintético · Almuerzo')).length).toBeGreaterThan(0);
    expect(screen.getAllByText('93,33 %').length).toBeGreaterThan(0);
    // Sin peticiones registradas: «sin datos», no «0 %».
    const tarjeta = screen.getByText('Peticiones extra a tiempo').closest('article');
    expect(within(tarjeta).getByText('sin datos')).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/(^|\s)0 %/);
    expect(screen.getAllByText('Jugo sintético').length).toBeGreaterThan(0);
    expect(Object.fromEntries(pedidasA('/reportes/desempeno')[0].searchParams)).toEqual({
      periodo_id: '11',
    });

    await usuario.click(screen.getByRole('button', { name: /^Export/ }));
    await waitFor(() => expect(pedidasA('/reportes/desempeno/exportar')).toHaveLength(1));
    expect(Object.fromEntries(pedidasA('/reportes/desempeno/exportar')[0].searchParams)).toEqual({
      periodo_id: '11',
      formato: 'xlsx',
    });
    await auditarAxe(container, 1440);
    await auditarAxe(container, 390);
  });

  it('Consumo: montos exactos, franjas por nombre y día sin camas como «sin datos»', async () => {
    configurar();
    const { container } = abrirReportes();
    const usuario = userEvent.setup();
    await elegirPeriodo(usuario);
    await usuario.click(screen.getByRole('tab', { name: 'Consumo' }));

    expect(await screen.findByText('$ 2.085.000,00')).toBeInTheDocument();
    expect(screen.getAllByText('$ 119.000,00').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Almuerzo').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Adicionales').length).toBeGreaterThan(0);
    expect(screen.getAllByText('sin datos (sin camas)').length).toBeGreaterThan(0);
    // Solo Desempeño tiene exportación en [API 14].
    expect(screen.queryByRole('button', { name: /^Export/ })).not.toBeInTheDocument();
    await auditarAxe(container, 390);
  });

  it('Consumo sin ninguna cama (`racion_paciente_dia: null`): sección sin datos', async () => {
    configurar({
      reportes: {
        consumo: {
          ...DESEMPENO_VACIO,
          fuentes_pendientes: [],
          totales_diarios: [{ fecha: '2026-11-01', por_franja: [], valor: '0.00' }],
          promedio_diario_por_franja: [],
          por_servicio: [],
          por_area: [],
          residentes_internos: [],
          proyeccion_mes: null,
          racion_paciente_dia: null,
        },
      },
    });
    abrirReportes();
    const usuario = userEvent.setup();
    await elegirPeriodo(usuario);
    await usuario.click(screen.getByRole('tab', { name: 'Consumo' }));
    const seccion = (
      await screen.findByRole('heading', { name: 'Costo de la ración por paciente día' })
    ).closest('section');
    expect(within(seccion).getByText('Fuente pendiente · sin datos')).toBeInTheDocument();
  });

  it('Presupuesto: monto grande sin float y ejecución en texto', async () => {
    configurar();
    const { container } = abrirReportes();
    const usuario = userEvent.setup();
    await elegirPeriodo(usuario);
    await usuario.click(screen.getByRole('tab', { name: 'Presupuesto' }));
    expect((await screen.findAllByText('$ 9.876.543.210.987,45')).length).toBeGreaterThan(0);
    expect(screen.getByText('$ 9.876.543.071.987,45')).toBeInTheDocument();
    expect(screen.getAllByText('0,00 %').length).toBeGreaterThan(0);
    await auditarAxe(container, 1440);
  });

  it('reporte vacío: periodo sin datos', async () => {
    configurar({ reportes: { desempeno: DESEMPENO_VACIO } });
    abrirReportes();
    await elegirPeriodo(userEvent.setup());
    expect(await screen.findByText('Sin datos en este periodo')).toBeInTheDocument();
  });

  it('fuentes pendientes: aviso de reporte parcial y secciones «sin datos»', async () => {
    configurar({
      reportes: {
        desempeno: {
          ...DESEMPENO_MOCK,
          fuentes_pendientes: ['envios', 'peticiones'],
          envios: null,
          entregas_fallidas: null,
          oportunidad_peticiones: null,
          peticiones_por_servicio_y_producto: null,
        },
      },
    });
    abrirReportes();
    await elegirPeriodo(userEvent.setup());
    expect(await screen.findByText('Reporte parcial')).toBeInTheDocument();
    expect(screen.getByText(/envíos, peticiones extra/)).toBeInTheDocument();
    expect(screen.getAllByText('Fuente pendiente · sin datos').length).toBe(2);
  });

  it('rango inválido: fecha final anterior o más de 366 días, sin pedir al servidor', async () => {
    configurar();
    abrirReportes();
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole('radio', { name: 'Rango de fechas' }));
    await usuario.type(screen.getByLabelText('Desde'), '2026-11-30');
    await usuario.type(screen.getByLabelText('Hasta'), '2026-11-01');
    await usuario.click(screen.getByRole('button', { name: 'Ver reporte' }));
    expect(
      await screen.findByText('La fecha final no puede ser anterior a la inicial.')
    ).toBeInTheDocument();
    expect(screen.getByLabelText('Hasta')).toHaveFocus();

    await usuario.clear(screen.getByLabelText('Desde'));
    await usuario.type(screen.getByLabelText('Desde'), '2025-01-01');
    await usuario.clear(screen.getByLabelText('Hasta'));
    await usuario.type(screen.getByLabelText('Hasta'), '2026-11-01');
    await usuario.click(screen.getByRole('button', { name: 'Ver reporte' }));
    expect(await screen.findByText('El rango no puede pasar de 366 días.')).toBeInTheDocument();
    expect(pedidasA('/reportes/desempeno')).toHaveLength(0);
  });

  it('rango de un solo día es válido y se manda como desde/hasta', async () => {
    configurar();
    abrirReportes();
    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole('radio', { name: 'Rango de fechas' }));
    await usuario.type(screen.getByLabelText('Desde'), '2026-11-10');
    await usuario.type(screen.getByLabelText('Hasta'), '2026-11-10');
    await usuario.click(screen.getByRole('button', { name: 'Ver reporte' }));
    await waitFor(() => expect(pedidasA('/reportes/desempeno')).toHaveLength(1));
    expect(Object.fromEntries(pedidasA('/reportes/desempeno')[0].searchParams)).toEqual({
      desde: '2026-11-10',
      hasta: '2026-11-10',
    });
  });

  it('400 del servidor (rango inválido): muestra su mensaje y el de cada campo', async () => {
    configurar({
      reportes: {
        desempeno: () =>
          errorApi(400, 'rango_invalido', 'El rango supera el tope.', {
            hasta: 'Máximo 366 días.',
          }),
      },
    });
    abrirReportes();
    await elegirPeriodo(userEvent.setup());
    expect(await screen.findByText('No se pudo calcular el reporte')).toBeInTheDocument();
    expect(screen.getByText('El rango supera el tope.')).toBeInTheDocument();
    expect(screen.getByText('Máximo 366 días.')).toBeInTheDocument();
  });

  it('403: usuario sin permiso', async () => {
    configurar({ reportes: { desempeno: () => errorApi(403, 'sin_permiso', 'Sin permiso') } });
    abrirReportes();
    await elegirPeriodo(userEvent.setup());
    expect(
      await screen.findByText('No tienes permiso para ver esta información')
    ).toBeInTheDocument();
  });

  it('404: periodo inexistente', async () => {
    configurar({ reportes: { desempeno: () => errorApi(404, 'no_encontrado', 'No encontrado') } });
    abrirReportes();
    await elegirPeriodo(userEvent.setup());
    expect(await screen.findByText('Periodo no encontrado')).toBeInTheDocument();
  });

  it('error de red: ofrece reintentar', async () => {
    let intentos = 0;
    configurar({
      reportes: {
        desempeno: () => {
          intentos += 1;
          return intentos === 1 ? HttpResponse.error() : HttpResponse.json(DESEMPENO_MOCK);
        },
      },
    });
    abrirReportes();
    const usuario = userEvent.setup();
    await elegirPeriodo(usuario);
    expect(await screen.findByText(/No se pudo cargar la información/)).toBeInTheDocument();
    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }));
    expect((await screen.findAllByText('Piso 4 Sintético · Almuerzo')).length).toBeGreaterThan(0);
  });

  it('recuerda pestaña y filtro; las pestañas se recorren con flechas', async () => {
    guardarFiltrosVista('reportes', {
      pestana: 'presupuesto',
      filtros: { modo: 'periodo', periodoId: '10' },
    });
    configurar();
    abrirReportes();
    expect(await screen.findByRole('tab', { name: 'Presupuesto' })).toHaveAttribute(
      'aria-selected',
      'true'
    );
    await waitFor(() => expect(pedidasA('/reportes/presupuesto')).toHaveLength(1));
    expect(pedidasA('/reportes/presupuesto')[0].searchParams.get('periodo_id')).toBe('10');

    const usuario = userEvent.setup();
    screen.getByRole('tab', { name: 'Presupuesto' }).focus();
    await usuario.keyboard('{ArrowRight}');
    expect(screen.getByRole('tab', { name: 'Desempeño' })).toHaveFocus();
    expect(screen.getByRole('tab', { name: 'Desempeño' })).toHaveAttribute('aria-selected', 'true');
  });
});

describe('Historial de reportes (P11 T4)', () => {
  it('lista fotos con momento y estado, enlaza al detalle y descarga con los filtros', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:sintetico');
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    configurar(
      {},
      http.get('/api/v1/reportes/exportar', () => archivoExportado('historial.xlsx'))
    );
    const { container } = abrirHistorial();
    const usuario = userEvent.setup();

    expect((await screen.findAllByText('Aprobado')).length).toBeGreaterThan(0);
    expect(screen.getAllByText('Al cierre').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Reemplazado').length).toBeGreaterThan(0);
    // Escritorio: «Ver» con el reporte en texto para lector de pantalla (la tabla de
    // escritorio puede estar oculta por ancho en jsdom, de ahí `hidden`).
    const enlaces = await screen.findAllByRole('link', {
      name: 'Ver Desempeño Octubre 2026',
      hidden: true,
    });
    expect(enlaces.map((a) => a.getAttribute('href'))).toEqual([
      '/hoteleria/reportes/21',
      '/hoteleria/reportes/20',
    ]);

    await usuario.selectOptions(screen.getByLabelText('Tipo'), 'desempeno');
    await waitFor(() =>
      expect(pedidasA('/reportes').at(-1).searchParams.get('tipo')).toBe('desempeno')
    );
    await usuario.click(screen.getByRole('button', { name: 'Descargar' }));
    await waitFor(() => expect(pedidasA('/reportes/exportar')).toHaveLength(1));
    expect(Object.fromEntries(pedidasA('/reportes/exportar')[0].searchParams)).toEqual({
      tipo: 'desempeno',
      formato: 'xlsx',
    });
    await auditarAxe(container, 1440);
    await auditarAxe(container, 390);
  });

  it('vacío: sin reportes guardados', async () => {
    configurar({ historial: [] });
    abrirHistorial();
    expect(await screen.findByText('Sin reportes guardados')).toBeInTheDocument();
  });

  it('403: sin permiso', async () => {
    configurar(
      {},
      http.get('/api/v1/reportes', () => errorApi(403, 'sin_permiso', 'Sin permiso'))
    );
    abrirHistorial();
    expect(
      await screen.findByText('No tienes permiso para ver esta información')
    ).toBeInTheDocument();
  });
});

describe('Detalle del reporte (P11 T4)', () => {
  const foto = { ...HISTORIAL_MOCK[0], datos: { ...DESEMPENO_MOCK, momento: 'aprobacion' } };

  it('muestra la foto con sus cifras', async () => {
    configurar({ detalle: { 21: foto } });
    const { container } = abrirDetalle(21);
    expect(
      await screen.findByRole('heading', { name: 'Desempeño · Aprobado' })
    ).toBeInTheDocument();
    expect(screen.getAllByText('Piso 4 Sintético · Almuerzo').length).toBeGreaterThan(0);
    expect(screen.getByText('Vigente')).toBeInTheDocument();
    await auditarAxe(container, 1440);
    await auditarAxe(container, 390);
  });

  it('404: reporte inexistente', async () => {
    configurar();
    abrirDetalle(999);
    expect(await screen.findByText('Reporte no encontrado')).toBeInTheDocument();
  });

  it('id no numérico: no encontrado sin pedir al servidor', async () => {
    configurar();
    abrirDetalle('texto');
    expect(await screen.findByText('Reporte no encontrado')).toBeInTheDocument();
    expect(pedidas.filter((u) => u.pathname.startsWith('/api/v1/reportes/'))).toHaveLength(0);
  });

  it('liquidación: remite a Periodos de liquidación (P10)', async () => {
    configurar({
      detalle: { 30: { ...foto, id: 30, tipo: 'liquidacion', datos: { total: '1.00' } } },
    });
    abrirDetalle(30);
    expect(await screen.findByText('Vista no disponible')).toBeInTheDocument();
  });
});

describe('Rutas de P11', () => {
  it('registradas con su vista y el permiso reportes.consultar', () => {
    const rutas = RUTAS_POR_ROL.hoteleria.filter((r) => r.paquete === 'P11');
    expect(rutas.map((r) => r.ruta).sort()).toEqual([
      '/hoteleria/historiales/reportes',
      '/hoteleria/reportes',
      '/hoteleria/reportes/:id',
    ]);
    for (const r of rutas) {
      expect(r.permiso).toBe('reportes.consultar');
      expect(VISTAS_POR_RUTA[r.ruta]).toBeDefined();
    }
  });
});

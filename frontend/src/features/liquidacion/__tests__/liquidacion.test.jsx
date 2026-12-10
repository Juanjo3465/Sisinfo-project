import { afterEach, beforeAll, describe, expect, it } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { renderizarConRouter } from '../../../pruebas/renderizarConRouter.jsx';
import { obtenerMenuRol } from '../../../rutas/menus.js';
import { leerPreferencias } from '../../../preferencias.js';
import { DetalleLiquidacionPage } from '../DetalleLiquidacionPage.jsx';
import { PeriodosLiquidacionPage } from '../PeriodosLiquidacionPage.jsx';
import { TarjetaLiquidacionPeriodo } from '../TarjetaLiquidacionPeriodo.jsx';
import {
  USUARIO_HOTELERIA_MOCK,
  crearManejadoresLiquidacion,
  liquidacionPeriodoMock,
  liquidacionRangoMock,
} from '../simulacion.js';

// jsdom no implementa las descargas reales: se reemplazan por un doble inofensivo.
beforeAll(() => {
  URL.createObjectURL = () => 'blob:sintetico';
  URL.revokeObjectURL = () => {};
  HTMLAnchorElement.prototype.click = () => {};
});

afterEach(() => servidor.resetHandlers());

const PROPS_HOTELERIA = {
  sesion: 'Hotelería (líder) · C. Gómez',
  rolBase: 'hoteleria',
  menu: obtenerMenuRol('hoteleria', () => true),
  rutaActual: '/hoteleria/periodos',
};

async function auditarAxe(contenedor, ancho) {
  window.innerWidth = ancho;
  const resultado = await axe.run(contenedor, {
    rules: { 'color-contrast': { enabled: false } },
  });
  expect(resultado.violations).toEqual([]);
}

function renderizarDetalle(ruta, opciones) {
  return renderizarConRouter(
    <DetalleLiquidacionPage propsPantalla={{ ...PROPS_HOTELERIA, rutaActual: ruta }} />,
    { rutaInicial: ruta, ...opciones }
  );
}

describe('P10 · Liquidación', () => {
  it('muestra la liquidación provisional del periodo con sus tarjetas y servicios', async () => {
    servidor.use(...crearManejadoresLiquidacion());
    const { container } = renderizarDetalle('/hoteleria/periodos/5/liquidacion');

    expect(await screen.findByText('Provisional')).toBeInTheDocument();
    expect(screen.getByText('Subtotal')).toBeInTheDocument();
    expect(screen.getByText('Impuestos')).toBeInTheDocument();
    expect(screen.getByText('Ajustes')).toBeInTheDocument();
    expect(screen.getAllByText('Total').length).toBeGreaterThan(0);
    expect(screen.getByText('9214 registros')).toBeInTheDocument();
    expect(await screen.findByText('Dieta blanda')).toBeInTheDocument();
    expect(screen.queryByText('Actualizando cálculos…')).not.toBeInTheDocument();

    await auditarAxe(container, 1440);
    await auditarAxe(container, 390);
  });

  it('muestra el badge Final cuando la liquidación del periodo ya cerró', async () => {
    servidor.use(
      ...crearManejadoresLiquidacion({
        periodo: liquidacionPeriodoMock({ estado: 'final', pendientes: false }),
      })
    );
    renderizarDetalle('/hoteleria/periodos/5/liquidacion');

    expect(await screen.findByText('Final')).toBeInTheDocument();
    expect(screen.queryByText('Provisional')).not.toBeInTheDocument();
  });

  it('avisa cuando hay eventos de liquidación pendientes', async () => {
    servidor.use(
      ...crearManejadoresLiquidacion({
        periodo: liquidacionPeriodoMock({ pendientes: true }),
      })
    );
    renderizarDetalle('/hoteleria/periodos/5/liquidacion');

    expect(await screen.findByText('Actualizando cálculos…')).toBeInTheDocument();
  });

  it('agrupa la liquidación por rango con dos dimensiones', async () => {
    servidor.use(...crearManejadoresLiquidacion());
    renderizarDetalle('/hoteleria/liquidacion');

    const usuario = userEvent.setup();
    const primera = await screen.findByLabelText('Agrupar por');
    await usuario.selectOptions(primera, 'area');
    const segunda = screen.getByLabelText('Segunda dimensión');
    await usuario.selectOptions(segunda, 'servicio');

    expect(await screen.findByText('Agrupado por Área y Servicio')).toBeInTheDocument();
    const [tablaGrupos] = screen.getAllByRole('table');
    expect(within(tablaGrupos).getAllByText('Hospitalización').length).toBeGreaterThan(0);
    expect(within(tablaGrupos).getAllByText('Piso 12').length).toBeGreaterThan(0);
  });

  it('incluye el no liquidable en los totales y lo persiste en preferencias', async () => {
    servidor.use(...crearManejadoresLiquidacion({ rango: liquidacionRangoMock() }));
    renderizarDetalle('/hoteleria/liquidacion');

    const usuario = userEvent.setup();
    await usuario.click(await screen.findByLabelText('Incluir no liquidable en los totales'));

    expect(await screen.findByText(/2 registros no liquidables/)).toBeInTheDocument();
    expect(
      leerPreferencias().filtrosPorVista['hoteleria-liquidacion-rango'].incluir_no_liquidable
    ).toBe(true);
  });

  it('sigue la exportación 202 y descarga el archivo cuando el trabajo termina', async () => {
    servidor.use(...crearManejadoresLiquidacion());
    renderizarDetalle('/hoteleria/periodos/5/liquidacion');

    const usuario = userEvent.setup();
    await usuario.click(await screen.findByRole('button', { name: 'Factura (Excel)' }));

    await waitFor(() =>
      expect(screen.getByText(/Descarga lista: liquidacion\.xlsx/)).toBeInTheDocument()
    );
  });

  it('lista los periodos y ofrece abrir uno nuevo solo a quien puede editar parámetros', async () => {
    servidor.use(...crearManejadoresLiquidacion());
    renderizarConRouter(<PeriodosLiquidacionPage propsPantalla={PROPS_HOTELERIA} />, {
      rutaInicial: '/hoteleria/periodos',
    });

    expect((await screen.findAllByText('Noviembre 2026')).length).toBeGreaterThan(0);
    expect(screen.getAllByRole('link', { name: 'Liquidación' }).length).toBeGreaterThan(0);
    expect(
      await screen.findByRole('button', { name: 'Nuevo periodo de liquidación' })
    ).toBeInTheDocument();
  });

  it('oculta «Nuevo periodo» a quien no tiene parametros.editar', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () =>
        HttpResponse.json({ ...USUARIO_HOTELERIA_MOCK, permisos: ['cierre.ver'] })
      ),
      ...crearManejadoresLiquidacion()
    );
    renderizarConRouter(<PeriodosLiquidacionPage propsPantalla={PROPS_HOTELERIA} />, {
      rutaInicial: '/hoteleria/periodos',
    });

    expect((await screen.findAllByText('Noviembre 2026')).length).toBeGreaterThan(0);
    await waitFor(() =>
      expect(
        screen.queryByRole('button', { name: 'Nuevo periodo de liquidación' })
      ).not.toBeInTheDocument()
    );
  });

  it('la tarjeta del periodo resume el total y enlaza a la liquidación', async () => {
    servidor.use(...crearManejadoresLiquidacion());
    renderizarConRouter(
      <TarjetaLiquidacionPeriodo
        periodo={{ id: 5, nombre: 'Noviembre 2026', desde: '2026-11-01', hasta: '2026-11-30' }}
      />,
      { rutaInicial: '/hoteleria/periodo' }
    );

    expect(await screen.findByText('Provisional · 9214 registros')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ver liquidación' })).toHaveAttribute(
      'href',
      '/hoteleria/periodos/5/liquidacion'
    );
  });
});

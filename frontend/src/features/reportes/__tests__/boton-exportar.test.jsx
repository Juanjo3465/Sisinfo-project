import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { servidor } from '../../../pruebas/servidor.js';
import { renderizarConRouter } from '../../../pruebas/renderizarConRouter.jsx';
import { BotonExportar } from '../index.js';
import { archivoExportado, errorApi, trabajoAceptado } from '../simulacion.js';

const RUTA = '/api/v1/reportes/desempeno/exportar';
let pedidas;
let descargas;

beforeEach(() => {
  pedidas = [];
  descargas = [];
  URL.createObjectURL = vi.fn(() => 'blob:sintetico');
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function registrar() {
    descargas.push(this.download);
  });
  servidor.events.on('request:start', ({ request }) => pedidas.push(new URL(request.url)));
});

afterEach(() => {
  vi.restoreAllMocks();
  servidor.events.removeAllListeners('request:start');
});

function montar(props = {}) {
  return renderizarConRouter(
    <>
      <BotonExportar
        ruta="/reportes/desempeno/exportar"
        filtros={{ periodo_id: 11 }}
        nombreArchivo="reporte-desempeno"
        intervaloMs={20}
        {...props}
      />
      <button type="button">Otra acción</button>
    </>
  );
}

const boton = () => screen.getByRole('button', { name: /^Export/ });

/** Respuesta retenida hasta `soltar()`, para ver el estado intermedio. */
function retenida(respuesta) {
  let soltar;
  const espera = new Promise((r) => {
    soltar = r;
  });
  return { soltar: () => soltar(), manejador: async () => (await espera, respuesta()) };
}

describe('BotonExportar (P11 T4)', () => {
  it('200: descarga directa, deshabilitado mientras exporta y avisa la descarga', async () => {
    const r = retenida(() => archivoExportado('reporte-desempeno.xlsx'));
    servidor.use(http.get(RUTA, r.manejador));
    montar();
    const usuario = userEvent.setup();

    await usuario.click(boton());
    expect(boton()).toBeDisabled();
    expect(boton()).toHaveTextContent('Exportando…');
    expect(screen.getByLabelText('Formato')).toBeDisabled();
    r.soltar();

    await waitFor(() => expect(descargas).toEqual(['reporte-desempeno.xlsx']));
    expect(await screen.findByText(/Archivo descargado/)).toBeInTheDocument();
    expect(boton()).toBeEnabled();
    const url = pedidas.find((u) => u.pathname === RUTA);
    expect(Object.fromEntries(url.searchParams)).toEqual({ periodo_id: '11', formato: 'xlsx' });
  });

  it('elige PDF y lo manda en `formato`', async () => {
    servidor.use(http.get(RUTA, () => archivoExportado('reporte-desempeno.pdf')));
    montar();
    const usuario = userEvent.setup();
    await usuario.selectOptions(screen.getByLabelText('Formato'), 'pdf');
    await usuario.click(boton());
    await waitFor(() => expect(descargas).toEqual(['reporte-desempeno.pdf']));
    expect(pedidas.find((u) => u.pathname === RUTA).searchParams.get('formato')).toBe('pdf');
  });

  it('202 (exportación grande): avisa que estará disponible, no bloquea la pantalla y descarga al terminar', async () => {
    let consultas = 0;
    servidor.use(
      http.get(RUTA, () => trabajoAceptado(812)),
      http.get('/api/v1/trabajos/812', () => {
        consultas += 1;
        return HttpResponse.json(
          consultas < 3
            ? {
                id: 812,
                estado: 'en_proceso',
                avance: { hechas: 600, total: 7486 },
                resultado: null,
              }
            : {
                id: 812,
                estado: 'terminado',
                avance: { hechas: 7486, total: 7486 },
                resultado: { archivo_id: 99 },
              }
        );
      }),
      http.get('/api/v1/archivos/99', () => archivoExportado('reporte-desempeno.xlsx'))
    );
    montar();
    const usuario = userEvent.setup();

    await usuario.click(boton());
    expect(await screen.findByText(/Estará disponible en unos minutos/)).toBeInTheDocument();
    expect(
      await screen.findByText('Preparando el archivo (600 de 7486 filas)…')
    ).toBeInTheDocument();
    expect(boton()).toBeDisabled();
    // La pantalla sigue usable mientras se prepara.
    expect(screen.getByRole('button', { name: 'Otra acción' })).toBeEnabled();

    await waitFor(() => expect(descargas).toEqual(['reporte-desempeno.xlsx']));
    await waitFor(() => expect(boton()).toBeEnabled());
    expect(screen.queryByText(/Preparando el archivo/)).not.toBeInTheDocument();
    expect(pedidas.filter((u) => u.pathname === '/api/v1/archivos/99')).toHaveLength(1);
  });

  it('202 que falla: muestra el motivo y vuelve a habilitar el botón', async () => {
    servidor.use(
      http.get(RUTA, () => trabajoAceptado(813)),
      http.get('/api/v1/trabajos/813', () =>
        HttpResponse.json({
          id: 813,
          estado: 'fallido',
          avance: {},
          resultado: null,
          mensaje: 'No se pudo generar el archivo',
        })
      )
    );
    montar();
    await userEvent.setup().click(boton());
    expect(await screen.findByText('No se pudo generar el archivo')).toBeInTheDocument();
    await waitFor(() => expect(boton()).toBeEnabled());
    expect(descargas).toEqual([]);
  });

  it('400: muestra el mensaje del servidor (PDF de más de 5.000 filas)', async () => {
    servidor.use(
      http.get(RUTA, () =>
        errorApi(400, 'datos_invalidos', 'El PDF admite hasta 5.000 filas; exporta en Excel.', {
          formato: 'Usa xlsx',
        })
      )
    );
    montar();
    await userEvent.setup().click(boton());
    expect(
      await screen.findByText('El PDF admite hasta 5.000 filas; exporta en Excel.')
    ).toBeInTheDocument();
    expect(boton()).toBeEnabled();
  });

  it('403: usuario sin permiso', async () => {
    servidor.use(http.get(RUTA, () => errorApi(403, 'sin_permiso', 'Sin permiso')));
    montar();
    await userEvent.setup().click(boton());
    expect(
      await screen.findByText('No tienes permiso para exportar esta información')
    ).toBeInTheDocument();
    expect(descargas).toEqual([]);
  });

  it('404 al descargar el archivo del trabajo: lo avisa', async () => {
    servidor.use(
      http.get(RUTA, () => trabajoAceptado(814)),
      http.get('/api/v1/trabajos/814', () =>
        HttpResponse.json({
          id: 814,
          estado: 'terminado',
          avance: {},
          resultado: { archivo_id: 5 },
        })
      ),
      http.get('/api/v1/archivos/5', () =>
        errorApi(404, 'no_encontrado', 'El archivo ya no está disponible')
      )
    );
    montar();
    await userEvent.setup().click(boton());
    expect(await screen.findByText('El archivo ya no está disponible')).toBeInTheDocument();
  });

  it('error de red: avisa y ofrece reintentar', async () => {
    let intentos = 0;
    servidor.use(
      http.get(RUTA, () => {
        intentos += 1;
        return intentos === 1 ? HttpResponse.error() : archivoExportado();
      })
    );
    montar();
    const usuario = userEvent.setup();
    await usuario.click(boton());
    expect(await screen.findByText(/revisa tu conexión/)).toBeInTheDocument();
    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }));
    await waitFor(() => expect(descargas).toHaveLength(1));
  });

  it('sin filtros (nada que exportar) queda deshabilitado; un solo formato oculta el selector', () => {
    montar({ filtros: null, formatos: ['xlsx'] });
    expect(boton()).toBeDisabled();
    expect(screen.queryByLabelText('Formato')).not.toBeInTheDocument();
  });
});

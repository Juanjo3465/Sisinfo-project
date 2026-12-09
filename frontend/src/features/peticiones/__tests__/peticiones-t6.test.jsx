import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../pruebas/manejadores.js';
import { renderizarConRouter } from '../../../pruebas/renderizarConRouter.jsx';
import { guardarFiltrosVista, leerPreferencias } from '../../../preferencias.js';
import { obtenerMenuRol } from '../../../rutas/menus.js';
import { hoyBogota } from '../api.js';
import { PeticionesExtraPage } from '../PeticionesExtraPage.jsx';
import { crearManejadoresPeticiones, PETICIONES_MOCK } from '../simulacion.js';

// Permisos reales de P4 (guía §5); las semillas de F1 aún dicen `peticiones.crear`.
const USUARIOS = {
  enfermeria: {
    ...USUARIOS_SEMILLA.enfermeria,
    permisos: ['peticiones.consultar', 'peticiones.registrar', 'peticiones.cancelar'],
  },
  nutricion: {
    ...USUARIOS_SEMILLA.nutricion,
    permisos: ['peticiones.consultar', 'peticiones.registrar', 'peticiones.cancelar'],
  },
  hoteleria: { ...USUARIOS_SEMILLA.hoteleria, permisos: ['peticiones.consultar'] },
};

// Las fechas de los datos se alinean con «hoy» en Bogotá: la vista diaria pide desde=hasta=hoy.
const DE_HOY = PETICIONES_MOCK.map((p) => ({ ...p, fecha: hoyBogota() }));

let pedidas;
const escuchar = ({ request }) => {
  const url = new URL(request.url);
  if (url.pathname === '/api/v1/peticiones-extra') pedidas.push(url.searchParams);
};

beforeEach(() => {
  pedidas = [];
  servidor.events.on('request:start', escuchar);
});
afterEach(() => servidor.events.removeListener('request:start', escuchar));

function configurar(rol, extra = []) {
  servidor.use(
    ...extra,
    http.get('/api/v1/auth/me', () => HttpResponse.json(USUARIOS[rol])),
    http.get('/api/v1/notificaciones', () =>
      HttpResponse.json({ marca: '2026-12-09T12:00:00Z', elementos: [] })
    ),
    ...crearManejadoresPeticiones({ peticiones: DE_HOY })
  );
}

function renderizar(rol) {
  const ruta = rol === 'hoteleria' ? '/hoteleria/peticiones' : `/${rol}/peticiones`;
  const propsPantalla = {
    sesion: `${rol} · ${USUARIOS[rol].nombre}`,
    rolBase: rol,
    menu: obtenerMenuRol(rol, () => true),
    rutaActual: ruta,
  };
  return renderizarConRouter(<PeticionesExtraPage propsPantalla={propsPantalla} />, {
    rutaInicial: ruta,
  });
}

const ultima = () => pedidas.at(-1);
const filtrosGuardados = () => leerPreferencias().filtrosPorVista['peticiones-extra'];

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

describe('P4 T6 · PeticionesExtraPage y ConsultaPeticiones', () => {
  it.each(['enfermeria', 'nutricion'])(
    '%s ve la lista y el botón «Nueva petición extra», que lleva al alta',
    async (rol) => {
      const usuario = userEvent.setup();
      configurar(rol);
      const { router } = renderizar(rol);

      expect(
        await screen.findByRole('heading', { name: 'Peticiones extra', level: 1 })
      ).toBeInTheDocument();
      expect((await screen.findAllByText('Gelatina sin azúcar ×1')).length).toBeGreaterThan(0);
      await usuario.click(await screen.findByRole('button', { name: 'Nueva petición extra' }));
      expect(router.state.location.pathname).toBe(`/${rol}/peticiones/nueva`);
    }
  );

  it('hotelería consulta sin botones de escritura', async () => {
    configurar('hoteleria');
    renderizar('hoteleria');

    expect((await screen.findAllByText('Yogur natural ×2')).length).toBeGreaterThan(0);
    expect(screen.queryByRole('button', { name: 'Nueva petición extra' })).toBeNull();
    expect(screen.queryByRole('button', { name: /cancelar/i })).toBeNull();
  });

  it('la vista diaria pide solo hoy y enlaza el detalle de cada fila', async () => {
    configurar('enfermeria');
    renderizar('enfermeria');

    const tabla = await screen.findByRole('table');
    const enlaces = within(tabla).getAllByRole('link', { name: 'Ver detalle' });
    expect(enlaces[0]).toHaveAttribute('href', '/enfermeria/peticiones/4');
    expect(ultima().get('desde')).toBe(hoyBogota());
    expect(ultima().get('hasta')).toBe(hoyBogota());
  });

  it('guarda los filtros de catálogo, nunca la búsqueda, y los recupera al volver', async () => {
    const usuario = userEvent.setup();
    configurar('nutricion');
    const { unmount } = renderizar('nutricion');
    await screen.findByRole('table');

    await usuario.selectOptions(screen.getByLabelText('Estado'), 'enviada');
    await usuario.selectOptions(await screen.findByLabelText('Piso'), '7');
    await usuario.type(screen.getByLabelText(/Buscar/), 'HC-S-2');
    await waitFor(() => expect(ultima().get('q')).toBe('HC-S-2'));
    expect(ultima().get('estado')).toBe('enviada');
    expect(ultima().get('servicio_id')).toBe('7');
    expect(filtrosGuardados()).toEqual({ estado: 'enviada', servicio_id: '7' });
    expect(JSON.stringify(leerPreferencias())).not.toContain('HC-S-2');

    unmount();
    renderizar('nutricion');
    await screen.findByRole('table');
    expect(screen.getByLabelText('Estado')).toHaveValue('enviada');
    expect(screen.getByLabelText(/Buscar/)).toHaveValue('');
    expect(ultima().get('estado')).toBe('enviada');
    expect(ultima().has('q')).toBe(false);
  });

  it('«Restablecer filtros» borra lo guardado y vuelve a pedir sin filtros', async () => {
    const usuario = userEvent.setup();
    guardarFiltrosVista('peticiones-extra', { estado: 'cancelada' });
    configurar('enfermeria');
    renderizar('enfermeria');
    await screen.findByRole('table');
    expect(ultima().get('estado')).toBe('cancelada');

    await usuario.click(screen.getByRole('button', { name: 'Restablecer filtros' }));
    await waitFor(() => expect(ultima().has('estado')).toBe(false));
    expect(filtrosGuardados()).toBeUndefined();
    expect(screen.getByLabelText('Estado')).toHaveValue('');
  });

  it('la sección se habilita con el piso y se limpia al cambiarlo', async () => {
    const usuario = userEvent.setup();
    configurar('enfermeria');
    renderizar('enfermeria');
    await screen.findByRole('table');

    expect(screen.getByLabelText('Sección')).toBeDisabled();
    await usuario.selectOptions(await screen.findByLabelText('Piso'), '12');
    await usuario.selectOptions(screen.getByLabelText('Sección'), '42');
    await waitFor(() => expect(ultima().get('seccion_id')).toBe('42'));
    await usuario.selectOptions(screen.getByLabelText('Piso'), '7');
    await waitFor(() => expect(ultima().has('seccion_id')).toBe(false));
  });

  it('muestra el estado vacío', async () => {
    configurar('enfermeria', [
      http.get('/api/v1/peticiones-extra', () =>
        HttpResponse.json({ elementos: [], total: 0, pagina: 1, tamano: 50 })
      ),
    ]);
    renderizar('enfermeria');
    expect(await screen.findByText('Sin peticiones extra')).toBeInTheDocument();
  });

  it('muestra el error de carga con «Reintentar»', async () => {
    configurar('enfermeria', [
      http.get('/api/v1/peticiones-extra', () =>
        HttpResponse.json({ error: { codigo: 'error_interno', mensaje: 'x' } }, { status: 500 })
      ),
    ]);
    renderizar('enfermeria');
    expect(await screen.findByText(/No se pudo cargar la información/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument();
  });

  it('muestra «sin permiso» ante un 403', async () => {
    configurar('hoteleria', [
      http.get('/api/v1/peticiones-extra', () =>
        HttpResponse.json({ error: { codigo: 'sin_permiso', mensaje: 'x' } }, { status: 403 })
      ),
    ]);
    renderizar('hoteleria');
    expect(
      await screen.findByText('No tienes permiso para ver esta información')
    ).toBeInTheDocument();
  });

  it.each([1440, 390])('axe sin violaciones a %i px', async (ancho) => {
    configurar('enfermeria');
    const { container } = renderizar('enfermeria');
    await screen.findByRole('table');
    await auditarAxe(container, ancho);
  });
});

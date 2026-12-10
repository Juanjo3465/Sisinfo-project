import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../pruebas/manejadores.js';
import { renderizarConRouter } from '../../../pruebas/renderizarConRouter.jsx';
import { obtenerMenuRol } from '../../../rutas/menus.js';
import { motivoSinAhoraParaDieta } from '../entrega.js';
import { NuevaPeticionExtraPage } from '../NuevaPeticionExtraPage.jsx';
import {
  crearManejadoresPeticiones,
  EFECTOS_DIETA_MOCK,
  FECHA_SIMULADA,
  FRANJAS_MOCK,
  MENSAJES_API,
  PETICIONES_MOCK,
} from '../simulacion.js';

// Permisos reales de P4 (guía §5).
const ENFERMERIA = {
  ...USUARIOS_SEMILLA.enfermeria,
  permisos: ['peticiones.consultar', 'peticiones.registrar', 'peticiones.cancelar'],
};
const RUTA = '/enfermeria/peticiones/nueva';
const A_LAS_9_BOGOTA = new Date('2026-12-09T14:00:00Z');
const A_LAS_13_45_BOGOTA = new Date('2026-12-09T18:45:00Z'); // franja intermedia

let enviados;

function configurar({ post, ...opciones } = {}) {
  enviados = [];
  servidor.use(
    // Registra cada POST y deja seguir al manejador que corresponda.
    http.post('/api/v1/peticiones-extra', async ({ request }) => {
      enviados.push({
        cuerpo: await request.clone().json(),
        clave: request.headers.get('Idempotency-Key'),
      });
    }),
    ...(post ? [http.post('/api/v1/peticiones-extra', post)] : []),
    http.get('/api/v1/auth/me', () => HttpResponse.json(ENFERMERIA)),
    http.get('/api/v1/notificaciones', () =>
      HttpResponse.json({ marca: '2026-12-09T12:00:00Z', elementos: [] })
    ),
    ...crearManejadoresPeticiones(opciones)
  );
}

function renderizar({ estado } = {}) {
  const propsPantalla = {
    sesion: 'Enfermería · D. Suárez',
    rolBase: 'enfermeria',
    menu: obtenerMenuRol('enfermeria', () => true),
    rutaActual: RUTA,
  };
  return renderizarConRouter(<NuevaPeticionExtraPage propsPantalla={propsPantalla} />, {
    rutaInicial: estado ? { pathname: RUTA, state: estado } : RUTA,
  });
}

async function elegirPaciente(usuario) {
  await usuario.type(screen.getByLabelText('Cama'), '1201');
  const lista = await screen.findByRole('listbox', { name: 'Pacientes encontrados' });
  await usuario.click(within(lista).getByRole('option', { name: /Paciente Sintético Uno/ }));
}

async function llenar(usuario, { producto = 'Gelatina sin azúcar', entrega = 'ahora' } = {}) {
  await elegirPaciente(usuario);
  await usuario.selectOptions(
    screen.getByLabelText('Producto o cambio'),
    await screen.findByRole('option', { name: producto })
  );
  await usuario.selectOptions(screen.getByLabelText('Hora de entrega'), entrega);
}

const errorPara = (estado, codigo, mensaje) => () =>
  HttpResponse.json({ error: { codigo, mensaje } }, { status: estado });

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(A_LAS_9_BOGOTA);
});
afterEach(() => vi.useRealTimers());

describe('P4 T7 · NuevaPeticionExtraPage', () => {
  it('registra un adicional simple (201), avisa y vuelve con la fila resaltada', async () => {
    const usuario = userEvent.setup();
    configurar();
    const { router } = renderizar();
    await llenar(usuario);
    await usuario.clear(screen.getByLabelText('Cantidad'));
    await usuario.type(screen.getByLabelText('Cantidad'), '2');
    expect(screen.getByText('Máximo 2 por petición.')).toBeInTheDocument();

    await usuario.click(screen.getByRole('button', { name: 'Registrar petición' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/enfermeria/peticiones'));
    expect(router.state.location.state).toEqual({ resaltadoId: 5 });
    expect(await screen.findByText('Petición registrada')).toBeInTheDocument();
    expect(enviados).toHaveLength(1);
    expect(enviados[0].cuerpo).toEqual({
      paciente_id: 901,
      menu_dieta_id: 31,
      cantidad: 2,
      entrega_tipo: 'ahora',
      confirmar: false,
    });
    expect(enviados[0].clave).toBeTruthy();
  });

  it('envía la hora elegida con la zona de Bogotá', async () => {
    const usuario = userEvent.setup();
    configurar();
    renderizar();
    await llenar(usuario, { entrega: 'hora' });
    await usuario.type(screen.getByLabelText('Hora'), '10:30');
    await usuario.click(screen.getByRole('button', { name: 'Registrar petición' }));
    await waitFor(() => expect(enviados).toHaveLength(1));
    expect(enviados[0].cuerpo.hora_entrega).toBe('2026-12-09T10:30:00-05:00');
  });

  it('un 400 marca el campo con erroresDeCampo y lo enfoca', async () => {
    const usuario = userEvent.setup();
    configurar({
      post: () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'datos_invalidos',
              mensaje: MENSAJES_API.datosInvalidos,
              campos: { cantidad: 'Máximo 2 por petición.' },
            },
          },
          { status: 400 }
        ),
    });
    renderizar();
    await llenar(usuario);
    await usuario.click(screen.getByRole('button', { name: 'Registrar petición' }));

    const cantidad = screen.getByLabelText('Cantidad');
    await waitFor(() => expect(cantidad).toHaveFocus());
    expect(cantidad).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByText(MENSAJES_API.datosInvalidos)).toBeInTheDocument();
  });

  it('test_s30 dieta: 409 requiere_confirmacion → diálogo con los dos registros → confirma → 201', async () => {
    const usuario = userEvent.setup();
    configurar();
    const { router } = renderizar();
    await llenar(usuario, { producto: 'Dieta blanda', entrega: 'franja' });
    await usuario.selectOptions(screen.getByLabelText('Franja'), '5');
    expect(screen.getByLabelText('Cantidad')).toBeDisabled();
    await usuario.click(screen.getByRole('button', { name: 'Registrar petición' }));

    const dialogo = await screen.findByRole('alertdialog', {
      name: '¿Registrar el cambio de dieta?',
    });
    expect(within(dialogo).getByText('Normal · registro 1')).toBeInTheDocument();
    expect(within(dialogo).getByText('Normal · registro 2')).toBeInTheDocument();
    expect(within(dialogo).getByText('Jugo de guayaba')).toBeInTheDocument();
    expect(within(dialogo).getByText('Caldo de verduras')).toBeInTheDocument();
    expect(within(dialogo).queryByText('La dieta de la lista ya se envió')).toBeNull();

    await usuario.click(within(dialogo).getByRole('button', { name: 'Sí, registrar' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/enfermeria/peticiones'));
    expect(enviados.map((e) => e.cuerpo.confirmar)).toEqual([false, true]);
    expect(enviados[1].clave).toBe(enviados[0].clave); // misma operación, misma clave
    expect(enviados[1].cuerpo).toMatchObject({ menu_dieta_id: 50, franja_id: 5, cantidad: 1 });
  });

  it('D6 temporal: dieta ya enviada pide la justificación en el formulario y la envía al confirmar', async () => {
    const usuario = userEvent.setup();
    configurar({ efectosDieta: { ...EFECTOS_DIETA_MOCK, dieta_ya_enviada: true } });
    renderizar();
    await llenar(usuario, { producto: 'Dieta blanda', entrega: 'franja' });
    await usuario.selectOptions(screen.getByLabelText('Franja'), '5');
    await usuario.click(screen.getByRole('button', { name: 'Registrar petición' }));

    const campo = screen.getByLabelText(/Justificación/);
    await waitFor(() => expect(campo).toHaveFocus());
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(screen.getByText(/Obligatoria: la dieta de la lista ya se envió/)).toBeInTheDocument();

    await usuario.type(campo, 'Cambio indicado por el médico tratante');
    await usuario.click(screen.getByRole('button', { name: 'Registrar petición' }));
    const dialogo = await screen.findByRole('alertdialog');
    expect(within(dialogo).getByText('La dieta de la lista ya se envió')).toBeInTheDocument();
    await usuario.click(within(dialogo).getByRole('button', { name: 'Sí, registrar' }));

    await waitFor(() => expect(enviados.at(-1).cuerpo.confirmar).toBe(true));
    expect(enviados.at(-1).cuerpo.justificacion).toBe('Cambio indicado por el médico tratante');
  });

  it('muestra el 409 ya_existe sin perder lo escrito', async () => {
    const mensaje = 'Esta petición ya fue registrada por D. Suárez a las 09:00.';
    const usuario = userEvent.setup();
    configurar({ post: errorPara(409, 'ya_existe', mensaje) });
    renderizar();
    await llenar(usuario);
    await usuario.click(screen.getByRole('button', { name: 'Registrar petición' }));

    expect(await screen.findByText(mensaje)).toBeInTheDocument();
    expect(screen.getByLabelText('Producto o cambio')).toHaveValue('31');
    expect(screen.queryByRole('alertdialog')).toBeNull();
  });

  // Simulaciones de la ventana de la dieta (CL-08) y del cambio repetido con los textos
  // reales del backend: el manejador MSW decide con la hora `ahora` y las franjas.
  it.each([
    ['antes_del_corte', '2026-12-09T16:00:00Z', MENSAJES_API.antesDelCorte],
    [
      'fuera_de_ventana',
      '2026-12-09T20:30:00Z',
      MENSAJES_API.fueraDeVentana(FRANJAS_MOCK.find((f) => f.nombre === 'Almuerzo')),
    ],
  ])('dieta: muestra el 409 %s sin perder lo escrito', async (_codigo, ahora, mensaje) => {
    const usuario = userEvent.setup();
    configurar({ ahora });
    renderizar();
    await llenar(usuario, { producto: 'Dieta blanda', entrega: 'franja' });
    await usuario.selectOptions(screen.getByLabelText('Franja'), '5');
    await usuario.click(screen.getByRole('button', { name: 'Registrar petición' }));

    expect(await screen.findByText(mensaje)).toBeInTheDocument();
    expect(screen.getByLabelText('Producto o cambio')).toHaveValue('50');
    expect(screen.queryByRole('alertdialog')).toBeNull();
  });

  it('dieta: un segundo cambio en la misma franja responde 409 cambio_dieta_repetido', async () => {
    const usuario = userEvent.setup();
    const yaPedida = {
      ...PETICIONES_MOCK[2],
      id: 40,
      estado: 'registrada',
      paciente: { id: 901, nombre: 'Paciente Sintético Uno', historia_clinica: 'HC-S-901' },
      franja: { id: 5, nombre: 'Almuerzo', tipo: 'normal' },
      fecha: FECHA_SIMULADA,
    };
    configurar({ peticiones: [yaPedida] });
    renderizar();
    await llenar(usuario, { producto: 'Dieta blanda', entrega: 'franja' });
    await usuario.selectOptions(screen.getByLabelText('Franja'), '5');
    await usuario.click(screen.getByRole('button', { name: 'Registrar petición' }));

    expect(await screen.findByText(MENSAJES_API.cambioDietaRepetido)).toBeInTheDocument();
    expect(screen.queryByRole('alertdialog')).toBeNull();
  });

  it('avisa cuando el registro creó una novedad (novedad_creada)', async () => {
    const usuario = userEvent.setup();
    configurar({ novedadAlRegistrar: true });
    renderizar();
    await llenar(usuario);
    await usuario.click(screen.getByRole('button', { name: 'Registrar petición' }));
    expect(
      await screen.findByText('Petición registrada · se creó una novedad para revisión')
    ).toBeInTheDocument();
  });

  it('D2: en una franja intermedia, «Ahora» se deshabilita para dietas y se explica', async () => {
    vi.setSystemTime(A_LAS_13_45_BOGOTA);
    const usuario = userEvent.setup();
    configurar();
    renderizar();
    await elegirPaciente(usuario);
    const producto = screen.getByLabelText('Producto o cambio');
    await usuario.selectOptions(
      producto,
      await screen.findByRole('option', { name: 'Gelatina sin azúcar' })
    );
    expect(screen.getByRole('option', { name: 'Ahora' })).toBeEnabled();

    await usuario.selectOptions(producto, 'Dieta blanda');
    expect(screen.getByRole('option', { name: 'Ahora' })).toBeDisabled();
    expect(
      screen.getByText(/Ahora es «Entre almuerzo y onces», entre comidas/)
    ).toBeInTheDocument();
    expect(motivoSinAhoraParaDieta(FRANJAS_MOCK, '12:10')).toBeNull();
  });

  it('llega con el paciente preseleccionado desde DetalleDieta (estado, no URL)', async () => {
    configurar();
    const { router } = renderizar({
      estado: {
        paciente: {
          id: 902,
          nombre: 'Paciente Sintético Dos',
          cama: '702',
          seccion: { nombre: 'Pediatría' },
        },
      },
    });
    expect(
      await screen.findByText('Paciente Sintético Dos · Cama 702 · Pediatría')
    ).toBeInTheDocument();
    expect(screen.queryByLabelText('Cama')).toBeNull();
    expect(router.state.location.search).toBe('');
  });

  it('pide confirmar antes de salir con cambios (SalirSinGuardar)', async () => {
    const usuario = userEvent.setup();
    configurar();
    const { router } = renderizar();
    await usuario.selectOptions(
      screen.getByLabelText('Producto o cambio'),
      await screen.findByRole('option', { name: 'Gelatina sin azúcar' })
    );
    await usuario.click(screen.getByRole('button', { name: 'Cancelar' }));
    expect(
      await screen.findByRole('alertdialog', { name: '¿Salir sin guardar?' })
    ).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(RUTA);
  });

  it.each([1440, 390])('axe sin violaciones a %i px (formulario y diálogo)', async (ancho) => {
    const usuario = userEvent.setup();
    configurar();
    const { container } = renderizar();
    await act(async () => {
      window.innerWidth = ancho;
      window.dispatchEvent(new Event('resize'));
    });
    await llenar(usuario, { producto: 'Dieta blanda', entrega: 'franja' });
    const auditar = async () => {
      const r = await axe.run(container.ownerDocument.body, {
        runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
        rules: { 'color-contrast': { enabled: false } },
      });
      expect(r.violations).toEqual([]);
    };
    await auditar();
    await usuario.selectOptions(screen.getByLabelText('Franja'), '5');
    await usuario.click(screen.getByRole('button', { name: 'Registrar petición' }));
    await screen.findByRole('alertdialog');
    await auditar();
  });
});

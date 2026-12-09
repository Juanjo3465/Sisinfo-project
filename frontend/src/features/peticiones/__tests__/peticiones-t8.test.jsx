import { StrictMode } from 'react';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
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
import { accionesDieta } from '../../programacion/index.js';
import {
  AccionNuevaPeticionDieta,
  DetallePeticionExtraPage,
  HistorialPeticionesExtraPage,
  registrarPeticiones,
} from '../index.js';
import { crearManejadoresPeticiones, MENSAJES_API, PETICIONES_MOCK } from '../simulacion.js';

// Permisos reales de P4 (guía §5).
const REGISTRA = ['peticiones.consultar', 'peticiones.registrar', 'peticiones.cancelar'];
const USUARIOS = {
  enfermeria: { ...USUARIOS_SEMILLA.enfermeria, permisos: REGISTRA },
  nutricion: { ...USUARIOS_SEMILLA.nutricion, permisos: REGISTRA },
  contratista: {
    ...USUARIOS_SEMILLA.contratista,
    permisos: ['peticiones.consultar', 'envios.confirmar'],
  },
  hoteleria: { ...USUARIOS_SEMILLA.hoteleria, permisos: ['peticiones.consultar'] },
};

// Plazo de edición lejano: las pruebas no dependen del reloj real.
const FUTURO = '2099-01-01T05:00:00Z';
const DATOS = PETICIONES_MOCK.map((p) => (p.editable_hasta ? { ...p, editable_hasta: FUTURO } : p));

let pedidas;
const escuchar = ({ request }) => {
  const url = new URL(request.url);
  if (url.pathname.startsWith('/api/v1/peticiones-extra'))
    pedidas.push({
      metodo: request.method,
      ruta: url.pathname,
      clave: request.headers.get('Idempotency-Key'),
    });
};
const vistas = () => pedidas.filter((p) => p.ruta.endsWith('/vista'));

beforeEach(() => {
  pedidas = [];
  servidor.events.on('request:start', escuchar);
});
afterEach(() => servidor.events.removeListener('request:start', escuchar));

function configurar(rol, { extra = [], ...opciones } = {}) {
  servidor.use(
    ...extra,
    http.get('/api/v1/auth/me', () => HttpResponse.json(USUARIOS[rol])),
    http.get('/api/v1/notificaciones', () =>
      HttpResponse.json({ marca: '2026-12-09T12:00:00Z', elementos: [] })
    ),
    ...crearManejadoresPeticiones({ peticiones: DATOS, ...opciones })
  );
}

function propsDe(rol, rutaMenu) {
  return {
    sesion: `${rol} · ${USUARIOS[rol].nombre}`,
    rolBase: rol,
    menu: obtenerMenuRol(rol, () => true),
    rutaActual: rutaMenu,
  };
}

function abrirDetalle(rol, id, { estricto = false } = {}) {
  const pagina = <DetallePeticionExtraPage propsPantalla={propsDe(rol, `/${rol}/peticiones`)} />;
  const arbol = (
    <Routes>
      <Route
        path="/:rol/peticiones/:id"
        element={estricto ? <StrictMode>{pagina}</StrictMode> : pagina}
      />
    </Routes>
  );
  return renderizarConRouter(arbol, { rutaInicial: `/${rol}/peticiones/${id}` });
}

const errorPara = (estado, codigo, mensaje) => () =>
  HttpResponse.json({ error: { codigo, mensaje, campos: {} } }, { status: estado });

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

const seguimiento = () => screen.getByRole('list', { name: 'Seguimiento de la petición' });

describe('Detalle de la petición extra (P4 T8)', () => {
  it('Enfermería: datos, seguimiento y acciones; no dispara /vista', async () => {
    configurar('enfermeria');
    abrirDetalle('enfermeria', 1);

    expect(
      await screen.findByRole('heading', { name: 'Detalle de la petición' })
    ).toBeInTheDocument();
    expect(await screen.findByText('Gelatina sin azúcar')).toBeInTheDocument();
    expect(screen.getByText('Paciente Sintético 1')).toBeInTheDocument();
    expect(within(seguimiento()).getByText('Registrada')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Editar' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Cancelar petición' })).toBeInTheDocument();
    await act(async () => {});
    expect(vistas()).toEqual([]);
  });

  it('Nutrición edita la cantidad y el seguimiento muestra «Modificada» con quién (D7)', async () => {
    const usuario = userEvent.setup();
    const cuerpos = [];
    configurar('nutricion', {
      extra: [
        http.patch('/api/v1/peticiones-extra/:id', async ({ request }) => {
          cuerpos.push(await request.clone().json());
        }),
      ],
    });
    abrirDetalle('nutricion', 1);
    await usuario.click(await screen.findByRole('button', { name: 'Editar' }));
    const cantidad = screen.getByLabelText('Cantidad');
    await usuario.clear(cantidad);
    await usuario.type(cantidad, '2');
    await usuario.click(screen.getByRole('button', { name: 'Guardar cambios' }));

    expect(await within(seguimiento()).findByText('Modificada')).toBeInTheDocument();
    const modificada = within(seguimiento()).getByText('Modificada').closest('li');
    expect(within(modificada).getByText(/por D\. Suárez/)).toBeInTheDocument();
    expect(cuerpos).toEqual([{ version: 1, cantidad: 2 }]);
    expect(screen.queryByRole('button', { name: 'Guardar cambios' })).toBeNull();
  });

  it('cancela con DialogoConfirmacion («Sí, cancelar») y la clave de idempotencia', async () => {
    const usuario = userEvent.setup();
    configurar('enfermeria');
    abrirDetalle('enfermeria', 1);
    await usuario.click(await screen.findByRole('button', { name: 'Cancelar petición' }));
    let dialogo = screen.getByRole('alertdialog', { name: '¿Cancelar la petición?' });
    await usuario.click(within(dialogo).getByRole('button', { name: 'Cancelar' }));
    expect(screen.queryByRole('alertdialog')).toBeNull();
    expect(pedidas.filter((p) => p.ruta.endsWith('/cancelar'))).toEqual([]);

    await usuario.click(screen.getByRole('button', { name: 'Cancelar petición' }));
    dialogo = screen.getByRole('alertdialog', { name: '¿Cancelar la petición?' });
    await usuario.click(within(dialogo).getByRole('button', { name: 'Sí, cancelar' }));

    expect(await within(seguimiento()).findByText('Cancelada')).toBeInTheDocument();
    expect(within(seguimiento()).getByText(/La canceló quien la pidió/)).toBeInTheDocument();
    const cancelaciones = pedidas.filter((p) => p.ruta.endsWith('/cancelar'));
    expect(cancelaciones).toHaveLength(1);
    expect(cancelaciones[0].clave).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Cancelar petición' })).toBeNull();
  });

  it('409 edicion_vencida al cancelar: lo explica y recarga el detalle', async () => {
    const usuario = userEvent.setup();
    // El detalle llega cancelable (M-4), pero el servidor rechaza la acción porque venció
    // entre la carga y el clic: así se prueba el manejo del 409, no el reloj del navegador.
    configurar('enfermeria', {
      extra: [
        http.post(
          '/api/v1/peticiones-extra/:id/cancelar',
          errorPara(409, 'edicion_vencida', MENSAJES_API.vencidaCancelar)
        ),
      ],
    });
    abrirDetalle('enfermeria', 1);
    await usuario.click(await screen.findByRole('button', { name: 'Cancelar petición' }));
    await usuario.click(screen.getByRole('button', { name: 'Sí, cancelar' }));

    expect(await screen.findByText('Ya pasó la hora límite')).toBeInTheDocument();
    expect(screen.getByText(MENSAJES_API.vencidaCancelar)).toBeInTheDocument();
  });

  it.each([
    ['ya_enviado', MENSAJES_API.yaEnviada, 'La petición ya salió de cocina'],
    ['operacion_no_permitida', MENSAJES_API.estadoFinal.cancelada, 'La petición ya está cerrada'],
  ])('409 %s al cancelar se muestra con su texto', async (codigo, mensaje, titulo) => {
    const usuario = userEvent.setup();
    configurar('nutricion', {
      extra: [http.post('/api/v1/peticiones-extra/:id/cancelar', errorPara(409, codigo, mensaje))],
    });
    abrirDetalle('nutricion', 1);
    await usuario.click(await screen.findByRole('button', { name: 'Cancelar petición' }));
    await usuario.click(screen.getByRole('button', { name: 'Sí, cancelar' }));

    expect(await screen.findByText(titulo)).toBeInTheDocument();
    expect(screen.getByText(mensaje)).toBeInTheDocument();
  });

  it('409 edicion_vencida al editar: avisa y cierra el formulario', async () => {
    const usuario = userEvent.setup();
    // Editable al cargar (M-4); el PATCH rechaza por vencimiento entre la carga y el guardado.
    configurar('enfermeria', {
      extra: [
        http.patch(
          '/api/v1/peticiones-extra/:id',
          errorPara(409, 'edicion_vencida', MENSAJES_API.vencidaModificar)
        ),
      ],
    });
    abrirDetalle('enfermeria', 1);
    await usuario.click(await screen.findByRole('button', { name: 'Editar' }));
    await usuario.clear(screen.getByLabelText('Cantidad'));
    await usuario.type(screen.getByLabelText('Cantidad'), '2');
    await usuario.click(screen.getByRole('button', { name: 'Guardar cambios' }));

    expect(await screen.findByText(MENSAJES_API.vencidaModificar)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Guardar cambios' })).toBeNull();
  });

  it('una petición «Ahora» se cancela pero no se edita; una enviada no tiene acciones', async () => {
    configurar('enfermeria');
    const { unmount } = abrirDetalle('enfermeria', 4);
    expect(await screen.findByRole('button', { name: 'Cancelar petición' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Editar' })).toBeNull();
    unmount();

    abrirDetalle('enfermeria', 2);
    expect(await screen.findByText('Yogur natural')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Editar' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Cancelar petición' })).toBeNull();
  });

  it('F-4: una dieta registrada no ofrece «Cancelar» (S-44), pero sí «Editar»', async () => {
    const dietaRegistrada = { ...PETICIONES_MOCK[2], estado: 'registrada', editable_hasta: FUTURO };
    configurar('enfermeria', { peticiones: [dietaRegistrada] });
    abrirDetalle('enfermeria', dietaRegistrada.id);

    expect(await screen.findByText('Dieta blanda')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Editar' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Cancelar petición' })).toBeNull();
  });

  it('Contratista: solo lectura y un único POST /vista aun en StrictMode', async () => {
    configurar('contratista');
    abrirDetalle('contratista', 1, { estricto: true });

    expect(
      await within(
        await screen.findByRole('list', { name: 'Seguimiento de la petición' })
      ).findByText('Vista en cocina')
    ).toBeInTheDocument();
    expect(vistas()).toHaveLength(1);
    expect(vistas()[0]).toMatchObject({ metodo: 'POST', ruta: '/api/v1/peticiones-extra/1/vista' });
    expect(vistas()[0].clave).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Editar' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Cancelar petición' })).toBeNull();
  });

  it('M-6: al reabrir el detalle ya marcado no repite el POST /vista', async () => {
    configurar('contratista');
    const { unmount } = abrirDetalle('contratista', 1);
    expect(await screen.findByText('Gelatina sin azúcar')).toBeInTheDocument();
    await waitFor(() => expect(vistas()).toHaveLength(1));
    unmount();

    abrirDetalle('contratista', 1);
    expect(await screen.findByText('Gelatina sin azúcar')).toBeInTheDocument();
    await act(async () => {});
    expect(vistas()).toHaveLength(1);
  });

  it('Contratista: si ya estaba vista no vuelve a marcarla', async () => {
    configurar('contratista');
    abrirDetalle('contratista', 2);
    expect(await screen.findByText('Yogur natural')).toBeInTheDocument();
    await act(async () => {});
    expect(vistas()).toEqual([]);
  });

  it('Hotelería: solo lectura y no dispara /vista', async () => {
    configurar('hoteleria');
    abrirDetalle('hoteleria', 1);
    expect(await screen.findByText('Gelatina sin azúcar')).toBeInTheDocument();
    await act(async () => {});
    expect(vistas()).toEqual([]);
    expect(screen.queryByRole('button', { name: 'Editar' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Cancelar petición' })).toBeNull();
  });

  it('petición inexistente: estado «no encontrada»', async () => {
    configurar('hoteleria');
    abrirDetalle('hoteleria', 999);
    expect(await screen.findByText('Petición no encontrada')).toBeInTheDocument();
  });

  it.each([1440, 390])('axe sin violaciones a %i px', async (ancho) => {
    configurar('enfermeria');
    const { container } = abrirDetalle('enfermeria', 1);
    await screen.findByText('Gelatina sin azúcar');
    await auditarAxe(container, ancho);
  });
});

describe('Historial de peticiones extra (P4 T8)', () => {
  it('Hotelería consulta por rango y enlaza al detalle de su rol', async () => {
    configurar('hoteleria');
    const ruta = '/hoteleria/historiales/peticiones';
    renderizarConRouter(
      <HistorialPeticionesExtraPage propsPantalla={propsDe('hoteleria', ruta)} />,
      {
        rutaInicial: ruta,
      }
    );
    expect(
      await screen.findByRole('heading', { name: 'Historial de peticiones extra', level: 1 })
    ).toBeInTheDocument();
    expect(screen.getByLabelText('Desde')).toBeInTheDocument();
    expect(screen.getByLabelText('Hasta')).toBeInTheDocument();
  });
});

describe('Integración con P3 y rutas (P4 T8)', () => {
  it('registra «Nueva petición extra» en el slot de DetalleDieta (M-5: registro explícito)', () => {
    registrarPeticiones(); // en la app lo llama main.jsx al arrancar; es idempotente.
    expect(accionesDieta()).toContain(AccionNuevaPeticionDieta);
  });

  it('el botón lleva al paciente en el estado de navegación (no en la URL)', async () => {
    const usuario = userEvent.setup();
    configurar('enfermeria');
    const dieta = {
      id: 5821,
      paciente: { id: 901, nombre: 'Paciente Sintético Uno' },
      cama: { id: 405, codigo: '122701' },
      seccion: { id: 41, codigo: '12S', nombre: 'Doce sur' },
    };
    const { router } = renderizarConRouter(
      <AccionNuevaPeticionDieta dieta={dieta} rolBase="enfermeria" />,
      { rutaInicial: '/enfermeria/dietas/5821' }
    );
    await usuario.click(await screen.findByRole('button', { name: 'Nueva petición extra' }));
    await waitFor(() =>
      expect(router.state.location.pathname).toBe('/enfermeria/peticiones/nueva')
    );
    expect(router.state.location.search).toBe('');
    expect(router.state.location.state.paciente).toEqual({
      id: 901,
      nombre: 'Paciente Sintético Uno',
      cama: '122701',
      seccion: dieta.seccion,
    });
  });

  it('Hotelería no ve el botón en el detalle de la dieta', async () => {
    configurar('hoteleria');
    const dieta = { id: 1, paciente: { id: 901 }, cama: null, seccion: null };
    renderizarConRouter(<AccionNuevaPeticionDieta dieta={dieta} rolBase="hoteleria" />);
    await act(async () => {});
    expect(screen.queryByRole('button', { name: 'Nueva petición extra' })).toBeNull();
  });

  it.each([
    [
      'nutricion',
      [
        '/nutricion/peticiones',
        '/nutricion/peticiones/nueva',
        '/nutricion/peticiones/:id',
        '/nutricion/historiales/peticiones',
      ],
    ],
    [
      'enfermeria',
      [
        '/enfermeria/peticiones',
        '/enfermeria/peticiones/nueva',
        '/enfermeria/peticiones/:id',
        '/enfermeria/historiales/peticiones',
      ],
    ],
    ['contratista', ['/contratista/peticiones/:id']],
    ['hoteleria', ['/hoteleria/historiales/peticiones', '/hoteleria/peticiones/:id']],
  ])('%s tiene sus rutas de P4 con vista real', (rol, rutas) => {
    const propias = RUTAS_POR_ROL[rol].filter((r) => r.paquete === 'P4').map((r) => r.ruta);
    expect(propias.sort()).toEqual([...rutas].sort());
    for (const ruta of rutas) expect(VISTAS_POR_RUTA[ruta]).toBeTypeOf('function');
    const detalle = RUTAS_POR_ROL[rol].find((r) => r.ruta.endsWith('/peticiones/:id'));
    expect(detalle.permiso).toBe('peticiones.consultar');
  });
});

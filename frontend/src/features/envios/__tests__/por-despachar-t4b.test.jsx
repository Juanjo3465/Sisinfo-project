import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { renderizarConRouter } from '../../../pruebas/renderizarConRouter.jsx';
import { obtenerMenuRol } from '../../../rutas/menus.js';
import { PorDespacharPage } from '../PorDespacharPage.jsx';

/** Auditoría axe a una anchura dada (mismo criterio que P4: 1440 px escritorio, 390 px móvil). */
async function auditarAxe(contenedor, ancho) {
  window.innerWidth = ancho;
  const resultado = await axe.run(contenedor, { rules: { 'color-contrast': { enabled: false } } });
  expect(resultado.violations).toEqual([]);
}

const USUARIO = {
  id: 7,
  usuario: 'jrios.ext',
  nombre: 'Julián Ríos',
  rol: 'contratista',
  permisos: ['envios.confirmar', 'entregas.marcar', 'dietas.consultar', 'envios.consultar'],
};

function programa({ definitiva = true, vista = null, id = 77 } = {}) {
  return {
    version: {
      id,
      numero: 4,
      estado: definitiva ? 'definitiva' : 'vigente',
      vista_por_cocina_en: vista,
    },
    definitiva,
    corte: '2026-12-09T16:00:00Z',
    servicios: [
      {
        id: 12,
        piso: 12,
        nombre: 'Piso 12',
        secciones: [
          {
            id: 41,
            codigo: '12S',
            nombre: 'DOCE SUR',
            dietas: [
              {
                id: 5821,
                paciente: { id: 1, nombre: 'Paciente Sintético Uno' },
                cama: '122701',
                prioridad: { orden: 2, criterio: 'Adultos mayores' },
                dieta: { id: 21, nombre: 'Diabética II', sin_servicio: false },
                estado: 'programada',
                adicionales: [],
                peticiones: [],
              },
              {
                id: 5822,
                paciente: { id: 2, nombre: 'Paciente Sintético Dos' },
                cama: '122702',
                prioridad: null,
                dieta: { id: 99, nombre: 'Nada vía oral', sin_servicio: true },
                estado: 'programada',
                adicionales: [],
                peticiones: [],
              },
            ],
          },
        ],
      },
    ],
  };
}

let vistas;
let vistasIds;
let envios;
let marcas;

beforeEach(() => {
  vistas = 0;
  vistasIds = [];
  envios = [];
  marcas = [];
});

function servir(datos = programa()) {
  servidor.use(
    http.get('/api/v1/auth/me', () => HttpResponse.json(USUARIO)),
    http.get('/api/v1/notificaciones', () =>
      HttpResponse.json({ marca: '2026-12-09T12:00:00Z', elementos: [] })
    ),
    http.get('/api/v1/franjas', () =>
      HttpResponse.json({ elementos: [{ id: 3, nombre: 'Almuerzo', corte: '11:00' }] })
    ),
    http.get('/api/v1/programacion', () => HttpResponse.json(datos)),
    http.post('/api/v1/versiones-programacion/:id/vista', ({ params }) => {
      vistas += 1;
      vistasIds.push(Number(params.id));
      return HttpResponse.json({ id: 77, vista_por_cocina_en: '2026-12-09T12:01:00Z' });
    }),
    http.post('/api/v1/envios', async ({ request }) => {
      envios.push(await request.json());
      return HttpResponse.json({ id: 1205 }, { status: 201 });
    }),
    http.post('/api/v1/marcas-entrega', async ({ request }) => {
      marcas.push(await request.json());
      return HttpResponse.json({ estado: 'no_elaborada' });
    })
  );
}

afterEach(() => {
  servidor.resetHandlers();
});

function renderizar(clienteConsultas) {
  const propsPantalla = {
    sesion: `contratista · ${USUARIO.nombre}`,
    rolBase: 'contratista',
    menu: obtenerMenuRol('contratista', () => true),
    rutaActual: '/contratista/despacho',
  };
  return renderizarConRouter(<PorDespacharPage propsPantalla={propsPantalla} />, {
    rutaInicial: '/contratista/despacho',
    clienteConsultas,
  });
}

describe('Por despachar (P5 T4b)', () => {
  it('muestra la sección con su prioridad y no deja elegir «Nada vía oral»', async () => {
    servir();
    renderizar();

    const tabla = await screen.findByRole('table');
    expect(within(tabla).getByText('Paciente Sintético Uno')).toBeInTheDocument();
    expect(within(tabla).getByText('Adultos mayores')).toBeInTheDocument();
    expect(within(tabla).getByText(/NVO/)).toBeInTheDocument();
    expect(within(tabla).getByRole('checkbox', { name: /Diabética II/ })).toBeInTheDocument();
    expect(within(tabla).queryByRole('checkbox', { name: /Nada vía oral/ })).toBeNull();
  });

  it('marca la versión como vista una sola vez al abrir la lista', async () => {
    servir();
    renderizar();

    await screen.findByRole('table');
    await waitFor(() => expect(vistas).toBe(1));
  });

  it('pide la vista de cocina también cuando cambia la versión en la misma pantalla (M-P5-4)', async () => {
    let versionActual = 77;
    servir();
    servidor.use(
      http.get('/api/v1/programacion', () => HttpResponse.json(programa({ id: versionActual })))
    );
    const { qc } = renderizar();
    await waitFor(() => expect(vistasIds).toEqual([77]));

    versionActual = 78;
    await act(async () => {
      await qc.invalidateQueries({ queryKey: ['envios', 'por-despachar'] });
    });

    await waitFor(() => expect(vistasIds).toEqual([77, 78]));
  });

  it('no vuelve a marcar la vista al remontar la página (M-P5-2)', async () => {
    servir();
    const primera = renderizar();
    await waitFor(() => expect(vistas).toBe(1));
    const { qc } = primera;
    primera.unmount();

    renderizar(qc);
    await screen.findByRole('table');
    expect(vistas).toBe(1);
  });

  it('confirma una sección: pide confirmación y envía modo seccion', async () => {
    servir();
    const usuario = userEvent.setup();
    renderizar();

    await usuario.click(await screen.findByRole('button', { name: /Confirmar sección \(1\)/ }));
    await usuario.click(await screen.findByRole('button', { name: 'Confirmar envío' }));

    await waitFor(() => expect(envios).toHaveLength(1));
    expect(envios[0]).toMatchObject({ modo: 'seccion', franja_id: 3, seccion_id: 41 });
  });

  it('con la lista sin definitiva, avisa y bloquea confirmar', async () => {
    servir(programa({ definitiva: false }));
    renderizar();

    expect(await screen.findByText('La lista todavía no es definitiva')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Confirmar sección \(1\)/ })).toBeDisabled();
  });

  it.each([1440, 390])('axe sin violaciones a %i px', async (ancho) => {
    servir();
    const { container } = renderizar();
    await screen.findByRole('table');
    await auditarAxe(container, ancho);
  });

  it('marca no elaborada con justificación y la envía al servidor', async () => {
    servir();
    const usuario = userEvent.setup();
    renderizar();

    await usuario.click(await screen.findByRole('button', { name: 'No elaborada' }));
    await usuario.type(await screen.findByLabelText(/Justificación/), 'Se cayó la olla');
    await usuario.click(screen.getByRole('button', { name: 'Guardar marca' }));

    await waitFor(() => expect(marcas).toHaveLength(1));
    expect(marcas[0]).toMatchObject({
      marca: 'no_elaborada',
      clase: 'dieta',
      id: 5821,
      justificacion: 'Se cayó la olla',
    });
  });

  it('no envía la marca sin justificación y avisa en el campo', async () => {
    servir();
    const usuario = userEvent.setup();
    renderizar();

    await usuario.click(await screen.findByRole('button', { name: 'No elaborada' }));
    await usuario.click(screen.getByRole('button', { name: 'Guardar marca' }));

    expect(await screen.findByText('Escribe la justificación.')).toBeInTheDocument();
    expect(marcas).toHaveLength(0);
  });
});

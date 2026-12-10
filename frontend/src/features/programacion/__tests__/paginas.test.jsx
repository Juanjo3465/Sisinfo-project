import { beforeEach, describe, expect, it } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../pruebas/manejadores.js';
import { ProveedorDialogos, ProveedorNotificaciones } from '../../../components/ui/index.js';
import { RutasSgda } from '../../../rutas/RutasSgda.jsx';

const NUTRICION = {
  ...USUARIOS_SEMILLA.nutricion,
  permisos: [
    'programacion.cargar',
    'programacion.publicar',
    'dietas.consultar',
    'cargas.consultar',
  ],
};
const ENFERMERIA = {
  ...USUARIOS_SEMILLA.enfermeria,
  permisos: ['dietas.consultar', 'peticiones.registrar'],
};
const HOTELERIA = {
  ...USUARIOS_SEMILLA.hoteleria,
  permisos: ['dietas.consultar'],
};

const FRANJAS = {
  elementos: [
    { id: 2, nombre: 'Almuerzo', tipo: 'normal', aplica_a: 'pacientes', corte: '09:00' },
    { id: 3, nombre: 'Cena', tipo: 'normal', aplica_a: 'pacientes', corte: '15:00' },
    { id: 9, nombre: 'Almuerzo médicos', tipo: 'normal', aplica_a: 'medicos', corte: null },
  ],
};

const DIETA_BASE = {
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
  prioridad: { orden: 1, criterio: 'Pediatría' },
  cambio: 'cambio',
  dieta_anterior: { id: 21, nombre: 'Corriente' },
  estado: 'programada',
  envio_id: null,
  adicionales: [
    { id: 1, producto: { id: 40, nombre: 'Gelatina' }, cantidad: 2, estado: 'programada' },
  ],
  peticiones: [],
  cancelacion: null,
};
const SALUD = {
  dieta_texto: 'HIPOSODICA',
  observaciones: 'Sin lácteos',
  restricciones: 'Alérgica al maní',
  area_servicio: 'Hospitalización',
  ordenada_en: '2026-12-07T13:00:00Z',
};
const DIETA = { ...DIETA_BASE, ...SALUD };

const PROGRAMACION = {
  version: {
    id: 7,
    numero: 2,
    estado: 'vigente',
    publicada_en: '2026-12-07T13:30:00Z',
    vista_por_cocina_en: null,
  },
  definitiva: false,
  servicios: [
    {
      id: 1,
      piso: 5,
      nombre: 'Piso 5',
      secciones: [{ id: 4, codigo: '5A', nombre: 'Medicina interna', dietas: [DIETA] }],
    },
  ],
};

const BORRADOR = {
  id: 8,
  fecha: '2026-12-07',
  franja_id: 2,
  numero: 3,
  version: 1,
  version_vigente_id: 7,
  corte: '2026-12-07T14:00:00Z',
  cargas: [
    { id: 51, tipo: 'dinamica_hospitalizacion', filas_validas: 30 },
    { id: 52, tipo: 'dinamica_urgencias', filas_validas: 8 },
  ],
  secciones: [{ id: 4, codigo: '5A', nombre: 'Medicina interna' }],
  dietas: 38,
  cambios: {
    ingresos: [{ paciente_id: 12, seccion_id: 4 }],
    altas: [],
    cambios_dieta: [
      { paciente_id: 11, seccion_id: 4, antes: 21, despues: 20 },
      { paciente_id: 13, seccion_id: 4, antes: 21, despues: 22 },
    ],
  },
};

async function auditarAxe(contenedor) {
  const resultado = await axe.run(contenedor, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    rules: { 'color-contrast': { enabled: false } },
  });
  expect(resultado.violations).toEqual([]);
}

function renderizarRuta(ruta, usuario) {
  servidor.use(
    http.get('/api/v1/auth/me', () => HttpResponse.json(usuario)),
    http.get('/api/v1/franjas', () => HttpResponse.json(FRANJAS)),
    http.get('/api/v1/programacion/hoy', () =>
      HttpResponse.json({ fecha: '2026-12-07', franjas: [] })
    )
  );
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[ruta]}>
        <ProveedorNotificaciones>
          <ProveedorDialogos>
            <RutasSgda />
          </ProveedorDialogos>
        </ProveedorNotificaciones>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  servidor.use(http.get('/api/v1/servicios', () => HttpResponse.json({ areas: [] })));
});

async function elegirFranja(usuarioEv, nombre = 'Almuerzo') {
  const selector = await screen.findByLabelText('Franja');
  await waitFor(() => expect(within(selector).getByRole('option', { name: nombre })).toBeTruthy());
  await usuarioEv.selectOptions(selector, within(selector).getByRole('option', { name: nombre }));
}

describe('Dietas del piso (Enfermería)', () => {
  it('pide la franja antes de consultar y solo ofrece franjas de pacientes', async () => {
    renderizarRuta('/enfermeria/dietas', ENFERMERIA);
    expect(await screen.findByText('Elige una franja')).toBeTruthy();
    const selector = await screen.findByLabelText('Franja');
    await waitFor(() =>
      expect(within(selector).getByRole('option', { name: 'Cena' })).toBeTruthy()
    );
    expect(within(selector).queryByRole('option', { name: 'Almuerzo médicos' })).toBeNull();
  });

  it('muestra la lista publicada por piso y sección con datos de salud', async () => {
    const usuarioEv = userEvent.setup();
    let pedida;
    servidor.use(
      http.get('/api/v1/programacion', ({ request }) => {
        pedida = new URL(request.url);
        return HttpResponse.json(PROGRAMACION);
      })
    );
    renderizarRuta('/enfermeria/dietas', ENFERMERIA);
    await elegirFranja(usuarioEv);
    const seccion = await screen.findByRole('region', { name: 'Medicina interna' });
    expect(within(seccion).getAllByText('Rosa Elena Pardo').length).toBeGreaterThan(0);
    expect(within(seccion).getAllByText('Hiposódica').length).toBeGreaterThan(0);
    expect(within(seccion).getAllByText('2 Gelatina').length).toBeGreaterThan(0);
    expect(within(seccion).getAllByText('Alérgica al maní').length).toBeGreaterThan(0);
    expect(screen.getByText(/Versión 2 · Vigente/)).toBeTruthy();
    expect(pedida.searchParams.get('franja_id')).toBe('2');
    expect(pedida.searchParams.get('fecha')).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });

  it('filtra solo prioritarias', async () => {
    const usuarioEv = userEvent.setup();
    const pedidas = [];
    servidor.use(
      http.get('/api/v1/programacion', ({ request }) => {
        pedidas.push(new URL(request.url));
        return HttpResponse.json(PROGRAMACION);
      })
    );
    renderizarRuta('/enfermeria/dietas', ENFERMERIA);
    await elegirFranja(usuarioEv);
    await screen.findByRole('region', { name: 'Medicina interna' });
    await usuarioEv.click(screen.getByRole('button', { name: 'Solo prioritarias' }));
    await waitFor(() =>
      expect(pedidas.some((u) => u.searchParams.get('prioritaria') === 'true')).toBe(true)
    );
  });

  it('avisa cuando Nutrición no ha publicado', async () => {
    const usuarioEv = userEvent.setup();
    servidor.use(
      http.get('/api/v1/programacion', () =>
        HttpResponse.json({ version: null, definitiva: false, servicios: [] })
      )
    );
    renderizarRuta('/enfermeria/dietas', ENFERMERIA);
    await elegirFranja(usuarioEv);
    expect(await screen.findByText('Sin programación publicada')).toBeTruthy();
  });
});

describe('Historial de dietas', () => {
  it('Hotelería no ve columnas de salud', async () => {
    servidor.use(
      http.get('/api/v1/dietas-programadas', () =>
        HttpResponse.json({ elementos: [DIETA_BASE], total: 1, pagina: 1, tamano: 25 })
      )
    );
    renderizarRuta('/hoteleria/historiales/dietas', HOTELERIA);
    expect((await screen.findAllByText('Rosa Elena Pardo')).length).toBeGreaterThan(0);
    expect(screen.queryByRole('columnheader', { name: 'Restricciones' })).toBeNull();
    expect(screen.queryByText('Alérgica al maní')).toBeNull();
  });

  it('Nutrición ve observaciones y busca por texto', async () => {
    const usuarioEv = userEvent.setup();
    const pedidas = [];
    servidor.use(
      http.get('/api/v1/dietas-programadas', ({ request }) => {
        pedidas.push(new URL(request.url));
        return HttpResponse.json({ elementos: [DIETA], total: 1, pagina: 1, tamano: 25 });
      })
    );
    renderizarRuta('/nutricion/historiales/dietas', NUTRICION);
    expect((await screen.findAllByText('Sin lácteos')).length).toBeGreaterThan(0);
    expect(screen.getByRole('columnheader', { name: 'Restricciones' })).toBeTruthy();
    await usuarioEv.type(screen.getByLabelText('Buscar'), '512');
    await waitFor(() => expect(pedidas.some((u) => u.searchParams.get('q') === '512')).toBe(true));
  });

  it('no consulta con un rango de fechas al revés', async () => {
    const usuarioEv = userEvent.setup();
    const pedidas = [];
    servidor.use(
      http.get('/api/v1/dietas-programadas', ({ request }) => {
        pedidas.push(new URL(request.url));
        return HttpResponse.json({ elementos: [], total: 0, pagina: 1, tamano: 25 });
      })
    );
    renderizarRuta('/enfermeria/historiales/dietas', ENFERMERIA);
    await screen.findByText('Sin dietas');
    await usuarioEv.type(screen.getByLabelText('Desde'), '2026-12-10');
    await usuarioEv.type(screen.getByLabelText(/Hasta/), '2026-12-01');
    expect(await screen.findByText('La fecha final es anterior a la inicial.')).toBeTruthy();
    expect(pedidas.some((u) => u.searchParams.get('hasta') === '2026-12-01')).toBe(false);
  });
});

describe('Versiones publicadas', () => {
  it('lista las versiones con su estado y franja', async () => {
    servidor.use(
      http.get('/api/v1/versiones-programacion', () =>
        HttpResponse.json({
          elementos: [
            {
              id: 7,
              fecha: '2026-12-07',
              franja_id: 2,
              numero: 2,
              estado: 'definitiva',
              tardia: true,
              publicada_en: '2026-12-07T15:10:00Z',
            },
          ],
          total: 1,
          pagina: 1,
          tamano: 25,
        })
      )
    );
    renderizarRuta('/nutricion/historiales/versiones', NUTRICION);
    expect((await screen.findAllByText('Versión 2')).length).toBeGreaterThan(0);
    expect(screen.getAllByRole('cell', { name: 'Definitiva' }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole('cell', { name: 'Tardía' }).length).toBeGreaterThan(0);
    await waitFor(() => expect(screen.getAllByText('Almuerzo').length).toBeGreaterThan(0));
  });
});

describe('Programación de hoy (Nutrición)', () => {
  it('muestra el borrador y publica con clave de idempotencia', async () => {
    const usuarioEv = userEvent.setup();
    let publicada;
    servidor.use(
      http.get('/api/v1/versiones-programacion/borrador', () => HttpResponse.json(BORRADOR)),
      http.get('/api/v1/programacion', () => HttpResponse.json(PROGRAMACION)),
      http.post('/api/v1/versiones-programacion/:id/publicar', ({ params, request }) => {
        publicada = { id: params.id, clave: request.headers.get('Idempotency-Key') };
        return HttpResponse.json({ id: 8, numero: 3, estado: 'vigente', tardia: false });
      })
    );
    renderizarRuta('/nutricion/programacion', NUTRICION);
    await elegirFranja(usuarioEv);
    expect(await screen.findByText('Borrador · versión 3')).toBeTruthy();
    expect(screen.getByText(/Lista de hospitalización · 30 filas/)).toBeTruthy();
    expect(screen.getByText(/Lista de urgencias · 8 filas/)).toBeTruthy();
    expect(screen.getByText('Cambios de dieta')).toBeTruthy();
    await usuarioEv.click(screen.getByRole('button', { name: 'Publicar versión 3' }));
    await usuarioEv.click(await screen.findByRole('button', { name: 'Sí, publicar' }));
    expect(await screen.findByText('Versión 3 publicada')).toBeTruthy();
    expect(publicada.id).toBe('8');
    expect(publicada.clave).toBeTruthy();
  });

  it('no deja publicar sin listas cargadas', async () => {
    const usuarioEv = userEvent.setup();
    servidor.use(
      http.get('/api/v1/versiones-programacion/borrador', () =>
        HttpResponse.json({
          ...BORRADOR,
          version_vigente_id: null,
          cargas: [],
          dietas: 0,
          cambios: { ingresos: [], altas: [], cambios_dieta: [] },
        })
      ),
      http.get('/api/v1/programacion', () =>
        HttpResponse.json({ version: null, definitiva: false, servicios: [] })
      )
    );
    renderizarRuta('/nutricion/programacion', NUTRICION);
    await elegirFranja(usuarioEv);
    expect(await screen.findByText('Todavía no hay listas')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Publicar versión 3' }).disabled).toBe(true);
    expect(screen.queryByRole('button', { name: 'Retirar versión publicada' })).toBeNull();
  });

  it('retira la versión publicada con un motivo', async () => {
    const usuarioEv = userEvent.setup();
    let retiro;
    servidor.use(
      http.get('/api/v1/versiones-programacion/borrador', () => HttpResponse.json(BORRADOR)),
      http.get('/api/v1/programacion', () => HttpResponse.json(PROGRAMACION)),
      http.post('/api/v1/versiones-programacion/:id/retirar', async ({ params, request }) => {
        retiro = { id: params.id, cuerpo: await request.json() };
        return HttpResponse.json({ id: 7, estado: 'retirada' });
      })
    );
    renderizarRuta('/nutricion/programacion', NUTRICION);
    await elegirFranja(usuarioEv);
    const boton = await screen.findByRole('button', { name: 'Retirar versión publicada' });
    expect(boton.disabled).toBe(true);
    await usuarioEv.type(
      screen.getByLabelText('Motivo para retirar la versión publicada'),
      'Se cargó la lista de otro día'
    );
    await usuarioEv.click(boton);
    await usuarioEv.click(await screen.findByRole('button', { name: 'Sí, retirar' }));
    expect(await screen.findByText('Versión retirada')).toBeTruthy();
    expect(retiro).toEqual({ id: '7', cuerpo: { motivo: 'Se cargó la lista de otro día' } });
  });

  it('muestra el motivo cuando el borrador no se puede armar', async () => {
    const usuarioEv = userEvent.setup();
    servidor.use(
      http.get('/api/v1/versiones-programacion/borrador', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'periodo_cerrado',
              mensaje: 'El período de esa fecha ya está aprobado.',
            },
          },
          { status: 409 }
        )
      ),
      http.get('/api/v1/programacion', () =>
        HttpResponse.json({ version: null, definitiva: false, servicios: [] })
      )
    );
    renderizarRuta('/nutricion/programacion', NUTRICION);
    await elegirFranja(usuarioEv);
    expect(await screen.findByText('El período de esa fecha ya está aprobado.')).toBeTruthy();
  });

  it('oculta publicar y retirar sin el permiso programacion.publicar', async () => {
    const usuarioEv = userEvent.setup();
    const sinPublicar = {
      ...NUTRICION,
      permisos: ['programacion.cargar', 'dietas.consultar', 'cargas.consultar'],
    };
    servidor.use(
      http.get('/api/v1/versiones-programacion/borrador', () => HttpResponse.json(BORRADOR)),
      http.get('/api/v1/programacion', () => HttpResponse.json(PROGRAMACION))
    );
    renderizarRuta('/nutricion/programacion', sinPublicar);
    await elegirFranja(usuarioEv);
    await screen.findByText('Borrador · versión 3');
    expect(screen.queryByRole('button', { name: /Publicar versión/ })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Retirar versión publicada' })).toBeNull();
  });

  it('oculta retirar cuando la versión publicada ya es definitiva', async () => {
    const usuarioEv = userEvent.setup();
    servidor.use(
      http.get('/api/v1/versiones-programacion/borrador', () => HttpResponse.json(BORRADOR)),
      http.get('/api/v1/programacion', () =>
        HttpResponse.json({ ...PROGRAMACION, definitiva: true })
      )
    );
    renderizarRuta('/nutricion/programacion', NUTRICION);
    await elegirFranja(usuarioEv);
    await screen.findByRole('button', { name: /Publicar versión/ });
    expect(screen.queryByRole('button', { name: 'Retirar versión publicada' })).toBeNull();
  });
});

describe('Equivalencias de textos (derivación sin destino)', () => {
  it('permite crear y editar una derivación sin elegir ítem del catálogo', async () => {
    const usuarioEv = userEvent.setup();
    const lider = {
      ...NUTRICION,
      permisos: [...NUTRICION.permisos, 'equivalencias.editar'],
    };
    let creada;
    let editada;
    servidor.use(
      http.get('/api/v1/equivalencias', () =>
        HttpResponse.json({
          elementos: [
            {
              id: 91,
              tipo: 'derivacion',
              texto: 'TODO COCIDO',
              menu_dieta_id: null,
              franja_id: null,
              activa: true,
              creada_en: '2026-12-07T10:00:00Z',
              version: 1,
            },
          ],
          total: 1,
          pagina: 1,
          tamano: 25,
        })
      ),
      http.get('/api/v1/menus-dietas', () =>
        HttpResponse.json({ elementos: [], total: 0, pagina: 1, tamano: 25 })
      ),
      http.post('/api/v1/equivalencias', async ({ request }) => {
        creada = await request.json();
        return HttpResponse.json({ id: 92, ...creada, activa: true, version: 1 }, { status: 201 });
      }),
      http.patch('/api/v1/equivalencias/91', async ({ request }) => {
        editada = await request.json();
        return HttpResponse.json({ id: 91, tipo: 'derivacion', texto: 'TODO COCIDO', ...editada });
      })
    );

    renderizarRuta('/nutricion/configuracion/equivalencias', lider);
    await usuarioEv.click(await screen.findByRole('button', { name: 'Nueva equivalencia' }));
    const nueva = screen.getByRole('heading', { name: 'Nueva equivalencia' }).closest('section');
    await usuarioEv.selectOptions(within(nueva).getByLabelText('Tipo'), 'derivacion');
    expect(within(nueva).queryByLabelText('Equivale a')).toBeNull();
    await usuarioEv.type(within(nueva).getByLabelText('Texto como llega en la lista'), 'SIN SAL');
    await usuarioEv.click(within(nueva).getByRole('button', { name: 'Guardar equivalencia' }));
    await waitFor(() =>
      expect(creada).toEqual({
        tipo: 'derivacion',
        texto: 'SIN SAL',
        menu_dieta_id: null,
        franja_id: null,
      })
    );

    await usuarioEv.click(screen.getByRole('button', { name: 'Editar TODO COCIDO' }));
    expect(screen.queryByLabelText('Equivale a')).toBeNull();
    await usuarioEv.type(screen.getByLabelText('Motivo del cambio'), 'Ya no aplica');
    await usuarioEv.click(screen.getByRole('button', { name: 'Guardar cambios' }));
    await waitFor(() =>
      expect(editada).toEqual({
        menu_dieta_id: null,
        franja_id: null,
        activa: true,
        motivo: 'Ya no aplica',
        version: 1,
      })
    );
  });
});

describe('Filtros y estados compartidos de T8', () => {
  it('DietasDelDiaPage filtra por piso y sección', async () => {
    const usuarioEv = userEvent.setup();
    const pedidas = [];
    servidor.use(
      http.get('/api/v1/servicios', () =>
        HttpResponse.json({
          areas: [
            {
              id: 1,
              codigo: 'hospitalizacion',
              nombre: 'Hospitalización',
              servicios: [
                {
                  id: 10,
                  piso: 5,
                  nombre: 'Piso 5',
                  secciones: [{ id: 4, codigo: '5A', nombre: 'Medicina interna' }],
                },
                {
                  id: 20,
                  piso: 2,
                  nombre: 'Piso 2',
                  secciones: [{ id: 8, codigo: '2C', nombre: 'UCI' }],
                },
              ],
            },
          ],
        })
      ),
      http.get('/api/v1/programacion', ({ request }) => {
        pedidas.push(new URL(request.url));
        return HttpResponse.json(PROGRAMACION);
      })
    );
    renderizarRuta('/enfermeria/dietas', ENFERMERIA);
    await elegirFranja(usuarioEv);
    const piso = await screen.findByLabelText('Piso');
    await waitFor(() => expect(within(piso).getByRole('option', { name: /Piso 5/ })).toBeTruthy());
    await usuarioEv.selectOptions(piso, '10');
    const seccion = screen.getByLabelText('Sección');
    expect(within(seccion).queryByRole('option', { name: /2C/ })).toBeNull();
    await usuarioEv.selectOptions(seccion, '4');
    await waitFor(() =>
      expect(
        pedidas.some(
          (u) =>
            u.searchParams.get('servicio_id') === '10' && u.searchParams.get('seccion_id') === '4'
        )
      ).toBe(true)
    );
  });

  it('FichaPacientePage muestra aviso Info cuando el paciente fue dado de alta', async () => {
    servidor.use(
      http.get('/api/v1/pacientes/77', () =>
        HttpResponse.json({
          id: 77,
          nombre: 'Carlos Egresado',
          historia_clinica: '90001122',
          activo_en_censo: false,
          edad: null,
          prioridad: null,
          area: null,
          servicio: null,
          seccion: null,
          cama: null,
          censo_generado_en: null,
          fecha: '2026-12-07',
          dietas_de_hoy: [],
        })
      ),
      http.get('/api/v1/pacientes/77/consumos', () =>
        HttpResponse.json({ elementos: [], peticiones: [], total: 0, pagina: 1, tamano: 25 })
      )
    );
    renderizarRuta('/nutricion/pacientes/77', {
      ...NUTRICION,
      permisos: [...NUTRICION.permisos, 'peticiones.registrar'],
    });
    expect(
      await screen.findByText('Paciente dado de alta: no figura en el último censo')
    ).toBeTruthy();
  });

  it('DialogoCancelar muestra error si se confirma con motivo vacío', async () => {
    const usuarioEv = userEvent.setup();
    let cancelada = false;
    const nutriCancelar = {
      ...NUTRICION,
      permisos: [...NUTRICION.permisos, 'dietas.cancelar'],
    };
    servidor.use(
      http.get('/api/v1/dietas-programadas/31', () =>
        HttpResponse.json({
          ...DIETA_BASE,
          version: { id: 7, numero: 2, estado: 'vigente' },
          envio: { id: 99, estado: 'enviada' },
          peticiones: [
            {
              id: 5,
              fecha: '2026-12-10',
              producto: 'Licuada',
              cantidad: 1,
              franja: 'Almuerzo',
              estado: 'registrada',
            },
          ],
        })
      ),
      http.post('/api/v1/dietas-programadas/31/cancelar', () => {
        cancelada = true;
        return HttpResponse.json({ ...DIETA_BASE, estado: 'cancelada' });
      })
    );
    renderizarRuta('/nutricion/dietas/31', nutriCancelar);
    await screen.findByText('#99');
    expect((await screen.findAllByText('Licuada')).length).toBeGreaterThan(0);
    await usuarioEv.click(screen.getByRole('button', { name: 'Cancelar dieta' }));
    await usuarioEv.click(await screen.findByRole('button', { name: 'Sí, cancelar dieta' }));
    expect(await screen.findByText('Escribe al menos 3 caracteres.')).toBeTruthy();
    expect(cancelada).toBe(false);
  });
});

describe('Accesibilidad de las pantallas de P3', () => {
  it('Programación de hoy con borrador y lista publicada', async () => {
    const usuarioEv = userEvent.setup();
    servidor.use(
      http.get('/api/v1/versiones-programacion/borrador', () => HttpResponse.json(BORRADOR)),
      http.get('/api/v1/programacion', () => HttpResponse.json(PROGRAMACION))
    );
    const { container } = renderizarRuta('/nutricion/programacion', NUTRICION);
    await elegirFranja(usuarioEv);
    await screen.findByText('Borrador · versión 3');
    await screen.findByRole('region', { name: 'Medicina interna' });
    await auditarAxe(container);
  });

  it('Dietas del piso', async () => {
    const usuarioEv = userEvent.setup();
    servidor.use(http.get('/api/v1/programacion', () => HttpResponse.json(PROGRAMACION)));
    const { container } = renderizarRuta('/enfermeria/dietas', ENFERMERIA);
    await elegirFranja(usuarioEv);
    await screen.findByRole('region', { name: 'Medicina interna' });
    await auditarAxe(container);
  });

  it('Historial de dietas', async () => {
    servidor.use(
      http.get('/api/v1/dietas-programadas', () =>
        HttpResponse.json({ elementos: [DIETA], total: 1, pagina: 1, tamano: 25 })
      )
    );
    const { container } = renderizarRuta('/nutricion/historiales/dietas', NUTRICION);
    await screen.findAllByText('Sin lácteos');
    await auditarAxe(container);
  });

  it('Versiones publicadas', async () => {
    servidor.use(
      http.get('/api/v1/versiones-programacion', () =>
        HttpResponse.json({
          elementos: [
            {
              id: 7,
              fecha: '2026-12-07',
              franja_id: 2,
              numero: 2,
              estado: 'vigente',
              tardia: false,
              publicada_en: '2026-12-07T13:30:00Z',
            },
          ],
          total: 1,
          pagina: 1,
          tamano: 25,
        })
      )
    );
    const { container } = renderizarRuta('/nutricion/historiales/versiones', NUTRICION);
    await screen.findAllByText('Versión 2');
    await auditarAxe(container);
  });
});

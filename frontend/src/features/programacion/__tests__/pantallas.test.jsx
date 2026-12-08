import { afterEach, describe, expect, it } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, useLocation } from 'react-router';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../pruebas/manejadores.js';
import { ProveedorDialogos, ProveedorNotificaciones } from '../../../components/ui/index.js';
import { RutasSgda } from '../../../rutas/RutasSgda.jsx';
import { ConsultaDietas, DetalleDieta, FichaPaciente, registrarAccionDieta } from '../index.js';

const NUTRICION = {
  ...USUARIOS_SEMILLA.nutricion,
  permisos: [
    'programacion.cargar',
    'programacion.publicar',
    'dietas.consultar',
    'peticiones.registrar',
    'cargas.consultar',
  ],
};
const NUTRICION_CANCELA = { ...NUTRICION, permisos: [...NUTRICION.permisos, 'dietas.cancelar'] };
const NUTRICION_LIDER = {
  ...NUTRICION,
  permisos: [...NUTRICION.permisos, 'equivalencias.editar', 'prioridad.configurar'],
};
const ENFERMERIA = {
  ...USUARIOS_SEMILLA.enfermeria,
  permisos: ['dietas.consultar', 'peticiones.registrar'],
};
const HOTELERIA = { ...USUARIOS_SEMILLA.hoteleria, permisos: ['dietas.consultar'] };

const FRANJAS = {
  elementos: [
    { id: 2, nombre: 'Almuerzo', tipo: 'normal', aplica_a: 'pacientes', corte: '09:00' },
    { id: 3, nombre: 'Cena', tipo: 'normal', aplica_a: 'pacientes', corte: '15:00' },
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
  prioridad: { orden: 2, criterio: 'Adultos mayores' },
  cambio: 'cambio',
  dieta_anterior: { id: 21, nombre: 'Corriente' },
  estado: 'programada',
  envio_id: null,
  adicionales: [
    { id: 1, producto: { id: 40, nombre: 'Gelatina' }, cantidad: 2, estado: 'programada' },
  ],
  peticiones: [],
  cancelacion: null,
  version: { id: 7, numero: 2, estado: 'vigente' },
};
const DIETA = {
  ...DIETA_BASE,
  dieta_texto: 'HIPOSODICA',
  observaciones: 'Sin lácteos',
  restricciones: 'Alérgica al maní',
  area_servicio: 'Hospitalización',
  ordenada_en: '2026-12-07T13:00:00Z',
};

const FICHA = {
  id: 11,
  nombre: 'Rosa Elena Pardo',
  historia_clinica: '52147896',
  edad: 74,
  prioridad: { orden: 2, criterio: 'Adultos mayores' },
  area: 'hospitalizacion',
  servicio: { id: 1, piso: 5 },
  seccion: { id: 4, codigo: '5A', nombre: 'Medicina interna' },
  cama: '512',
  censo_generado_en: '2026-12-07T10:30:00Z',
  fecha: '2026-12-07',
  dietas_de_hoy: [DIETA],
};

const EQUIVALENCIA = {
  id: 9,
  tipo: 'dieta',
  texto: 'HIPOSOD.',
  texto_normalizado: 'HIPOSOD',
  menu_dieta_id: 20,
  franja_id: null,
  activa: true,
  creada_por: 1,
  creada_en: '2026-12-01T15:00:00Z',
  version: 3,
};
const CATALOGO = {
  elementos: [
    { id: 20, nombre: 'Hiposódica', categoria: 'dieta' },
    { id: 21, nombre: 'Corriente', categoria: 'dieta' },
    { id: 40, nombre: 'Gelatina', categoria: 'adicional' },
  ],
  total: 3,
};

const CRITERIOS = {
  criterios: [
    {
      id: 1,
      codigo: 'pediatria',
      nombre: 'Pediatría',
      tipo: 'edad',
      edad_menor_que: 18,
      edad_desde: null,
      patron_nombre: null,
      orden: 1,
      activo: true,
      version: 1,
      secciones: [],
    },
    {
      id: 2,
      codigo: 'adultos_mayores',
      nombre: 'Adultos mayores',
      tipo: 'edad',
      edad_menor_que: null,
      edad_desde: 60,
      patron_nombre: null,
      orden: 2,
      activo: true,
      version: 1,
      secciones: [],
    },
    {
      id: 3,
      codigo: 'oncologia',
      nombre: 'Oncología',
      tipo: 'seccion',
      edad_menor_que: null,
      edad_desde: null,
      patron_nombre: 'ONCO',
      orden: 3,
      activo: true,
      version: 4,
      secciones: [],
    },
  ],
};
const SERVICIOS = {
  areas: [
    {
      id: 1,
      codigo: 'hospitalizacion',
      nombre: 'Hospitalización',
      servicios: [
        {
          id: 1,
          piso: 5,
          nombre: 'Piso 5',
          secciones: [
            {
              id: 4,
              codigo: '5A',
              nombre: 'Medicina interna',
              prioridad: null,
              asignada_a_mano: false,
              version: 2,
            },
          ],
        },
      ],
    },
  ],
};

const HOY = {
  fecha: '2026-12-07',
  franjas: [
    {
      id: 2,
      nombre: 'Almuerzo',
      desde: '12:00',
      corte: '2026-12-07T14:00:00Z',
      corte_paso: false,
      estado: 'por_corregir',
      cargas: [
        {
          id: 51,
          tipo: 'dinamica_hospitalizacion',
          estado: 'por_corregir',
          filas_validas: 28,
          filas_con_error: 2,
        },
      ],
      inconsistencias: 2,
      censos: [],
      borrador: null,
      version: null,
    },
    {
      id: 3,
      nombre: 'Cena',
      desde: '17:00',
      corte: '2026-12-07T20:00:00Z',
      corte_paso: false,
      estado: 'publicada',
      cargas: [],
      inconsistencias: 0,
      censos: [],
      borrador: null,
      version: { id: 8, numero: 1, estado: 'vigente', tardia: false, publicada_en: null },
    },
  ],
};

const VERSION = {
  id: 7,
  fecha: '2026-12-07',
  franja_id: 2,
  numero: 2,
  estado: 'retirada',
  tardia: false,
  version_anterior_id: 6,
  publicada_por: 1,
  publicada_en: '2026-12-07T13:30:00Z',
  definitiva_en: null,
  retirada_por: 1,
  retirada_en: '2026-12-07T13:45:00Z',
  motivo_retiro: 'Se cargó la lista de otro día',
  vista_por_cocina_en: null,
  cargas: [51],
  secciones: [{ id: 4, codigo: '5A', nombre: 'Medicina interna', dietas: 12 }],
  dietas: 12,
  cambios: { ingreso: 1, cambio: 3 },
  version: 2,
};

function VisorRuta() {
  const ubicacion = useLocation();
  return <span data-testid="ruta-actual">{ubicacion.pathname}</span>;
}

function renderizarRuta(ruta, usuario) {
  servidor.use(
    http.get('/api/v1/auth/me', () => HttpResponse.json(usuario)),
    http.get('/api/v1/franjas', () => HttpResponse.json(FRANJAS)),
    http.get('/api/v1/menus-dietas', () => HttpResponse.json(CATALOGO))
  );
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[ruta]}>
        <ProveedorNotificaciones>
          <ProveedorDialogos>
            <RutasSgda />
            <VisorRuta />
          </ProveedorDialogos>
        </ProveedorNotificaciones>
      </MemoryRouter>
    </QueryClientProvider>
  );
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

afterEach(() => anchoDePantalla(ANCHO_ORIGINAL));

describe('Detalle de la dieta', () => {
  it('Nutrición ve todo, enlaza a la ficha y sin el permiso no ve Cancelar', async () => {
    servidor.use(http.get('/api/v1/dietas-programadas/31', () => HttpResponse.json(DIETA)));
    renderizarRuta('/nutricion/dietas/31', NUTRICION);
    expect(await screen.findByText('Alérgica al maní')).toBeTruthy();
    expect(screen.getByText('Corriente')).toBeTruthy();
    expect(screen.getByText('2 Gelatina')).toBeTruthy();
    expect(await screen.findByText('Almuerzo')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Ver ficha del paciente' }).getAttribute('href')).toBe(
      '/nutricion/pacientes/11'
    );
    expect(screen.queryByRole('button', { name: 'Cancelar dieta' })).toBeNull();
  });

  it('con el permiso cancela con motivo y clave de idempotencia', async () => {
    const usuarioEv = userEvent.setup();
    let pedida;
    servidor.use(
      http.get('/api/v1/dietas-programadas/31', () => HttpResponse.json(DIETA)),
      http.post('/api/v1/dietas-programadas/31/cancelar', async ({ request }) => {
        pedida = { cuerpo: await request.json(), clave: request.headers.get('Idempotency-Key') };
        return HttpResponse.json({ ...DIETA, estado: 'cancelada' });
      })
    );
    renderizarRuta('/nutricion/dietas/31', NUTRICION_CANCELA);
    await usuarioEv.click(await screen.findByRole('button', { name: 'Cancelar dieta' }));
    const dialogo = await screen.findByRole('alertdialog');
    await usuarioEv.type(within(dialogo).getByLabelText('Motivo'), 'Paciente en ayuno');
    await usuarioEv.click(within(dialogo).getByRole('button', { name: 'Sí, cancelar dieta' }));
    expect(await screen.findByText('Dieta cancelada')).toBeTruthy();
    expect(pedida.cuerpo).toEqual({ motivo: 'Paciente en ayuno' });
    expect(pedida.clave).toBeTruthy();
  });

  it('muestra el 409 del servidor al cancelar', async () => {
    const usuarioEv = userEvent.setup();
    servidor.use(
      http.get('/api/v1/dietas-programadas/31', () => HttpResponse.json(DIETA)),
      http.post('/api/v1/dietas-programadas/31/cancelar', () =>
        HttpResponse.json(
          { error: { codigo: 'ya_enviado', mensaje: 'La dieta ya está enviada.' } },
          { status: 409 }
        )
      )
    );
    renderizarRuta('/nutricion/dietas/31', NUTRICION_CANCELA);
    await usuarioEv.click(await screen.findByRole('button', { name: 'Cancelar dieta' }));
    const dialogo = await screen.findByRole('alertdialog');
    await usuarioEv.type(within(dialogo).getByLabelText('Motivo'), 'Paciente en ayuno');
    await usuarioEv.click(within(dialogo).getByRole('button', { name: 'Sí, cancelar dieta' }));
    expect(await screen.findByText('La dieta ya está enviada.')).toBeTruthy();
  });

  it('después del corte ya no se puede cancelar', async () => {
    servidor.use(
      http.get('/api/v1/dietas-programadas/31', () =>
        HttpResponse.json({ ...DIETA, version: { id: 7, numero: 2, estado: 'definitiva' } })
      )
    );
    renderizarRuta('/nutricion/dietas/31', NUTRICION_CANCELA);
    await screen.findByText('Alérgica al maní');
    expect(screen.queryByRole('button', { name: 'Cancelar dieta' })).toBeNull();
  });

  it('Hotelería no ve datos clínicos ni la ficha', async () => {
    servidor.use(http.get('/api/v1/dietas-programadas/31', () => HttpResponse.json(DIETA_BASE)));
    renderizarRuta('/hoteleria/dietas/31', HOTELERIA);
    expect(await screen.findByText('Hiposódica')).toBeTruthy();
    expect(screen.queryByText('Indicaciones clínicas')).toBeNull();
    expect(screen.queryByRole('link', { name: 'Ver ficha del paciente' })).toBeNull();
  });

  it('otros paquetes pueden montar sus botones', async () => {
    function NuevaPeticion({ dieta }) {
      return <button type="button">Nueva petición para {dieta.paciente.nombre}</button>;
    }
    registrarAccionDieta(NuevaPeticion);
    servidor.use(http.get('/api/v1/dietas-programadas/31', () => HttpResponse.json(DIETA)));
    renderizarRuta('/enfermeria/dietas/31', ENFERMERIA);
    expect(
      await screen.findByRole('button', { name: 'Nueva petición para Rosa Elena Pardo' })
    ).toBeTruthy();
  });

  it('la dieta que no existe muestra No encontrada', async () => {
    servidor.use(
      http.get('/api/v1/dietas-programadas/99', () =>
        HttpResponse.json(
          { error: { codigo: 'no_encontrado', mensaje: 'La dieta no existe.' } },
          { status: 404 }
        )
      )
    );
    renderizarRuta('/nutricion/dietas/99', NUTRICION);
    expect(await screen.findByText('Dieta no encontrada')).toBeTruthy();
  });
});

describe('Ficha del paciente', () => {
  it('muestra prioridad, la dieta de hoy y el historial de consumo', async () => {
    const usuarioEv = userEvent.setup();
    const pedidas = [];
    servidor.use(
      http.get('/api/v1/pacientes/11', () => HttpResponse.json(FICHA)),
      http.get('/api/v1/pacientes/11/consumos', ({ request }) => {
        pedidas.push(new URL(request.url));
        return HttpResponse.json({
          elementos: [{ ...DIETA, id: 30, fecha: '2026-12-06' }],
          peticiones: [{ id: 1 }],
          total: 1,
          pagina: 1,
          tamano: 25,
        });
      })
    );
    renderizarRuta('/enfermeria/pacientes/11', ENFERMERIA);
    expect(await screen.findByRole('heading', { name: 'Rosa Elena Pardo' })).toBeTruthy();
    expect(screen.getByText('Adultos mayores')).toBeTruthy();
    expect(screen.getByText('Dieta y restricciones de hoy')).toBeTruthy();
    expect((await screen.findAllByText('Alérgica al maní')).length).toBeGreaterThan(0);
    expect(await screen.findByText('Peticiones extra en este rango: 1')).toBeTruthy();
    await usuarioEv.type(screen.getByLabelText('Desde'), '2026-12-01');
    await waitFor(() =>
      expect(pedidas.some((u) => u.searchParams.get('desde') === '2026-12-01')).toBe(true)
    );
  });

  it('Hotelería no tiene ficha del paciente', async () => {
    renderizarRuta('/hoteleria/pacientes/11', HOTELERIA);
    expect(await screen.findByText(/No encontrado|no existe/i)).toBeTruthy();
  });
});

describe('Equivalencias de textos', () => {
  it('Nutrición general consulta pero no edita', async () => {
    servidor.use(
      http.get('/api/v1/equivalencias', () =>
        HttpResponse.json({ elementos: [EQUIVALENCIA], total: 1, pagina: 1, tamano: 25 })
      )
    );
    renderizarRuta('/nutricion/configuracion/equivalencias', NUTRICION);
    expect((await screen.findAllByText('HIPOSOD.')).length).toBeGreaterThan(0);
    await waitFor(() => expect(screen.getAllByText('Hiposódica').length).toBeGreaterThan(0));
    expect(screen.queryByRole('button', { name: 'Nueva equivalencia' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Editar HIPOSOD.' })).toBeNull();
  });

  it('la líder crea una equivalencia nueva', async () => {
    const usuarioEv = userEvent.setup();
    let creada;
    servidor.use(
      http.get('/api/v1/equivalencias', () =>
        HttpResponse.json({ elementos: [EQUIVALENCIA], total: 1, pagina: 1, tamano: 25 })
      ),
      http.post('/api/v1/equivalencias', async ({ request }) => {
        creada = { cuerpo: await request.json(), clave: request.headers.get('Idempotency-Key') };
        return HttpResponse.json({ ...EQUIVALENCIA, id: 10 }, { status: 201 });
      })
    );
    renderizarRuta('/nutricion/configuracion/equivalencias', NUTRICION_LIDER);
    await usuarioEv.click(await screen.findByRole('button', { name: 'Nueva equivalencia' }));
    await usuarioEv.type(screen.getByLabelText('Texto como llega en la lista'), 'CORR.');
    const destino = screen.getByLabelText('Equivale a');
    await waitFor(() =>
      expect(within(destino).getByRole('option', { name: 'Corriente' })).toBeTruthy()
    );
    expect(within(destino).queryByRole('option', { name: 'Gelatina' })).toBeNull();
    await usuarioEv.selectOptions(destino, '21');
    await usuarioEv.click(screen.getByRole('button', { name: 'Guardar equivalencia' }));
    expect(await screen.findByText('«CORR.» quedó guardada')).toBeTruthy();
    expect(creada.cuerpo).toEqual({
      tipo: 'dieta',
      texto: 'CORR.',
      menu_dieta_id: 21,
      franja_id: null,
    });
    expect(creada.clave).toBeTruthy();
  });

  it('la líder desactiva una equivalencia con motivo y versión', async () => {
    const usuarioEv = userEvent.setup();
    let editada;
    servidor.use(
      http.get('/api/v1/equivalencias', () =>
        HttpResponse.json({ elementos: [EQUIVALENCIA], total: 1, pagina: 1, tamano: 25 })
      ),
      http.patch('/api/v1/equivalencias/9', async ({ request }) => {
        editada = await request.json();
        return HttpResponse.json({ ...EQUIVALENCIA, activa: false, version: 4 });
      })
    );
    renderizarRuta('/nutricion/configuracion/equivalencias', NUTRICION_LIDER);
    await usuarioEv.click(await screen.findByRole('button', { name: 'Editar HIPOSOD.' }));
    await usuarioEv.selectOptions(screen.getByLabelText('Estado de la equivalencia'), 'no');
    await usuarioEv.type(screen.getByLabelText('Motivo del cambio'), 'Ya no se usa');
    await usuarioEv.click(screen.getByRole('button', { name: 'Guardar cambios' }));
    expect(await screen.findByText('«HIPOSOD.» quedó actualizada')).toBeTruthy();
    expect(editada).toEqual({
      menu_dieta_id: 20,
      franja_id: null,
      activa: false,
      motivo: 'Ya no se usa',
      version: 3,
    });
  });
});

describe('Prioridad', () => {
  function conPrioridad() {
    servidor.use(
      http.get('/api/v1/criterios-prioridad', () => HttpResponse.json(CRITERIOS)),
      http.get('/api/v1/servicios', () => HttpResponse.json(SERVICIOS))
    );
  }

  it('solo la líder entra', async () => {
    conPrioridad();
    renderizarRuta('/nutricion/configuracion/prioridad', NUTRICION);
    expect(await screen.findByText('No tienes permiso para ver esta pantalla')).toBeTruthy();
  });

  it('sin motivo no deja mover; con motivo sube un criterio', async () => {
    const usuarioEv = userEvent.setup();
    let orden;
    conPrioridad();
    servidor.use(
      http.post('/api/v1/criterios-prioridad/orden', async ({ request }) => {
        orden = { cuerpo: await request.json(), clave: request.headers.get('Idempotency-Key') };
        return HttpResponse.json(CRITERIOS);
      })
    );
    renderizarRuta('/nutricion/configuracion/prioridad', NUTRICION_LIDER);
    const subir = await screen.findByRole('button', { name: 'Subir Adultos mayores' });
    expect(subir.disabled).toBe(true);
    await usuarioEv.type(screen.getByLabelText('Motivo del cambio'), 'Indicación de la jefatura');
    await usuarioEv.click(subir);
    expect(await screen.findByText('Orden guardado')).toBeTruthy();
    expect(orden.cuerpo).toEqual({ ids: [2, 1, 3], motivo: 'Indicación de la jefatura' });
    expect(orden.clave).toBeTruthy();
  });

  it('asigna una sección a un criterio por sección', async () => {
    const usuarioEv = userEvent.setup();
    let asignada;
    conPrioridad();
    servidor.use(
      http.patch('/api/v1/secciones/4', async ({ request }) => {
        asignada = await request.json();
        return HttpResponse.json({});
      })
    );
    renderizarRuta('/nutricion/configuracion/prioridad', NUTRICION_LIDER);
    await usuarioEv.type(
      await screen.findByLabelText('Motivo del cambio'),
      'Pacientes oncológicos en 5A'
    );
    const selector = await screen.findByLabelText(/5A · Medicina interna/);
    expect(within(selector).queryByRole('option', { name: 'Pediatría' })).toBeNull();
    await usuarioEv.selectOptions(selector, '3');
    expect(await screen.findByText('Sección 5A actualizada')).toBeTruthy();
    expect(asignada).toEqual({
      criterio_prioridad_id: 3,
      motivo: 'Pacientes oncológicos en 5A',
      version: 2,
    });
  });
});

describe('Tablero de Programación de hoy', () => {
  it('muestra cada franja y lleva a revisar la lista con errores', async () => {
    const usuarioEv = userEvent.setup();
    servidor.use(
      http.get('/api/v1/programacion/hoy', () => HttpResponse.json(HOY)),
      http.get('/api/v1/versiones-programacion/borrador', () =>
        HttpResponse.json({
          id: 9,
          fecha: '2026-12-07',
          franja_id: 3,
          numero: 2,
          version: 1,
          version_vigente_id: 8,
          corte: '2026-12-07T20:00:00Z',
          cargas: [],
          secciones: [],
          dietas: 0,
          cambios: { ingresos: [], altas: [], cambios_dieta: [] },
        })
      ),
      http.get('/api/v1/programacion', () =>
        HttpResponse.json({ version: null, definitiva: false, servicios: [] })
      )
    );
    renderizarRuta('/nutricion/programacion', NUTRICION);
    const tablero = await screen.findByRole('region', { name: 'Estado de hoy' });
    expect(await within(tablero).findByText('Por corregir')).toBeTruthy();
    expect(within(tablero).getByText('Publicada')).toBeTruthy();
    expect(within(tablero).getByText(/2 filas por corregir/)).toBeTruthy();
    expect(
      within(tablero)
        .getByRole('link', { name: 'Revisar inconsistencias de Almuerzo' })
        .getAttribute('href')
    ).toBe('/nutricion/cargas/51');
    await usuarioEv.click(within(tablero).getByRole('button', { name: 'Ver franja Cena' }));
    expect(await screen.findByText('Borrador · versión 2')).toBeTruthy();
    expect(screen.getByLabelText('Franja').value).toBe('3');
    expect(screen.getByRole('link', { name: 'Equivalencias de textos' })).toBeTruthy();
    expect(screen.queryByRole('link', { name: 'Prioridad' })).toBeNull();
  });
});

describe('Versión publicada', () => {
  it('se abre desde Versiones publicadas y muestra el retiro', async () => {
    const usuarioEv = userEvent.setup();
    servidor.use(
      http.get('/api/v1/versiones-programacion', () =>
        HttpResponse.json({ elementos: [VERSION], total: 1, pagina: 1, tamano: 25 })
      ),
      http.get('/api/v1/versiones-programacion/7', () => HttpResponse.json(VERSION))
    );
    renderizarRuta('/nutricion/historiales/versiones', NUTRICION);
    const enlace = await screen.findByRole('link', { name: /Ver versión 2 del/ });
    await usuarioEv.click(enlace);
    expect(await screen.findByText('Se cargó la lista de otro día')).toBeTruthy();
    expect(screen.getByTestId('ruta-actual').textContent).toBe(
      '/nutricion/programacion/versiones/7'
    );
    expect(screen.getAllByText('Medicina interna').length).toBeGreaterThan(0);
    expect(screen.getByRole('link', { name: 'Carga 51' }).getAttribute('href')).toBe(
      '/nutricion/cargas/51'
    );
  });

  it('Enfermería no entra a las versiones', async () => {
    renderizarRuta('/enfermeria/programacion/versiones/7', ENFERMERIA);
    expect(await screen.findByText(/No encontrado|no existe/i)).toBeTruthy();
  });
});

describe('Piezas reutilizables para otros paquetes', () => {
  function montar(elemento) {
    servidor.use(http.get('/api/v1/franjas', () => HttpResponse.json(FRANJAS)));
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>{elemento}</MemoryRouter>
      </QueryClientProvider>
    );
  }

  it('ConsultaDietas aplica los filtros fijos del paquete que la monta', async () => {
    const pedidas = [];
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(NUTRICION)),
      http.get('/api/v1/dietas-programadas', ({ request }) => {
        pedidas.push(new URL(request.url));
        return HttpResponse.json({ elementos: [DIETA], total: 1, pagina: 1, tamano: 25 });
      })
    );
    montar(<ConsultaDietas rolBase="nutricion" filtrosFijos={{ seccion_id: 4 }} />);
    expect((await screen.findAllByText('Rosa Elena Pardo')).length).toBeGreaterThan(0);
    expect(pedidas[0].searchParams.get('seccion_id')).toBe('4');
  });

  it('DetalleDieta y FichaPaciente se muestran fuera de sus pantallas', async () => {
    servidor.use(
      http.get('/api/v1/auth/me', () => HttpResponse.json(NUTRICION)),
      http.get('/api/v1/dietas-programadas/31', () => HttpResponse.json(DIETA)),
      http.get('/api/v1/pacientes/11', () => HttpResponse.json(FICHA)),
      http.get('/api/v1/pacientes/11/consumos', () =>
        HttpResponse.json({ elementos: [], peticiones: [], total: 0, pagina: 1, tamano: 25 })
      )
    );
    montar(
      <>
        <DetalleDieta dietaId="31" rolBase="nutricion" />
        <FichaPaciente pacienteId="11" rolBase="nutricion" />
      </>
    );
    expect((await screen.findAllByText('Alérgica al maní')).length).toBeGreaterThan(0);
    expect(await screen.findByRole('heading', { name: 'Rosa Elena Pardo' })).toBeTruthy();
  });
});

describe('Accesibilidad de las pantallas nuevas en escritorio y celular', () => {
  const casos = [
    ['Detalle de la dieta', '/nutricion/dietas/31', NUTRICION_CANCELA, 'Alérgica al maní'],
    ['Ficha del paciente', '/nutricion/pacientes/11', NUTRICION, 'Historial de consumo'],
    [
      'Equivalencias de textos',
      '/nutricion/configuracion/equivalencias',
      NUTRICION_LIDER,
      'Nueva equivalencia',
    ],
    ['Prioridad', '/nutricion/configuracion/prioridad', NUTRICION_LIDER, 'Criterios en orden'],
    ['Versión publicada', '/nutricion/programacion/versiones/7', NUTRICION, 'Listas incluidas'],
  ];

  for (const ancho of [1440, 390]) {
    for (const [nombre, ruta, usuario, texto] of casos) {
      it(`${nombre} a ${ancho} px`, async () => {
        anchoDePantalla(ancho);
        servidor.use(
          http.get('/api/v1/dietas-programadas/31', () => HttpResponse.json(DIETA)),
          http.get('/api/v1/pacientes/11', () => HttpResponse.json(FICHA)),
          http.get('/api/v1/pacientes/11/consumos', () =>
            HttpResponse.json({
              elementos: [DIETA],
              peticiones: [],
              total: 1,
              pagina: 1,
              tamano: 25,
            })
          ),
          http.get('/api/v1/equivalencias', () =>
            HttpResponse.json({ elementos: [EQUIVALENCIA], total: 1, pagina: 1, tamano: 25 })
          ),
          http.get('/api/v1/criterios-prioridad', () => HttpResponse.json(CRITERIOS)),
          http.get('/api/v1/servicios', () => HttpResponse.json(SERVICIOS)),
          http.get('/api/v1/versiones-programacion/7', () => HttpResponse.json(VERSION))
        );
        const { container } = renderizarRuta(ruta, usuario);
        expect((await screen.findAllByText(texto)).length).toBeGreaterThan(0);
        await waitFor(() => expect(screen.queryByText(/Cargando/)).toBeNull());
        await auditarAxe(container);
      });
    }
  }
});

import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { http, HttpResponse } from 'msw';
import axe from 'axe-core';
import { servidor } from '../../../pruebas/servidor.js';
import { USUARIOS_SEMILLA } from '../../../pruebas/manejadores.js';
import { ProveedorDialogos, ProveedorNotificaciones } from '../../../components/ui/index.js';
import { RutasSgda } from '../../../rutas/RutasSgda.jsx';
import { deducirMesDesdeNombreArchivo } from '../mesArchivo.js';
import { crearManejadoresConvenios } from '../simulacion.js';

async function auditarAxe(contenedor) {
  const resultado = await axe.run(contenedor, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] },
    rules: { 'color-contrast': { enabled: false } },
  });
  expect(resultado.violations).toEqual([]);
}

function renderizarRuta(rutaInicial) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter([{ path: '*', element: <RutasSgda /> }], {
    initialEntries: [rutaInicial],
  });
  return render(
    <QueryClientProvider client={qc}>
      <ProveedorNotificaciones>
        <ProveedorDialogos>
          <RouterProvider router={router} />
        </ProveedorDialogos>
      </ProveedorNotificaciones>
    </QueryClientProvider>
  );
}

const DOCENCIA_GENERAL = {
  ...USUARIOS_SEMILLA.docencia,
  es_lider: false,
  rol: 'Docencia',
  rol_base: 'docencia',
  permisos: ['convenios.cargar'],
};

const DOCENCIA_LIDER = {
  ...USUARIOS_SEMILLA.docencia,
  es_lider: true,
  rol: 'Docencia · líder',
  rol_base: 'docencia',
  permisos: ['convenios.cargar', 'convenios.editar', 'festivos.editar'],
};

function configurarUsuario(usuario, extra = []) {
  servidor.use(
    http.get('/api/v1/auth/me', () => HttpResponse.json(usuario)),
    http.get('/api/v1/panel', () => HttpResponse.json({ bloques: [] })),
    http.get('/api/v1/notificaciones', () =>
      HttpResponse.json({ marca: '2026-12-06T12:00:00Z', elementos: [] })
    ),
    ...crearManejadoresConvenios(),
    ...extra
  );
}

describe('P6 T6 · Cargar Excel de convenios, Calendario de festivos e Historial', () => {
  it('test_s04_deducir_mes_desde_nombre_archivo sugiere AAAA-MM desde nombre real', () => {
    expect(
      deducirMesDesdeNombreArchivo('Listado de Alimentación JUNIO 2026 (Actualizado 30052026).xlsx')
    ).toBe('2026-06');
    expect(deducirMesDesdeNombreArchivo('Novedad 1 Alimentación Marzo 2026.xlsx')).toBe('2026-03');
    expect(deducirMesDesdeNombreArchivo('convenios-2026-11.xlsx')).toBe('2026-11');
    expect(deducirMesDesdeNombreArchivo('convenios_06-2026.xlsx')).toBe('2026-06');
    expect(deducirMesDesdeNombreArchivo('reporte_2026-05-30.xlsx')).toBe('');
    expect(deducirMesDesdeNombreArchivo('sin_fecha.xlsx')).toBe('');
  });

  it('CargarExcelConveniosPage prellena mes (S-04) y alerta a_terminar en modo reemplazar', async () => {
    const usuario = userEvent.setup();
    configurarUsuario(DOCENCIA_GENERAL, [
      http.post('/api/v1/cargas', () =>
        HttpResponse.json(
          {
            recurso: '/api/v1/cargas/77',
            trabajo: { id: 901, estado: 'pendiente' },
          },
          { status: 202 }
        )
      ),
      http.get('/api/v1/trabajos/901', () =>
        HttpResponse.json({ id: 901, estado: 'terminado', progreso: 100 })
      ),
      http.get('/api/v1/cargas/77', () =>
        HttpResponse.json({
          id: 77,
          tipo: 'convenios',
          estado: 'lista',
          cargada_en: '2026-12-06T14:00:00Z',
          cargada_por: { id: 6, nombre: 'Carlos Méndez' },
          archivo: { id: 1, nombre: 'Listado de Alimentación JUNIO 2026.xlsx', tamano: 2048 },
          campos: { mes: '2026-06', modo: 'reemplazar' },
          filas_leidas: 2,
          filas_validas: 2,
          filas_con_error: 0,
          filas_novedad: 0,
          resumen: { nuevos: 0, modificados: 1, sin_cambios: 1, a_terminar: 3 },
        })
      ),
      http.get('/api/v1/cargas/77/observaciones', () =>
        HttpResponse.json({ elementos: [], total: 0, pagina: 1, tamano: 25 })
      ),
    ]);

    const { container } = renderizarRuta('/docencia/convenios/cargar');

    expect(
      await screen.findByRole('heading', { name: 'Cargar Excel de convenios' })
    ).toBeInTheDocument();

    const inputArchivo = container.querySelector('input[type="file"]');
    const archivo = new File(['contenido'], 'Listado de Alimentación JUNIO 2026.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    });
    await usuario.upload(inputArchivo, archivo);

    // S-04: Mes sugerido automáticamente desde el nombre del archivo
    const inputMes = screen.getByLabelText('Mes');
    expect(inputMes).toHaveValue('2026-06');

    // Cambiar modo a reemplazar y subir
    await usuario.selectOptions(screen.getByLabelText('Modo'), 'reemplazar');
    await auditarAxe(container);
    await usuario.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    // Al terminar validación, muestra alerta de convenios que pasarán a terminado
    expect(
      await screen.findByText(/3 convenio\(s\) vigente\(s\) del mes que no aparecen/i)
    ).toBeInTheDocument();
  }, 15000);

  it('CalendarioFestivosPage permite al líder agregar y deshabilitar festivos con motivo', async () => {
    const usuario = userEvent.setup();
    configurarUsuario(DOCENCIA_LIDER);
    const { container } = renderizarRuta('/docencia/festivos');

    expect((await screen.findAllByText('Inmaculada Concepción')).length).toBeGreaterThan(0);
    await auditarAxe(container);

    // Agregar nuevo festivo
    await usuario.click(screen.getByRole('button', { name: 'Agregar festivo' }));
    await usuario.clear(screen.getByLabelText('Fecha'));
    await usuario.type(screen.getByLabelText('Fecha'), '2026-07-20');
    await usuario.type(screen.getByLabelText('Nombre del festivo'), 'Día de la Independencia');
    await usuario.type(screen.getByLabelText('Motivo'), 'Festivo oficial 2026');
    await usuario.click(screen.getByRole('button', { name: 'Guardar festivo' }));

    expect(await screen.findByText('Festivo guardado')).toBeInTheDocument();

    // Deshabilitar festivo sin DELETE (D3)
    const botonesDeshab = screen.getAllByRole('button', { name: 'Deshabilitar' });
    await usuario.click(botonesDeshab[0]);
    const campoMotivo = await screen.findByLabelText('Motivo');
    await usuario.type(campoMotivo, 'Fecha ingresada por error');
    await usuario.click(screen.getByRole('button', { name: 'Sí, deshabilitar' }));

    expect(await screen.findByText('Festivo deshabilitado')).toBeInTheDocument();
  }, 15000);

  it('CalendarioFestivosPage permite lectura a Docencia general sin botones de edición', async () => {
    configurarUsuario(DOCENCIA_GENERAL);
    const { container } = renderizarRuta('/docencia/festivos');

    expect((await screen.findAllByText('Inmaculada Concepción')).length).toBeGreaterThan(0);
    expect(screen.queryByRole('button', { name: 'Agregar festivo' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Editar nombre' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Deshabilitar' })).not.toBeInTheDocument();
    await auditarAxe(container);
  });

  it('CalendarioFestivosPage muestra error 409 de festivo en uso dentro del diálogo', async () => {
    const usuario = userEvent.setup();
    configurarUsuario(DOCENCIA_LIDER);
    servidor.use(
      http.post('/api/v1/festivos/:fecha/deshabilitar', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'operacion_no_permitida',
              mensaje: 'No se puede deshabilitar el festivo: está usado en 2 convenio(s).',
            },
          },
          { status: 409 }
        )
      )
    );

    renderizarRuta('/docencia/festivos');
    const botonesDeshab = await screen.findAllByRole('button', { name: 'Deshabilitar' });
    await usuario.click(botonesDeshab[0]);
    await usuario.type(await screen.findByLabelText('Motivo'), 'Intento sobre festivo en uso');
    await usuario.click(screen.getByRole('button', { name: 'Sí, deshabilitar' }));

    expect(
      await screen.findByText('No se puede deshabilitar el festivo: está usado en 2 convenio(s).')
    ).toBeInTheDocument();
  }, 15000);

  it('CargarExcelConveniosPage invalida convenios y servicios-medicos al aplicar carga', async () => {
    const usuario = userEvent.setup();
    let consultasConvenios = 0;
    let consultasServicios = 0;
    let aplicada = false;

    configurarUsuario(DOCENCIA_GENERAL);
    servidor.use(
      http.get('/api/v1/convenios', () => {
        consultasConvenios += 1;
        return HttpResponse.json({ elementos: [], total: 0, pagina: 1, tamano: 50 });
      }),
      http.get('/api/v1/servicios-medicos', () => {
        consultasServicios += 1;
        return HttpResponse.json({ elementos: [] });
      }),
      http.post('/api/v1/cargas', () =>
        HttpResponse.json(
          { recurso: '/api/v1/cargas/88', trabajo: { id: 902, estado: 'pendiente' } },
          { status: 202 }
        )
      ),
      http.get('/api/v1/trabajos/902', () =>
        HttpResponse.json({ id: 902, estado: 'terminado', progreso: 100 })
      ),
      http.get('/api/v1/cargas/88', () =>
        HttpResponse.json({
          id: 88,
          tipo: 'convenios',
          estado: aplicada ? 'incluida' : 'lista',
          cargada_en: '2026-12-06T14:00:00Z',
          cargada_por: { id: 6, nombre: 'Carlos Méndez' },
          archivo: { id: 1, nombre: 'Novedad JUNIO 2026.xlsx', tamano: 1024 },
          campos: { mes: '2026-06', modo: 'novedades' },
          filas_leidas: 1,
          filas_validas: 1,
          filas_con_error: 0,
          filas_novedad: 0,
          resumen: { nuevos: 1, modificados: 0, sin_cambios: 0, a_terminar: 0 },
        })
      ),
      http.get('/api/v1/cargas/88/observaciones', () =>
        HttpResponse.json({ elementos: [], total: 0, pagina: 1, tamano: 25 })
      ),
      http.post('/api/v1/cargas/88/aplicar', () => {
        aplicada = true;
        return HttpResponse.json(
          { recurso: '/api/v1/cargas/88', trabajo: { id: 903, estado: 'pendiente' } },
          { status: 202 }
        );
      }),
      http.get('/api/v1/trabajos/903', () =>
        HttpResponse.json({ id: 903, estado: 'terminado', progreso: 100 })
      )
    );

    const { container } = renderizarRuta('/docencia/convenios/cargar');
    expect(
      await screen.findByRole('heading', { name: 'Cargar Excel de convenios' })
    ).toBeInTheDocument();

    const inputArchivo = container.querySelector('input[type="file"]');
    const archivo = new File(['contenido'], 'Novedad JUNIO 2026.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    });
    await usuario.upload(inputArchivo, archivo);
    await usuario.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    const btnAplicar = await screen.findByRole('button', { name: /aplicar/i });
    await usuario.click(btnAplicar);
    const btnConfirmar = await screen.findByRole('button', { name: /sí, aplicar/i });
    await usuario.click(btnConfirmar);

    expect(
      await screen.findByRole('heading', { name: 'Convenios del mes' })
    ).toBeInTheDocument();
    expect(consultasConvenios).toBeGreaterThan(0);
    expect(consultasServicios).toBeGreaterThan(0);
  }, 15000);

  it('HistorialConveniosPage muestra cambios filtrables con etiquetas legibles y enlace al detalle', async () => {
    configurarUsuario(DOCENCIA_GENERAL);
    const { container } = renderizarRuta('/docencia/historiales/convenios');

    expect((await screen.findAllByText('CARLOS ALBERTO GÓMEZ')).length).toBeGreaterThan(0);
    expect(screen.getAllByText('Excel').length).toBeGreaterThan(0);
    expect(screen.getAllByRole('link', { name: 'Ver detalle' }).length).toBeGreaterThan(0);
    await auditarAxe(container);
  });
});

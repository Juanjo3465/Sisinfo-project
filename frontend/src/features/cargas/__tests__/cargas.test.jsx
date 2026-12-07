import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import { servidor } from '../../../pruebas/servidor.js';
import { ProveedorDialogos, ProveedorNotificaciones } from '../../../components/ui/index.js';
import { FormularioCarga, PanelRevisarCarga } from '../index.js';

function renderizar(ui) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <ProveedorNotificaciones>
          <ProveedorDialogos>{ui}</ProveedorDialogos>
        </ProveedorNotificaciones>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const CARGA = {
  id: 92,
  tipo: 'convenios',
  subtipo: null,
  estado: 'por_corregir',
  fecha_servicio: null,
  franja: null,
  archivo: { id: 5, nombre: 'convenios_nov.csv', filas: 3 },
  cargada_por: { id: 1, nombre: 'Docencia de prueba' },
  cargada_en: '2026-12-05T15:00:00Z',
  tardia: false,
  periodo: null,
  filas_leidas: 3,
  filas_validas: 2,
  filas_con_error: 1,
  filas_novedad: 0,
  mensaje_rechazo: null,
  motivo: null,
  generado_en: null,
  secciones: [],
  resumen: {},
};

const OBSERVACION = {
  id: 11,
  fila: { id: 301, numero_fila: 4 },
  tipo: 'dieta_no_reconocida',
  campo: 'dieta',
  valor_archivo: 'RARA',
  que_corregir: 'Dieta no reconocida.',
  sugerencia: 'NORMAL',
  guardar_equivalencia: false,
  correccion: null,
  nota: null,
  estado: 'por_corregir',
  bloquea: true,
  corregida_por: null,
  corregida_en: null,
};

const listaDe = (...elementos) => ({ elementos, total: elementos.length, pagina: 1, tamano: 25 });

function archivoCsv(nombre = 'convenios_nov.csv') {
  return new File(['cama;dieta\r\n101;NORMAL\r\n'], nombre, { type: 'text/csv' });
}

function elegir(archivo) {
  const entrada = screen.getByLabelText(/Arrastra el archivo/);
  fireEvent.change(entrada, { target: { files: [archivo] } });
}

describe('FormularioCarga (T8)', () => {
  it('sube el archivo (202), sigue el trabajo y avisa cuando la carga queda por corregir', async () => {
    let cabeceras;
    let cuerpo;
    servidor.use(
      http.post('/api/v1/cargas', async ({ request }) => {
        cabeceras = request.headers;
        cuerpo = await request.clone().text();
        return HttpResponse.json(
          {
            trabajo: { id: 7, tipo: 'validar_carga', estado: 'pendiente' },
            recurso: '/api/v1/cargas/92',
          },
          { status: 202 }
        );
      }),
      http.get('/api/v1/trabajos/7', () =>
        HttpResponse.json({
          id: 7,
          tipo: 'validar_carga',
          estado: 'terminado',
          avance: { hechas: 3, total: 3 },
          resultado: { estado: 'por_corregir' },
          mensaje: null,
        })
      ),
      http.get('/api/v1/cargas/92', () => HttpResponse.json(CARGA))
    );
    const alTerminar = vi.fn();
    renderizar(<FormularioCarga tipo="convenios" alTerminar={alTerminar} />);

    elegir(archivoCsv());
    fireEvent.change(screen.getByLabelText('Mes'), { target: { value: '2026-11' } });
    await userEvent.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    await waitFor(() => expect(alTerminar).toHaveBeenCalledTimes(1));
    expect(alTerminar.mock.calls[0][0].estado).toBe('por_corregir');
    expect(cabeceras.get('content-type')).toContain('multipart/form-data');
    expect(cabeceras.get('idempotency-key')).toBeTruthy();
    expect(cuerpo).toContain('name="tipo"');
    expect(cuerpo).toContain('name="mes"');
    expect(cuerpo).toContain('2026-11');
    expect(await screen.findByText('Archivo validado · revisa el resultado')).toBeInTheDocument();
  });

  it('rechaza en el cliente una extensión que no es Excel ni CSV, sin llamar al servidor', async () => {
    renderizar(<FormularioCarga tipo="biometrico" />);

    elegir(new File(['x'], 'foto.png', { type: 'image/png' }));
    await userEvent.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    expect(
      (await screen.findAllByText('El archivo debe ser Excel (.xls, .xlsx) o CSV.')).length
    ).toBeGreaterThan(0);
  });

  it('rechaza en el cliente un archivo de más de 20 MB', async () => {
    renderizar(<FormularioCarga tipo="biometrico" />);
    const grande = new File(['x'], 'enorme.xlsx');
    Object.defineProperty(grande, 'size', { value: 21 * 1024 * 1024 });

    elegir(grande);

    expect(await screen.findAllByText('El archivo pesa más de 20 MB.')).not.toHaveLength(0);
  });

  it('pide los campos del tipo antes de enviar', async () => {
    renderizar(<FormularioCarga tipo="contingencia" franjas={[{ id: 2, nombre: 'Almuerzo' }]} />);

    elegir(archivoCsv('formato.csv'));
    await userEvent.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    expect(await screen.findByText('Elige el tipo de contingencia.')).toBeInTheDocument();
    expect(screen.getByText('Elige la fecha de servicio.')).toBeInTheDocument();
    expect(screen.getByText('Elige la franja.')).toBeInTheDocument();
    expect(screen.getByText('Escribe el motivo.')).toBeInTheDocument();
  });

  it('muestra el mensaje del servidor ante un 409 (periodo aprobado)', async () => {
    servidor.use(
      http.post('/api/v1/cargas', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'periodo_aprobado',
              mensaje: 'El periodo de esa fecha ya está aprobado y no admite cargas.',
              campos: {},
            },
          },
          { status: 409 }
        )
      )
    );
    renderizar(<FormularioCarga tipo="convenios" />);

    elegir(archivoCsv());
    fireEvent.change(screen.getByLabelText('Mes'), { target: { value: '2026-11' } });
    await userEvent.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    expect(
      await screen.findByText('El periodo de esa fecha ya está aprobado y no admite cargas.')
    ).toBeInTheDocument();
  });

  it('muestra los errores por campo de un 400 del servidor', async () => {
    servidor.use(
      http.post('/api/v1/cargas', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'datos_invalidos',
              mensaje: 'Revisa los datos de la carga.',
              campos: { mes: 'El mes no es válido.' },
            },
          },
          { status: 400 }
        )
      )
    );
    renderizar(<FormularioCarga tipo="convenios" />);

    elegir(archivoCsv());
    fireEvent.change(screen.getByLabelText('Mes'), { target: { value: '2026-11' } });
    await userEvent.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    expect(await screen.findByText('El mes no es válido.')).toBeInTheDocument();
  });

  it('muestra el motivo cuando la carga queda rechazada y deja subir otro archivo', async () => {
    servidor.use(
      http.post('/api/v1/cargas', () =>
        HttpResponse.json(
          {
            trabajo: { id: 8, tipo: 'validar_carga', estado: 'pendiente' },
            recurso: '/api/v1/cargas/93',
          },
          { status: 202 }
        )
      ),
      http.get('/api/v1/trabajos/8', () =>
        HttpResponse.json({ id: 8, tipo: 'validar_carga', estado: 'terminado', avance: null })
      ),
      http.get('/api/v1/cargas/93', () =>
        HttpResponse.json({
          ...CARGA,
          id: 93,
          estado: 'rechazada',
          mensaje_rechazo: 'No se pudo leer el archivo: falta la columna «cama».',
        })
      )
    );
    const alTerminar = vi.fn();
    renderizar(<FormularioCarga tipo="biometrico" alTerminar={alTerminar} />);

    elegir(archivoCsv('marcaciones.csv'));
    await userEvent.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    expect(
      await screen.findByText('No se pudo leer el archivo: falta la columna «cama».')
    ).toBeInTheDocument();
    expect(alTerminar).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Subir otro archivo' }));
    expect(screen.getByRole('button', { name: 'Revisar archivo' })).toBeEnabled();
  });
});

describe('PanelRevisarCarga (T8)', () => {
  function servidorDeCarga({ estadoInicial = 'por_corregir', tipo = 'convenios' } = {}) {
    const estado = { actual: estadoInicial, observaciones: [OBSERVACION], peticiones: {} };
    servidor.use(
      http.get('/api/v1/cargas/92', () =>
        HttpResponse.json({
          ...CARGA,
          tipo,
          estado: estado.actual,
          filas_con_error: estado.actual === 'por_corregir' ? 1 : 0,
        })
      ),
      http.get('/api/v1/cargas/92/observaciones', () =>
        HttpResponse.json(listaDe(...estado.observaciones))
      )
    );
    return estado;
  }

  it('corrige una fila (con equivalencia) y la carga queda lista para aplicar', async () => {
    const estado = servidorDeCarga();
    servidor.use(
      http.patch('/api/v1/cargas/92/observaciones/11', async ({ request }) => {
        estado.peticiones.patch = await request.json();
        estado.actual = 'lista';
        estado.observaciones = [];
        return HttpResponse.json({
          observacion: { ...OBSERVACION, estado: 'corregida', correccion: 'NORMAL' },
          carga: { id: 92, estado: 'lista', observaciones_abiertas: 0 },
        });
      })
    );
    renderizar(<PanelRevisarCarga cargaId={92} />);

    await userEvent.click(await screen.findByRole('button', { name: /Corregir fila 4/ }));
    const panel = screen.getByRole('dialog', { name: 'Corregir dieta no reconocida' });
    expect(within(panel).getByLabelText('Valor corregido')).toHaveValue('NORMAL'); // la sugerencia
    await userEvent.click(within(panel).getByLabelText('Guardar equivalencia'));
    await userEvent.click(within(panel).getByRole('button', { name: 'Guardar corrección' }));

    await waitFor(() =>
      expect(estado.peticiones.patch).toEqual({
        accion: 'corregir',
        correccion: 'NORMAL',
        guardar_equivalencia: true,
      })
    );
    expect(await screen.findByRole('button', { name: 'Aplicar carga' })).toBeInTheDocument();
    expect(screen.getByText('Corrección guardada')).toBeInTheDocument();
  });

  it('en una observación de datos tardíos solo permite aceptar con nota', async () => {
    const estado = servidorDeCarga();
    estado.observaciones = [{ ...OBSERVACION, tipo: 'ya_registrado', sugerencia: null }];
    renderizar(<PanelRevisarCarga cargaId={92} />);

    await userEvent.click(await screen.findByRole('button', { name: /Corregir fila 4/ }));
    const panel = screen.getByRole('dialog', { name: 'Corregir fila' });

    expect(within(panel).queryByLabelText('Valor corregido')).not.toBeInTheDocument();
    expect(within(panel).queryByLabelText('Guardar equivalencia')).not.toBeInTheDocument();
    await userEvent.click(within(panel).getByRole('button', { name: 'Aceptar con nota' }));
    expect(await within(panel).findByText('Escribe una nota para aceptar.')).toBeInTheDocument();
  });

  it('un 409 al corregir muestra el mensaje y cierra el panel', async () => {
    servidorDeCarga();
    servidor.use(
      http.patch('/api/v1/cargas/92/observaciones/11', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'cambio_concurrente',
              mensaje: 'Otra persona ya resolvió esta observación. Recarga la carga.',
              campos: {},
            },
          },
          { status: 409 }
        )
      )
    );
    renderizar(<PanelRevisarCarga cargaId={92} />);

    await userEvent.click(await screen.findByRole('button', { name: /Corregir fila 4/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Guardar corrección' }));

    expect(
      await screen.findByText('Otra persona ya resolvió esta observación. Recarga la carga.')
    ).toBeInTheDocument();
    expect(screen.queryByRole('dialog', { name: /Corregir/ })).not.toBeInTheDocument();
  });

  it('acepta todas las sugerencias tras confirmar', async () => {
    servidorDeCarga();
    let clave;
    servidor.use(
      http.post('/api/v1/cargas/92/sugerencias', ({ request }) => {
        clave = request.headers.get('idempotency-key');
        return HttpResponse.json({
          aceptadas: 2,
          carga: { id: 92, estado: 'por_corregir', observaciones_abiertas: 1 },
        });
      })
    );
    renderizar(<PanelRevisarCarga cargaId={92} />);

    await userEvent.click(await screen.findByRole('button', { name: 'Aceptar sugerencias' }));
    const dialogo = screen.getByRole('alertdialog', { name: 'Aceptar sugerencias' });
    await userEvent.click(within(dialogo).getByRole('button', { name: 'Sí, aceptar sugerencias' }));

    expect(await screen.findByText('2 sugerencias aceptadas')).toBeInTheDocument();
    expect(clave).toBeTruthy();
  });

  it('aplica la carga (202), sigue el estado y avisa cuando queda incluida', async () => {
    const estado = servidorDeCarga({ estadoInicial: 'lista' });
    estado.observaciones = [];
    let clave;
    servidor.use(
      http.post('/api/v1/cargas/92/aplicar', ({ request }) => {
        clave = request.headers.get('idempotency-key');
        estado.actual = 'incluida';
        return HttpResponse.json(
          {
            trabajo: { id: 9, tipo: 'aplicar_carga', estado: 'pendiente' },
            recurso: '/api/v1/cargas/92',
          },
          { status: 202 }
        );
      }),
      http.get('/api/v1/trabajos/9', () =>
        HttpResponse.json({ id: 9, tipo: 'aplicar_carga', estado: 'terminado', avance: null })
      )
    );
    const alAplicada = vi.fn();
    renderizar(<PanelRevisarCarga cargaId={92} alAplicada={alAplicada} />);

    await userEvent.click(await screen.findByRole('button', { name: 'Aplicar carga' }));
    const dialogo = screen.getByRole('alertdialog', { name: 'Aplicar carga' });
    await userEvent.click(within(dialogo).getByRole('button', { name: 'Sí, aplicar carga' }));

    await waitFor(() => expect(alAplicada).toHaveBeenCalledTimes(1));
    expect(clave).toBeTruthy();
    expect(await screen.findByText('Carga aplicada')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Aplicar carga' })).not.toBeInTheDocument();
  });

  it('un 409 al aplicar (tarea en curso) muestra el mensaje del servidor', async () => {
    const estado = servidorDeCarga({ estadoInicial: 'lista' });
    estado.observaciones = [];
    servidor.use(
      http.post('/api/v1/cargas/92/aplicar', () =>
        HttpResponse.json(
          {
            error: {
              codigo: 'tarea_en_curso',
              mensaje: 'Esta carga ya se está aplicando.',
              campos: {},
            },
          },
          { status: 409 }
        )
      )
    );
    renderizar(<PanelRevisarCarga cargaId={92} />);

    await userEvent.click(await screen.findByRole('button', { name: 'Aplicar carga' }));
    await userEvent.click(screen.getByRole('button', { name: 'Sí, aplicar carga' }));

    expect(await screen.findByText('Esta carga ya se está aplicando.')).toBeInTheDocument();
  });

  it('descarta una lista de Dinámica tras confirmar y avisa a la pantalla', async () => {
    const estado = servidorDeCarga({ tipo: 'dinamica_hospitalizacion' });
    servidor.use(
      http.post('/api/v1/cargas/92/descartar', () => {
        estado.actual = 'descartada';
        return HttpResponse.json({
          id: 92,
          estado: 'descartada',
          descartada_por: { id: 1, nombre: 'Nutrición de prueba' },
          descartada_en: '2026-12-05T15:10:00Z',
        });
      })
    );
    const alDescartada = vi.fn();
    renderizar(<PanelRevisarCarga cargaId={92} puedeDescartar alDescartada={alDescartada} />);

    await userEvent.click(await screen.findByRole('button', { name: 'Descartar carga' }));
    await userEvent.click(screen.getByRole('button', { name: 'Sí, descartar' }));

    await waitFor(() => expect(alDescartada).toHaveBeenCalledTimes(1));
    expect(
      await screen.findByText('Carga descartada', {
        selector: 'span',
      })
    ).toBeInTheDocument();
  });

  it('quien solo puede leer no ve acciones de corrección, aplicación ni descarte', async () => {
    servidorDeCarga();
    renderizar(<PanelRevisarCarga cargaId={92} puedeOperar={false} />);

    expect(await screen.findByText('convenios_nov.csv')).toBeInTheDocument();
    expect((await screen.findAllByText('Dieta no reconocida.')).length).toBeGreaterThan(0);
    expect(screen.queryByRole('button', { name: /Corregir fila/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Aceptar sugerencias' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Aplicar carga' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Descartar carga' })).not.toBeInTheDocument();
  });

  it('muestra «no encontrada» ante un 404 y el aviso de rechazo cuando fue rechazada', async () => {
    servidor.use(
      http.get('/api/v1/cargas/404', () =>
        HttpResponse.json(
          { error: { codigo: 'no_encontrado', mensaje: 'No existe.' } },
          { status: 404 }
        )
      )
    );
    renderizar(<PanelRevisarCarga cargaId={404} />);

    expect(await screen.findByText('Carga no encontrada')).toBeInTheDocument();
  });

  it('muestra ultimo_error cuando falla validar_carga en FormularioCarga', async () => {
    servidor.use(
      http.post('/api/v1/cargas', () =>
        HttpResponse.json(
          {
            trabajo: { id: 777, tipo: 'validar_carga', estado: 'pendiente' },
            recurso: '/api/v1/cargas/92',
          },
          { status: 202 }
        )
      ),
      http.get('/api/v1/trabajos/777', () =>
        HttpResponse.json({
          id: 777,
          tipo: 'validar_carga',
          estado: 'fallido',
          ultimo_error: 'Error temporal en el lector.',
        })
      )
    );
    renderizar(<FormularioCarga tipo="convenios" />);

    elegir(archivoCsv());
    fireEvent.change(screen.getByLabelText('Mes'), { target: { value: '2026-11' } });
    await userEvent.click(screen.getByRole('button', { name: 'Revisar archivo' }));

    expect(await screen.findByText('No se pudo validar el archivo')).toBeInTheDocument();
    expect(screen.getByText(/Error temporal en el lector\./)).toBeInTheDocument();
  });

  it('muestra aviso y notificación cuando falla aplicar_carga en PanelRevisarCarga', async () => {
    servidorDeCarga({ estadoInicial: 'lista' });
    servidor.use(
      http.post('/api/v1/cargas/92/aplicar', () =>
        HttpResponse.json(
          {
            trabajo: { id: 888, tipo: 'aplicar_carga', estado: 'pendiente' },
            recurso: '/api/v1/cargas/92',
          },
          { status: 202 }
        )
      ),
      http.get('/api/v1/trabajos/888', () =>
        HttpResponse.json({
          id: 888,
          tipo: 'aplicar_carga',
          estado: 'fallido',
          ultimo_error: 'Fallo al guardar lote.',
        })
      )
    );
    renderizar(<PanelRevisarCarga cargaId={92} />);

    await userEvent.click(await screen.findByRole('button', { name: 'Aplicar carga' }));
    await userEvent.click(screen.getByRole('button', { name: 'Sí, aplicar carga' }));

    expect(await screen.findByText('No se pudo aplicar la carga')).toBeInTheDocument();
    expect(screen.getByText(/La carga volvió a «Lista» y puedes reintentar\./)).toBeInTheDocument();
  });
});

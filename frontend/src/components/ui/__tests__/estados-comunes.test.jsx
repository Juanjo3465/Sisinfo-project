import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {
  ActualizadoA,
  AvisoSinPermiso,
  Cargando,
  ErrorDeCarga,
  PeriodoAprobado,
  Vacio,
  useEstadoDeConsulta,
} from '../index.js';

function DemoEstado({ consulta, opciones }) {
  const estado = useEstadoDeConsulta(consulta, opciones);
  if (!estado.listo) return estado.elemento;
  return <p>Datos listos</p>;
}

describe('Estados comunes (T9)', () => {
  it('renderiza Cargando, Vacio, ErrorDeCarga, AvisoSinPermiso, PeriodoAprobado y ActualizadoA', async () => {
    const usuario = userEvent.setup();
    const alReintentar = vi.fn();

    render(
      <>
        <Cargando />
        <Vacio titulo="Sin dietas" detalle="No hay dietas hoy." />
        <ErrorDeCarga hora="2026-11-08T17:41:00Z" alReintentar={alReintentar} />
        <AvisoSinPermiso />
        <PeriodoAprobado />
        <ActualizadoA fecha="2026-11-08T17:41:00Z" />
      </>
    );

    expect(screen.getByText('Cargando información…')).toBeInTheDocument();
    expect(screen.getByText('Sin dietas')).toBeInTheDocument();
    expect(screen.getByText('No se pudo cargar la información (12:41)')).toBeInTheDocument();
    expect(screen.getByText('Periodo aprobado: los cambios van como ajuste')).toBeInTheDocument();
    expect(screen.getByText('Actualizado a las 12:41')).toBeInTheDocument();

    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }));
    expect(alReintentar).toHaveBeenCalledTimes(1);
  });

  it('useEstadoDeConsulta maneja pendiente, 403, 404, 500 con refetch, array/paginado vacío y accionVacio', async () => {
    const usuario = userEvent.setup();
    const refetch = vi.fn();
    const alCrear = vi.fn();

    const { rerender } = render(<DemoEstado consulta={{ isPending: true }} />);
    expect(screen.getByText('Cargando información…')).toBeInTheDocument();

    rerender(<DemoEstado consulta={{ isPending: false, isError: true, error: { estado: 403 } }} />);
    expect(screen.getByText('No tienes permiso para ver esta información')).toBeInTheDocument();

    rerender(<DemoEstado consulta={{ isPending: false, isError: true, error: { estado: 404 } }} />);
    expect(screen.getByText('No encontrado')).toBeInTheDocument();

    rerender(
      <DemoEstado consulta={{ isPending: false, isError: true, error: { estado: 500 }, refetch }} />
    );
    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }));
    expect(refetch).toHaveBeenCalledTimes(1);

    rerender(
      <DemoEstado
        consulta={{ isPending: false, isError: false, data: { elementos: [], total: 0 } }}
        opciones={{ accionVacio: { texto: 'Crear primero', alHacerClic: alCrear } }}
      />
    );
    expect(screen.getByText('Sin registros')).toBeInTheDocument();
    await usuario.click(screen.getByRole('button', { name: 'Crear primero' }));
    expect(alCrear).toHaveBeenCalledTimes(1);

    rerender(<DemoEstado consulta={{ isPending: false, isError: false, data: [{ id: 1 }] }} />);
    expect(screen.getByText('Datos listos')).toBeInTheDocument();
  });
});

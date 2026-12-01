import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, useNavigate } from 'react-router';
import {
  ProveedorDialogos,
  ProveedorNotificaciones,
  useDialogos,
  useNotificaciones,
  useResaltarAlVolver,
} from '../index.js';

function DemoNotificaciones({ alDeshacer = () => {} }) {
  const { notificar, notificarDescarga } = useNotificaciones();
  return (
    <div>
      <button type="button" onClick={() => notificar({ mensaje: 'Guardado' })}>
        Normal
      </button>
      <button
        type="button"
        onClick={() => notificar({ mensaje: 'Cancelada', deshacer: true, alHacer: alDeshacer })}
      >
        Lanzar deshacer
      </button>
      <button
        type="button"
        onClick={() => notificar({ mensaje: 'Falló', esError: true, alHacer: () => {} })}
      >
        Error
      </button>
      <button type="button" onClick={notificarDescarga}>
        Descarga
      </button>
    </div>
  );
}

function DemoDialogos({ alResponder }) {
  const { confirmar } = useDialogos();
  return (
    <button
      type="button"
      onClick={async () => {
        const ok1 = confirmar({ titulo: 'Diálogo 1', mensaje: 'Primero' });
        const ok2 = confirmar({ titulo: 'Diálogo 2', mensaje: 'Segundo' });
        alResponder(await Promise.all([ok1, ok2]));
      }}
    >
      Abrir cola
    </button>
  );
}

function DemoResaltar() {
  const navegar = useNavigate();
  const { esResaltado } = useResaltarAlVolver(undefined, 1000);
  return (
    <div>
      <span>{esResaltado('row-1') ? 'Resaltado' : 'Normal'}</span>
      <button type="button" onClick={() => navegar('/lista', { state: { resaltadoId: 'row-1' } })}>
        Volver con row-1
      </button>
    </div>
  );
}

describe('Proveedores de notificaciones, diálogos y useResaltarAlVolver (T7)', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('cierra notificaciones normales a 2,5 s, con Deshacer a 5 s y nunca las de error', () => {
    vi.useFakeTimers();
    render(
      <ProveedorNotificaciones>
        <DemoNotificaciones />
      </ProveedorNotificaciones>
    );

    fireEvent.click(screen.getByRole('button', { name: 'Normal' }));
    expect(screen.getByRole('status')).toHaveTextContent('Guardado');
    act(() => vi.advanceTimersByTime(2500));
    expect(screen.queryByRole('status')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Lanzar deshacer' }));
    expect(screen.getByRole('status')).toHaveTextContent('Cancelada');
    act(() => vi.advanceTimersByTime(2600));
    expect(screen.getByRole('status')).toBeInTheDocument();
    act(() => vi.advanceTimersByTime(2500));
    expect(screen.queryByRole('status')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Error' }));
    act(() => vi.advanceTimersByTime(10000));
    expect(screen.getByRole('status')).toHaveTextContent('Falló');

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('al pulsar la acción de la notificación ejecuta alHacer y la cierra', () => {
    const alDeshacer = vi.fn();
    render(
      <ProveedorNotificaciones>
        <DemoNotificaciones alDeshacer={alDeshacer} />
      </ProveedorNotificaciones>
    );

    fireEvent.click(screen.getByRole('button', { name: 'Lanzar deshacer' }));
    fireEvent.click(screen.getByRole('button', { name: 'Deshacer' }));
    expect(alDeshacer).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('status')).not.toBeInTheDocument();
  });

  it('ProveedorDialogos encola confirmaciones concurrentes sin colgar promesas', async () => {
    const alResponder = vi.fn();
    render(
      <ProveedorDialogos>
        <DemoDialogos alResponder={alResponder} />
      </ProveedorDialogos>
    );

    const botonAbrir = screen.getByRole('button', { name: 'Abrir cola' });
    botonAbrir.focus();
    fireEvent.click(botonAbrir);

    expect(screen.getByRole('alertdialog', { name: 'Diálogo 1' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Sí, confirmar' }));

    expect(screen.getByRole('alertdialog', { name: 'Diálogo 2' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));

    await act(async () => {});
    expect(alResponder).toHaveBeenCalledWith([true, false]);
  });

  it('useResaltarAlVolver vuelve a resaltar si se regresa dos veces con el mismo id', () => {
    vi.useFakeTimers();
    render(
      <MemoryRouter initialEntries={['/lista']}>
        <DemoResaltar />
      </MemoryRouter>
    );

    expect(screen.getByText('Normal')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Volver con row-1' }));
    expect(screen.getByText('Resaltado')).toBeInTheDocument();

    act(() => vi.advanceTimersByTime(1100));
    expect(screen.getByText('Normal')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Volver con row-1' }));
    expect(screen.getByText('Resaltado')).toBeInTheDocument();
  });
});

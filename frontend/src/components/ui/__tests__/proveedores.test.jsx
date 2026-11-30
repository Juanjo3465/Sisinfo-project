import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import {
  ProveedorDialogos,
  ProveedorNotificaciones,
  useDialogos,
  useNotificaciones,
} from '../index.js';

function DemoNotificaciones() {
  const { notificar, notificarDescarga } = useNotificaciones();
  return (
    <div>
      <button type="button" onClick={() => notificar({ mensaje: 'Guardado' })}>
        Normal
      </button>
      <button
        type="button"
        onClick={() => notificar({ mensaje: 'Cancelada', deshacer: true, alHacer: () => {} })}
      >
        Deshacer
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
        const ok = await confirmar({
          titulo: '¿Confirmar envío?',
          mensaje: 'Se marcarán 12 dietas.',
          textoConfirmar: 'Sí, confirmar envío',
        });
        alResponder(ok);
      }}
    >
      Abrir
    </button>
  );
}

describe('Proveedores de notificaciones y diálogos (T7)', () => {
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

    fireEvent.click(screen.getByRole('button', { name: 'Deshacer' }));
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

  it('ProveedorDialogos resuelve la promesa y devuelve el foco al botón que lo abrió', async () => {
    const alResponder = vi.fn();
    render(
      <ProveedorDialogos>
        <DemoDialogos alResponder={alResponder} />
      </ProveedorDialogos>
    );

    const botonAbrir = screen.getByRole('button', { name: 'Abrir' });
    botonAbrir.focus();
    fireEvent.click(botonAbrir);

    expect(screen.getByRole('alertdialog', { name: '¿Confirmar envío?' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Sí, confirmar envío' }));

    await act(async () => {});
    expect(alResponder).toHaveBeenCalledWith(true);
    expect(botonAbrir).toHaveFocus();
  });
});

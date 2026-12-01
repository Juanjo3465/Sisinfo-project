import { describe, expect, it } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { App } from './App.jsx';

describe('App', () => {
  it('carga la sesión desde /auth/me y redirige a la pantalla de inicio del rol', async () => {
    render(<App />);
    await waitFor(() =>
      expect(screen.getByRole('heading', { name: /Programación de hoy/i })).toBeInTheDocument()
    );
  });
});

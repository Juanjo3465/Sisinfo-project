import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { App } from './App.jsx';

describe('App', () => {
  it('muestra el título inicial del SGDA', () => {
    render(<App />);
    expect(
      screen.getByRole('heading', { name: /SGDA · Sistema de Gestión de Dietas y Alimentación/i })
    ).toBeInTheDocument();
  });
});

import { describe, expect, it } from 'vitest';
import { fechaEnRango } from '../fechas.js';

const DICIEMBRE = { desde: '2026-12-01', hasta: '2026-12-31' };

describe('fechaEnRango', () => {
  it('deja igual una fecha dentro del periodo', () => {
    expect(fechaEnRango('2026-12-15', DICIEMBRE, 'desde')).toBe('2026-12-15');
  });

  it('recorta una fecha fuera del periodo', () => {
    expect(fechaEnRango('2026-11-20', DICIEMBRE, 'desde')).toBe('2026-12-01');
    expect(fechaEnRango('2027-01-10', DICIEMBRE, 'hasta')).toBe('2026-12-31');
  });

  it('una fecha vacía vuelve a su extremo', () => {
    expect(fechaEnRango('', DICIEMBRE, 'desde')).toBe('2026-12-01');
    expect(fechaEnRango('', DICIEMBRE, 'hasta')).toBe('2026-12-31');
  });

  it('sin rango no cambia nada', () => {
    expect(fechaEnRango('', undefined, 'desde')).toBe('');
    expect(fechaEnRango('2026-11-20', undefined, 'hasta')).toBe('2026-11-20');
  });
});

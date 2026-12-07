import { describe, expect, it } from 'vitest';
import {
  formatearFechaCorta,
  formatearFechaHora,
  formatearFechaLarga,
  formatearPesos,
} from '../../formato.js';

describe('Formato en hora de Bogotá y es-CO (T6)', () => {
  const fecha = '2026-11-08T17:41:00Z'; // 12:41 en America/Bogota (UTC-5)

  it('formatea fechas según el glosario', () => {
    expect(formatearFechaCorta(fecha)).toBe('8 nov');
    expect(formatearFechaHora(fecha)).toBe('8 nov · 12:41');
    expect(formatearFechaLarga(fecha)).toBe('8 nov 2026');
    expect(formatearFechaLarga('2026-12-01')).toBe('1 dic 2026');
  });

  it('maneja DATE puro sin retroceder día, UTC sin sufijo Z y valores nulos', () => {
    expect(formatearFechaCorta('2026-11-08')).toBe('8 nov');
    expect(formatearFechaLarga('2026-11-08')).toBe('8 nov 2026');
    expect(formatearFechaHora('2026-11-08T17:41:00')).toBe('8 nov · 12:41');
    expect(formatearFechaCorta(null)).toBe('—');
    expect(formatearFechaLarga(undefined)).toBe('—');
    expect(formatearFechaHora('')).toBe('—');
    expect(formatearFechaCorta('fecha-invalida')).toBe('—');
  });

  it('formatea dinero en pesos colombianos y muestra — si falta valor', () => {
    const texto = formatearPesos(12500);
    expect(texto).toContain('12.500');
    expect(formatearPesos(null)).toBe('—');
    expect(formatearPesos(undefined)).toBe('—');
    expect(formatearPesos('abc')).toBe('—');
  });
});

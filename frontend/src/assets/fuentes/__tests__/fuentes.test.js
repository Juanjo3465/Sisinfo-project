import { existsSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const carpetaFuentes = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const css = readFileSync(resolve(carpetaFuentes, 'fuentes.css'), 'utf8');

describe('Fuentes propias (T2)', () => {
  it('declara solo fuentes locales sin URLs externas', () => {
    expect(css).not.toMatch(/https?:\/\//i);
    expect(css).toContain("font-family: 'Big Shoulders Display'");
    expect(css).toContain("font-family: 'Atkinson Hyperlegible Next'");
  });

  it('usa font-display: swap y únicamente los pesos requeridos', () => {
    const bloques = css.match(/@font-face\s*\{[^}]+\}/g) ?? [];
    expect(bloques).toHaveLength(4);
    for (const bloque of bloques) {
      expect(bloque).toContain('font-display: swap');
    }
    expect(css).toContain('font-weight: 800');
    expect(css).toContain('font-weight: 900');
    expect(css).toContain('font-weight: 400');
    expect(css).toContain('font-weight: 700');
  });

  it('incluye todos los archivos woff2 y sus licencias OFL en el repositorio', () => {
    const esperados = [
      'big-shoulders-display-latin-800-normal.woff2',
      'big-shoulders-display-latin-900-normal.woff2',
      'atkinson-hyperlegible-next-latin-400-normal.woff2',
      'atkinson-hyperlegible-next-latin-700-normal.woff2',
      'OFL-BigShouldersDisplay.txt',
      'OFL-AtkinsonHyperlegibleNext.txt',
    ];
    for (const archivo of esperados) {
      expect(existsSync(resolve(carpetaFuentes, archivo))).toBe(true);
    }
  });
});

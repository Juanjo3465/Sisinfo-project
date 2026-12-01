import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const carpeta = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const css = readFileSync(resolve(carpeta, 'tokens.css'), 'utf8');
const origen = JSON.parse(readFileSync(resolve(carpeta, 'figma-tokens.json'), 'utf8'));

describe('Tokens del sistema de diseño (T3)', () => {
  it('incluye las 42 variables de Figma (28 colores + 14 dimensiones) en :root', () => {
    const colores = origen.colecciones.find((c) => c.nombre === 'Color · Escudo HOMIL').variables;
    const dimensiones = origen.colecciones.find((c) => c.nombre === 'Dimensiones').variables;

    expect(colores).toHaveLength(28);
    expect(dimensiones).toHaveLength(14);

    for (const v of [...colores, ...dimensiones]) {
      const varCss = `--${v.nombre.replaceAll('/', '-')}:`;
      expect(css).toContain(varCss);
    }
  });

  it('incluye el modo oscuro bajo [data-tema="oscuro"] con las 28 variables de color', () => {
    const bloqueOscuro = css.match(/\[data-tema="oscuro"\]\s*\{([^}]+)\}/);
    expect(bloqueOscuro).not.toBeNull();

    const colores = origen.colecciones.find((c) => c.nombre === 'Color · Escudo HOMIL').variables;
    for (const v of colores) {
      const varCss = `--${v.nombre.replaceAll('/', '-')}:`;
      expect(bloqueOscuro[1]).toContain(varCss);
    }
  });

  it('incluye los 19 estilos de texto SGDA v3', () => {
    expect(origen.estilosTexto).toHaveLength(19);
    for (const e of origen.estilosTexto) {
      expect(css).toContain(`.${e.clase} {`);
    }
  });
});

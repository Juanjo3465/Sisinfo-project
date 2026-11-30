import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const raizSrc = resolve(dirname(fileURLToPath(import.meta.url)), '../..');

function listarCss(dir) {
  const salida = [];
  for (const entrada of readdirSync(dir, { withFileTypes: true })) {
    const ruta = join(dir, entrada.name);
    if (entrada.isDirectory()) {
      salida.push(...listarCss(ruta));
    } else if (entrada.name.endsWith('.css')) {
      salida.push(ruta);
    }
  }
  return salida;
}

describe('Sin valores sueltos en CSS de componentes y módulos (T3)', () => {
  const archivos = [
    ...listarCss(resolve(raizSrc, 'components')),
    ...listarCss(resolve(raizSrc, 'features')),
  ];

  it('no usa colores hexadecimales ni medidas en px sueltas fuera de @media o 1px', () => {
    for (const archivo of archivos) {
      const contenido = readFileSync(archivo, 'utf8')
        .replace(/\/\*[\s\S]*?\*\//g, '')
        .replace(/@media[^{]+/g, '');
      expect(contenido, `Color hex suelto en ${archivo}`).not.toMatch(/#[0-9a-fA-F]{3,8}\b/);
      const pxs = contenido.match(/\b(\d+(?:\.\d+)?)px\b/g) ?? [];
      const prohibidos = pxs.filter((m) => m !== '1px' && m !== '0px');
      expect(prohibidos, `Medidas px sueltas en ${archivo}: ${prohibidos.join(', ')}`).toEqual([]);
    }
  });
});

import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const carpeta = dirname(fileURLToPath(import.meta.url));
const origen = JSON.parse(readFileSync(resolve(carpeta, 'figma-tokens.json'), 'utf8'));

const aCss = (nombre) => `--${nombre.replaceAll('/', '-')}`;

const colores = origen.colecciones.find((c) => c.nombre === 'Color · Escudo HOMIL');
const dimensiones = origen.colecciones.find((c) => c.nombre === 'Dimensiones');

const lineas = [
  '/* Archivo generado por `npm run tokens` desde src/tokens/figma-tokens.json. No editar a mano. */',
  '/* Puntos de corte de referencia: móvil <= 767px (390px); escritorio >= 1024px (1440px). */',
  '',
  ':root {',
  '  /* Color · Escudo HOMIL (Claro) */',
  ...colores.variables.map((v) => `  ${aCss(v.nombre)}: ${v.claro};`),
  '',
  '  /* Dimensiones */',
  ...dimensiones.variables.map((v) => `  ${aCss(v.nombre)}: ${v.valor};`),
  '',
  '  /* Puntos de corte de referencia */',
  '  --punto-corte-movil: 767px;',
  '  --punto-corte-escritorio: 1024px;',
  '}',
  '',
  '[data-tema="oscuro"] {',
  '  /* Color · Escudo HOMIL (Oscuro) */',
  ...colores.variables.map((v) => `  ${aCss(v.nombre)}: ${v.oscuro};`),
  '}',
  '',
  '/* Estilos de texto SGDA v3 */',
];

for (const e of origen.estilosTexto) {
  lineas.push(`.${e.clase} {`);
  lineas.push(`  font-family: '${e.familia}', sans-serif;`);
  lineas.push(`  font-weight: ${e.peso};`);
  lineas.push(`  font-size: ${e.tamano}px;`);
  lineas.push(`  line-height: ${e.alto};`);
  if (e.tabular) {
    lineas.push('  font-variant-numeric: tabular-nums;');
  }
  lineas.push('}');
  lineas.push('');
}

lineas.push('body {');
lineas.push('  margin: 0;');
lineas.push('  background-color: var(--fondo-base);');
lineas.push('  color: var(--texto-tinta);');
lineas.push("  font-family: 'Atkinson Hyperlegible Next', sans-serif;");
lineas.push('  font-size: 17px;');
lineas.push('  line-height: 1.5;');
lineas.push('}');
lineas.push('');

writeFileSync(resolve(carpeta, 'tokens.css'), lineas.join('\n'), 'utf8');
console.log(
  `Generado tokens.css: ${colores.variables.length} colores, ${dimensiones.variables.length} dimensiones, ${origen.estilosTexto.length} estilos de texto.`
);

import path from 'node:path';
import js from '@eslint/js';
import globals from 'globals';
import react from 'eslint-plugin-react';
import reactHooks from 'eslint-plugin-react-hooks';
import reactRefresh from 'eslint-plugin-react-refresh';
import prettier from 'eslint-config-prettier';

const SIN_ALMACENAMIENTO = [
  {
    name: 'localStorage',
    message: 'No uses localStorage directamente; usa src/preferencias.js sin datos personales.',
  },
  {
    name: 'sessionStorage',
    message: 'No uses sessionStorage; la sesión vive en cookies HttpOnly del servidor.',
  },
];

const SIN_FETCH = {
  name: 'fetch',
  message: 'No uses fetch directamente; todas las peticiones pasan por src/api/cliente.js.',
};

const REGLAS_FETCH_ESTRICTAS = [
  {
    selector: 'MemberExpression[object.name=/^(window|globalThis|self)$/][property.name="fetch"]',
    message: 'No uses fetch directamente; todas las peticiones pasan por src/api/cliente.js.',
  },
  {
    selector: 'MemberExpression[object.name=/^(window|globalThis|self)$/][property.value="fetch"]',
    message: 'No uses fetch directamente; todas las peticiones pasan por src/api/cliente.js.',
  },
  {
    selector:
      'VariableDeclarator[init.name=/^(window|globalThis|self)$/] > ObjectPattern > Property[key.name="fetch"]',
    message: 'No uses fetch directamente; todas las peticiones pasan por src/api/cliente.js.',
  },
];

const REGLAS_ALMACENAMIENTO_ESTRICTAS = [
  {
    selector:
      'MemberExpression[object.name=/^(window|globalThis|self)$/][property.name=/^(localStorage|sessionStorage)$/]',
    message: 'No uses almacenamiento del navegador fuera de src/preferencias.js.',
  },
  {
    selector:
      'MemberExpression[object.name=/^(window|globalThis|self)$/][property.value=/^(localStorage|sessionStorage)$/]',
    message: 'No uses almacenamiento del navegador fuera de src/preferencias.js.',
  },
  {
    selector:
      'VariableDeclarator[init.name=/^(window|globalThis|self)$/] > ObjectPattern > Property[key.name=/^(localStorage|sessionStorage)$/]',
    message: 'No uses almacenamiento del navegador fuera de src/preferencias.js.',
  },
];

const pluginSgda = {
  rules: {
    'sin-import-interno-feature': {
      meta: {
        type: 'problem',
        docs: {
          description: 'Prohíbe importar archivos internos de otro módulo de src/features/',
        },
        messages: {
          interno:
            'No importes archivos internos del módulo "{{modulo}}"; usa su punto de entrada público (index.js).',
        },
        schema: [],
      },
      create(context) {
        const archivo = context.filename.replaceAll('\\', '/');
        const raizSrc = archivo.includes('/src/') ? archivo.split('/src/')[0] + '/src' : null;
        const matchPropio = archivo.match(/\/src\/features\/([^/]+)\//);
        const moduloPropio = matchPropio?.[1] ?? null;

        return {
          ImportDeclaration(nodo) {
            const origen = nodo.source.value;
            if (typeof origen !== 'string' || !raizSrc) return;

            let rutaDestino = null;
            if (origen.startsWith('@/')) {
              rutaDestino = path.posix.normalize(`${raizSrc}/${origen.slice(2)}`);
            } else if (origen.startsWith('.')) {
              rutaDestino = path.posix.normalize(
                path.posix.join(path.posix.dirname(archivo), origen)
              );
            }
            if (!rutaDestino) return;

            const matchDestino = rutaDestino.match(/\/src\/features\/([^/]+)\/(.+)$/);
            if (!matchDestino) return;

            const [, moduloDestino, resto] = matchDestino;
            if (moduloDestino === moduloPropio) return;
            if (resto === 'index.js' || resto === 'index.jsx' || resto === 'index') return;

            context.report({
              node: nodo.source,
              messageId: 'interno',
              data: { modulo: moduloDestino },
            });
          },
        };
      },
    },
  },
};

export default [
  { ignores: ['dist', 'node_modules', 'public/mockServiceWorker.js'] },
  js.configs.recommended,
  {
    files: ['**/*.{js,jsx}'],
    languageOptions: {
      ecmaVersion: 2024,
      sourceType: 'module',
      globals: {
        ...globals.browser,
      },
      parserOptions: {
        ecmaFeatures: { jsx: true },
      },
    },
    settings: {
      react: { version: 'detect' },
    },
    plugins: {
      react,
      'react-hooks': reactHooks,
      'react-refresh': reactRefresh,
      sgda: pluginSgda,
    },
    rules: {
      ...react.configs.recommended.rules,
      ...react.configs['jsx-runtime'].rules,
      ...reactHooks.configs.recommended.rules,
      'react/prop-types': 'off',
      'react/no-danger': 'error',
      'react-refresh/only-export-components': [
        'warn',
        {
          allowConstantExport: true,
          allowExportNames: [
            'useTema',
            'useSesion',
            'CLAVE_SESION',
            'useDialogos',
            'useNotificaciones',
            'useEstadoDeConsulta',
          ],
        },
      ],
      'sgda/sin-import-interno-feature': 'error',
      'no-restricted-globals': ['error', SIN_FETCH, ...SIN_ALMACENAMIENTO],
      'no-restricted-syntax': [
        'error',
        ...REGLAS_FETCH_ESTRICTAS,
        ...REGLAS_ALMACENAMIENTO_ESTRICTAS,
      ],
    },
  },
  {
    files: ['src/api/**/*.{js,jsx}'],
    rules: {
      'no-restricted-globals': ['error', ...SIN_ALMACENAMIENTO],
      'no-restricted-syntax': ['error', ...REGLAS_ALMACENAMIENTO_ESTRICTAS],
    },
  },
  {
    files: ['src/preferencias.js'],
    rules: {
      'no-restricted-globals': ['error', SIN_FETCH],
      'no-restricted-syntax': ['error', ...REGLAS_FETCH_ESTRICTAS],
    },
  },
  {
    files: ['vite.config.js', 'eslint.config.js', 'src/tokens/generar-tokens.mjs'],
    languageOptions: {
      globals: {
        ...globals.node,
      },
    },
  },
  prettier,
];

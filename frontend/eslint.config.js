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

export default [
  { ignores: ['dist', 'node_modules'] },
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
    },
    rules: {
      ...react.configs.recommended.rules,
      ...react.configs['jsx-runtime'].rules,
      ...reactHooks.configs.recommended.rules,
      'react/prop-types': 'off',
      'react/no-danger': 'error',
      'react-refresh/only-export-components': ['warn', { allowConstantExport: true }],
      'no-restricted-globals': ['error', SIN_FETCH, ...SIN_ALMACENAMIENTO],
      'no-restricted-syntax': [
        'error',
        {
          selector:
            'MemberExpression[object.name=/^(window|globalThis|self)$/][property.name="fetch"]',
          message: 'No uses fetch directamente; todas las peticiones pasan por src/api/cliente.js.',
        },
        {
          selector:
            'MemberExpression[object.name=/^(window|globalThis|self)$/][property.name=/^(localStorage|sessionStorage)$/]',
          message: 'No uses almacenamiento del navegador fuera de src/preferencias.js.',
        },
      ],
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: [
                '@/features/*/*',
                '../features/*/*',
                '../../features/*/*',
                '../../../features/*/*',
              ],
              message:
                'No importes archivos internos de otro módulo; usa su punto de entrada público (index.js).',
            },
          ],
        },
      ],
    },
  },
  {
    files: ['src/features/**/*.{js,jsx}'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: ['@/features/*/*', '../*/*'],
              message:
                'No importes archivos internos de otro módulo; usa su punto de entrada público (index.js).',
            },
          ],
        },
      ],
    },
  },
  {
    files: ['src/api/**/*.{js,jsx}'],
    rules: {
      'no-restricted-globals': ['error', ...SIN_ALMACENAMIENTO],
      'no-restricted-syntax': [
        'error',
        {
          selector:
            'MemberExpression[object.name=/^(window|globalThis|self)$/][property.name=/^(localStorage|sessionStorage)$/]',
          message: 'No uses almacenamiento del navegador fuera de src/preferencias.js.',
        },
      ],
    },
  },
  {
    files: ['src/preferencias.js'],
    rules: {
      'no-restricted-globals': ['error', SIN_FETCH],
      'no-restricted-syntax': [
        'error',
        {
          selector:
            'MemberExpression[object.name=/^(window|globalThis|self)$/][property.name="fetch"]',
          message: 'No uses fetch directamente; todas las peticiones pasan por src/api/cliente.js.',
        },
      ],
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

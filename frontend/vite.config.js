import { fileURLToPath, URL } from 'node:url';
// `vitest/config` (no `vite`) para que el bloque `test` —y `setupFiles`— se cableen en
// Vitest 5; con `vite` el setup corre fuera del runner ("failed to find the runner").
import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

const destinoApi = process.env.VITE_API_TARGET || 'http://localhost:8000';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    proxy: {
      '/api': {
        target: destinoApi,
        changeOrigin: true,
      },
    },
  },
  build: {
    assetsDir: 'assets',
    sourcemap: false,
    cssCodeSplit: false,
  },
  test: {
    environment: 'jsdom',
    environmentOptions: { jsdom: { url: 'http://localhost:3000' } },
    setupFiles: ['./src/pruebas/configuracion.js'],
    css: true,
    pool: 'threads',
    maxWorkers: 2,
  },
});

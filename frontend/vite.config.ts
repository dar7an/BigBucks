import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({command}) => ({
  plugins: [react()],
  base: command === 'build' ? '/static/app/' : '/',
  html: {
    // Flask replaces this exact token with a per-request nonce in the built shell.
    cspNonce: 'BIGBUCKS_CSP_NONCE_PLACEHOLDER',
  },
  build: {
    outDir: '../bigbucks/static/app',
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:5000',
    },
  },
}));

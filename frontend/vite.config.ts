// ============================================================
// OPSYN VITE CONFIG — apps/frontend/vite.config.ts
// ============================================================

import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { resolve } from 'path'

const zustandEsm = resolve(__dirname, 'node_modules/zustand/esm')

export default defineConfig({
  plugins: [react()],

  resolve: {
    alias: [
      // Map zustand and its sub-paths to ESM so rollup's CJS plugin never
      // tries to parse zustand's CJS files, which have an unparseable
      // nested-object `exports.default` entry in zustand v4.
      { find: /^zustand\/(.+)$/, replacement: `${zustandEsm}/$1.js` },
      { find: 'zustand', replacement: `${zustandEsm}/index.js` },

      // Project path aliases
      // NOTE: '@shared' must precede '@' -- vite matches prefixes in
      // array order, so '@' would otherwise swallow it.
      { find: '@shared', replacement: resolve(__dirname, './shared-types/index.ts') },
      { find: '@', replacement: resolve(__dirname, './src') },
      { find: '@api', replacement: resolve(__dirname, './src/api') },
      { find: '@components', replacement: resolve(__dirname, './src/components') },
      { find: '@hooks', replacement: resolve(__dirname, './src/hooks') },
      { find: '@pages', replacement: resolve(__dirname, './src/pages') },
      { find: '@store', replacement: resolve(__dirname, './src/store') },
      { find: '@types', replacement: resolve(__dirname, './src/types') },
      { find: '@utils', replacement: resolve(__dirname, './src/utils') },
      { find: '@assets', replacement: resolve(__dirname, './src/assets') },
    ],
  },

  server: {
    port: 5173,

    // Browser-test output (traces, screenshots, the HTML report) is written under e2e/.artifacts while the dev server
    // runs. Watching it made the server send a full page reload to every open page each time the report was rewritten,
    // and added thousands of files to the polling watcher.
    watch: { ignored: ['**/e2e/.artifacts/**'] },

    // Allow Cloudflare Quick Tunnel URLs
    allowedHosts: ['.trycloudflare.com'],

    proxy: {
      '/api': {
        // In Docker Compose, resolve the backend by its service name. Local
        // Vite runs keep the localhost default; compose can override it.
        target: process.env.VITE_API_PROXY_TARGET || 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },

  // `vite preview` serves the production build (dist/). The browser tests run against it (playwright.config.ts): no
  // live reload, no on-demand compiling, no file watcher -- the dev server froze and reloaded pages mid-test.
  preview: {
    port: 4173,
    strictPort: true,
    proxy: {
      '/api': { target: process.env.VITE_API_PROXY_TARGET || 'http://localhost:8000', changeOrigin: true },
    },
  },

  build: {
    rollupOptions: {
      output: {
        // Function form: Vite 8 bundles with Rolldown, which no longer
        // accepts the object form. Same two chunks as before.
        manualChunks(id: string) {
          const pkg = id.match(/node_modules[\\/]((?:@[^\\/]+[\\/])?[^\\/]+)/)?.[1]?.replace('\\', '/');
          if (!pkg) return undefined;
          if (['react', 'react-dom', 'scheduler', 'react-router', 'react-router-dom'].includes(pkg)) return 'vendor';
          if (pkg === '@tanstack/react-query' || pkg === '@tanstack/query-core') return 'query';
          return undefined;
        },
      },
    },
    chunkSizeWarningLimit: 800,
  },

  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
  },
})

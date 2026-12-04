import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    rolldownOptions: {
      output: {
        // Vite 8 bundles with Rolldown, where the Rollup-style `manualChunks`
        // function is deprecated and its per-module assignments are overridden
        // by importer relationships. `codeSplitting.groups` with priorities is
        // the supported equivalent: a module matching several groups goes to
        // the group with the highest priority. Only libraries the shell needs
        // at boot get a group: a group chunk loads whole, so a catch-all would
        // put page-only libraries (recharts, leaflet, ...) on every first paint.
        codeSplitting: {
          groups: [
            { name: 'vendor-react-query', test: /@tanstack\/react-query/, priority: 50 },
            { name: 'vendor-mantine', test: /@mantine\//, priority: 35 },
            { name: 'vendor-router', test: /react-router/, priority: 25 },
            {
              name: 'vendor-react',
              test: /[\\/](?:react-dom|react|scheduler)[\\/]/,
              priority: 20,
            },
          ],
        },
      },
    },
  },
  server: {
    proxy: {
      // Default matches the compose topology (http://backend:8000). Override
      // with VITE_DEV_PROXY_TARGET=http://localhost:8000 for bare-metal dev.
      ...(Object.fromEntries(['/api', '/media'].map((path) => [
        path,
        {
          // Dev parity with the production nginx (fullstack-nginx.conf):
          // document embeds fetch authenticated API blob instead of /media/.
          target: process.env.VITE_DEV_PROXY_TARGET ?? 'http://backend:8000',
          changeOrigin: true,
        },
      ]))),
    },
  },
})

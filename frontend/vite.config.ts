import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  build: {
    rolldownOptions: {
      output: {
        // Rolldown gives the highest-priority matching group precedence. Group only startup
        // dependencies. A catch-all would load page-specific libraries such as Recharts and
        // Leaflet with the shell.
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

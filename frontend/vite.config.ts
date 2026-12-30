import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { browserPolicy } from './scripts/browser-policy'

export default defineConfig({
  plugins: [react(), browserPolicy],
  build: {
    rolldownOptions: {
      output: {
        // Limit groups to startup modules so route-only code stays lazy.
        // Merge the remaining shared startup modules to reduce preload requests.
        codeSplitting: {
          groups: [
            { name: 'vendor-react-query', tags: ['$initial'], test: /@tanstack\/react-query/, priority: 50 },
            { name: 'vendor-mantine', tags: ['$initial'], test: /@mantine\//, priority: 35 },
            { name: 'vendor-router', tags: ['$initial'], test: /react-router/, priority: 25 },
            {
              name: 'vendor-react',
              tags: ['$initial'],
              test: /[\\/](?:react-dom|react|scheduler)[\\/]/,
              priority: 20,
            },
            { name: 'shell', tags: ['$initial'] },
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

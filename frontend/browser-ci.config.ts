import { defineConfig } from '@playwright/test'
import screenshots, { browserSpecs } from './screenshots.config'

// Only these regressions still need the setup login and a seeded backend.
const seeded = [
  'action-menu.spec.ts', // Demo meter and assignment actions.
  'app-shell.spec.ts', // Admin settings, VAT and email templates.
  'field-geometry.spec.ts', // Community and admin forms.
  'layout-overflow.spec.ts', // Demo communities, participant impersonation and delivered invoices.
  'metering-points.spec.ts', // Assigned meters, participant impersonation and live list responses.
  'row-actions.spec.ts', // Admin accounts and communities.
  'sign-in-csrf-django.spec.ts', // Real session and CSRF cookies from the local Django stack.
  'table-layout.spec.ts', // Populated admin tables, tariff groups and document recipients.
  'table-sorting.spec.ts', // Multiple sortable rows across buildings and billing periods.
]

// Run these against Vite's source modules. Everything else gets the production build.
const dev = [
  'dialog-behavior.spec.ts', // Mounts fixtures/confirmation.tsx.
  'dialog-modality.spec.ts', // Mounts fixtures/confirmation.tsx.
  'field-states.spec.ts', // Mounts fixtures/field-states.tsx.
  'page-layout.spec.ts', // Mounts fixtures/page-layout.tsx.
]

function server(script: 'preview' | 'dev', port: number) {
  return {
    command: `npm run ${script} -- --host 127.0.0.1 --port ${port} --strictPort`,
    url: `http://127.0.0.1:${port}`,
    // Preview must use the policy from the build, even under a different environment.
    env: script === 'preview' ? { VITE_API_BASE_URL: 'https://preview-only.example.test/api/v1' } : undefined,
  }
}

const preview = server('preview', Number(process.env.BROWSER_PREVIEW_PORT ?? 4173))
const vite = server('dev', Number(process.env.BROWSER_DEV_PORT ?? 4174))
const specPath = (name: string) => `**/screenshots/${name}`

export default defineConfig({
  ...screenshots,
  forbidOnly: true,
  preserveOutput: 'failures-only',
  webServer: [preview, vite],
  projects: [
    {
      name: 'preview',
      testMatch: browserSpecs.testMatch,
      testIgnore: [...browserSpecs.testIgnore, ...seeded.map(specPath), ...dev.map(specPath)],
      use: { baseURL: preview.url },
    },
    {
      name: 'dev',
      testMatch: dev.map(specPath),
      use: { baseURL: vite.url },
    },
  ],
})

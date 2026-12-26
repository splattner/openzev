/**
 * Run npm run screenshots to refresh the user guide. All projects share the setup login. Only
 * capture needs the fixtures from capture-data.
 *
 * For the dev stack, set SCREENSHOT_BASE_URL to http://localhost:5173 and SCREENSHOT_API_URL to
 * http://localhost:8001/api/v1. Override the demo credentials with SCREENSHOT_USER and
 * SCREENSHOT_PASSWORD, or the browser with SCREENSHOT_CHANNEL.
 */
import { defineConfig } from '@playwright/test'
import os from 'node:os'
import { AUTH_STATE_PATH } from './screenshots/helpers'

export const browserSpecs = {
  testMatch: /\.spec\.ts$/,
  testIgnore: ['**/screenshots/capture.spec.ts', '**/screenshots/shot.spec.ts'],
}

export default defineConfig({
  testDir: './screenshots',
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  retries: 0,
  // Cap concurrency to avoid overloading the dev backend. Override with --workers=N.
  workers: Math.min(8, Math.max(1, Math.floor(os.cpus().length / 2))),
  use: {
    baseURL: process.env.SCREENSHOT_BASE_URL ?? 'http://localhost:8080',
    viewport: { width: 1440, height: 900 },
    actionTimeout: 10_000,
    locale: 'de-CH',
    colorScheme: 'light',
    // Recharts respects reduced motion, so captures skip chart animations.
    reducedMotion: 'reduce',
    screenshot: 'off', // we take them manually
    // Full chromium build: the headless shell renders inline PDFs blank.
    channel: process.env.SCREENSHOT_CHANNEL ?? 'chromium',
  },
  projects: [
    {
      name: 'setup',
      testMatch: /auth\.setup\.ts/,
      use: { storageState: undefined },
    },
    {
      name: 'capture-data',
      dependencies: ['setup'],
      testMatch: /capture\.setup\.ts/,
      use: { storageState: AUTH_STATE_PATH },
    },
    {
      name: 'capture',
      dependencies: ['capture-data'],
      testMatch: /capture\.spec\.ts/,
      use: { storageState: AUTH_STATE_PATH },
    },
    {
      name: 'shot',
      dependencies: ['setup'],
      testMatch: /shot\.spec\.ts$/,
      use: { storageState: AUTH_STATE_PATH },
    },
    {
      name: 'browser',
      dependencies: ['setup'],
      ...browserSpecs,
      use: { storageState: AUTH_STATE_PATH },
    },
  ],
})

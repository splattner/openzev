/**
 * Save the admin cookies and sidebar preference once. Reusing this state keeps parallel captures
 * below the per-IP login limit.
 */
import { expect, test as setup } from '@playwright/test'
import fs from 'fs'
import path from 'path'
import { accessCookie, AUTH_STATE_PATH, API_BASE, BASE, USER, PASS } from './helpers'

setup('authenticate as admin', async ({ request }) => {
  const resp = await request.post(`${API_BASE}/auth/token/`, {
    data: { email: USER, password: PASS },
  })
  expect(resp.ok(), `Login failed (${resp.status()})`).toBeTruthy()

  // The API login sets cookies but opens no page, so add the sidebar preference explicitly.
  const state = await request.storageState()
  expect(accessCookie(state.cookies), 'Access cookie missing after login').toBeDefined()
  state.origins = [
    {
      origin: new URL(BASE).origin,
      localStorage: [{ name: 'openzev.sidebarCollapsed', value: 'false' }],
    },
  ]

  fs.mkdirSync(path.dirname(AUTH_STATE_PATH), { recursive: true })
  fs.writeFileSync(AUTH_STATE_PATH, JSON.stringify(state))
})

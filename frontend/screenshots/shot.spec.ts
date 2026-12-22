/**
 * Capture a release-note image once and commit the PNG. Keep it with the release it illustrates,
 * separate from the regenerated user-guide set.
 *
 * Example from frontend/
 * SHOT_NAME=1.9.0-bands-after SHOT_URL=/invoices npm run shot
 *
 * SHOT_NAME and SHOT_URL are required. The name is the file stem, usually
 * <version>-<slug>[-before or -after]. The URL is an app path.
 *
 * SHOT_SELECTOR crops to one element and overrides SHOT_MODE (full or viewport, default full).
 * SHOT_DIR defaults to docs/release-notes/screenshots.
 * SHOT_WAIT adds a delay in milliseconds (default 0).
 * SHOT_LANG sets the UI language (de/fr/it/en, default en).
 * SHOT_NO_PIN skips demo ZEV selection.
 *
 * Connection and login settings come from screenshots.config.ts and the shared helpers.
 */
import { test, expect, type Page } from '@playwright/test'
import path from 'path'
import { fileURLToPath } from 'url'
import {
  navigateTo,
  pinDemoZev,
  resetHover,
  screenshotFull,
  screenshotViewport,
} from './helpers'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)

const NAME = process.env.SHOT_NAME
const URL_PATH = process.env.SHOT_URL
const SELECTOR = process.env.SHOT_SELECTOR
const MODE = process.env.SHOT_MODE ?? 'full'
const WAIT = Number(process.env.SHOT_WAIT ?? 0)
const LANG = process.env.SHOT_LANG ?? 'en'
const DIR = process.env.SHOT_DIR
  ? path.resolve(process.env.SHOT_DIR)
  : path.resolve(__dirname, '../../docs/release-notes/screenshots')

/** Crop to one element — the padding keeps a card's own shadow in frame. */
async function screenshotElement(page: Page, dir: string, name: string, selector: string) {
  await resetHover(page)
  const target = page.locator(selector).first()
  await expect(target, `SHOT_SELECTOR matched nothing: ${selector}`).toBeVisible()
  await target.screenshot({ path: path.join(dir, `${name}.png`) })
}

test('shot', async ({ page }) => {
  expect(NAME, 'SHOT_NAME is required').toBeTruthy()
  expect(URL_PATH, 'SHOT_URL is required').toBeTruthy()

  await page.addInitScript((lang: string) => {
    localStorage.setItem('openzev.language', lang)
  }, LANG)
  if (!process.env.SHOT_NO_PIN) {
    expect(await pinDemoZev(page), 'demo ZEV not found — is the stack seeded?').toBe(true)
  }
  await navigateTo(page, URL_PATH!)
  if (WAIT) await page.waitForTimeout(WAIT)

  if (SELECTOR) {
    await screenshotElement(page, DIR, NAME!, SELECTOR)
  } else if (MODE === 'viewport') {
    await screenshotViewport(page, DIR, NAME!)
  } else {
    await screenshotFull(page, DIR, NAME!)
  }
  console.log(`\n  wrote ${path.join(DIR, `${NAME}.png`)}\n`)
})

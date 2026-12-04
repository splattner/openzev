import { it, expect, vi } from 'vitest'
import { en } from '../src/i18n/locales/en'

// A dictionary that fails to load (offline, an outdated deploy) must not keep the app from starting.
vi.mock('../src/i18n/locales/it', () => {
    throw new Error('chunk failed to load')
})

it('starts in English when the initial language chunk fails to load', async () => {
    localStorage.setItem('openzev.language', 'it')
    const { default: i18n, i18nReady } = await import('../src/i18n')

    await expect(i18nReady).resolves.toBeTypeOf('function')
    expect(i18n.t('common.loading')).toBe(en.common.loading)
})

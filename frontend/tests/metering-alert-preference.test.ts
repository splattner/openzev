import MockAdapter from 'axios-mock-adapter'
import { act, createElement } from 'react'
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest'
import { MeteringAlertPreference } from '../src/features/meteringPoints/MeteringAlertPreference'
import i18n, { i18nReady } from '../src/i18n'
import { api } from '../src/lib/api/client'
import { renderWithProviders } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ isCurrentSession: () => true }) }))

const url = '/notifications/metering-email/z1/'
const cleanups: Array<() => void> = []
let mock: MockAdapter

beforeAll(async () => {
    await i18nReady
    await i18n.changeLanguage('en')
})
beforeEach(() => {
    mock = new MockAdapter(api, { onNoMatch: 'throwException' })
    cleanups.push(() => mock.restore())
})
afterEach(() => cleanups.splice(0).reverse().forEach(cleanup => cleanup()))

async function mount() {
    const { container } = await renderWithProviders(createElement(MeteringAlertPreference, { userId: 1, zev: 'z1' }), cleanups)
    return { container, checkbox: () => container.querySelector<HTMLInputElement>('input[type="checkbox"]')! }
}

it('saves the choice and explains it only while email is off', async () => {
    let respond!: (value: [number, object]) => void
    mock.onGet(url).reply(() => new Promise(resolve => { respond = resolve }))
    mock.onPut(url, { enabled: true }).reply(200, { enabled: true })
    const { container, checkbox } = await mount()
    expect(checkbox().disabled).toBe(true)
    await waitForCondition(() => !!respond, 'preference request')
    await act(async () => respond([200, { enabled: false }]))
    await waitForCondition(() => !checkbox().disabled, 'loaded preference')
    expect(container.querySelector('label')?.textContent).toContain('whole days without readings')
    await act(async () => checkbox().click())
    await waitForCondition(() => checkbox().checked, 'saved preference')
    expect(container.querySelector('label')?.textContent).toBe('Email me about new gaps in this community')
})

it('keeps the saved choice and explains an address the server refuses', async () => {
    mock.onGet(url).reply(200, { enabled: false })
    mock.onPut(url).reply(400, { code: 'invalid_metering_alert_email', detail: 'Check your address.' })
    const { container, checkbox } = await mount()
    await waitForCondition(() => !checkbox().disabled, 'loaded preference')
    await act(async () => checkbox().click())
    await waitForCondition(() => !!container.querySelector('[role="alert"]'), 'refusal')
    expect(container.querySelector('[role="alert"]')?.textContent)
        .toBe('Check your account email address before enabling these alerts.')
    expect(checkbox().checked).toBe(false)
})

it('offers a retry when the preference cannot be loaded', async () => {
    mock.onGet(url).replyOnce(500).onGet(url).reply(200, { enabled: true })
    const { container, checkbox } = await mount()
    await waitForCondition(() => !!container.querySelector('[role="alert"] button'), 'retry')
    await act(async () => container.querySelector<HTMLButtonElement>('[role="alert"] button')!.click())
    await waitForCondition(() => !!checkbox()?.checked, 'preference after the retry')
})

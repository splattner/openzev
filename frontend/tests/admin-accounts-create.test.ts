import MockAdapter from 'axios-mock-adapter'
import { createInstance } from 'i18next'
import { act, createElement } from 'react'
import { I18nextProvider } from 'react-i18next'
import { afterEach, expect, it, vi } from 'vitest'
import { de } from '../src/i18n/locales/de'
import { en } from '../src/i18n/locales/en'
import { api } from '../src/lib/api/client'
import { ToastProvider } from '../src/lib/toast'
import { AdminAccountsPage } from '../src/pages/AdminAccountsPage'
import { renderWithProviders, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { id: 1, role: 'admin' } }) }))
vi.mock('../src/lib/appSettings', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../src/lib/appSettings')>()),
    useAppSettings: () => ({ settings: {} }),
}))

const cleanups: Array<() => void> = []
afterEach(() => cleanups.splice(0).reverse().forEach((cleanup) => cleanup()))

it.each([
    { response: {}, message: 'Konto konnte nicht erstellt werden.' },
    { response: { detail: 'Diese E-Mail-Adresse wird bereits verwendet.' }, message: 'Diese E-Mail-Adresse wird bereits verwendet.' },
])('shows "$message" after account creation fails', async ({ response, message }) => {
    const requests = new MockAdapter(api)
    cleanups.push(() => requests.restore())
    requests.onGet('/auth/users/').reply(200, [])
    requests.onGet('/zev/zevs/').reply(200, [])
    requests.onPost('/auth/users/').reply(400, response)

    const i18n = createInstance()
    await i18n.init({ lng: 'de', fallbackLng: 'en', resources: { de: { translation: de }, en: { translation: en } } })
    const { container } = await renderWithProviders(
        createElement(I18nextProvider, { i18n }, createElement(ToastProvider, null, createElement(AdminAccountsPage))),
        cleanups,
    )
    const createButton = () => [...container.querySelectorAll('button')]
        .find((button) => button.textContent === de.pages.accounts.createModal.openButton)
    await waitForCondition(() => createButton() !== undefined, 'the new account button')
    await act(async () => createButton()!.click())

    const form = container.querySelector<HTMLFormElement>('[role="dialog"] form')!
    const [username, email, firstName, lastName] = form.querySelectorAll('input')
    await act(async () => {
        setInputValue(username, 'new-admin')
        setInputValue(email, 'new-admin@example.test')
        setInputValue(firstName, 'Alex')
        setInputValue(lastName, 'Example')
    })
    await act(async () => form.requestSubmit())

    const alert = () => form.querySelector('[role="alert"]')
    await waitForCondition(() => alert() !== null, 'the create-account error')
    expect(alert()?.textContent).toBe(message)
    expect(requests.history.post).toHaveLength(1)
})

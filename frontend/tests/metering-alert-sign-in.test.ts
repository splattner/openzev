import MockAdapter from 'axios-mock-adapter'
import { act, createElement } from 'react'
import { useLocation } from 'react-router-dom'
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest'
import { AppRoutes } from '../src/components/AppRoutes'
import i18n, { i18nReady } from '../src/i18n'
import { api } from '../src/lib/api/client'
import { AuthProvider } from '../src/lib/auth'
import { useManagedZev } from '../src/lib/managedZev'
import { rememberOAuthAlert } from '../src/lib/meteringAlertLogin'
import { ToastProvider } from '../src/lib/toast'
import { renderWithDataRouter, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('../src/components/Layout', async () => ({ Layout: (await import('react-router-dom')).Outlet }))
vi.mock('../src/pages/MeteringChartPage', () => ({
    MeteringChartPage: () => {
        const { selectedZevId } = useManagedZev()
        const { pathname, search } = useLocation()
        return createElement('output', null, `${selectedZevId} ${pathname}${search}`)
    },
}))

const dates = 'period_start=2026-03-22&period_end=2026-04-04'
const cleanups: Array<() => void> = []
let mock: MockAdapter

beforeAll(async () => {
    await i18nReady
    await i18n.changeLanguage('en')
})

beforeEach(() => {
    // Any other request, such as saving community B as the preference, fails the test.
    mock = new MockAdapter(api, { onNoMatch: 'throwException' })
    cleanups.push(() => mock.restore())
    mock.onGet('/auth/me/').reply(401)
    mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'masked' })
    mock.onPost('/auth/token/refresh/').reply(401)
    mock.onGet('/auth/registration-enabled/').reply(200, { enabled: false })
    mock.onGet('/auth/oauth/providers/').reply(200, [])
    mock.onGet('/auth/me/mfa/').reply(200, { totp: null, passkeys: [], recovery_codes_remaining: 0, required: false, grace_until: null })
    mock.onGet('/zev/zevs/').reply(200, { count: 2, next: null, previous: null, results: [{ id: 'a', name: 'A' }, { id: 'b', name: 'B' }] })
})

afterEach(() => cleanups.splice(0).reverse().forEach(cleanup => cleanup()))

function signIn() {
    mock.onGet('/auth/me/').reply(200, {
        id: 1, role: 'user', email: 'manager@example.com', must_change_password: false, preferred_zev: 'a',
        memberships: ['a', 'b'].map(zev => ({ zev, zev_name: zev.toUpperCase(), access: 'manager', participants: [] })),
    })
}

const open = (path: string) => renderWithDataRouter(
    createElement(AuthProvider, null, createElement(ToastProvider, null, createElement(AppRoutes))), cleanups, [path],
)

async function expectCommunityB(container: HTMLElement) {
    await waitForCondition(() => !!container.querySelector('output'), 'Data Quality', 5000)
    expect(container.querySelector('output')?.textContent).toBe(`b /metering/quality?${dates}`)
    expect(mock.history.patch).toHaveLength(0)
}

it.each([
    `/metering/quality?zev=b&${dates}`,
    `/metering/quality?${dates}&zev=b`,
])('opens %s in the right community after a password sign-in', async link => {
    const { container } = await open(link)
    await waitForCondition(() => !!container.querySelector('input[name="password"]'), 'sign-in form')
    mock.onPost('/auth/token/').reply(() => {
        signIn()
        return [200, {}]
    })
    act(() => {
        setInputValue(container.querySelector<HTMLInputElement>('input[name="email"]')!, 'manager@example.com')
        setInputValue(container.querySelector<HTMLInputElement>('input[name="password"]')!, 'a-password')
    })
    await act(async () => {
        container.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    })
    await expectCommunityB(container)
})

it('opens the alert after returning from an OAuth provider', async () => {
    rememberOAuthAlert(`?zev=b&${dates}`)
    mock.onPost('/auth/oauth/token-exchange/').reply(() => {
        signIn()
        return [200, {}]
    })
    const { container } = await open('/oauth/callback?code=once')
    await expectCommunityB(container)
})

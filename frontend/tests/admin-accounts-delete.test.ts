import { act, createElement } from 'react'
import { afterEach, expect, it, vi } from 'vitest'
import { AdminAccountsPage } from '../src/pages/AdminAccountsPage'
import type { AdminUser } from '../src/types/api'
import { renderWithProviders } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { id: 1, role: 'admin' }, startImpersonation: vi.fn(), logout: vi.fn() }) }))
vi.mock('../src/lib/appSettings', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../src/lib/appSettings')>()), useAppSettings: () => ({ settings: {} }),
}))
// The memberships column links into each community; not under test here.
vi.mock('../src/features/accounts/AccountMemberships', () => ({ AccountMemberships: () => null }))
const account = (id: number, username: string, over: Partial<AdminUser> = {}): AdminUser => ({
    id, username, email: `${username}@example.test`, first_name: username, last_name: 'Example', role: 'user',
    must_change_password: false, preferred_zev: null, is_active: true, memberships: [], mfa_methods: [], mfa_compliance: null,
    last_login: null, ...over,
})
vi.mock('../src/lib/api/auth', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../src/lib/api/auth')>()),
    fetchUsers: async () => [
        account(1, 'operator', { role: 'admin' }),
        account(2, 'member', { memberships: [{ zev: 'a', zev_name: 'A', zev_disabled: false, access: 'viewer', participants: [] }] }),
        account(3, 'loose'),
    ],
}))
vi.mock('../src/lib/api/zev', async (importOriginal) => ({ ...(await importOriginal<typeof import('../src/lib/api/zev')>()), fetchZevs: async () => [] }))

const cleanups: Array<() => void> = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

async function itemFor(container: HTMLElement, username: string, label = 'common.delete') {
    const trigger = container.querySelector<HTMLButtonElement>(`button[aria-label="pages.accounts.moreActions: ${username}"]`)!
    await act(async () => trigger.click())
    await waitForCondition(() => document.querySelector('[role="menu"] [role="menuitem"]') !== null, 'the row menu')
    const item = Array.from(document.querySelectorAll<HTMLButtonElement>('[role="menu"] [role="menuitem"]'))
        .find((element) => (element.querySelector('.action-menu-item-label') ?? element).textContent === label)
    await act(async () => trigger.click())
    await waitForCondition(() => document.querySelector('[role="menu"]') === null, 'the menu closes')
    return item
}

it('only offers MFA reset for a different account', async () => {
    const { container } = await renderWithProviders(createElement(AdminAccountsPage), cleanups)
    await waitForCondition(() => container.textContent?.includes('operator') === true, 'the accounts')
    // With reset and sign-out hidden, Activity is the only remaining action.
    // ActionMenu renders a single item directly instead of a popup.
    const ownRow = Array.from(container.querySelectorAll('tbody tr')).find(row => row.textContent?.includes('operator'))!
    expect(ownRow.textContent).toContain('pages.accounts.viewActivity')
    expect(ownRow.querySelector('button[aria-label="pages.accounts.moreActions: operator"]')).toBeNull()
    expect(ownRow.textContent).not.toContain('pages.accounts.resetMfa')
    expect(await itemFor(container, 'member', 'pages.accounts.resetMfa')).toBeDefined()
})

it('says why an account that belongs to a community cannot be deleted', async () => {
    const { container } = await renderWithProviders(createElement(AdminAccountsPage), cleanups)
    await waitForCondition(() => container.textContent?.includes('loose') === true, 'the accounts')

    const blocked = (await itemFor(container, 'member'))!
    expect(blocked.getAttribute('aria-disabled')).toBe('true')
    expect(blocked.textContent).toContain('pages.accounts.deleteNeedsNoMemberships')

    const free = (await itemFor(container, 'loose'))!
    expect(free.getAttribute('aria-disabled')).toBeNull()
    expect(free.textContent).toBe('common.delete')
})

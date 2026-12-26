import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MantineProvider } from '@mantine/core'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { TeamsSection } from '../src/features/account/TeamsSection'
import { copyToClipboard } from '../src/lib/clipboard'
import { changeTeam, fetchTeams } from '../src/lib/api/teams'
import { waitForCondition } from './helpers/waitForCondition'

const refreshUser = vi.fn()
const user = { id: 7, role: 'user' }
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/appSettings', () => ({ useAppSettings: () => ({ settings: {} }), formatShortDate: (v: string) => v }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user, refreshUser }) }))
vi.mock('../src/lib/clipboard', () => ({ copyToClipboard: vi.fn().mockResolvedValue(true) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/api/teams', () => ({ fetchTeams: vi.fn(), changeTeam: vi.fn() }))

const cleanups: (() => void)[] = []
afterEach(() => {
    cleanups.splice(0).forEach(cleanup => cleanup())
    vi.clearAllMocks()
    user.role = 'user'
})

async function render(canEdit: boolean, pending = false, disabled = false) {
    const members = [{ id: 'member', active: true, role: 'admin' as const, user: {
        id: 7, email: 'staff@example.org', first_name: '', last_name: '', pending_invitation: false,
    } }]
    vi.mocked(fetchTeams).mockResolvedValue([{ id: 'team', name: 'Agency', can_edit: canEdit, members: canEdit ? members : undefined,
        membership_id: user.role === 'admin' ? undefined : 'member',
        communities: pending ? [{
            zev: 'z1', name: 'West', is_disabled: disabled,
            offer: { id: 'request', team: 'team', role: 'viewer', requester: 'owner@example.org',
                valid_from: null, valid_to: null, expires_on: '2027-02-01', organisation: null, organisation_name: '', replaces: null },
            grant: null, links: disabled ? [{ name: 'Office', roles: ['issuer'] }] : [],
        }] : [] }])
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    cleanups.push(() => { act(() => root.unmount()); client.clear(); container.remove() })
    await act(async () => root.render(
        createElement(MantineProvider, null, createElement(QueryClientProvider, { client }, createElement(TeamsSection))),
    ))
    await waitForCondition(() => !!container.querySelector('code'), 'team ID')
    return container
}

function button(row: Element, label: string) {
    return [...row.querySelectorAll('button')].find(node => node.textContent === label)!
}

describe('TeamsSection', () => {
    it('copies a form link to members without roster actions', async () => {
        const container = await render(false)
        expect(container.querySelector('code')?.textContent).toBe('team')
        expect(container.textContent).not.toContain('staff@example.org')
        expect(container.textContent).not.toContain('teams.invite')
        await act(async () => button(container, 'teams.copyLink').click())
        expect(copyToClipboard).toHaveBeenCalledWith(`${window.location.origin}/zev-settings/people?team=team`)
    })

    it('lets an ordinary member leave only after confirming and refreshes their access', async () => {
        const container = await render(false)
        vi.mocked(changeTeam).mockResolvedValueOnce({})
        vi.mocked(fetchTeams).mockResolvedValueOnce([])
        await act(async () => button(container, 'teams.leave').click())
        expect(changeTeam).not.toHaveBeenCalled()
        const dialog = document.querySelector('.confirm-dialog')!
        expect(dialog.textContent).toContain('teams.leaveHint')
        await act(async () => button(dialog, 'teams.leave').click())
        expect(vi.mocked(changeTeam).mock.calls[0][0]).toEqual({ action: 'remove', team: 'team', member: 'member' })
        await waitForCondition(() => !container.querySelector('.team-card'), 'left team')
        expect(refreshUser).toHaveBeenCalled()
    })

    it('explains how to hand off the last admin role and prevents removal', async () => {
        const container = await render(true)
        await act(async () => container.querySelector<HTMLButtonElement>('[aria-haspopup="menu"]')!.click())
        const remove = () => [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(item => item.textContent?.includes('teams.leave'))
        await waitForCondition(() => !!remove(), 'member menu')
        expect(remove()!.getAttribute('aria-disabled')).toBe('true')
        expect(remove()!.textContent).toContain('teams.lastAdmin')
        await act(async () => remove()!.click())
        expect(container.querySelector('.confirm-dialog')).toBeNull()
        expect(changeTeam).not.toHaveBeenCalled()
    })

    it('confirms the exact offer before accepting it', async () => {
        vi.mocked(changeTeam).mockResolvedValue({})
        const container = await render(true, true)
        expect(container.textContent).toContain('West')
        await act(async () => button(container, 'teams.accept').click())
        expect(changeTeam).not.toHaveBeenCalled()
        const dialog = document.querySelector('.confirm-dialog')!
        expect(dialog.textContent).toContain('teams.acceptHint')
        await act(async () => button(dialog, 'teams.accept').click())
        expect(vi.mocked(changeTeam).mock.calls[0][0]).toEqual({ action: 'accept', team: 'team', offer: 'request' })
    })

    it.each([403, 404, 409])('refreshes on %i and stops offering an invalid acceptance', async status => {
        const container = await render(true, true)
        vi.mocked(changeTeam).mockRejectedValueOnce({ isAxiosError: true, response: { status } })
        if (status !== 409) {
            vi.mocked(fetchTeams).mockResolvedValueOnce([{ id: 'team', name: 'Agency', can_edit: false }])
        }
        await act(async () => button(container, 'teams.accept').click())
        await act(async () => button(document.querySelector('.confirm-dialog')!, 'teams.accept').click())
        await waitForCondition(() => !button(container, 'teams.accept'), 'stale action removed')
        expect(fetchTeams).toHaveBeenCalledTimes(2)
        expect(refreshUser).toHaveBeenCalled()
        expect(container.textContent).toContain('teams.accessChanged')
        expect(!!button(container, 'teams.decline')).toBe(status === 409)
        if (status === 409) expect(container.textContent).toContain('teams.unavailable')
    })

    it.each(['admin', 'user'])('shows only allowed actions in a disabled community for %s', async role => {
        user.role = role
        const container = await render(true, true, true)
        expect(container.textContent).toContain('teams.communityDisabled')
        expect(container.textContent).toContain('teams.unavailable')
        expect(container.textContent).not.toContain('teams.waiting')
        expect(button(container, 'teams.accept')).toBeUndefined()
        expect(button(container, 'teams.decline')).toBeDefined()
        expect(!!button(container, 'teams.disconnect')).toBe(role === 'admin')
    })

    it('lets a team admin invite a member with the least privileged role', async () => {
        vi.mocked(changeTeam).mockResolvedValue({ email_sent: true })
        const container = await render(true)
        expect(container.textContent).toContain('staff@example.org')
        expect(container.textContent).not.toContain('teams.create')
        const invite = [...container.querySelectorAll('button')].find(node => node.textContent === 'teams.invite')!
        await act(async () => invite.click())
        const form = container.querySelector<HTMLFormElement>('form')!
        expect(form.textContent).toContain('teams.signInHint')
        form.querySelector<HTMLInputElement>('input[type=email]')!.value = 'new@example.org'
        await act(async () => form.requestSubmit())
        expect(vi.mocked(changeTeam).mock.calls[0][0]).toEqual({ action: 'invite', email: 'new@example.org', role: 'member', team: 'team' })
        expect(refreshUser).toHaveBeenCalled()
    })

    it('lets a platform admin create a team with an existing first admin', async () => {
        user.role = 'admin'
        vi.mocked(changeTeam).mockResolvedValue({})
        const container = await render(true)
        const create = [...container.querySelectorAll('button')].find(node => node.textContent === 'teams.create')!
        await act(async () => create.click())
        const form = container.querySelector<HTMLFormElement>('form')!
        expect(form.textContent).toContain('teams.signInHint')
        form.querySelector<HTMLInputElement>('input[name=name]')!.value = 'South'
        form.querySelector<HTMLInputElement>('input[type=email]')!.value = 'lead@example.org'
        await act(async () => form.requestSubmit())
        expect(vi.mocked(changeTeam).mock.calls[0][0]).toEqual({ action: 'create', name: 'South', admin_email: 'lead@example.org' })
    })
})

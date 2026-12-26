import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import type { Party, ZevAccessGrant, ZevPartyRole } from '../src/types/api'

// ZEV settings → People & access (#761): every person's access on its own row.

vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (key: string, values?: Record<string, string>) => (values?.name ? `${key}:${values.name}` : key) }),
}))
const pushToast = vi.fn()
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast }) }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { id: 1 }, refreshUser: vi.fn() }) }))
vi.mock('../src/lib/dates', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../src/lib/dates')>()),
    todayBusinessIso: () => '2026-06-15',
}))
vi.mock('../src/lib/appSettings', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../src/lib/appSettings')>()),
    useAppSettings: () => ({ settings: { date_format_short: 'dd.MM.yyyy' } }),
}))
vi.mock('../src/lib/api/teams', () => ({ fetchTeams: vi.fn(), fetchTeamOffers: vi.fn(), closeOffer: vi.fn(), endTeamAccess: vi.fn() }))
vi.mock('../src/lib/api/zev', () => ({
    fetchParties: vi.fn(),
    fetchBuildings: vi.fn().mockResolvedValue([]),
    fetchPartyRoles: vi.fn(),
    fetchZevAccess: vi.fn(),
    createParty: vi.fn(),
    updateParty: vi.fn(),
    deleteParty: vi.fn(),
    assignPartyRole: vi.fn(),
    endPartyRole: vi.fn(),
    createZevAccess: vi.fn(),
    updateZevAccess: vi.fn(),
    revokeZevAccess: vi.fn(),
    resendZevInvitation: vi.fn(),
}))

import { fetchTeams, fetchTeamOffers, closeOffer, endTeamAccess } from '../src/lib/api/teams'
import { createZevAccess, fetchParties, fetchPartyRoles, fetchZevAccess, revokeZevAccess, updateParty, updateZevAccess } from '../src/lib/api/zev'
import { ZevPeopleSection } from '../src/features/zev/ZevPeopleSection'
import { waitForCondition } from './helpers/waitForCondition'

const user = (id: number, email: string) => ({ id, email, first_name: '', last_name: '', pending_invitation: false })
const party = (id: string, name: string, over: Partial<Party> = {}): Party => ({
    id, zev: 'z1', kind: 'person', title: '', first_name: '', last_name: name, organisation_name: '', name_addition: '',
    email: '', phone: '', address_line1: '', address_line2: '', postal_code: '', city: '', notes: '',
    display_name: name, participations: [], roles: [], accounts: [], created_at: '', updated_at: '', ...over,
})
const role = (id: string, partyId: string, name: string, kind: ZevPartyRole['role']): ZevPartyRole => ({
    id, zev: 'z1', party: partyId, party_display_name: name, role: kind, valid_from: '2026-01-01', valid_to: null,
    created_at: '', updated_at: '',
})
const entry = (id: string, account: ReturnType<typeof user>, over: Partial<ZevAccessGrant> = {}): ZevAccessGrant => ({
    id, zev: 'z1', role: 'manager', valid_from: '2026-01-01', valid_to: null, is_active: true, granted_by: null,
    created_at: '', user: account, source: 'grant', ...over,
})

const paula = user(7, 'paula@example.com')
const lena = user(8, 'lena@example.com')
const bookkeeper = user(9, 'books@example.com')

const cleanups: (() => void)[] = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))
beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(fetchTeams).mockResolvedValue([])
    vi.mocked(fetchTeamOffers).mockResolvedValue([])
    vi.mocked(updateParty).mockResolvedValue(party('c1', 'Verwaltung Nord'))
    vi.mocked(fetchParties).mockResolvedValue([
        party('p1', 'Paula', { participations: [{ id: 'x', valid_from: '2026-01-01', valid_to: null }], accounts: [{ id: 7, email: paula.email, full_name: '', is_active: true }] }),
        party('p2', 'Lena', { participations: [{ id: 'y', valid_from: '2026-01-01', valid_to: null }], accounts: [{ id: 8, email: lena.email, full_name: '', is_active: true }] }),
        party('c1', 'Verwaltung Nord', { kind: 'organisation', organisation_name: 'Verwaltung Nord', email: 'nord@example.com' }),
    ])
    vi.mocked(fetchPartyRoles).mockResolvedValue([role('r1', 'p1', 'Paula', 'issuer'), role('r2', 'p2', 'Lena', 'landowner')])
    vi.mocked(fetchZevAccess).mockResolvedValue([
        entry('role-r1-7', paula, { source: 'role', party_role: { role: 'issuer', party: 'p1', party_display_name: 'Paula' } }),
        entry('g9', bookkeeper, { role: 'viewer' }),
    ])
    vi.mocked(createZevAccess).mockResolvedValue({ ...entry('g10', lena, { role: 'viewer' }), email_sent: true })
    vi.mocked(updateZevAccess).mockResolvedValue(entry('g9', bookkeeper))
    vi.mocked(revokeZevAccess).mockResolvedValue(undefined)
})

async function render(canManage = true, sharedTeam?: string) {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    cleanups.push(() => { act(() => root.unmount()); container.remove() })
    await act(async () => root.render(
        createElement(MantineProvider, null,
            createElement(QueryClientProvider, { client }, createElement(ZevPeopleSection, { zevId: 'z1', canManage, sharedTeam }))),
    ))
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)) })
    return container
}

// A person is a row of the contacts table or of the roles sheet.
const rowOf = (container: Element, name: string) =>
    Array.from(container.querySelectorAll('tr.people-row, .zev-role-row')).find((row) => row.textContent?.includes(name))!
const button = (row: Element, label: string) =>
    Array.from(row.querySelectorAll('button')).find((item) => item.textContent?.includes(label))!
const menuItem = (label: string) =>
    Array.from(document.querySelectorAll<HTMLElement>('[role="menuitem"]')).find((item) => item.textContent?.includes(label))
async function openMenu(row: Element, label: string) {
    await act(async () => row.querySelector<HTMLButtonElement>('button[aria-haspopup="menu"]')!.click())
    await waitForCondition(() => menuItem(label) !== undefined, `menu item ${label}`)
    return menuItem(label)!
}
const levelSelect = (form: Element) =>
    Array.from(form.querySelectorAll('select')).find((select) => Array.from(select.options).some((option) => option.value === 'manager'))!

const otherId = 'b5085648-67e4-4383-9f5d-b9ae339b1530'
const knownTeam = { id: '28e79f88-5652-4bac-8819-3517171cc542', name: 'Nord', can_edit: false }
const viewerOffer = {
    id: 'offer', team: knownTeam.id, role: 'viewer' as const, expires_on: '2026-06-21', valid_from: null,
    valid_to: null, organisation: null, organisation_name: '', replaces: null,
}
const linkedParty = party('c1', 'Verwaltung Nord', { kind: 'organisation', team: knownTeam.id, team_name: knownTeam.name })
async function chooseTeam(form: HTMLFormElement, id: string) {
    const option = () => form.querySelector<HTMLOptionElement>(`option[value="${id}"]`)
    await waitForCondition(() => !!option(), 'team choice')
    const select = option()!.closest('select')!
    await act(async () => {
        select.value = id
        select.dispatchEvent(new Event('change', { bubbles: true }))
    })
}

describe('ZevPeopleSection', () => {
    it('shows individual access on the issuer row without an empty team card', async () => {
        const container = await render()
        // Roles and other people.
        expect(container.querySelectorAll('section.card, section.table-card')).toHaveLength(2)
        const issuer = rowOf(container, 'Paula')
        // The role heading says the login manages; the row names the login without a tag.
        expect(issuer.textContent).not.toContain('pages.zevSettings.access.managesByRole')
        expect(issuer.textContent).toContain('paula@example.com')
    })

    it('gives a landowner read-only access from its row', async () => {
        const container = await render()
        const landowner = rowOf(container, 'Lena')
        expect(landowner.textContent).toContain('pages.zevSettings.access.none')
        await act(async () => { button(landowner, 'pages.zevSettings.access.add').click() })
        const form = container.querySelector<HTMLFormElement>('.form-modal form')!
        expect(form.querySelector<HTMLSelectElement>('select option[value="p2"]')?.selected).toBe(true)
        await act(async () => { form.requestSubmit() })
        expect(createZevAccess).toHaveBeenCalledWith('z1', { party: 'p2', role: 'viewer', valid_to: null })
    })

    it('invites a contact as manager when chosen', async () => {
        const container = await render()
        const contact = rowOf(container, 'Verwaltung Nord')
        await act(async () => { button(contact, 'pages.zevSettings.access.invite').click() })
        const form = container.querySelector<HTMLFormElement>('.form-modal form')!
        const select = levelSelect(form)
        await act(async () => {
            select.value = 'manager'
            select.dispatchEvent(new Event('change', { bubbles: true }))
        })
        await act(async () => { form.requestSubmit() })
        expect(createZevAccess).toHaveBeenCalledWith('z1', { party: 'c1', role: 'manager', valid_to: null })
    })

    it('lists a login given access by email, with its actions in the row menu', async () => {
        const container = await render()
        const books = rowOf(container, 'books@example.com')
        expect(books.textContent).toContain('pages.zevSettings.access.level.viewer')
        expect(books.querySelector('.badge-neutral, .badge-info')).toBeNull()
        // One quiet menu, no row of buttons.
        expect(books.querySelectorAll('button')).toHaveLength(1)
        await act(async () => { (await openMenu(books, 'pages.zevSettings.access.makeManager')).click() })
        expect(updateZevAccess).toHaveBeenCalledWith('z1', 'g9', { role: 'manager' })
        await act(async () => { (await openMenu(books, 'pages.zevSettings.access.revoke')).click() })
        expect(document.body.textContent).toContain('pages.zevSettings.access.revokeTitle')
    })

    it('reports an empty "Give access" form next to its field, not in a toast', async () => {
        const container = await render()
        await act(async () => { button(container.querySelector('.people-rows-header')!, 'pages.zevSettings.access.add').click() })
        const form = container.querySelector<HTMLFormElement>('.form-modal form')!
        expect(form.closest('.form-modal')?.querySelector('h2')?.textContent).toBe('pages.zevSettings.access.formTitle')
        await act(async () => { form.requestSubmit() })
        const input = form.querySelector<HTMLInputElement>('input[type="email"]')!
        expect(input.getAttribute('aria-invalid')).toBe('true')
        expect(document.activeElement).toBe(input)
        expect(form.querySelector('.field-error')?.textContent).toBe('pages.zevSettings.access.emailRequired')
        expect(pushToast).not.toHaveBeenCalled()
        expect(createZevAccess).not.toHaveBeenCalled()
    })

    it('does not repeat a login that is the contact\'s own email', async () => {
        vi.mocked(fetchParties).mockResolvedValue([
            party('c2', 'Marco', { email: 'marco@example.com', accounts: [{ id: 11, email: 'marco@example.com', full_name: '', is_active: true }] }),
        ])
        vi.mocked(fetchPartyRoles).mockResolvedValue([])
        vi.mocked(fetchZevAccess).mockResolvedValue([entry('g11', user(11, 'marco@example.com'), { role: 'viewer' })])
        const container = await render()
        const row = rowOf(container, 'Marco')
        expect(row.textContent?.match(/marco@example\.com/g)).toHaveLength(1)
    })

    it('marks a pending invitation as a warning, with the resend in the menu', async () => {
        vi.mocked(fetchZevAccess).mockResolvedValue([
            entry('g9', { ...bookkeeper, pending_invitation: true }, { role: 'viewer' }),
        ])
        const container = await render()
        const books = rowOf(container, 'books@example.com')
        expect(books.closest('.issue-scope')?.querySelector('.issue-legend')?.textContent).toContain('common.needsAttention')
        expect(books.querySelector('.issue-text--warning')?.textContent).toContain('pages.zevSettings.access.pending')
        expect(books.querySelector('.badge-warning')).toBeNull()
        await openMenu(books, 'pages.zevSettings.access.resend')
    })

    it('shows Delete for a contact nobody depends on', async () => {
        vi.mocked(fetchParties).mockResolvedValue([party('c3', 'Hans', { email: 'hans@example.com' })])
        vi.mocked(fetchPartyRoles).mockResolvedValue([])
        vi.mocked(fetchZevAccess).mockResolvedValue([])
        const container = await render()
        const hans = rowOf(container, 'Hans')
        expect(button(hans, 'common.edit') ?? hans.querySelector('button[aria-label="common.edit"]')).toBeTruthy()
        expect(hans.querySelector('button[aria-label="common.edit"]')!.textContent).toBe('')
        const remove = hans.querySelector('button[aria-label="common.deleteNamed:Hans"]')!
        expect(remove.textContent).toBe('')
        expect(remove.classList.contains('button-destructive')).toBe(true)
    })

    async function openTeamForm(container: HTMLElement) {
        await act(async () => button(container.querySelector('.people-rows-header')!, 'pages.zevSettings.access.add').click())
        const form = container.querySelector<HTMLFormElement>('.form-modal form')!
        await chooseTeam(form, 'team')
        return form
    }

    it('validates an ID and submits a shared link as one viewer offer', async () => {
        vi.mocked(createZevAccess).mockResolvedValue({ offer: viewerOffer })
        const form = await openTeamForm(await render())
        const input = form.querySelector<HTMLInputElement>('input[autocomplete="off"]')!
        const paste = (value: string) => act(async () => {
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, value)
            input.dispatchEvent(new Event('input', { bubbles: true }))
        })
        await paste('incomplete')
        await act(async () => form.requestSubmit())
        expect(document.activeElement).toBe(input)
        expect(form.querySelector('.field-error')?.textContent).toBe('teams.invalidId')
        expect(createZevAccess).not.toHaveBeenCalled()
        await paste(`${window.location.origin}/zev-settings/people?team=${knownTeam.id}`)
        await act(async () => form.requestSubmit())
        expect(createZevAccess).toHaveBeenCalledWith('z1', { team: knownTeam.id, role: 'viewer', valid_to: null })
        expect(pushToast).toHaveBeenCalledWith('teams.sent', 'success')
    })

    it('avoids a late offer confirmation after leaving the community', async () => {
        let finish!: () => void
        vi.mocked(createZevAccess).mockImplementationOnce(() => new Promise(resolve => {
            finish = () => resolve({ offer: viewerOffer })
        }))
        const container = await render(true, knownTeam.id)
        await act(async () => container.querySelector<HTMLFormElement>('.form-modal form')!.requestSubmit())
        expect(createZevAccess).toHaveBeenCalledOnce()
        cleanups.pop()!()
        await act(async () => finish())
        expect(pushToast).not.toHaveBeenCalled()
    })

    it('offers visible teams by name and rejects duplicate grants', async () => {
        vi.mocked(fetchTeams).mockResolvedValue([knownTeam, { ...knownTeam, id: otherId, name: 'South' }])
        vi.mocked(fetchZevAccess).mockResolvedValue([entry('existing', paula, { user: null, team: knownTeam })])
        const container = await render()
        const form = await openTeamForm(container)
        await act(async () => form.requestSubmit())
        expect(form.querySelector('.field-error')?.textContent).toBe('teams.chooseOrEnter')
        expect(createZevAccess).not.toHaveBeenCalled()
        await chooseTeam(form, knownTeam.id)
        await act(async () => form.requestSubmit())
        expect(form.querySelector('.field-error')?.textContent).toBe('teams.alreadyGranted')
        await chooseTeam(form, otherId)
        expect(form.textContent).toContain('South')
        expect(form.querySelector('input[type=email]')).toBeNull()
        await act(async () => form.requestSubmit())
        expect(createZevAccess).toHaveBeenCalledWith('z1', { team: otherId, role: 'viewer', valid_to: null })
    })

    it('offers role-based management only for teams and only on an available organisation', async () => {
        const container = await render(true, knownTeam.id)
        const form = container.querySelector<HTMLFormElement>('.form-modal form')!
        expect(form.querySelector('option[value=role]')).toBeNull()
        await chooseTeam(form, 'manager')
        await chooseTeam(form, 'role')
        expect(form.textContent).toContain('Verwaltung Nord')
        expect(form.textContent).toContain('teams.linkHint')
        expect(createZevAccess).not.toHaveBeenCalled()
        await act(async () => form.requestSubmit())
        expect(createZevAccess).toHaveBeenCalledWith('z1', { team: knownTeam.id, role: 'manager', organisation: 'c1' })
        expect(updateParty).not.toHaveBeenCalled()
    })

    it('shows pending terms and lets a manager withdraw only the offer', async () => {
        vi.mocked(fetchTeamOffers).mockResolvedValue([{
            id: 'offer', team: knownTeam.id, role: 'manager', expires_on: '2026-06-21', valid_from: null,
            valid_to: null, organisation: 'c1', organisation_name: 'Nord', replaces: null,
        }])
        const container = await render()
        expect(container.textContent).toContain('teams.roleTerms:Nord')
        await act(async () => button(container, 'teams.cancelOffer').click())
        expect(closeOffer).not.toHaveBeenCalled()
        await act(async () => button(document.querySelector('.confirm-dialog')!, 'teams.cancelOffer').click())
        expect(closeOffer).toHaveBeenCalledWith(knownTeam.id, 'offer')
        expect(revokeZevAccess).not.toHaveBeenCalled()
    })

    it('refreshes pending offers and granted access when another admin already handled an offer', async () => {
        vi.mocked(fetchTeamOffers).mockResolvedValueOnce([{
            id: 'offer', team: knownTeam.id, role: 'viewer', expires_on: '2026-06-21', valid_from: null,
            valid_to: null, organisation: null, organisation_name: '', replaces: null,
        }])
        vi.mocked(closeOffer).mockRejectedValueOnce({ isAxiosError: true, response: { status: 404 } })
        const container = await render()
        await act(async () => button(container, 'teams.cancelOffer').click())
        await act(async () => button(document.querySelector('.confirm-dialog')!, 'teams.cancelOffer').click())
        await waitForCondition(() => !container.textContent?.includes('teams.cancelOffer'), 'withdrawn offer removed')
        expect(fetchTeamOffers).toHaveBeenCalledTimes(2)
        expect(fetchZevAccess).toHaveBeenCalledTimes(2)
        expect(pushToast).toHaveBeenCalledWith('teams.accessChanged', 'error')
    })

    it('requires the end date when chosen and clears it when switching back', async () => {
        const container = await render(true, knownTeam.id)
        const form = container.querySelector<HTMLFormElement>('.form-modal form')!
        await chooseTeam(form, 'date')
        await act(async () => form.requestSubmit())
        expect(form.textContent).toContain('teams.dateRequired')
        expect(createZevAccess).not.toHaveBeenCalled()
        await chooseTeam(form, 'open')
        await act(async () => form.requestSubmit())
        expect(createZevAccess).toHaveBeenCalledWith('z1', { team: knownTeam.id, role: 'viewer', valid_to: null })
    })

    it('groups the roster once and confirms unlinking separately from the grant', async () => {
        vi.mocked(fetchParties).mockResolvedValue([linkedParty])
        const team = { ...knownTeam, members: [bookkeeper] }
        vi.mocked(fetchZevAccess).mockResolvedValue([
            entry('direct', bookkeeper, { role: 'viewer' }),
            entry('team-grant', bookkeeper, { user: null, team, role: 'viewer' }),
            entry('derived', bookkeeper, { user: null, team, source: 'role',
                party_role: { party: 'c1', party_display_name: 'Nord', role: 'issuer' } }),
        ])
        const container = await render()
        expect(rowOf(container, bookkeeper.email).textContent).toContain('teams.direct')
        expect(rowOf(container, bookkeeper.email).textContent).toContain('teams.via:Nord')
        const rosters = container.querySelectorAll('details')
        const teamRows = [...rosters].filter(node => node.textContent?.includes('teams.members'))
        expect(teamRows).toHaveLength(1)
        expect(teamRows[0].textContent).toContain(bookkeeper.email)
        const section = container.querySelector('section.team-card')!
        expect(section.textContent).toContain('pages.zevSettings.access.level.manager')
        const sources = section.querySelectorAll('.team-access-source')
        expect(sources).toHaveLength(2)
        expect(sources[0].textContent).toContain('teams.grant')
        expect(sources[1].textContent).toContain('teams.through:Verwaltung Nord')
        await act(async () => button(sources[1], 'teams.unlink').click())
        expect(updateParty).not.toHaveBeenCalled()
        expect(document.body.textContent).toContain('teams.unlinkHint:Nord')
        await act(async () => document.querySelector<HTMLButtonElement>('.confirm-dialog .button-danger')!.click())
        expect(updateParty).toHaveBeenCalledWith('c1', { team: null })
        expect(revokeZevAccess).not.toHaveBeenCalled()
    })

    it('confirms ending all team sources as a single action', async () => {
        vi.mocked(fetchParties).mockResolvedValue([linkedParty])
        vi.mocked(fetchZevAccess).mockResolvedValue([entry('direct', paula, { user: null, team: knownTeam })])
        const container = await render()
        await act(async () => button(container, 'teams.disconnect').click())
        expect(endTeamAccess).not.toHaveBeenCalled()
        await act(async () => button(document.querySelector('.confirm-dialog')!, 'teams.disconnect').click())
        expect(endTeamAccess).toHaveBeenCalledWith(knownTeam.id, 'z1')
        expect(revokeZevAccess).not.toHaveBeenCalled()
        expect(updateParty).not.toHaveBeenCalled()
    })

    it('confirms team-wide promotion, keeps the scheduled start and end', async () => {
        const valid_to = '2026-12-31'
        vi.mocked(fetchZevAccess).mockResolvedValue([
            entry('scheduled', paula, {
                user: null, team: knownTeam, role: 'viewer', valid_from: '2026-08-01', valid_to, is_active: false,
            }),
        ])
        const container = await render()
        const source = container.querySelector('.team-access-source')!
        expect(source.textContent).toContain('pages.zevSettings.access.starts')
        await act(async () => (await openMenu(source, 'pages.zevSettings.access.makeManager')).click())
        expect(updateZevAccess).not.toHaveBeenCalled()
        const dialog = document.querySelector('.confirm-dialog')!
        expect(dialog.textContent).toContain('pages.zevSettings.access.promoteTeam:Nord')
        expect(dialog.textContent).toContain('teams.keepStart')
        await act(async () => button(dialog, 'pages.zevSettings.access.makeManager').click())
        expect(updateZevAccess).toHaveBeenCalledWith('z1', 'scheduled', { role: 'manager' })
    })

    it('offers an earlier team start only through a separate confirmed action', async () => {
        vi.mocked(fetchZevAccess).mockResolvedValue([entry('planned', paula, {
            user: null, team: knownTeam, role: 'viewer', valid_from: '2026-08-01', is_active: false,
        })])
        const container = await render()
        await act(async () => (await openMenu(container.querySelector('.team-access-source')!, 'teams.earlier')).click())
        expect(updateZevAccess).not.toHaveBeenCalled()
        const dialog = document.querySelector('.confirm-dialog')!
        expect(dialog.textContent).toContain('teams.earlierHint:Nord')
        await act(async () => button(dialog, 'teams.sendOffer').click())
        expect(updateZevAccess).toHaveBeenCalledWith('z1', 'planned', { start_today: true })
    })

    it('also preserves a personal grant’s end date when the level changes', async () => {
        const valid_to = '2026-12-31'
        vi.mocked(fetchZevAccess).mockResolvedValue([entry('personal', bookkeeper, { role: 'viewer', valid_to })])
        const container = await render()
        const books = rowOf(container, bookkeeper.email)
        await act(async () => (await openMenu(books, 'pages.zevSettings.access.makeManager')).click())
        expect(updateZevAccess).toHaveBeenCalledWith('z1', 'personal', { role: 'manager' })
    })

    it('gives a viewer no access controls', async () => {
        vi.mocked(fetchZevAccess).mockResolvedValue([
            entry('direct', bookkeeper),
            entry('grant', paula, { user: null, team: { ...knownTeam, members: [bookkeeper] } }),
        ])
        const container = await render(false)
        const section = container.querySelector('section.team-card')!
        expect(section.textContent).toContain('Nord')
        expect(section.querySelector('button, details')).toBeNull()
        expect(section.textContent).not.toContain(bookkeeper.email)
        expect(rowOf(container, bookkeeper.email).textContent).not.toContain('teams.via')
        expect(fetchTeams).not.toHaveBeenCalled()
        expect(fetchTeamOffers).not.toHaveBeenCalled()
        expect(rowOf(container, 'Lena').querySelectorAll('button')).toHaveLength(0)
        expect(rowOf(container, 'books@example.com').querySelectorAll('button')).toHaveLength(0)
    })
})

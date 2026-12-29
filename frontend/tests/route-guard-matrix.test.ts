import { describe, it, expect, vi } from 'vitest'
import { createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { act } from 'react'
import { MemoryRouter, Outlet, useLocation } from 'react-router-dom'
import { MantineProvider } from '@mantine/core'
import { AppRoutes } from '../src/components/AppRoutes'
import type { ShellRole } from '../src/lib/communityAccess'

// The enrolment gate has its own tests (mfa.test.ts); the shell under test
// here is not what is being asserted about.
vi.mock('../src/components/MfaEnrolmentGate', () => ({
    MfaEnrolmentGate: ({ children }: { children: unknown }) => children,
}))

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (k: string) => k,
        i18n: { language: 'en', changeLanguage: vi.fn() },
    }),
}))

const pushToast = vi.fn()
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast }) }))
const mockAuth = vi.fn()
const renderPage = vi.hoisted(() => vi.fn())

vi.mock('../src/lib/auth', () => ({
    useAuth: () => mockAuth(),
}))

const mockManaged = vi.fn(() => ({}))

vi.mock('../src/lib/managedZev', () => ({
    ManagedZevProvider: (props: { children: unknown }) => props.children,
    useManagedZev: () => ({
        refetch: async () => ({ data: (mockManaged() as { managedZevs: unknown[] }).managedZevs }),
        ...mockManaged(),
    }),
    useOptionalManagedZev: () => mockManaged(),
}))

vi.mock('../src/components/Layout', () => ({
    Layout: () => createElement(Outlet),
}))

// Observe the period alias before navigation; both allowance and denial end at /.
vi.mock('../src/components/RouteAliases', async (importOriginal) => {
    const actual = await importOriginal<typeof import('../src/components/RouteAliases')>()
    const PeriodsAliasMarker = marker('periods-alias')
    return {
        ...actual,
        AliasNavigate: ({ to }: { to: string }) => to === '/'
            ? createElement(PeriodsAliasMarker)
            : createElement(actual.AliasNavigate, { to }),
    }
})

function marker(id: string) {
    return function PageMarker() {
        renderPage(id)
        const { pathname, search, state } = useLocation()
        return createElement('div', {
            'data-testid': `page-${id}`,
            'data-location': `${pathname}${search}`,
            'data-location-state': JSON.stringify(state),
        }, id)
    }
}

vi.mock('../src/pages/DashboardPage', () => ({ DashboardPage: marker('dashboard') }))
vi.mock('../src/pages/HomePage', () => ({ HomePage: marker('home') }))
vi.mock('../src/pages/InitialPasswordPage', () => ({ InitialPasswordPage: marker('initial-password') }))
vi.mock('../src/pages/AccountProfilePage', () => ({ AccountProfilePage: marker('account') }))
vi.mock('../src/pages/AdminDashboardPage', () => ({ AdminDashboardPage: marker('admin') }))
vi.mock('../src/pages/AdminSystemSettingsPage', () => ({ AdminSystemSettingsPage: marker('admin-system-settings') }))
vi.mock('../src/pages/AdminPdfTemplatesPage', () => ({ AdminPdfTemplatesPage: marker('admin-pdf-templates') }))
vi.mock('../src/pages/AdminEmailTemplatesPage', () => ({ AdminEmailTemplatesPage: marker('admin-email-templates') }))
vi.mock('../src/pages/AdminInvoicesPage', () => ({ AdminInvoicesContent: marker('admin-invoices') }))
vi.mock('../src/pages/AdminAuditLogsPage', () => ({ AuditLogsPage: marker('audit-logs') }))
vi.mock('../src/pages/AdminAccountsPage', () => ({ AdminAccountsPage: marker('admin-accounts') }))
vi.mock('../src/pages/AdminCredentialsPage', () => ({ AdminCredentialsPage: marker('admin-credentials') }))
vi.mock('../src/pages/ZevListPage', () => ({ ZevListPage: marker('admin-zevs') }))
vi.mock('../src/pages/ParticipantsPage', () => ({ ParticipantsPage: marker('participants') }))
vi.mock('../src/pages/ZevSettingsPage', () => ({
    ZevSettingsTabRoute: marker('zev-settings'),
}))
vi.mock('../src/pages/MeteringPointsPage', () => ({ MeteringPointsPage: marker('metering-points') }))
vi.mock('../src/pages/MeteringChartPage', () => ({ MeteringChartPage: marker('metering-chart') }))
vi.mock('../src/pages/TariffsHubPage', () => ({ TariffsHubPage: marker('tariffs') }))
vi.mock('../src/pages/InvoicesPage', () => ({ InvoicesContent: marker('invoices') }))
vi.mock('../src/pages/DocumentsPage', () => ({ DocumentsPage: marker('my-documents') }))
vi.mock('../src/pages/ParticipantDocumentsPage', () => ({ ParticipantDocumentsPage: marker('participant-documents') }))
vi.mock('../src/pages/MyMeteringPointsPage', () => ({ MyMeteringPointsPage: marker('my-metering-points') }))
vi.mock('../src/pages/InvoiceDetailPage', () => ({ InvoiceDetailPage: marker('invoice-detail') }))
vi.mock('../src/pages/ReportsPage', () => ({ ReportsPage: marker('reports') }))
vi.mock('../src/pages/FeasibilityCalculatorPage', () => ({ FeasibilityCalculatorPage: marker('feasibility') }))
vi.mock('../src/pages/ImportsPage', () => ({ ImportsContent: marker('imports') }))
vi.mock('../src/pages/LoginPage', () => ({ LoginPage: marker('login') }))
vi.mock('../src/pages/InitialCommunityPage', () => ({ InitialCommunityPage: marker('community-setup') }))
vi.mock('../src/pages/VerifyEmailPage', () => ({ VerifyEmailPage: marker('verify-email') }))
vi.mock('../src/pages/ConfirmEmailChangePage', () => ({ ConfirmEmailChangePage: marker('confirm-email-change') }))
vi.mock('../src/pages/OAuthCallbackPage', () => ({ OAuthCallbackPage: marker('oauth') }))
vi.mock('../src/pages/ParticipantOnboardingPage', () => ({ ParticipantOnboardingPage: marker('join') }))
vi.mock('../src/pages/PrivacyPage', () => ({ PrivacyPage: marker('privacy') }))
vi.mock('../src/pages/MagicSignInPage', () => ({ MagicSignInPage: marker('sign-in') }))
vi.mock('../src/pages/PublicInvoicePage', () => ({ PublicInvoicePage: marker('public-invoice') }))
vi.mock('../src/pages/NotFoundPage', () => ({ NotFoundPage: marker('not-found') }))
// The embedded page mocks supply the route markers.
vi.mock('../src/pages/BillingHubPage', () => ({ BillingHubPage: marker('billing-hub') }))
vi.mock('../src/pages/AdminOverviewHubPage', () => ({ AdminOverviewHubPage: marker('admin-overview-hub') }))
vi.mock('../src/pages/AdminAccountsHubPage', () => ({ AdminAccountsHubPage: marker('admin-accounts-hub') }))
vi.mock('../src/pages/AdminTemplatesHubPage', () => ({ AdminTemplatesHubPage: marker('admin-templates-hub') }))
vi.mock('../src/pages/AdminSystemHealthPanel', () => ({ AdminSystemHealthPanel: marker('admin-system-health') }))

function mockPersona(persona: ShellRole) {
    const role = persona === 'admin' ? 'admin' : 'user'
    mockManaged.mockReturnValue(persona === 'none' ? {} : { relation: persona })
    mockAuth.mockReturnValue({
        isAuthenticated: true,
        refreshUser: vi.fn(async () => mockAuth().user),
        isLoading: false,
        isImpersonating: false,
        impersonator: null,
        user: {
            id: 7,
            username: `${role}@example.com`,
            email: `${role}@example.com`,
            first_name: '',
            last_name: '',
            role,
            must_change_password: false,
            preferred_zev: null,
        },
    })
}

async function renderPath(path: string) {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    await act(async () => {
        root.render(
            createElement(
                MemoryRouter,
                { initialEntries: [path] },
                // Mantine context for the lazy-loading fallback (PageSkeleton).
                createElement(MantineProvider, null, createElement(AppRoutes)),
            ),
        )
    })
    return {
        shows: (id: string) => container.querySelector(`[data-testid="page-${id}"]`) !== null,
        location: () => container.querySelector('[data-location]')?.getAttribute('data-location'),
        state: () => JSON.parse(container.querySelector('[data-location-state]')?.getAttribute('data-location-state') ?? 'null'),
        unmount: () => {
            act(() => root.unmount())
            container.remove()
        },
    }
}

// path → [page marker when allowed] × per-role expectation.
// DENY lands on "/" (role-aware home marker) via ProtectedRoute — that is what
// makes a wrong guard fail here instead of staying green.
const MATRIX: Array<{ path: string; marker: string; allow: Record<ShellRole, boolean> }> = [
    { path: '/', marker: 'home', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: true } },
    { path: '/account/', marker: 'account', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: true } },
    { path: '/account?tab=security', marker: 'account', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: true } },
    { path: '/metering-data', marker: 'metering-chart', allow: { admin: true, manager: true, viewer: true, participant: true, former: false, none: false } },
    { path: '/verify-email?token=example', marker: 'verify-email', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: true } },
    { path: '/oauth/callback', marker: 'oauth', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: true } },
    { path: '/join/example?s=secret', marker: 'join', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: true } },
    { path: '/signin/example', marker: 'sign-in', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: true } },
    { path: '/i/example?s=secret', marker: 'public-invoice', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: true } },
    { path: '/dashboard', marker: 'dashboard', allow: { admin: true, manager: true, viewer: true, participant: true, former: false, none: false } },
    { path: '/analysis', marker: 'dashboard', allow: { admin: true, manager: true, viewer: true, participant: true, former: false, none: false } },
    { path: '/metering/chart', marker: 'metering-chart', allow: { admin: true, manager: true, viewer: true, participant: true, former: false, none: false } },
    { path: '/metering/quality', marker: 'metering-chart', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/metering/imports', marker: 'metering-chart', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/metering-points', marker: 'metering-points', allow: { admin: true, manager: true, viewer: true, participant: true, former: false, none: false } },
    { path: '/metering/points', marker: 'metering-points', allow: { admin: true, manager: true, viewer: true, participant: true, former: false, none: false } },
    { path: '/billing/periods', marker: 'periods-alias', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/billing/invoices', marker: 'billing-hub', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/billing/emails', marker: 'billing-hub', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/documents', marker: 'participant-documents', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    // The old tab of the billing hub redirects to the page of its own.
    { path: '/billing/documents', marker: 'participant-documents', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/billing/statements', marker: 'reports', allow: { admin: true, manager: true, viewer: true, participant: true, former: false, none: false } },
    { path: '/billing/invoices/42', marker: 'invoice-detail', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: false } },
    { path: '/me/statement', marker: 'reports', allow: { admin: false, manager: false, viewer: false, participant: true, former: false, none: false } },
    // My invoices was folded into My documents: the old address lands there.
    { path: '/me/invoices', marker: 'my-documents', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: false } },
    // Open to management shells too: a manager who is also a participant reads what was addressed to them.
    { path: '/me/documents', marker: 'my-documents', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: false } },
    // Open to management shells too: a manager who is also a participant sets up their own energy data there.
    { path: '/me/metering-points', marker: 'my-metering-points', allow: { admin: true, manager: true, viewer: true, participant: true, former: false, none: false } },
    { path: '/reports', marker: 'reports', allow: { admin: true, manager: true, viewer: true, participant: true, former: false, none: false } },
    { path: '/participants', marker: 'participants', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/tariffs', marker: 'tariffs', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/zev-settings', marker: 'zev-settings', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/zev-settings/audit', marker: 'zev-settings', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/feasibility', marker: 'feasibility', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/account', marker: 'account', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: true } },
    // Audit log lives in the ZEV settings hub now: legacy URL redirects into
    // the hub's audit tab (marker = the settings page).
    { path: '/audit-logs', marker: 'zev-settings', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/admin', marker: 'admin-overview-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/zevs', marker: 'admin-overview-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/invoices', marker: 'admin-overview-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/dynamic-sources', marker: 'admin-overview-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/audit', marker: 'admin-overview-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/audit-logs', marker: 'admin-overview-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/health', marker: 'admin-overview-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/accounts', marker: 'admin-accounts-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/accounts/tokens', marker: 'admin-accounts-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/accounts/api-keys', marker: 'admin-accounts-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/api-keys', marker: 'admin-accounts-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/templates', marker: 'admin-templates-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/templates/pdf', marker: 'admin-templates-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/pdf-templates', marker: 'admin-templates-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/email-templates', marker: 'admin-templates-hub', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/admin/system-settings', marker: 'admin-system-settings', allow: { admin: true, manager: false, viewer: false, participant: false, former: false, none: false } },
    { path: '/metering', marker: 'metering-chart', allow: { admin: true, manager: true, viewer: true, participant: true, former: false, none: false } },
    { path: '/billing', marker: 'billing-hub', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/invoices', marker: 'billing-hub', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/invoices/42', marker: 'invoice-detail', allow: { admin: true, manager: true, viewer: true, participant: true, former: true, none: false } },
    { path: '/imports', marker: 'metering-chart', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/metering-data?tab=quality', marker: 'metering-chart', allow: { admin: true, manager: true, viewer: true, participant: false, former: false, none: false } },
    { path: '/metering-data?metering_point=7', marker: 'metering-chart', allow: { admin: true, manager: true, viewer: true, participant: true, former: false, none: false } },
]

describe('route guard matrix (tests AppRoutes, not the guard in isolation)', () => {
    const roles: ShellRole[] = ['admin', 'manager', 'viewer', 'participant', 'former', 'none']
    it.each(MATRIX.flatMap((row) => roles.map((role) => ({ ...row, role }))))('$role: $path', async (row) => {
        mockPersona(row.role)
        renderPage.mockClear()
        const page = await renderPath(row.path)
        try {
            if (row.allow[row.role]) {
                expect(page.shows(row.marker)).toBe(true)
                if (row.path === '/analysis') expect(page.location()).toBe('/dashboard?tab=analysis')
                if (row.marker !== 'home') {
                    expect(page.shows('home')).toBe(false)
                }
            } else {
                expect(page.shows(row.marker)).toBe(false)
                expect(renderPage).not.toHaveBeenCalledWith(row.marker)
                expect(page.shows('home')).toBe(true)
            }
        } finally {
            page.unmount()
        }
    })

    it.each([
        { path: '/login', marker: 'login' },
        { path: '/privacy', marker: 'privacy' },
        { path: '/verify-email?token=example', marker: 'verify-email' },
        { path: '/confirm-email-change?token=example', marker: 'confirm-email-change' },
        { path: '/oauth/callback', marker: 'oauth' },
        { path: '/join/example?s=secret', marker: 'join' },
        { path: '/signin/example', marker: 'sign-in' },
        { path: '/i/example?s=secret', marker: 'public-invoice' },
    ])('keeps $path outside the authentication guard', async (row) => {
        mockPersona('none')
        mockAuth.mockReturnValue({ ...mockAuth(), isAuthenticated: false, user: null })
        const page = await renderPath(row.path)
        try {
            expect(page.shows(row.marker)).toBe(true)
            expect(page.shows('home')).toBe(false)
        } finally {
            page.unmount()
        }
    })

    it('resumes a self-registration on the authenticated home route after MFA enrolment', async () => {
        mockPersona('none')
        Object.assign(mockAuth().user, { may_create_zev: true, memberships: [] })
        const page = await renderPath('/')
        try {
            expect(page.shows('community-setup')).toBe(true)
        } finally {
            page.unmount()
        }
    })

    it.each([
        { relation: 'participant', access: null, disabled: false, allowed: true },
        { relation: 'former', access: null, disabled: false, allowed: true },
        { relation: 'viewer', access: 'viewer', disabled: false, allowed: true },
        { relation: 'manager', access: 'manager', disabled: true, allowed: true },
        { relation: 'manager', access: 'manager', disabled: false, allowed: false },
    ] as const)('keeps the $relation home and checks explicit setup (disabled=$disabled)', async row => {
        mockPersona(row.relation)
        Object.assign(mockAuth().user, {
            may_create_zev: true, memberships: [{ access: row.access, zev_disabled: row.disabled }],
        })
        for (const path of ['/', '/?setup=zev']) {
            const page = await renderPath(path)
            try {
                const setup = path !== '/' && row.allowed
                expect(page.shows('community-setup')).toBe(setup)
                expect(page.shows('home')).toBe(!setup)
            } finally {
                page.unmount()
            }
        }
    })

    it.each([
        { path: '/', expected: '/account', state: null },
        { path: '/dashboard', expected: '/account', state: null },
        { path: '/metering/chart', expected: '/account', state: null },
        { path: '/account?tab=profile', expected: '/account?tab=profile', state: null },
        { path: '/account/', expected: '/account/', state: null },
        { path: '/account/?tab=profile', expected: '/account/?tab=profile', state: null },
    ])(
        'keeps forced password-change access for an account without community access at $path', async ({ path, expected, state }) => {
            mockPersona('none')
            mockAuth().user.must_change_password = true
            const page = await renderPath(path)
            try {
                expect(page.shows('account')).toBe(false)
                expect(page.shows('initial-password')).toBe(true)
                expect(page.location()).toBe(expected)
                expect(page.state()).toEqual(state)
                expect(page.shows('dashboard')).toBe(false)
                expect(page.shows('metering-chart')).toBe(false)
            } finally {
                page.unmount()
            }
        },
    )
})

// #761: the guard follows the relation to the selected community. A viewer
// gets the management pages; a former participant only its invoices.
describe('route guard by relation to the selected community', () => {
    const cases: Array<{ relation: string; path: string; marker: string; allow: boolean }> = [
        { relation: 'viewer', path: '/participants', marker: 'participants', allow: true },
        { relation: 'viewer', path: '/tariffs', marker: 'tariffs', allow: true },
        { relation: 'viewer', path: '/zev-settings/access', marker: 'zev-settings', allow: true },
        { relation: 'viewer', path: '/me/statement', marker: 'reports', allow: false },
        { relation: 'manager', path: '/billing/invoices', marker: 'billing-hub', allow: true },
        { relation: 'former', path: '/me/invoices', marker: 'my-documents', allow: true },
        { relation: 'former', path: '/me/statement', marker: 'reports', allow: false },
        { relation: 'former', path: '/participants', marker: 'participants', allow: false },
        { relation: 'former', path: '/dashboard', marker: 'dashboard', allow: false },
        { relation: 'former', path: '/metering/chart', marker: 'metering-chart', allow: false },
        { relation: 'former', path: '/metering/points', marker: 'metering-points', allow: false },
    ]

    it.each(cases)('$relation → $path', async ({ relation, path, marker, allow }) => {
        mockPersona('participant')
        mockManaged.mockReturnValue({ relation })
        try {
            const page = await renderPath(path)
            expect(page.shows(marker)).toBe(allow)
            if (!allow) expect(page.shows('home')).toBe(true)
            page.unmount()
        } finally {
            mockManaged.mockReturnValue({})
        }
    })
})

describe('scoped manager notifications', () => {
    const dates = 'period_start=2025-10-01&period_end=2025-12-31'
    it.each([
        { path: '/metering/imports', query: 'import=log-1', marker: 'metering-chart' },
        { path: '/billing/invoices', query: dates, marker: 'billing-hub' },
    ])('opens $path in its source community without saving the selection', async ({ path, query, marker }) => {
        mockPersona('former')
        mockAuth().user.memberships = [{ zev: 'source', access: 'manager' }]
        const switchScope = vi.fn()
        const context = { managedZevs: [{ id: 'source' }], setSelectedZevId: switchScope }
        mockManaged.mockReturnValue({ ...context, relation: 'former', selectedZevId: 'old' })
        const link = `${path}?zev=source&${query}&unrelated=drop`
        renderPage.mockClear()
        const switching = await renderPath(link)
        try {
            expect(switchScope).toHaveBeenCalledWith('source', { persist: false })
            expect(renderPage).not.toHaveBeenCalledWith(marker)
        } finally {
            switching.unmount()
        }
        mockManaged.mockReturnValue({ ...context, relation: 'manager', selectedZevId: 'source' })
        const page = await renderPath(link)
        try {
            expect(page.shows(marker)).toBe(true)
            expect(page.location()).toBe(`${path}?${query}`)
            expect(page.state()).toEqual({ notificationScope: { zev: 'source', path: `${path}?${query}` } })
        } finally {
            page.unmount()
        }
    })

    it.each([
        '/metering/imports?zev=source',
        '/metering/imports?zev=source&import=a&import=b',
        '/metering/imports?zev=source&zev=other&import=a',
        '/billing/invoices?zev=source&period_start=2026-01-01&period_start=2026-01-02&period_end=2026-02-01',
        '/metering/imports?zev=gone&import=old',
        '/billing/invoices?zev=source&period_start=2026-01-01',
        `/billing/invoices?zev=source&${dates}`,
        `/billing/invoices?zev=gone&${dates}`,
    ])('does not substitute a different period or community for %s', async link => {
        mockPersona('manager')
        mockAuth().user.memberships = [{ zev: 'source', access: 'manager' }]
        const switchScope = vi.fn()
        mockManaged.mockReturnValue({
            relation: 'manager', selectedZevId: 'other', setSelectedZevId: switchScope,
            managedZevs: [{ id: 'source', start_date: '2026-01-01' }],
        })
        const page = await renderPath(link)
        try {
            expect(page.shows('home')).toBe(true)
            expect(switchScope).not.toHaveBeenCalled()
        } finally {
            page.unmount()
        }
    })
})

describe('metering alert links', () => {
    const dates = 'period_start=2026-03-22&period_end=2026-04-04'
    const link = `/metering/quality?zev=target&${dates}`

    it('selects the managed target before rendering quality from participant scope', async () => {
        mockPersona('participant')
        mockAuth().user.memberships = [{ zev: 'target', access: 'manager' }]
        const switchScope = vi.fn()
        mockManaged.mockReturnValue({
            relation: 'participant', selectedZevId: 'another', managedZevs: [{ id: 'target' }],
            setSelectedZevId: switchScope,
        })
        renderPage.mockClear()
        const switching = await renderPath(link)
        try {
            expect(switchScope).toHaveBeenCalledWith('target', { persist: false })
            expect(renderPage).not.toHaveBeenCalledWith('metering-chart')
        } finally {
            switching.unmount()
        }

        mockManaged.mockReturnValue({ relation: 'manager', selectedZevId: 'target', managedZevs: [{ id: 'target' }] })
        const page = await renderPath(link)
        try {
            expect(page.shows('metering-chart')).toBe(true)
            expect(page.location()).toBe(`/metering/quality?${dates}`)
        } finally {
            page.unmount()
        }
    })

    it.each(['revoked', 'disabled', 'viewer'])('never falls back to the current community for a %s target', async reason => {
        mockPersona('manager')
        mockAuth().user.memberships = [{ zev: 'target', access: reason === 'viewer' ? 'viewer' : 'manager' }]
        mockManaged.mockReturnValue({
            relation: 'manager', selectedZevId: 'another',
            managedZevs: reason === 'revoked' ? [] : [{ id: 'target', disabled_at: reason === 'disabled' ? '2026-01-01' : null }],
        })
        renderPage.mockClear()
        const page = await renderPath(link)
        try {
            expect(page.shows('home')).toBe(true)
            expect(renderPage).not.toHaveBeenCalledWith('metering-chart')
        } finally {
            page.unmount()
        }
    })

    it('keeps the alert and retry focus through membership and community failures', async () => {
        mockPersona('manager')
        mockAuth().user.memberships = [{ zev: 'target', access: 'manager' }]
        mockAuth().refreshUser.mockRejectedValueOnce(new Error('Memberships unavailable'))
        const refetch = vi.fn().mockResolvedValueOnce({ isError: true }).mockResolvedValue({ data: [{ id: 'target' }] })
        mockManaged.mockReturnValue({ relation: 'manager', selectedZevId: 'target', managedZevs: [{ id: 'target' }], isError: true, refetch })
        const page = await renderPath(link)
        const retry = () => document.querySelector<HTMLButtonElement>('[role="alert"] button')!
        try {
            expect(page.shows('home')).toBe(false)
            expect(page.shows('metering-chart')).toBe(false)
            expect(refetch).not.toHaveBeenCalled()
            expect(document.activeElement).toBe(retry())
            await act(async () => retry().click())
            expect(page.shows('metering-chart')).toBe(false)
            expect(document.activeElement).toBe(retry())
            await act(async () => retry().click())
            expect(mockAuth().refreshUser).toHaveBeenCalledTimes(3)
            expect(refetch).toHaveBeenCalledTimes(2)
            expect(page.shows('metering-chart')).toBe(true)
        } finally {
            page.unmount()
        }
    })

    it('rejects a community disabled after the shell loaded', async () => {
        mockPersona('manager')
        mockAuth().user.memberships = [{ zev: 'target', access: 'manager' }]
        mockManaged.mockReturnValue({
            relation: 'manager', selectedZevId: 'target', managedZevs: [{ id: 'target' }],
            refetch: async () => ({ data: [{ id: 'target', disabled_at: '2026-01-01' }] }),
        })
        pushToast.mockClear()
        const page = await renderPath(link)
        try {
            expect(page.shows('home')).toBe(true)
            expect(pushToast).toHaveBeenCalledWith('notifications.unavailable', 'error')
        } finally {
            page.unmount()
        }
    })

    it('checks a new manager grant before rejecting a cached viewer', async () => {
        mockPersona('viewer')
        mockAuth().user.memberships = [{ zev: 'target', access: 'viewer' }]
        mockAuth().refreshUser.mockResolvedValue({ memberships: [{ zev: 'target', access: 'manager' }] })
        mockManaged.mockReturnValue({ relation: 'viewer', selectedZevId: 'target', managedZevs: [{ id: 'target' }] })
        const page = await renderPath(link)
        try {
            expect(page.shows('metering-chart')).toBe(true)
        } finally {
            page.unmount()
        }
    })

    it('applies the password gate before resolving a scoped link', async () => {
        mockPersona('manager')
        mockAuth().user.must_change_password = true
        const page = await renderPath(link)
        try {
            expect(page.location()).toBe('/account')
            expect(mockAuth().refreshUser).not.toHaveBeenCalled()
        } finally {
            page.unmount()
        }
    })

    it('carries only the alert query across sign-in', async () => {
        mockPersona('none')
        mockAuth.mockReturnValue({ ...mockAuth(), isAuthenticated: false, user: null })
        const page = await renderPath(link)
        try {
            expect(page.location()).toBe('/login')
            expect(page.state()).toEqual({ meteringAlert: `?zev=target&${dates}` })
        } finally {
            page.unmount()
        }
    })
})

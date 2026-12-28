import { Children, Suspense, isValidElement, lazy as reactLazy, type ComponentType, type ReactNode } from 'react'
import { Route, Routes, createRoutesFromChildren, matchRoutes, useLocation } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { useTranslation } from 'react-i18next'
import { LinkEntry } from './LinkEntry'
import { Layout } from './Layout'
import { MfaEnrolmentGate } from './MfaEnrolmentGate'
import { MeteringAlertScope } from './MeteringAlertScope'
import { ProtectedRoute } from './ProtectedRoute'
import { AliasNavigate, InvoiceDetailAlias, MeteringDataAlias } from './RouteAliases'
import { PageSkeleton } from './PageSkeleton'
import { useAuth } from '../lib/auth'
import { ManagedZevProvider } from '../lib/managedZev'
import { canResumeCommunitySetup, type ShellRole } from '../lib/communityAccess'

/** Management views of the selected community: readable by admins, managers and viewers (#761). */
const ZEV_SCOPE: ShellRole[] = ['admin', 'manager', 'viewer']
const ACTIVE_SCOPE: ShellRole[] = [...ZEV_SCOPE, 'participant']

/** React's `lazy`, plus `preload()` to fetch the page chunk before the page first renders. */
function lazy<T extends ComponentType<any>>(load: () => Promise<{ default: T }>) {
  // A failed preload changes nothing: rendering the page loads it again and reports the error.
  return Object.assign(reactLazy(load), { preload: () => void load().catch(() => undefined) })
}

const AccountProfilePage = lazy(async () => ({ default: (await import('../pages/AccountProfilePage')).AccountProfilePage }))
const AdminOverviewHubPage = lazy(async () => ({ default: (await import('../pages/AdminOverviewHubPage')).AdminOverviewHubPage }))
const AdminAccountsHubPage = lazy(async () => ({ default: (await import('../pages/AdminAccountsHubPage')).AdminAccountsHubPage }))
const AdminTemplatesHubPage = lazy(async () => ({ default: (await import('../pages/AdminTemplatesHubPage')).AdminTemplatesHubPage }))
const ParticipantDocumentsPage = lazy(async () => ({ default: (await import('../pages/ParticipantDocumentsPage')).ParticipantDocumentsPage }))
const BillingHubPage = lazy(async () => ({ default: (await import('../pages/BillingHubPage')).BillingHubPage }))
const FeasibilityCalculatorPage = lazy(async () => ({ default: (await import('../pages/FeasibilityCalculatorPage')).FeasibilityCalculatorPage }))
const AdminSystemSettingsPage = lazy(async () => ({ default: (await import('../pages/AdminSystemSettingsPage')).AdminSystemSettingsPage }))
const MyEnergyPage = lazy(async () => ({ default: (await import('../pages/MyEnergyPage')).MyEnergyPage }))
const DashboardPage = lazy(async () => ({ default: (await import('../pages/DashboardPage')).DashboardPage }))
const HomePage = lazy(async () => ({ default: (await import('../pages/HomePage')).HomePage }))
const ReportsPage = lazy(async () => ({ default: (await import('../pages/ReportsPage')).ReportsPage }))
const InvoiceDetailPage = lazy(async () => ({ default: (await import('../pages/InvoiceDetailPage')).InvoiceDetailPage }))
const MyMeteringPointsPage = lazy(async () => ({ default: (await import('../pages/MyMeteringPointsPage')).MyMeteringPointsPage }))
const DocumentsPage = lazy(async () => ({ default: (await import('../pages/DocumentsPage')).DocumentsPage }))
const LoginPage = lazy(async () => ({ default: (await import('../pages/LoginPage')).LoginPage }))
const MeteringChartPage = lazy(async () => ({ default: (await import('../pages/MeteringChartPage')).MeteringChartPage }))
const MeteringPointsPage = lazy(async () => ({ default: (await import('../pages/MeteringPointsPage')).MeteringPointsPage }))
const NotFoundPage = lazy(async () => ({ default: (await import('../pages/NotFoundPage')).NotFoundPage }))
const MagicSignInPage = lazy(async () => ({ default: (await import('../pages/MagicSignInPage')).MagicSignInPage }))
const ParticipantOnboardingPage = lazy(async () => ({ default: (await import('../pages/ParticipantOnboardingPage')).ParticipantOnboardingPage }))
const PrivacyPage = lazy(async () => ({ default: (await import('../pages/PrivacyPage')).PrivacyPage }))
const PublicInvoicePage = lazy(async () => ({ default: (await import('../pages/PublicInvoicePage')).PublicInvoicePage }))
const ParticipantsPage = lazy(async () => ({ default: (await import('../pages/ParticipantsPage')).ParticipantsPage }))
const TariffsHubPage = lazy(async () => ({ default: (await import('../pages/TariffsHubPage')).TariffsHubPage }))
const ConfirmEmailChangePage = lazy(async () => ({ default: (await import('../pages/ConfirmEmailChangePage')).ConfirmEmailChangePage }))
const ForgotPasswordPage = lazy(async () => ({ default: (await import('../pages/ForgotPasswordPage')).ForgotPasswordPage }))
const ResetPasswordPage = lazy(async () => ({ default: (await import('../pages/ResetPasswordPage')).ResetPasswordPage }))
const InitialCommunityPage = lazy(async () => ({ default: (await import('../pages/InitialCommunityPage')).InitialCommunityPage }))
const VerifyEmailPage = lazy(async () => ({ default: (await import('../pages/VerifyEmailPage')).VerifyEmailPage }))
const ZevSettingsTabRoute = lazy(async () => ({ default: (await import('../pages/ZevSettingsPage')).ZevSettingsTabRoute }))
const OAuthCallbackPage = lazy(async () => ({ default: (await import('../pages/OAuthCallbackPage')).OAuthCallbackPage }))

function AuthRouteFallback() {
  const { t } = useTranslation()
  return <div className="app-route-loading">{t('common.loading')}</div>
}

/** A verified signup can resume community setup after a new MFA sign-in. */
function CommunityRoot({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const { pathname, search } = useLocation()
  if (pathname === '/' && canResumeCommunitySetup(user)
      && (user?.memberships?.length === 0 || new URLSearchParams(search).get('setup') === 'community')) {
    return <VerifyEmailPage resume />
  }
  return <ManagedZevProvider>{children}</ManagedZevProvider>
}

function SignInRoute() {
  const { isLoading } = useAuth()
  return isLoading ? <AuthRouteFallback /> : <Outlet />
}

const appRoutes = (
      <>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/privacy" element={<PrivacyPage />} />
        <Route path="/verify-email" element={<LinkEntry field="token"><VerifyEmailPage /></LinkEntry>} />
        {/* Link emailed to a new address: public, the token is the authority. */}
        <Route path="/confirm-email-change" element={<LinkEntry field="token"><ConfirmEmailChangePage /></LinkEntry>} />
        {/* Password recovery: public, the emailed token is the authority. */}
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<LinkEntry field="token"><ResetPasswordPage /></LinkEntry>} />
        <Route element={<SignInRoute />}>
          <Route path="/oauth/callback" element={<OAuthCallbackPage />} />
        </Route>
        {/* Public (QR on invoice): no session, no app chrome. */}
        <Route path="/i/:prefix" element={<LinkEntry field="s"><PublicInvoicePage /></LinkEntry>} />
        <Route path="/signin/:token?" element={<LinkEntry field="token"><MagicSignInPage /></LinkEntry>} />
        {/* Onboarding link emailed to a participant: no session yet either. */}
        <Route path="/join/:prefix" element={<LinkEntry field="s"><ParticipantOnboardingPage /></LinkEntry>} />
        <Route
          path="/"
          element={
            <ProtectedRoute allowUnlinked>
              <MfaEnrolmentGate>
                <CommunityRoot>
                  <Suspense fallback={<PageSkeleton variant="page" />}>
                    <MeteringAlertScope>
                      <ProtectedRoute>
                        <Layout />
                      </ProtectedRoute>
                    </MeteringAlertScope>
                  </Suspense>
                </CommunityRoot>
              </MfaEnrolmentGate>
            </ProtectedRoute>
          }
        >
          <Route index element={<HomePage />} />
          <Route path="dashboard" element={<ProtectedRoute allowedRoles={ACTIVE_SCOPE}><DashboardPage /></ProtectedRoute>} />
          <Route path="analysis" element={<ProtectedRoute allowedRoles={ACTIVE_SCOPE}><AliasNavigate to="/dashboard?tab=analysis" /></ProtectedRoute>} />
          <Route path="my-energy" element={<ProtectedRoute allowedRoles={ACTIVE_SCOPE}><MyEnergyPage /></ProtectedRoute>} />
          {/* The former "Live" page, kept for bookmarks and the Home Assistant docs. */}
          <Route path="live" element={<AliasNavigate to="/my-energy" />} />
          <Route path="account" element={<AccountProfilePage />} />
          {/* Legacy admin URLs redirect to the corresponding tab. */}
          <Route
            path="admin"
            element={
              <ProtectedRoute allowedRoles={['admin']}>
                <AdminOverviewHubPage />
              </ProtectedRoute>
            }
          />
          {(['overview', 'zevs', 'invoices', 'dynamic-sources', 'audit', 'health'] as const).map((adminTab) => (
            <Route
              key={adminTab}
              path={`admin/${adminTab}`}
              element={
                <ProtectedRoute allowedRoles={['admin']}>
                  <AdminOverviewHubPage tab={adminTab} />
                </ProtectedRoute>
              }
            />
          ))}
          <Route
            path="admin/accounts"
            element={
              <ProtectedRoute allowedRoles={['admin']}>
                <AdminAccountsHubPage />
              </ProtectedRoute>
            }
          />
          {(['users', 'tokens'] as const).map((accountsTab) => (
            <Route
              key={accountsTab}
              path={`admin/accounts/${accountsTab === 'tokens' ? 'tokens' : 'users'}`}
              element={
                <ProtectedRoute allowedRoles={['admin']}>
                  <AdminAccountsHubPage tab={accountsTab} />
                </ProtectedRoute>
              }
            />
          ))}
          <Route path="admin/accounts/api-keys" element={<AliasNavigate to="/admin/accounts/tokens" />} />
          <Route path="admin/api-keys" element={<AliasNavigate to="/admin/accounts/tokens" />} />
          <Route
            path="admin/templates"
            element={
              <ProtectedRoute allowedRoles={['admin']}>
                <AdminTemplatesHubPage />
              </ProtectedRoute>
            }
          />
          {(['pdf', 'email'] as const).map((templatesTab) => (
            <Route
              key={templatesTab}
              path={`admin/templates/${templatesTab}`}
              element={
                <ProtectedRoute allowedRoles={['admin']}>
                  <AdminTemplatesHubPage tab={templatesTab} />
                </ProtectedRoute>
              }
            />
          ))}
          <Route path="admin/pdf-templates" element={<AliasNavigate to="/admin/templates/pdf" />} />
          <Route path="admin/email-templates" element={<AliasNavigate to="/admin/templates/email" />} />
          <Route path="admin/audit-logs" element={<AliasNavigate to="/admin/audit" />} />
          <Route
            path="admin/system-settings"
            element={
              <ProtectedRoute allowedRoles={['admin']}>
                <AdminSystemSettingsPage />
              </ProtectedRoute>
            }
          />
          <Route path="admin/settings/regional" element={<AliasNavigate to="/admin/system-settings?tab=regional" />} />
          <Route path="admin/settings/vat" element={<AliasNavigate to="/admin/system-settings?tab=vat" />} />
          <Route path="admin/features" element={<AliasNavigate to="/admin/system-settings?tab=features" />} />
          <Route path="admin/oauth" element={<AliasNavigate to="/admin/system-settings?tab=oauth" />} />
          <Route
            path="participants"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <ParticipantsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="zev-settings"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <ZevSettingsTabRoute />
              </ProtectedRoute>
            }
          />
          <Route
            path="zev-settings/:tab"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <ZevSettingsTabRoute />
              </ProtectedRoute>
            }
          />
          <Route path="metering/points" element={<ProtectedRoute allowedRoles={ACTIVE_SCOPE}><MeteringPointsPage /></ProtectedRoute>} />
          <Route path="metering-points" element={<AliasNavigate to="/metering/points" />} />
          {/* Keep identical wrappers so tab navigation preserves page state. */}
          <Route
            path="metering/chart"
            element={
              <ProtectedRoute allowedRoles={ACTIVE_SCOPE}>
                <MeteringChartPage tab="chart" />
              </ProtectedRoute>
            }
          />
          <Route
            path="metering/quality"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <MeteringChartPage tab="quality" />
              </ProtectedRoute>
            }
          />
          <Route path="metering-data" element={<MeteringDataAlias />} />
          <Route path="metering" element={<AliasNavigate to="/metering/chart" />} />
          <Route
            path="tariffs"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <TariffsHubPage tab="components" />
              </ProtectedRoute>
            }
          />
          <Route
            path="tariffs/progression"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <TariffsHubPage tab="progression" />
              </ProtectedRoute>
            }
          />
          {/* The old billing-period URL must still enforce community access. */}
          <Route
            path="billing/periods"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <AliasNavigate to="/" />
              </ProtectedRoute>
            }
          />
          <Route
            path="billing/invoices"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <BillingHubPage tab="invoices" />
              </ProtectedRoute>
            }
          />
          <Route
            path="billing/payments"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <BillingHubPage tab="payments" />
              </ProtectedRoute>
            }
          />
          <Route
            path="billing/emails"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <BillingHubPage tab="emails" />
              </ProtectedRoute>
            }
          />
          <Route path="billing/documents" element={<AliasNavigate to="/documents" />} />
          <Route
            path="documents"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <ParticipantDocumentsPage />
              </ProtectedRoute>
            }
          />
          <Route path="billing/statements" element={<AliasNavigate to="/reports" />} />
          <Route path="billing/invoices/:invoiceId" element={<InvoiceDetailPage />} />
          <Route path="billing" element={<AliasNavigate to="/billing/invoices" />} />
          <Route path="invoices" element={<AliasNavigate to="/billing/invoices" />} />
          <Route path="invoices/:invoiceId" element={<InvoiceDetailAlias />} />
          <Route path="audit-logs" element={<AliasNavigate to="/zev-settings/audit" />} />
          <Route
            path="me/statement"
            element={
              <ProtectedRoute allowedRoles={['participant']}>
                <ReportsPage />
              </ProtectedRoute>
            }
          />
          <Route path="me/invoices" element={<AliasNavigate to="/me/documents" />} />
          {/* Former participants retain access to documents delivered to their account (ADR 0045). */}
          <Route
            path="me/documents"
            element={
              <ProtectedRoute allowedRoles={[...ZEV_SCOPE, 'participant', 'former']}>
                <DocumentsPage />
              </ProtectedRoute>
            }
          />
          {/* Managers who also participate can open their own meters here. */}
          <Route
            path="me/metering-points"
            element={
              <ProtectedRoute allowedRoles={ACTIVE_SCOPE}>
                <MyMeteringPointsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="reports"
            element={
              <ProtectedRoute allowedRoles={[...ZEV_SCOPE, 'participant']}>
                <ReportsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="feasibility"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <FeasibilityCalculatorPage />
              </ProtectedRoute>
            }
          />
          <Route path="imports" element={<AliasNavigate to="/metering/imports" />} />
          <Route
            path="metering/imports"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <MeteringChartPage tab="imports" />
              </ProtectedRoute>
            }
          />
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </>
)

export function AppRoutes() {
  return (
    <Suspense fallback={<AuthRouteFallback />}>
      <Routes>{appRoutes}</Routes>
    </Suspense>
  )
}

function preloadPages(node: ReactNode) {
  if (!isValidElement<{ children?: ReactNode }>(node)) return
  ;(node.type as { preload?: () => void }).preload?.()
  Children.forEach(node.props.children, preloadPages)
}

/**
 * Starts fetching the page chunk(s) `pathname` routes to, while `/auth/me/` is in flight rather
 * than after the auth gate opens. The gates still decide what renders.
 */
export function preloadRoute(pathname: string) {
  matchRoutes(createRoutesFromChildren(appRoutes), pathname)?.forEach((match) => preloadPages(match.route.element))
}

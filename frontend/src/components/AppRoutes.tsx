import { Children, Suspense, isValidElement, lazy as reactLazy, type ComponentType, type ReactNode } from 'react'
import { Route, Routes, createRoutesFromChildren, matchRoutes } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Layout } from './Layout'
import { MfaEnrolmentGate } from './MfaEnrolmentGate'
import { ProtectedRoute } from './ProtectedRoute'
import { AliasNavigate, InvoiceDetailAlias, MeteringDataAlias } from './RouteAliases'
import { PageSkeleton } from './PageSkeleton'
import { ManagedZevProvider } from '../lib/managedZev'
import type { ShellRole } from '../lib/communityAccess'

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
const VerifyEmailPage = lazy(async () => ({ default: (await import('../pages/VerifyEmailPage')).VerifyEmailPage }))
const ZevSettingsTabRoute = lazy(async () => ({ default: (await import('../pages/ZevSettingsPage')).ZevSettingsTabRoute }))
const OAuthCallbackPage = lazy(async () => ({ default: (await import('../pages/OAuthCallbackPage')).OAuthCallbackPage }))

function AuthRouteFallback() {
  const { t } = useTranslation()
  return <div className="app-route-loading">{t('common.loading')}</div>
}

const appRoutes = (
      <>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/privacy" element={<PrivacyPage />} />
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        {/* Link emailed to a new address: public, the token is the authority. */}
        <Route path="/confirm-email-change" element={<ConfirmEmailChangePage />} />
        {/* Password recovery: public, the emailed token is the authority. */}
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/oauth/callback" element={<OAuthCallbackPage />} />
        {/* Public (QR on invoice): no session, no app chrome. */}
        <Route path="/i/:prefix" element={<PublicInvoicePage />} />
        <Route path="/signin/:token" element={<MagicSignInPage />} />
        {/* Onboarding link emailed to a participant: no session yet either. */}
        <Route path="/join/:prefix" element={<ParticipantOnboardingPage />} />
        <Route
          path="/"
          element={
            <ProtectedRoute allowUnlinked>
              <MfaEnrolmentGate>
                <ManagedZevProvider>
                  <Suspense fallback={<PageSkeleton variant="page" />}>
                    <ProtectedRoute>
                      <Layout />
                    </ProtectedRoute>
                  </Suspense>
                </ManagedZevProvider>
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
          {/* Admin console (nav-regroup phase 3): four hub pages with
              tab-as-route. Legacy /admin/* URLs redirect into the matching
              hub tab so deep links keep working. */}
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
          {/* Legacy audit-log deep link → admin Overview audit tab. */}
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
          {/* ZEV settings hub (phase 3): tabs are sub-routes; /zev-settings
              renders the first tab. */}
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
          {/* Current participants keep read-only deep links; former participants keep invoices only. */}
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
          {/* Period work now lives on the manager Overview. Keep the former
              tab URL as a guarded compatibility redirect. */}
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
            path="billing/emails"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <BillingHubPage tab="emails" />
              </ProtectedRoute>
            }
          />
          {/* The participant documents moved out of the billing hub into a page of their own. */}
          <Route path="billing/documents" element={<AliasNavigate to="/documents" />} />
          <Route
            path="documents"
            element={
              <ProtectedRoute allowedRoles={ZEV_SCOPE}>
                <ParticipantDocumentsPage />
              </ProtectedRoute>
            }
          />
          {/* Annual statements moved to Reports with the other yearly documents. */}
          <Route path="billing/statements" element={<AliasNavigate to="/reports" />} />
          <Route path="billing/invoices/:invoiceId" element={<InvoiceDetailPage />} />
          <Route path="billing" element={<AliasNavigate to="/billing/invoices" />} />
          <Route path="invoices" element={<AliasNavigate to="/billing/invoices" />} />
          <Route path="invoices/:invoiceId" element={<InvoiceDetailAlias />} />
          {/* Audit log moved into the hubs (phase 3): the ZEV log is a
              ZEV-settings tab, the platform log an admin Overview tab.
              Legacy URLs redirect so deep links keep working. */}
          <Route path="audit-logs" element={<AliasNavigate to="/zev-settings/audit" />} />
          <Route
            path="me/statement"
            element={
              <ProtectedRoute allowedRoles={['participant']}>
                <ReportsPage />
              </ProtectedRoute>
            }
          />
          {/* My invoices was folded into My documents (invoices and credit notes carry their amounts there); the
              old address, the bell and bookmarks land on the list that has them. */}
          <Route path="me/invoices" element={<AliasNavigate to="/me/documents" />} />
          {/* The participant document inbox (SPEC-2026-11-participant-document-inbox §7.1): what was
              delivered to the account. A former participant keeps reading what it was sent; a manager who
              is also a participant reads what was addressed to them. */}
          <Route
            path="me/documents"
            element={
              <ProtectedRoute allowedRoles={[...ZEV_SCOPE, 'participant', 'former']}>
                <DocumentsPage />
              </ProtectedRoute>
            }
          />
          {/* The participant's own meters, and the energy data of those with generation behind
              the meter. A manager who is also a participant lands here from their own call to action. */}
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
          {/* Import history is a Metering-hub tab (phase 3); the same route
              renders the hub shell so tab state stays consistent. */}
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

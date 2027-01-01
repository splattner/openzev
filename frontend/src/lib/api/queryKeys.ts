import type { AssignmentFilter } from './zev'
import type { InvoiceListFilters, SavingsParams, SavingsRange } from '../../types/api'

const gridBalance = (zevId: string) => ['metering', 'grid-balance', zevId] as const

export const queryKeys = {
  managementList: (prefix: readonly string[], scope?: { accountId?: number; canWrite: boolean; role?: string }) =>
    scope ? [...prefix, 'management', scope] as const : [...prefix, 'management'] as const,
  teams: (accountId?: number) => ['teams', accountId] as const,
  teamOffers: (zev: string, accountId?: number) => ['team-offers', zev, accountId] as const,
  notifications: {
    unreadCount: () => ['notifications', 'unread-count'] as const,
    lists: ['notifications', 'list'] as const,
    list: (page = 1, unreadOnly = false) => ['notifications', 'list', page, unreadOnly] as const,
    meteringEmail: (userId: number, zev: string) => ['notifications', 'metering-email', userId, zev] as const,
  },
  public: {
    privacyNotice: () => ['public', 'privacy-notice'] as const,
  },
  auth: {
    appSettings: () => ['auth', 'app-settings'] as const,
    installationStatisticsPreview: () => ['auth', 'installation-statistics', 'preview'] as const,
    systemHealth: () => ['auth', 'system-health'] as const,
    users: () => ['auth', 'users'] as const,
    featureFlags: () => ['auth', 'feature-flags'] as const,
    registrationEnabled: () => ['auth', 'registration-enabled'] as const,
    vatRates: () => ['auth', 'vat-rates'] as const,
    oauthProviders: () => ['auth', 'oauth-providers'] as const,
    socialAccounts: () => ['auth', 'social-accounts'] as const,
    mfa: () => ['auth', 'mfa'] as const,
    credentials: () => ['auth', 'credentials'] as const,
    allCredentialsRoot: ['auth', 'all-credentials'] as const,
    allCredentials: (user?: number | '', kind?: string, status?: string) =>
      [...queryKeys.auth.allCredentialsRoot, user ?? '', kind ?? '', status ?? ''] as const,
    oauthProviderConfigs: () => ['auth', 'oauth-provider-configs'] as const,
  },
  zev: {
    list: () => ['zev', 'list'] as const,
    participants: (zevId?: string) => ['zev', 'participants', zevId ?? 'all'] as const,
    participantHistory: (zevId: string, id: string) => [...queryKeys.zev.participants(zevId), 'history', id] as const,
    participantExport: (accountId: number, zevId: string, participantId: string) =>
      ['zev', 'participantExport', accountId, zevId, participantId] as const,
    transferSections: () => ['zev', 'transfer-sections'] as const,
    gridOperators: () => ['zev', 'grid-operators'] as const,
    gridOperatorSuggestions: (postalCode: string) => ['zev', 'grid-operators', 'suggest', postalCode] as const,
    buildingMapTiles: () => ['zev', 'building-map-tiles'] as const,
    accessRoot: ['zev', 'access'] as const,
    accessForZev: (zevId: string) => [...queryKeys.zev.accessRoot, zevId] as const,
    access: (zevId: string, includeEnded = false) => [...queryKeys.zev.accessForZev(zevId), includeEnded] as const,
    parties: (zevId: string) => ['zev', 'parties', zevId] as const,
    buildings: (zevId: string) => ['zev', 'buildings', zevId] as const,
    pvPlanes: (meteringPointId: string) => ['zev', 'pv-planes', meteringPointId] as const,
    partyRolesForZev: (zevId: string) => ['zev', 'partyRoles', zevId] as const,
    partyRoles: (zevId: string, includeEnded = false) => [...queryKeys.zev.partyRolesForZev(zevId), includeEnded] as const,
  },
  tariffs: {
    advisory: (zevId: string) => ['tariffs', 'elcom', zevId] as const,
    series: (zevId?: string) => ['tariffs', 'series', zevId ?? 'all'] as const,
    progression: (zevId: string, energyType: string, from?: string, to?: string) =>
      ['tariffs', 'progression', zevId, energyType, from ?? '', to ?? ''] as const,
    // Global, not per-ZEV: every community's tariff form reads the same list.
    dynamicSources: () => ['tariffs', 'dynamic-sources'] as const,
    dynamicPrices: (sourceId: string, dateFrom: string, dateTo: string) =>
      ['tariffs', 'dynamic-sources', sourceId, 'prices', dateFrom, dateTo] as const,
  },
  charges: {
    lists: () => ['charges', 'list'] as const,
    listsForZev: (zevId: string) => [...queryKeys.charges.lists(), zevId] as const,
    list: (zevId?: string, periodStart?: string, periodEnd?: string) =>
      [...queryKeys.charges.listsForZev(zevId ?? 'all'), periodStart ?? null, periodEnd ?? null] as const,
    preview: (payload: unknown) => ['charges', 'preview', payload] as const,
  },
  bankPayments: {
    all: ['bank-payments'] as const,
    imports: (zevId: string, page: number) => [...queryKeys.bankPayments.all, 'imports', zevId, page] as const,
    transactions: (zevId: string, status: string, page: number, ordering?: string) =>
      [...queryKeys.bankPayments.all, 'transactions', zevId, status, page, ordering] as const,
  },
  feasibility: {
    enabled: () => ['feasibility', 'enabled'] as const,
  },
  backups: {
    destinations: () => ['backups', 'destinations'] as const,
    jobs: () => ['backups', 'jobs'] as const,
    status: () => ['backups', 'status'] as const,
    schedule: () => ['backups', 'schedule'] as const,
    restores: () => ['backups', 'restores'] as const,
    restore: (id: string) => ['backups', 'restores', id] as const,
  },
  inbox: {
    all: ['inbox'] as const,
    list: (scope: 'mine' | 'outbox', filters: object = {}) => ['inbox', 'list', scope, filters] as const,
  },
  invoices: {
    lists: () => ['invoices', 'list'] as const,
    listsForZev: (zevId: string) => [...queryKeys.invoices.lists(), zevId] as const,
    platformLists: () => queryKeys.invoices.listsForZev('all'),
    list: (zevId?: string, filters?: InvoiceListFilters) =>
      [...(zevId === undefined ? queryKeys.invoices.platformLists() : queryKeys.invoices.listsForZev(zevId)), filters ?? 'all'] as const,
    mine: () => ['invoices', 'mine'] as const,
    credits: () => ['invoices', 'credits'] as const,
    detailRoot: ['invoices', 'detail'] as const,
    detail: (invoiceId: string) => [...queryKeys.invoices.detailRoot, invoiceId] as const,
    emailHistory: (invoiceId?: string, logId?: string | null, status?: string | null) =>
      [...queryKeys.invoices.detail(invoiceId ?? ''), 'email-history', logId, status] as const,
    calculationPreview: (invoiceId: string) => [...queryKeys.invoices.detail(invoiceId), 'calculation-preview'] as const,
    dashboard: () => ['invoices', 'dashboard'] as const,
    periodOverviewRoot: ['invoices', 'period-overview'] as const,
    periodOverviewsForZev: (zevId: string) => [...queryKeys.invoices.periodOverviewRoot, zevId] as const,
    periodOverview: (zevId: string, periodStart: string, periodEnd: string) =>
      [...queryKeys.invoices.periodOverviewsForZev(zevId), periodStart, periodEnd] as const,
    readinessRoot: ['invoices', 'readiness'] as const,
    readiness: (zevId?: string) => [...queryKeys.invoices.readinessRoot, zevId ?? 'all'] as const,
    readinessListRoot: ['invoices', 'readiness-list'] as const,
    readinessList: (zevId?: string) => [...queryKeys.invoices.readinessListRoot, zevId ?? 'all'] as const,
    attentionRoot: ['invoices', 'attention'] as const,
    attention: (zevId?: string) => [...queryKeys.invoices.attentionRoot, zevId ?? 'all'] as const,
    annualReportsForZev: (zevId: string) => ['invoices', 'annual-report', zevId] as const,
    annualReport: (zevId: string, year: number) => [...queryKeys.invoices.annualReportsForZev(zevId), year] as const,
  },
  admin: {
    emailTemplate: (templateKey: string, language?: string) =>
      (language ? ['admin', 'email-template', templateKey, language] : ['admin', 'email-template', templateKey]) as readonly string[],
    invoicePdfTemplate: () => ['admin', 'pdf-template', 'invoice'] as const,
    contractPdfTemplate: () => ['admin', 'pdf-template', 'contract'] as const,
    annualStatementPdfTemplate: () => ['admin', 'pdf-template', 'annual-statement'] as const,
    creditNotePdfTemplate: () => ['admin', 'pdf-template', 'credit-note'] as const,
    auditEvents: (filters?: unknown) => ['admin', 'audit-events', filters ?? {}] as const,
    auditEvent: (eventId: string) => ['admin', 'audit-event', eventId] as const,
    auditFilterOptions: () => ['admin', 'audit-events', 'filter-options'] as const,
  },
  metering: {
    operatingDay: (account: number | undefined, point: string, day: string) =>
      ['metering', 'operating-day', account, point, day] as const,
    gridBalance,
    boundary: (zevId: string, page = 1) => [...gridBalance(zevId), 'inventory', page] as const,
    reconciliation: (zevId: string, start: string, end: string) => [...gridBalance(zevId), 'report', start, end] as const,
    savingsOptions: (userId: number, managed: boolean, range: SavingsRange) =>
      ['metering', 'savings-options', userId, managed, range] as const,
    savings: (userId: number, params: SavingsParams) => ['metering', 'savings', userId, params] as const,
    points: (zevId?: string) => ['metering', 'points', zevId ?? 'all'] as const,
    pointAssignmentsRoot: ['metering', 'point-assignments'] as const,
    pointAssignments: (filter: AssignmentFilter) => [...queryKeys.metering.pointAssignmentsRoot, filter] as const,
    importLogs: () => ['metering', 'import-logs'] as const,
    sdatInbox: (accountId: number, zevId: string, canWrite: boolean) => ['metering', 'sdat-inbox', accountId, zevId, canWrite] as const,
    importLog: (id: string) => ['metering', 'import-log', id] as const,
    chartData: (meteringPointId: string, dateFrom: string, dateTo: string, bucket: 'day' | 'hour' | 'month') =>
      ['metering', 'chart-data', meteringPointId, dateFrom, dateTo, bucket] as const,
    rawData: (meteringPointId: string, dateFrom: string, dateTo: string) =>
      ['metering', 'raw-data', meteringPointId, dateFrom, dateTo] as const,
    rawDay: (meteringPointId: string, date: string) =>
      ['metering', 'raw-day', meteringPointId, date] as const,
    heldReadings: (
      meteringPointId: string,
      dateFrom: string,
      dateTo: string,
      importBatch: string,
      page: number,
    ) =>
      ['metering', 'held-readings', meteringPointId, dateFrom, dateTo, importBatch, page] as const,
    dashboardSummary: (params: Record<string, string | undefined>) => ['metering', 'dashboard-summary', params] as const,
    analysisForZev: (zevId: string) => ['metering', 'analysis', zevId] as const,
    analysis: (zevId: string, params: { userId: number; scope: string; participants: string[]; from: string; to: string; communityAccess: boolean; granularity: 'hour' | 'day' }) =>
      [...queryKeys.metering.analysisForZev(zevId), params] as const,
    qualityStatusRoot: ['metering', 'quality-status'] as const,
    qualityStatus: (dateFrom: string, dateTo: string, zevId?: string, meteringPointId?: string) =>
      [...queryKeys.metering.qualityStatusRoot, dateFrom, dateTo, zevId ?? 'all', meteringPointId ?? 'all'] as const,
    supplementarySources: () => ['metering', 'supplementary-sources'] as const,
    supplementaryEligible: () => ['metering', 'supplementary-eligible'] as const,
    supplementaryZevEligibleAll: () => ['metering', 'supplementary-zev-eligible'] as const,
    supplementaryZevEligible: (zevId: string) => ['metering', 'supplementary-zev-eligible', zevId] as const,
    supplementaryReconciliation: (sourceId: string) => ['metering', 'supplementary-reconciliation', sourceId] as const,
    hourlyProfileRoot: ['metering', 'hourly-profile'] as const,
    hourlyProfile: (dateFrom: string, dateTo: string, zevId?: string, participantId?: string) =>
      [...queryKeys.metering.hourlyProfileRoot, dateFrom, dateTo, zevId ?? 'all', participantId ?? 'all'] as const,
  },
  live: {
    all: ['live'] as const,
    enabled: () => ['live', 'enabled'] as const,
    snapshot: (zevId: string) => ['live', 'snapshot', zevId] as const,
    curve: (zevId: string, date: string, participantId = '') => ['live', 'curve', zevId, date, participantId] as const,
    forecast: (zevId: string) => ['live', 'forecast', zevId] as const,
    ownSeriesForZev: (zevId: string) => ['live', 'own-series', zevId] as const,
    ownSeries: (zevId: string, participantId: string, from: string, to: string, bucket: string) =>
      [...queryKeys.live.ownSeriesForZev(zevId), participantId, from, to, bucket] as const,
  },
}

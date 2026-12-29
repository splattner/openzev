import axios from 'axios'
import { csrfPath } from './client'
import i18n from 'i18next'
import { en } from '../../i18n/locales/en'
import type { ApiErrorResponse } from '../../types/api'
import type { Translate } from '../translate'

function isRecord(data: unknown): data is Record<string, unknown> {
  return typeof data === 'object' && data !== null && !Array.isArray(data)
}

export function isErrorMetadata(data: object, key: string): boolean {
  return (key === 'code' || key === 'params') && 'code' in data && typeof data.code === 'string'
}

function isApiError(data: unknown): data is ApiErrorResponse {
  return isRecord(data) && typeof data.code === 'string' && typeof data.detail === 'string'
    && (data.params === undefined || isRecord(data.params))
}

function fallbackText(key: 'requestFailed' | 'validation'): string {
  return i18n.isInitialized ? i18n.t(`apiErrors.${key}`) : en.apiErrors[key]
}

/** Codes whose text needs no value from the response. */
const PLAIN_CODES: Record<string, string> = {
  login_unavailable: 'apiErrors.loginUnavailable',
  boundary_conflict: 'pages.gridBalance.conflict',
  boundary_stale: 'pages.gridBalance.stale',
  boundary_withdrawal: 'pages.gridBalance.withdrawError',
  boundary_period: 'pages.gridBalance.periodError',
  boundary_profile: 'pages.gridBalance.profileError',
  boundary_reset_profile: 'pages.gridBalance.resetProfile',
  boundary_history: 'pages.gridBalance.historyError',
  boundary_limit: 'pages.gridBalance.limit',
  password_too_short: 'account.passwordLength',
  password_too_long: 'account.passwordLength',
  password_whitespace: 'account.passwordWhitespace',
  password_too_common: 'account.passwordCommon',
  password_too_similar: 'account.passwordContext',
  password_invalid: 'account.passwordInvalid',
  participant_contact_changed: 'pages.participants.form.partyChanged',
  backup_destination_in_use: 'apiErrors.backupDestinationInUse',
  backup_destination_busy: 'apiErrors.backupDestinationBusy',
  backup_destination_unverified: 'apiErrors.backupDestinationUnverified',
  backup_destination_changed: 'apiErrors.backupDestinationChanged',
  backup_restore_enqueue_failed: 'apiErrors.backupRestoreEnqueueFailed',
  backup_restore_active: 'pages.backups.restore.conflict.restore_in_progress',
  backup_restore_preview_stale: 'apiErrors.backupRestorePreviewStale',
  csrf_failed: 'apiErrors.csrfFailed',
  reauth_required: 'reauth.expired',
  reauth_expired: 'reauth.expired',
  reauth_failed: 'reauth.failed',
  reauth_cancelled: 'reauth.cancelled',
  reauth_mail_failed: 'reauth.mailFailed',
  reauth_unavailable: 'reauth.setup',
  reauth_link_expired: 'reauth.linkExpired',
  reauth_setup_expired: 'reauth.setupExpired',
  last_login_method: 'reauth.lastMethod',
  inbox_pdf_invalid: 'inbox.upload.problem.invalid',
  inbox_pdf_unsupported: 'inbox.upload.problem.unsupported',
  inbox_pdf_limits: 'inbox.upload.problem.limits',
  inbox_pdf_blocked: 'inbox.upload.problem.blocked',
  inbox_pdf_too_large: 'inbox.upload.problem.serverLimit',
  inbox_check_unavailable: 'inbox.upload.problem.unavailable',
  transfer_invalid_source: 'zevTransfer.invalidSource',
  supplementary_meter_inactive: 'apiErrors.supplementaryMeterInactive',
  registration_unavailable: 'apiErrors.registrationUnavailable',
  credentials_unavailable: 'apiErrors.credentialsUnavailable',
  onboarding_delivery_failed: 'apiErrors.onboardingDeliveryFailed',
  camt_invalid_xml: 'apiErrors.camtInvalidXml',
  camt_unknown_document: 'apiErrors.camtUnknownDocument',
  camt_transaction_conflict: 'apiErrors.camtTransactionConflict',
  camt_booking_conflict: 'apiErrors.camtBookingConflict',
  camt_test_file: 'apiErrors.camtTestFile',
  bank_transaction_closed: 'apiErrors.bankTransactionClosed',
  bank_transaction_not_assignable: 'apiErrors.bankTransactionNotAssignable',
  bank_transaction_used_elsewhere: 'pages.bankPayments.reason.used_elsewhere',
  bank_transaction_changed: 'apiErrors.bankTransactionChanged',
  bank_transaction_amount_exceeded: 'apiErrors.bankTransactionAmountExceeded',
  invoice_takes_no_payment: 'apiErrors.invoiceTakesNoPayment',
  unit_confirmation: 'pages.imports.units.unit_confirmation',
  import_selection_changed: 'pages.imports.delete.selectionChanged',
  import_review_required: 'pages.imports.delete.reviewRequired',
}

/** Codes whose text names one value of the response. */
const VALUE_CODES: Record<string, { param: string; key: string }> = {
  supplementary_csv_syntax: { param: 'line', key: 'supplementary.csv.syntaxError' },
  email_template_subject_too_long: { param: 'limit', key: 'pages.zevSettings.validation.emailSubjectTooLong' },
  camt_too_large: { param: 'limit_mb', key: 'apiErrors.camtTooLarge' },
  camt_wrong_message: { param: 'found', key: 'apiErrors.camtWrongMessage' },
  camt_unsupported_version: { param: 'found', key: 'apiErrors.camtUnsupportedVersion' },
  camt_account_unknown: { param: 'account', key: 'apiErrors.camtAccountUnknown' },
}

export function archiveLimitMessage({ reason, limit, member, section }: Record<string, unknown>, t: Translate): string {
  if (typeof limit === 'number' && Number.isSafeInteger(limit) && limit > 0) {
    switch (reason) {
      case 'pdfs': return t('zevTransfer.exportPdfLimit', { limit })
      case 'members': return t('zevTransfer.exportFileLimit', { limit })
      case 'total': return t('zevTransfer.archiveTotalLimit', { limit })
      case 'compressed_mb': return t('zevTransfer.exportUploadLimit', { limit })
      case 'expanded_mb': return t('zevTransfer.exportExpandedLimit', { limit })
      case 'compression_ratio':
        if (typeof section === 'string' && Object.hasOwn(en.zevTransfer.sections, section)) {
          return t('zevTransfer.archiveRatioSection', { limit, section: t(`zevTransfer.sections.${section}`) })
        }
        if (typeof member === 'string' && member) return t('zevTransfer.archiveRatioLimit', { limit, member })
    }
  }
  return t('zevTransfer.exportLimit')
}

/** Recognized codes only. Each caller owns its legacy fallback. */
export function translateApiError(data: unknown, t: Translate): string | undefined {
  if (!isApiError(data)) return
  if (Object.hasOwn(PLAIN_CODES, data.code)) return t(PLAIN_CODES[data.code])
  if (Object.hasOwn(VALUE_CODES, data.code)) {
    const { param, key } = VALUE_CODES[data.code]
    const value = data.params?.[param]
    return typeof value === 'string' || typeof value === 'number' ? t(key, { value }) : undefined
  }
  switch (data.code) {
    case 'supplementary_csv_header': {
      const { line, columns } = data.params ?? {}
      if (typeof columns === 'string') return t('supplementary.csv.missingColumns', { columns })
      if (typeof line === 'string') return t('supplementary.csv.headerError', { line })
      return
    }
    case 'supplementary_csv_width': {
      const { line, expected, actual } = data.params ?? {}
      if (typeof line === 'string' && typeof expected === 'string' && typeof actual === 'string') {
        return t('supplementary.csv.widthError', { line, expected, actual })
      }
      return
    }
    case 'transfer_archive_limit':
      return archiveLimitMessage(data.params ?? {}, t)
    case 'camt_invalid_content': {
      const { entry, field } = data.params ?? {}
      if (typeof entry === 'number' && typeof field === 'string') return t('apiErrors.camtInvalidContent', { entry, field })
      return
    }
    case 'participant_csv_stale':
      return t('pages.participants.csv.stale')
    case 'participant_csv_invalid': {
      const reason = data.params?.reason
      if (typeof reason !== 'string') return
      return t(`pages.participants.csv.errors.${reason}`, {
        line: data.params?.line, field: data.params?.field, defaultValue: t('pages.participants.csv.failed'),
      })
    }
    case 'initial_password_required':
      return t('account.passwordChangeRequired')
    case 'initial_password_reused':
      return t('account.initialPasswordReused')
    case 'invalid_credentials':
      return t('auth.invalid')
    case 'impersonation_session_expired':
      return t('auth.adminSessionExpired')
    case 'privileged_mfa_required':
      return t('mfaGate.signInAgain')
    case 'totp_unavailable':
      return t('auth.mfa.totpUnavailable')
    case 'totp_setup_unavailable':
      return t('account.mfa.setupUnavailable')
    case 'totp_not_configured':
      return t('account.mfa.notConfigured')
    case 'invalid_metering_alert_email':
      return t('notifications.invalidEmail')
    case 'boundary_format': {
      const row = data.params?.row
      // The first row is the fixed header. There are no meter values to correct there.
      return typeof row === 'number' && row > 1
        ? t('pages.gridBalance.invalidRow', { row })
        : t('pages.gridBalance.invalidFile')
    }
    case 'audit_export_limit_exceeded': {
      const limit = data.params?.limit
      if (typeof limit === 'number' && Number.isSafeInteger(limit) && limit > 0) {
        return t('apiErrors.auditExportLimit', { limit })
      }
      return
    }
    case 'email_in_progress':
      return t('apiErrors.emailInProgress')
    case 'email_attempt_outdated':
      return t('apiErrors.emailAttemptOutdated')
    case 'throttled':
      return throttleMessage(data.params?.wait_seconds, t)
  }
}

export function throttleMessage(seconds: unknown, t: Translate): string {
  if (typeof seconds !== 'number' || !Number.isSafeInteger(seconds) || seconds <= 0) return t('apiErrors.throttled')
  return seconds < 60
    ? t('apiErrors.throttledWithWait', { seconds })
    : t('apiErrors.throttledMinutes', { minutes: Math.ceil(seconds / 60) })
}

/** Translate coded and transient failures. Callers supply their own validation messages. */
export function requestFailureMessage(error: unknown, t: Translate): string | undefined {
  if (!axios.isAxiosError(error)) return
  const { response } = error
  const translated = translateApiError(response?.data, t)
  if (translated) return translated
  if (response?.status === 429) return t('apiErrors.throttled')
  if (error.config?.url === csrfPath || (error.config?.sessionPost && [403, 415].includes(response?.status ?? 0))) {
    return t('apiErrors.requestFailed')
  }
  if (!response || response.status >= 500) return t('apiErrors.requestFailed')
}

function flattenErrorMessages(data: unknown, prefix = ''): string[] {
  if (data == null) {
    return []
  }

  if (typeof data === 'string') {
    if (!data.trim()) return []
    return [prefix ? `${prefix}: ${data}` : data]
  }

  if (Array.isArray(data)) {
    return data.flatMap((entry) => flattenErrorMessages(entry, prefix))
  }

  if (isRecord(data)) {
    const entries = Object.entries(data)
    return entries.flatMap(([key, value]) => {
      if (!prefix && isErrorMetadata(data, key)) return []
      const label = key === 'non_field_errors' ? fallbackText('validation') : key
      const nextPrefix = prefix ? `${prefix} → ${label}` : label
      return flattenErrorMessages(value, nextPrefix)
    })
  }

  return [prefix ? `${prefix}: ${String(data)}` : String(data)]
}

/** Formats JSON objects and arrays. Transport errors and text bodies use the fallback. */
export function formatApiError(
  error: unknown,
  fallbackMessage = fallbackText('requestFailed'),
): string {
  if (!axios.isAxiosError(error)) {
    return fallbackMessage
  }

  return formatResponseData(error.response?.data, fallbackMessage)
}

function formatResponseData(responseData: unknown, fallbackMessage: string): string {
  if (isRecord(responseData)) {
    const translated = i18n.isInitialized && translateApiError(responseData, i18n.t)
    if (translated) return translated
    const { detail, error: message } = responseData
    if (typeof detail === 'string' && detail.trim()) {
      return detail
    }
    if (typeof message === 'string' && message.trim()) {
      return message
    }
  }

  if (!isRecord(responseData) && !Array.isArray(responseData)) return fallbackMessage
  return flattenErrorMessages(responseData).join(' | ') || fallbackMessage
}

/** Errors of one nested object, by field: `{ price_chf_per_kwh: ['A price band needs a price.'] }`. */
export type ItemFieldErrors = Record<string, string[]>

/**
 * A 400 on a nested list (`{ key: [{}, { field: ['...'] }] }`) split into the
 * errors of each item, by position in the request, and what is left of the
 * response once that key is taken out. `items` is `null` when the response
 * holds no such list (a plain message under the key is part of `rest`).
 */
export function splitIndexedErrors(
  error: unknown,
  key: string,
): { items: ItemFieldErrors[] | null; rest: Record<string, unknown> | null } {
  const payload = apiErrorPayload(error)
  if (!payload) return { items: null, rest: null }
  const { [key]: indexed, ...rest } = payload
  const isList = Array.isArray(indexed) && indexed.every(isRecord)
  if (!isList) return { items: null, rest: payload }
  const items = indexed.map((entry) => Object.fromEntries(
    Object.entries(entry).map(([field, messages]) => [field, (Array.isArray(messages) ? messages : [messages]).map(String)]),
  ))
  return { items, rest }
}

/** `formatApiError` for a response with one key taken out; `fallbackMessage` when nothing else is left. */
export function formatApiErrorRest(rest: Record<string, unknown> | null, fallbackMessage: string): string {
  return rest && Object.keys(rest).length > 0 ? formatResponseData(rest, fallbackMessage) : fallbackMessage
}

export function apiErrorPayload(error: unknown): Record<string, unknown> | null {
  if (!axios.isAxiosError(error)) {
    return null
  }
  const data = error.response?.data
  return isRecord(data) ? data : null
}

/** Downloads use responseType=blob even when the server sends a JSON denial.
 * Read its code without replacing the original response seen by the caller. */
export async function sessionErrorCode(error: unknown): Promise<unknown> {
  if (!axios.isAxiosError(error)) return
  const data = error.response?.data
  if (error.response?.status === 403 && data instanceof Blob && data.type.includes('json')) {
    try {
      const body: unknown = JSON.parse(await data.text())
      return isRecord(body) ? body.code : undefined
    } catch {
      return
    }
  }
  return apiErrorPayload(error)?.code
}

/** Dismissing the confirmation leaves the original form open without reporting a failed write. */
export function onAuthError(report: (error: unknown) => void) {
  return (error: unknown) => {
    if (apiErrorPayload(error)?.code !== 'reauth_cancelled') report(error)
  }
}

/** The server no longer shows this to the caller, so a copy loaded earlier must not stay on screen. */
export function isAccessLost(error: unknown): boolean {
  return axios.isAxiosError(error) && [401, 403, 404].includes(error.response?.status ?? 0)
}

export interface InvoiceNotReplaceablePayload {
  code: 'invoice_not_replaceable'
  reason: 'issued' | 'partial_overlap'
  invoice_number: string
}

export function invoiceNotReplaceablePayload(error: unknown): InvoiceNotReplaceablePayload | null {
  const payload = apiErrorPayload(error)
  if (payload?.code !== 'invoice_not_replaceable') return null
  if ((payload.reason !== 'issued' && payload.reason !== 'partial_overlap') || typeof payload.invoice_number !== 'string') return null
  return { code: 'invoice_not_replaceable', reason: payload.reason, invoice_number: payload.invoice_number }
}

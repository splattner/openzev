import { afterEach, beforeAll, expect, it } from 'vitest'
import i18n, { i18nReady } from '../src/i18n'
import { apiErrorPayload, formatApiError, requestFailureMessage } from '../src/lib/api/errors'

const failed = (data: unknown) => ({
    isAxiosError: true,
    message: 'Request failed with status code 500',
    response: { data },
})

beforeAll(async () => {
    await i18nReady
})

afterEach(async () => {
    await i18n.changeLanguage('en')
})

it.each(['en', 'de', 'fr', 'it'])('localizes import conflicts and supplementary CSV line numbers in %s', async language => {
    await i18n.changeLanguage(language)
    for (const code of ['import_selection_changed', 'import_review_required']) {
        expect(formatApiError(failed({ code, detail: 'fallback' }))).not.toBe('fallback')
    }
    for (const reason of ['header', 'width', 'syntax']) {
        const data = { code: `supplementary_csv_${reason}`, params: { line: '17', expected: '5', actual: '6' }, detail: 'fallback' }
        const message = formatApiError(failed(data))
        expect(message).toContain('17')
        if (reason === 'width') {
            expect(message).toContain('6')
            expect(message).toContain('5')
        }
    }
    const missing = { code: 'supplementary_csv_header', detail: 'fallback', params: { line: '1', columns: 'export_kwh' } }
    expect(formatApiError(failed(missing))).toContain('export_kwh')
})

it.each([
    ['en', 'add a new destination'],
    ['de', 'ein neues Ziel hinzu'],
    ['fr', 'ajoutez une nouvelle destination'],
    ['it', 'aggiunga una nuova destinazione'],
])('explains destination and restore conflicts in %s', async (language, guidance) => {
    await i18n.changeLanguage(language)
    expect(formatApiError(failed({ code: 'backup_destination_in_use', detail: 'Destination in use.' }))).toContain(guidance)
    expect(formatApiError(failed({ code: 'backup_destination_busy', detail: 'Wait.' })))
        .toBe(i18n.t('apiErrors.backupDestinationBusy'))
    expect(formatApiError(failed({ code: 'backup_destination_unverified', detail: 'Check the endpoint.' })))
        .toBe(i18n.t('apiErrors.backupDestinationUnverified'))
    expect(formatApiError(failed({ code: 'backup_destination_changed', detail: 'Reload.' })))
        .toBe(i18n.t('apiErrors.backupDestinationChanged'))
    expect(formatApiError(failed({ code: 'backup_restore_enqueue_failed', detail: 'Rejected.' })))
        .toBe(i18n.t('apiErrors.backupRestoreEnqueueFailed'))
    expect(formatApiError(failed({ code: 'backup_restore_preview_stale', detail: 'Stale preview.' })))
        .toBe(i18n.t('apiErrors.backupRestorePreviewStale'))
    expect(formatApiError(failed({ code: 'backup_restore_active', detail: 'Active restore.' })))
        .toBe(i18n.t('pages.backups.restore.conflict.restore_in_progress'))
})

it.each([
    ['en', 'Allow cookies'], ['de', 'Erlauben Sie Cookies'], ['fr', 'Autorisez les cookies'], ['it', 'Consenta i cookie'],
])('explains how to retry a failed security check in %s', async (language, guidance) => {
    await i18n.changeLanguage(language)
    const error = failed({ code: 'csrf_failed', detail: 'CSRF check failed.' })
    expect(formatApiError(error)).toContain(guidance)
    expect(requestFailureMessage(error, i18n.t)).toBe(formatApiError(error))
})

it.each([
    ['en', 'Too many requests. Try again in 30\u00a0s.'],
    ['de', 'Zu viele Anfragen. Versuchen Sie es in 30\u00a0s erneut.'],
    ['fr', 'Trop de requêtes. Réessayez dans 30\u00a0s.'],
    ['it', 'Troppe richieste. Riprovi tra 30\u00a0s.'],
])('translates a coded throttle response with its wait time in %s', async (language, expected) => {
    await i18n.changeLanguage(language)
    const error = failed({ code: 'throttled', detail: 'Request was throttled.', params: { wait_seconds: 30 } })
    expect(formatApiError(error)).toBe(expected)
    expect(requestFailureMessage(error, i18n.t)).toBe(expected)
})

it.each([undefined, '30', 0, -1, 1.5, Number.MAX_SAFE_INTEGER + 1])('uses the generic throttle message for wait time %s', (wait) => {
    const params = wait === undefined ? undefined : { wait_seconds: wait }
    expect(formatApiError(failed({ code: 'throttled', detail: 'Request was throttled.', params })))
        .toBe('Too many requests. Try again later.')
})

it.each([
    ['en', 'Shorten the date range'],
    ['de', 'Verkürzen Sie den Zeitraum'],
    ['fr', 'Réduisez la période'],
    ['it', 'Riduca l’intervallo di date'],
])('translates the audit export limit and narrowing guidance in %s', async (language, guidance) => {
    await i18n.changeLanguage(language)
    const error = failed({ code: 'audit_export_limit_exceeded', detail: 'Too many events.', params: { limit: 123 } })
    const message = requestFailureMessage(error, i18n.t)
    expect(message).toContain('123')
    expect(message).toContain(guidance)
    expect(formatApiError(error)).toBe(message)
})

it.each([
    ['en', 'can’t be checked', 'recovery code', 'start the setup again'],
    ['de', 'nicht geprüft werden', 'Wiederherstellungscode', 'beginnen Sie die Einrichtung neu'],
    ['fr', 'ne peuvent pas être vérifiés', 'code de récupération', 'recommencez la configuration'],
    ['it', 'non è possibile verificare', 'codice di recupero', 'Annulli la configurazione e ricominci'],
])('explains an authenticator the server cannot check in %s', async (language, problem, signIn, setup) => {
    await i18n.changeLanguage(language)
    for (const [code, guidance] of [['totp_unavailable', signIn], ['totp_setup_unavailable', setup]]) {
        const message = requestFailureMessage(failed({ code, detail: 'Cannot be checked.' }), i18n.t)
        expect(message).toContain(problem)
        expect(message).toContain(guidance)
    }
})

it.each([
    ['en', 'Add a passkey instead'],
    ['de', 'Fügen Sie stattdessen einen Passkey hinzu'],
    ['fr', 'Ajoutez plutôt une clé d’accès'],
    ['it', 'Aggiunga invece una passkey'],
])('does not name the server setting when setup cannot start in %s', async (language, guidance) => {
    await i18n.changeLanguage(language)
    const message = formatApiError(failed({ code: 'totp_not_configured', detail: 'MFA_ENCRYPTION_KEYS is missing or invalid.' }))
    expect(message).toContain(guidance)
    expect(message).not.toContain('MFA_ENCRYPTION_KEYS')
})

it('asks for a new contact check in the current language after a concurrent email change', async () => {
    await i18n.changeLanguage('de')
    const error = failed({ code: 'participant_contact_changed', detail: 'Contact changed.' })
    expect(formatApiError(error)).toContain('Der Kontakt hat sich geändert')
})

it('translates credential and registration failures ahead of the English detail', async () => {
    await i18n.changeLanguage('de')
    expect(formatApiError(failed({ code: 'invalid_credentials', detail: 'No active account.' })))
        .toBe('Anmeldung fehlgeschlagen. Prüfen Sie Ihre E-Mail-Adresse und Ihr Passwort. '
            + 'Warten Sie nach mehreren Versuchen 30 Sekunden, bevor Sie es erneut versuchen.')
    expect(formatApiError(failed({ code: 'login_unavailable', detail: 'Server error.' })))
        .toBe('Die Anmeldung ist vorübergehend nicht verfügbar. Versuchen Sie es später erneut.')
    expect(formatApiError(failed({ code: 'registration_unavailable', detail: 'Registration is unavailable.' })))
        .toBe('Die Registrierung ist vorübergehend nicht verfügbar. Versuchen Sie es später erneut.')
})

it.each(['de', 'fr', 'it', 'en'])('translates payment and credit refusals in %s', async language => {
    await i18n.changeLanguage(language)
    for (const [code, key] of [
        ['invoice_balance_changed', 'apiErrors.invoiceBalanceChanged'],
        ['credit_rounds_to_zero', 'apiErrors.creditRoundsToZero'],
        ['credit_balance_changed', 'apiErrors.creditBalanceChanged'],
        ['invoice_credits_changed', 'apiErrors.invoiceCreditsChanged'],
    ]) {
        expect(formatApiError(failed({ code, detail: 'Fallback' }))).toBe(i18n.t(key))
    }
})

it('says why the server refuses a second email', async () => {
    await i18n.changeLanguage('de')
    expect(formatApiError(failed({ code: 'email_in_progress', detail: 'An email for this invoice is being sent.' })))
        .toBe('Diese Rechnung wird gerade per E-Mail gesendet. Warten Sie, bis das Ergebnis feststeht.')
    expect(formatApiError(failed({ code: 'email_attempt_outdated', detail: 'This invoice has been emailed again since.' })))
        .toBe('Diese Rechnung wurde seither erneut per E-Mail gesendet. Prüfen Sie zuerst die neueste E-Mail.')
})

it.each([
    ['en', 'email subject'],
    ['de', 'E-Mail-Betreff'],
    ['fr', 'objet de l’e-mail'],
    ['it', 'oggetto dell’e-mail'],
])('localizes the email template subject limit in %s', async (language, field) => {
    await i18n.changeLanguage(language)
    const message = formatApiError(failed({ code: 'email_template_subject_too_long', detail: 'Too long.', params: { limit: 500 } }))
    expect(message).toContain(field)
    expect(message).toContain('500')
})

it.each([
    ['en', 'Check your account email address before enabling these alerts.'],
    ['de', 'Prüfen Sie zuerst die E-Mail-Adresse in Ihrem Konto.'],
    ['fr', 'Vérifiez d’abord l’adresse e-mail de votre compte.'],
    ['it', 'Controlli prima l’indirizzo e-mail del suo account.'],
])('explains a refused address for metering alerts in %s', async (language, expected) => {
    await i18n.changeLanguage(language)
    expect(formatApiError(failed({ code: 'invalid_metering_alert_email', detail: 'Check your address.' }))).toBe(expected)
})

it.each([
    ['en', 'static PDF', 'blocked', 'smaller', 'later'],
    ['de', 'statisches PDF', 'blockiert', 'kleineres', 'später'],
    ['fr', 'PDF statique', 'bloqué', 'plus petit', 'plus tard'],
    ['it', 'PDF statico', 'bloccato', 'più piccolo', 'più tardi'],
])('explains rejected documents and failed checks in %s', async (language, unsupported, blocked, limit, unavailable) => {
    await i18n.changeLanguage(language)
    for (const [code, expected] of [
        ['inbox_pdf_invalid', '.pdf'], ['inbox_pdf_unsupported', unsupported], ['inbox_pdf_blocked', blocked],
        ['inbox_pdf_limits', '500'],
        ['inbox_pdf_too_large', limit], ['inbox_check_unavailable', unavailable],
    ]) {
        expect(formatApiError(failed({ code, detail: 'Fallback.' }))).toContain(expected)
    }
})

it('uses JSON detail for unknown codes and reads legacy error messages', () => {
    const unknown = failed({ code: 'future_code', detail: 'Specific failure.' })
    expect(requestFailureMessage(unknown, i18n.t)).toBeUndefined()
    expect(formatApiError(unknown)).toBe('Specific failure.')
    expect(formatApiError(failed({ error: 'Legacy failure.' }))).toBe('Legacy failure.')
})

it.each(['<html>Proxy error</html>', 'Gateway unavailable'])('uses the translated fallback for text body %s', async (body) => {
    await i18n.changeLanguage('fr')
    const error = failed(body)
    expect(formatApiError(error)).toBe('La requête a échoué. Veuillez réessayer.')
    expect(formatApiError(error, 'Échec de l’enregistrement.')).toBe('Échec de l’enregistrement.')
})

it('uses a translated fallback for errors without a response', () => {
    expect(formatApiError({ isAxiosError: true, message: 'Network Error' }))
        .toBe('Request failed. Try again.')
})

it('formats JSON arrays without treating them as error records', () => {
    const error = failed(['First problem.', 'Second problem.'])
    expect(apiErrorPayload(error)).toBeNull()
    expect(formatApiError(error)).toBe('First problem. | Second problem.')
})

it('localizes nested non-field errors and preserves punctuation inside messages', async () => {
    await i18n.changeLanguage('it')
    expect(formatApiError(failed({ rows: [{ non_field_errors: ['Enter a value greater than 0.5.'] }] })))
        .toBe('rows → Convalida: Enter a value greater than 0.5.')
})

it('keeps unknown code metadata out of field messages and preserves a field named code', () => {
    const metadata = { code: 'future', params: { source: 'internal' } }
    expect(formatApiError(failed({ ...metadata, detail: ' ' }), 'fallback')).toBe('fallback')
    expect(formatApiError(failed({ ...metadata, email: ['Required.'] }))).toBe('email: Required.')
    expect(formatApiError(failed({ code: ['Invalid.'] }))).toBe('code: Invalid.')
})

it('handles uncoded 429 responses from older servers on the sign-in forms', () => {
    const error = { isAxiosError: true, response: { status: 429, data: 'Too Many Requests' } }
    expect(requestFailureMessage(error, i18n.t)).toBe('Too many requests. Try again later.')
})

it.each([[60, 1], [61, 2], [3412, 57]])('rounds %s seconds up to %s minutes', (wait_seconds, minutes) => {
    const error = failed({ code: 'throttled', detail: 'Throttled.', params: { wait_seconds } })
    expect(formatApiError(error)).toBe(`Too many requests. Try again in ${minutes}\u00a0min.`)
})

it.each([
    ['camt_too_large', { limit_mb: 10 }, 'The file is too large. The limit is 10\u00a0MB.'],
    ['camt_transaction_conflict', {}, 'ask the bank for a corrected file'],
    ['camt_booking_conflict', {}, 'remove the duplicate booking'],
    ['camt_invalid_content', { field: 'Amt', entry: 4 }, 'entry 4, field Amt'],
    ['camt_wrong_message', { found: 'camt.053.001.08' }, '“camt.053.001.08”'],
])('translates the billing code %s', (code, params, expected) => {
    expect(formatApiError(failed({ code, detail: 'English detail', params }))).toContain(expected)
})

it('keeps the server text when a named value is missing', () => {
    expect(formatApiError(failed({ code: 'camt_account_unknown', detail: 'English detail' }))).toBe('English detail')
})

it.each(['en', 'de', 'fr', 'it'])('translates credential and delivery errors in %s', async language => {
    await i18n.changeLanguage(language)
    for (const [code, message] of [
        ['credentials_unavailable', 'apiErrors.credentialsUnavailable'],
        ['onboarding_delivery_failed', 'apiErrors.onboardingDeliveryFailed'],
    ]) {
        const error = failed({ code, detail: 'Server fallback' })
        expect(formatApiError(error)).toBe(i18n.t(message))
        expect(requestFailureMessage(error, i18n.t)).toBe(i18n.t(message))
    }
})

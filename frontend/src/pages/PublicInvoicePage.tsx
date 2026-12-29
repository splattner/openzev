import { useId, useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useLinkCredential } from '../components/LinkEntry'
import { useCurrentLinkVisit } from '../lib/linkVisit'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { appLocale } from '../lib/dates'
import { downloadBlob } from '../lib/downloadBlob'
import { parseChf, PERCENT_SUFFIX } from '../lib/numbers'
import { Notice } from '../components/Notice'
import { PrivacyNotice } from '../components/PrivacyNotice'
import { requestFailureMessage, throttleMessage } from '../lib/api/errors'

import { groupItemsByCategory } from '../features/publicInvoice/grouping'
import { paymentState } from '../features/invoices/invoiceStatus'
import type { PublicInvoice } from '../types/api'
import {
    fetchPublicInvoice,
    fetchPublicInvoiceCharts,
    fetchPublicInvoicePdf,
    InvoiceRequestError,
    requestMagicLink,
} from '../lib/api/public'

// The link shows issued figures and payment status, never the payments.
function paymentSummary(invoice: PublicInvoice) {
    const due = invoice.amount_due_chf
    if (invoice.status === 'cancelled') return { label: 'invoice.status.cancelled', amount: '0.00' }
    if (Number(due) < 0) {
        return {
            label: invoice.is_paid ? 'pages.publicInvoice.paidOut' : 'pages.publicInvoice.payout',
            amount: due.replace(/^-/, ''),
        }
    }
    if (Number(due) === 0) return { label: 'pages.publicInvoice.nothingDue', amount: due }
    const state = paymentState(invoice)
    if (state === 'paid') return { label: 'invoice.payment.paid', amount: due }
    if (state) {
        return {
            label: `invoice.payment.${state}`,
            amount: due,
            caption: Number(invoice.credit_applied_chf) > 0
                ? 'pages.publicInvoice.billedAfterCredit'
                : 'pages.publicInvoice.billedAmount',
        }
    }
    return { label: 'pages.invoiceDetail.appliedCredits.invoiceTotal', amount: invoice.total_chf }
}

/**
 * One invoice, opened from the QR printed on it. No account, no session.
 *
 * This page mounts outside `ProtectedRoute` and deliberately renders no app
 * chrome: the reader has no ZEV switcher, no navigation and nothing to log
 * into, and showing the shell of an application they cannot enter would be
 * worse than showing a document.
 */
export function PublicInvoicePage() {
    const { t: tBrowser, i18n } = useTranslation()
    const { prefix = '' } = useParams<{ prefix: string }>()
    const secret = useLinkCredential()
    // A new visit must prove access, even to a previously viewed prefix.
    const visit = useId()
    const current = useCurrentLinkVisit()

    const client = useQueryClient()
    const invoiceKey = ['public-invoice', prefix, visit]
    const { data, isPending, isError, error, refetch, isFetching, isPaused } = useQuery({
        queryKey: invoiceKey,
        gcTime: 0,
        queryFn: async () => {
            const invoice = await fetchPublicInvoice(prefix, secret).catch((err: unknown) => {
                // Replace cached details on revocation. A later failed refresh retains the last result.
                if (err instanceof InvoiceRequestError && err.status === 404) return null
                throw err
            })
            if (invoice) await i18n.loadLanguages(invoice.language)
            return invoice
        },
        enabled: Boolean(prefix && secret),
        retry: false,
    })

    // Match the invoice's line items and SVG labels. getFixedT scopes the language to this page.
    // A global language change would persist the community's preference in the reader's browser.
    const language = data?.language
    const t = useMemo(
        () => (language ? i18n.getFixedT(language) : tBrowser),
        [language, i18n, tBrowser],
    )

    const grouped = useMemo(() => (data ? groupItemsByCategory(data.items) : []), [data])

    // Its own query, and not blocking the invoice: the server needs a full
    // period of allocation work to draw these, so the figures should render
    // while the pictures are still coming.
    const { data: charts } = useQuery({
        queryKey: ['public-invoice-charts', prefix, visit],
        gcTime: 0,
        queryFn: () => fetchPublicInvoiceCharts(prefix, secret).catch(async (err: unknown) => {
            if (!(err instanceof InvoiceRequestError) || err.status !== 404) throw err
            // Charts check the same link. A late detail response must not restore a revoked invoice.
            await client.cancelQueries({ queryKey: invoiceKey, exact: true })
            client.setQueryData(invoiceKey, null)
            return null
        }),
        enabled: Boolean(data),
        retry: false,
    })

    const chartList = charts?.charts ?? []

    const pdf = useMutation({
        mutationFn: async () => {
            if (!current() || !data?.has_pdf) return
            const blob = await fetchPublicInvoicePdf(prefix, secret)
            if (!current()) return
            // Match the server's sanitize_filename for legacy invoice numbers.
            const number = Array.from(data.invoice_number)
                .filter(char => char.charCodeAt(0) >= 32 && char.charCodeAt(0) !== 127)
                .join('').replaceAll('/', '_').replaceAll('\\', '_')
            downloadBlob(blob, `${number}.pdf`)
        },
        // Pending mutations reschedule collection after the last observer leaves.
        gcTime: 30_000,
    })

    const magicLink = useMutation({
        mutationFn: async () => {
            if (current()) await requestMagicLink(prefix, secret)
        },
        gcTime: 30_000,
    })

    // Swiss formatting in the document's language, so the figures on screen
    // are punctuated the way the printed ones are.
    const locale = language ? `${language}-CH` : appLocale()

    const money = new Intl.NumberFormat(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    const formatMoney = (value: string) => {
        const amount = parseChf(value)
        if (amount === null) return '—'
        const figure = money.format(Math.abs(amount))
        return amount < 0 && figure !== money.format(0) ? `−${figure}` : figure
    }

    // Format period dates in UTC so the viewer's time zone cannot shift the day.
    const formatPeriodDate = (value: string) =>
        new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeZone: 'UTC' }).format(new Date(value))

    const status = error instanceof InvoiceRequestError ? error.status : undefined
    const invalid = !prefix || !secret || data === null
    const refreshFailed = isError && !!data && (status === undefined || status === 429 || status >= 500)
    const failed = isError && !invalid && !refreshFailed
    const rateLimit = (err: unknown) => err instanceof InvoiceRequestError && err.status === 429
        ? throttleMessage(err.waitSeconds, t) : undefined
    const waitMessage = rateLimit(error)
    // Only a failed manual retry should reclaim lost focus, never a background refresh.
    const [retryError, setRetryError] = useState<Error | null>(null)
    const retry = {
        onRetry: () => void refetch().then(result => setRetryError(result.error)),
        isRetrying: isFetching,
        focusRetryIfLost: !!error && error === retryError && !isFetching,
    }
    useDocumentTitle(invalid
        ? t('pages.publicInvoice.invalidTitle')
        : failed ? t('pages.publicInvoice.loadFailed')
        : data ? t('pages.publicInvoice.title', { number: data.invoice_number }) : t('pages.publicInvoice.loading'))

    if (invalid || failed || isPending || !data) {
        return (
            <div className="center-screen">
                <div className="card public-invoice-card">
                    {invalid && <h2>{t('pages.publicInvoice.invalidTitle')}</h2>}
                    {isPaused && !invalid ? (
                        <Notice tone="warning">{t('pages.publicInvoice.offline')}</Notice>
                    ) : failed ? (
                        <Notice tone="error" {...retry}>
                            {waitMessage ?? t('pages.publicInvoice.loadFailed')}
                        </Notice>
                    ) : <p className="muted">{t(invalid ? 'pages.publicInvoice.invalidBody' : 'pages.publicInvoice.loading')}</p>}
                    <PrivacyNotice />
                </div>
            </div>
        )
    }

    const { label, amount, caption } = paymentSummary(data)
    const showTotal = (parseChf(data.total_chf) ?? 0) > 0 && parseChf(amount) !== parseChf(data.total_chf)
    const shownAmount = formatMoney(amount)

    return (
        // Scoped rather than set on <html>: this page speaks the document's
        // language, the app around it does not, and a screen reader needs to
        // know which one it is reading.
        <div className="public-invoice-page" lang={locale}>
            <main className="public-invoice-sheet">
                {isPaused ? (
                    <Notice tone="warning">{t('pages.publicInvoice.offline')} {t('common.refreshError')}</Notice>
                ) : refreshFailed && (
                    <Notice tone="warning" language={language} {...retry}>
                        {t('common.refreshError')} {waitMessage}
                    </Notice>
                )}
                <header className="public-invoice-header">
                    <div>
                        <div className="public-invoice-zev">{data.zev_name}</div>
                        <h1>{t('pages.publicInvoice.title', { number: data.invoice_number })}</h1>
                        <p className="muted">
                            {formatPeriodDate(data.period_start)} – {formatPeriodDate(data.period_end)}
                        </p>
                    </div>
                    <div className="public-invoice-total">
                        <span
                            className={`public-invoice-status${data.is_paid ? ' is-paid' : ''}${label === 'invoice.payment.overdue' ? ' is-overdue' : ''}`}
                        >
                            {t(label)}
                        </span>
                        {caption && <p className="muted m-0">{t(caption)}</p>}
                        <div className="public-invoice-amount">
                            {shownAmount !== '—' && <span className="public-invoice-currency">{data.currency}</span>}
                            {shownAmount}
                        </div>
                        {showTotal && (
                            <p className="public-invoice-credit">
                                {t('pages.invoiceDetail.appliedCredits.invoiceTotal')} {data.currency} {formatMoney(data.total_chf)}
                            </p>
                        )}
                    </div>
                </header>

                {data.energy_summary && (
                    <section className="public-invoice-kpis">
                        <div className="public-invoice-kpi">
                            <span className="kpi-label">{t('pages.publicInvoice.localEnergy')}</span>
                            <span className="kpi-value">
                                {data.energy_summary.local_kwh}
                                <small> kWh</small>
                            </span>
                        </div>
                        <div className="public-invoice-kpi">
                            <span className="kpi-label">{t('pages.publicInvoice.gridEnergy')}</span>
                            <span className="kpi-value">
                                {data.energy_summary.grid_kwh}
                                <small> kWh</small>
                            </span>
                        </div>
                        <div className="public-invoice-kpi">
                            <span className="kpi-label">{t('pages.publicInvoice.localShare')}</span>
                            <span className="kpi-value">
                                {data.energy_summary.local_share_pct}
                                <small>{PERCENT_SUFFIX}</small>
                            </span>
                        </div>
                    </section>
                )}

                <section className="public-invoice-items">
                    {grouped.map((group) => (
                        <div key={group.category} className="public-invoice-group">
                            <h2>{t(`pages.publicInvoice.categories.${group.category}`)}</h2>
                            <table>
                                <tbody>
                                    {group.items.map((item, index) => (
                                        <tr key={`${group.category}-${index}`}>
                                            <td>{item.description}</td>
                                            <td className="numeric muted">
                                                {item.unit === 'flat' ? t('pages.publicInvoice.unitFlat') : `${item.quantity} ${item.unit}`}
                                            </td>
                                            <td className="numeric">{formatMoney(item.total_chf)}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    ))}
                </section>

                {/* Optional chaining is not defensive habit here: this page is
                    served to someone with no session, no navigation and no
                    support channel, so an unexpected payload must degrade to a
                    missing figure rather than a white screen. */}
                {chartList.length > 0 && (
                    <section className="public-invoice-charts">
                        {/* Laid out like the invoice's insights page: a section
                            heading and intro, then each figure under its own
                            title and description. The SVGs and all of this copy
                            come from the server, so the screen and the paper say
                            the same things in the same language. */}
                        {charts?.title && <h2>{charts.title}</h2>}
                        {charts?.intro && <p className="muted">{charts.intro}</p>}
                        {chartList.map((chart) => (
                            <figure key={chart.key} className="public-invoice-chart">
                                <figcaption>
                                    <h3>{chart.title}</h3>
                                    <p className="muted">{chart.description}</p>
                                </figcaption>
                                <div dangerouslySetInnerHTML={{ __html: chart.svg }} />
                            </figure>
                        ))}
                    </section>
                )}

                <PrivacyNotice language={language} />

                <section className="public-invoice-more">
                    {magicLink.isSuccess ? (
                        <p className="muted">{t('pages.publicInvoice.linkSent')}</p>
                    ) : (
                        <>
                            <p className="muted">{t('pages.publicInvoice.moreBody')}</p>
                            {magicLink.isError && (
                                <div className="mb-1">
                                    <Notice tone="error">{requestFailureMessage(magicLink.error, t) ?? t('apiErrors.requestFailed')}</Notice>
                                </div>
                            )}
                            <button
                                type="button"
                                className="button button-primary"
                                disabled={magicLink.isPending}
                                onClick={() => magicLink.mutate()}
                            >
                                {t('pages.publicInvoice.requestLink')}
                            </button>
                        </>
                    )}
                </section>

                <footer className="public-invoice-footer">
                    {data.has_pdf && (
                        <button
                            type="button"
                            className="button button-secondary"
                            disabled={pdf.isPending}
                            onClick={() => pdf.mutate()}
                        >
                            {t('pages.publicInvoice.downloadPdf')}
                        </button>
                    )}
                    {pdf.isError && <Notice tone="error">{rateLimit(pdf.error) ?? t('inbox.downloadError')}</Notice>}
                    <p className="muted public-invoice-note">
                        {t('pages.publicInvoice.recipientNote', { name: data.participant_name })}
                    </p>
                </footer>
            </main>
        </div>
    )
}

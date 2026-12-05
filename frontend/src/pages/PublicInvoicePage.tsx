import { useMemo, useState } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { appLocale } from '../lib/dates'

import { groupItemsByCategory } from '../features/publicInvoice/grouping'
import { paymentState } from '../features/invoices/invoiceStatus'
import {
    fetchPublicInvoice,
    fetchPublicInvoiceCharts,
    publicInvoicePdfUrl,
    requestMagicLink,
} from '../lib/api/public'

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
    const [searchParams] = useSearchParams()
    const secret = searchParams.get('s') ?? ''

    const { data, isPending, isError } = useQuery({
        queryKey: ['public-invoice', prefix, secret],
        // Only the app language's dictionary is loaded at boot; `getFixedT` below needs the document's.
        queryFn: () => fetchPublicInvoice(prefix, secret).then((invoice) => i18n.loadLanguages(invoice.language).then(() => invoice)),
        enabled: Boolean(prefix && secret),
        // A bad link does not become good by asking again, and every failure
        // here is a 404 rather than a transient error.
        retry: false,
    })

    // The document has one language, and the payload names it. Everything the
    // reader is holding — the line-item descriptions the engine wrote, the
    // labels baked into the chart SVGs — is in it, so translating the frame
    // around them into the browser's locale would print an English "Grid fees"
    // heading over German line items.
    //
    // `getFixedT` rather than `changeLanguage`: the app persists a language
    // change to localStorage and re-renders every mounted tree, so switching
    // globally would leave this visitor's whole app in the ZEV's language long
    // after they closed the invoice. This binds one page, and nothing else.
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
        queryKey: ['public-invoice-charts', prefix, secret],
        queryFn: () => fetchPublicInvoiceCharts(prefix, secret),
        enabled: Boolean(data),
        retry: false,
    })

    const chartList = charts?.charts ?? []

    const [linkRequested, setLinkRequested] = useState(false)
    const magicLink = useMutation({
        mutationFn: () => requestMagicLink(prefix, secret),
        // The backend answers 202 whatever happens, so there is no failure to
        // distinguish and nothing to report differently. Showing one outcome
        // is not a simplification here — it is the design.
        onSettled: () => setLinkRequested(true),
    })

    // Swiss formatting in the document's language, so the figures on screen
    // are punctuated the way the printed ones are.
    const locale = language ? `${language}-CH` : appLocale()

    const formatMoney = (value: string) =>
        new Intl.NumberFormat(locale, { minimumFractionDigits: 2 }).format(Number(value))

    // Format period dates in UTC so the viewer's time zone cannot shift the day.
    const formatPeriodDate = (value: string) =>
        new Intl.DateTimeFormat(locale, { dateStyle: 'medium', timeZone: 'UTC' }).format(new Date(value))

    // The invoice's own language, like the page itself.
    useDocumentTitle(!prefix || !secret || isError
        ? t('pages.publicInvoice.invalidTitle')
        : data ? t('pages.publicInvoice.title', { number: data.invoice_number }) : t('pages.publicInvoice.loading'))

    if (!prefix || !secret || isError) {
        return (
            <div className="center-screen">
                <div className="card public-invoice-card">
                    <h2>{t('pages.publicInvoice.invalidTitle')}</h2>
                    <p className="muted">{t('pages.publicInvoice.invalidBody')}</p>
                </div>
            </div>
        )
    }

    if (isPending || !data) {
        return (
            <div className="center-screen">
                <div className="card public-invoice-card">
                    <p className="muted">{t('pages.publicInvoice.loading')}</p>
                </div>
            </div>
        )
    }

    // Payment information only: the recipient never sees workflow status.
    const paymentLabel = data.status === 'cancelled' ? 'cancelled' : (paymentState(data) ?? 'due')

    return (
        // Scoped rather than set on <html>: this page speaks the document's
        // language, the app around it does not, and a screen reader needs to
        // know which one it is reading.
        <div className="public-invoice-page" lang={locale}>
            <main className="public-invoice-sheet">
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
                            className={`public-invoice-status${data.is_paid ? ' is-paid' : ''}${paymentLabel === 'overdue' ? ' is-overdue' : ''}`}
                        >
                            {paymentLabel === 'cancelled'
                                ? t('invoice.status.cancelled')
                                : t(`invoice.payment.${paymentLabel}`)}
                        </span>
                        <div className="public-invoice-amount">
                            <span className="public-invoice-currency">{data.currency}</span>
                            {formatMoney(data.total_chf)}
                        </div>
                        {data.status !== 'cancelled' && Number(data.credit_applied_chf) > 0 && Number(data.amount_due_chf) !== Number(data.total_chf) && (
                            <p className="public-invoice-credit">
                                {t('pages.publicInvoice.amountDue', { amount: formatMoney(data.amount_due_chf) })}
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
                                <small> %</small>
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

                <section className="public-invoice-more">
                    {linkRequested ? (
                        <p className="muted">{t('pages.publicInvoice.linkSent')}</p>
                    ) : (
                        <>
                            <p className="muted">{t('pages.publicInvoice.moreBody')}</p>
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
                        <a
                            className="button button-secondary"
                            href={publicInvoicePdfUrl(prefix, secret)}
                            target="_blank"
                            rel="noreferrer"
                        >
                            {t('pages.publicInvoice.downloadPdf')}
                        </a>
                    )}
                    <p className="muted public-invoice-note">
                        {t('pages.publicInvoice.recipientNote', { name: data.participant_name })}
                    </p>
                </footer>
            </main>
        </div>
    )
}

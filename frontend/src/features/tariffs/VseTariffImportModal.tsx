import { SortableHeader, useTableSorting } from '../../components/tableSorting'
import { formatChfAmount } from '../../lib/numbers'
import { formatBandApplies, lowestTariffRate } from './rateLines'
import { ImportDiagnostic } from '../../components/ImportDiagnostic'
import { importRequestFailure } from '../../lib/importDiagnostics'
import { useAppSettings } from '../../lib/appSettings'
import { useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faArrowLeft, faDownload, faTriangleExclamation } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import { Badge } from '../../components/Badge'
import { FormModal } from '../../components/FormModal'
import { applyVseTariffImport, previewVseTariffImport } from '../../lib/api/tariffs'
import { useToast } from '../../lib/toast'
import { invalidateTariffQueries } from './invalidate'
import { VseComparison } from './VseComparison'
import { MONTH_KEYS, WEEKDAY_KEYS, bandsForDisplay } from './recurrence'
import {
    candidateEnd,
    candidateYears,
    defaultBillingModes,
    canChooseBillingMode,
    isSelectable,
    isValidInYear,
    recommendedKeys,
    selectionFor,
    toggleKey,
    trimPrice,
} from './vseImportSelection'
import type {
    VseTariffCandidate,
    VseTariffImportPreview,
    VseTariffImportResult,
} from '../../types/api'
import { FormModalCancelButton } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'

type VseTariffImportModalProps = {
    isOpen: boolean
    refreshWarning?: ReactNode
    onClose: () => void
    zevId: string
    /** The address already stored on the ZEV, so a yearly refresh is one click. */
    initialUrl: string
}

const CATEGORY_ORDER: VseTariffCandidate['category'][] = ['energy', 'grid_fees', 'levies', 'metering']

export function VseTariffImportModal({ isOpen, onClose, zevId, initialUrl, refreshWarning }: VseTariffImportModalProps) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { pushToast } = useToast()
    const queryClient = useQueryClient()

    const [url, setUrl] = useState(initialUrl)
    const [preview, setPreview] = useState<VseTariffImportPreview | null>(null)
    const [result, setResult] = useState<VseTariffImportResult | null>(null)
    const [selected, setSelected] = useState<Set<string>>(new Set())
    // Kept apart from `selected` so clearing and re-ticking rows does not throw
    // away a decision the user already made about how a fee is billed.
    const [modeByKey, setModeByKey] = useState<Record<string, string>>({})
    const [productByKey, setProductByKey] = useState<Record<string, string>>({})
    const [rememberUrl, setRememberUrl] = useState(true)
    const [year, setYear] = useState<number | null>(null)
    // Kept raw so the message follows a language switch while the dialog is open.
    const [requestError, setRequestError] = useState<unknown>(null)

    const previewMutation = useMutation({
        mutationFn: previewVseTariffImport,
        onSuccess: (data) => {
            setRequestError(null)
            setPreview(data)
            setSelected(recommendedKeys(data.candidates))
            setModeByKey(defaultBillingModes(data.candidates))
            setProductByKey({})
            setYear(null)
        },
        onError: error => setRequestError(error),
    })

    const applyMutation = useMutation({
        mutationFn: applyVseTariffImport,
        onSuccess: (data) => {
            setRequestError(null)
            setResult(data)
            invalidateTariffQueries(queryClient, zevId)
            if (data.created.length > 0) {
                pushToast(t('pages.tariffs.import.messages.imported', { count: data.created.length }), 'success')
            }
        },
        onError: error => setRequestError(error),
    })

    const years = useMemo(() => candidateYears(preview?.candidates ?? []), [preview])

    // Every candidate the year filter lets through. Selection never reaches
    // past it, so what is ticked is always what is on screen.
    const visible = useMemo(
        () => (preview?.candidates ?? []).filter((candidate) => isValidInYear(candidate, year)),
        [preview, year],
    )

    const sorting = useTableSorting(visible, {
        tariff: candidate => candidate.name,
        price: lowestTariffRate,
        billingMode: candidate => modeByKey[candidate.key] ?? candidate.billing_mode,
        validity: candidate => candidate.valid_from,
        status: candidate => candidate.status,
    })
    const grouped = CATEGORY_ORDER.map(category => ({
        category,
        candidates: sorting.rows.filter(candidate => candidate.category === category),
    })).filter(group => group.candidates.length > 0)

    const selectable = useMemo(() => visible.filter(isSelectable), [visible])

    function changeYear(next: number | null) {
        setYear(next)
        if (preview) {
            setSelected(recommendedKeys(preview.candidates.filter((candidate) => isValidInYear(candidate, next))))
        }
    }

    function reset() {
        setRequestError(null)
        setPreview(null)
        setResult(null)
        setSelected(new Set())
        setModeByKey({})
        setYear(null)
        previewMutation.reset()
        applyMutation.reset()
    }

    function handleClose() {
        reset()
        onClose()
    }

    function toggle(key: string) {
        setSelected((current) => toggleKey(current, key))
    }

    function submitUrl(event: FormEvent) {
        event.preventDefault()
        setRequestError(null)
        previewMutation.mutate({ zev: zevId, url: url.trim() || undefined })
    }

    function submitImport() {
        if (!preview || selected.size === 0) return
        setRequestError(null)
        applyMutation.mutate({
            zev: zevId,
            url: preview.source_url,
            selections: selectable
                .filter((candidate) => selected.has(candidate.key))
                .map((candidate) => ({
                    ...selectionFor(candidate, modeByKey[candidate.key]),
                    ...(candidate.dynamic_url ? { dynamic_tariff_name: productByKey[candidate.key]?.trim() ?? '' } : {}),
                })),
            document_digest: preview.document_digest,
            remember_url: rememberUrl,
        })
    }

    const step: 'url' | 'preview' | 'result' = result ? 'result' : preview ? 'preview' : 'url'

    return (
        <FormModal
            isOpen={isOpen}
            title={t('pages.tariffs.import.title')}
            onClose={handleClose}
            size="xl"
        >
            {refreshWarning && <div className="mb-1">{refreshWarning}</div>}
            {requestError !== null && <Notice tone="error">
                <ImportDiagnostic {...importRequestFailure(requestError, t, settings)} fallback={t(`pages.tariffs.import.errors.${step === 'url' ? 'previewFailed' : 'applyFailed'}`)} />
            </Notice>}
            {step === 'url' && (
                <form onSubmit={submitUrl} className="page-stack">
                    <p className="muted">{t('pages.tariffs.import.intro')}</p>
                    <label>
                        <span>{t('pages.tariffs.import.urlLabel')}</span>
                        <input
                            type="url"
                            value={url}
                            placeholder="https://…/tarife.json"
                            onChange={(event) => setUrl(event.target.value)}
                            required
                        />
                        <small className="muted">{t('pages.tariffs.import.urlHint')}</small>
                    </label>
                    <div className="actions-row actions-row-end">
                        <FormModalCancelButton onCancel={handleClose} />
                        <button className="button button-primary" type="submit" disabled={previewMutation.isPending}>
                            <FontAwesomeIcon icon={faDownload} fixedWidth />
                            {previewMutation.isPending
                                ? t('pages.tariffs.import.loading')
                                : t('pages.tariffs.import.load')}
                        </button>
                    </div>
                </form>
            )}

            {step === 'preview' && preview && (
                <div className="page-stack">
                    <div>
                        <p className="m-0">
                            <strong>{t('pages.tariffs.import.documentFrom', { name: preview.dso_name })}</strong>
                        </p>
                        <p className="muted" style={{ margin: 0, wordBreak: 'break-all' }}>{preview.source_url}</p>
                    </div>

                    {preview.errors.length > 0 && (
                        <div className="card error-banner">
                            <p className="mt-0">
                                <FontAwesomeIcon icon={faTriangleExclamation} fixedWidth />{' '}
                                {t('pages.tariffs.import.documentErrors', { count: preview.errors.length })}
                            </p>
                            <ul role="list" className="response-list">
                                {preview.errors.map((error) => (
                                    <li key={`${error.tariff}-${error.error}`}>
                                        <strong>{error.tariff}</strong>: <ImportDiagnostic text={error.error} diagnostic={error.error_diagnostic} fallback={t('importDiagnostics.entryInvalid')} />
                                    </li>
                                ))}
                            </ul>
                        </div>
                    )}

                    <div className="actions-row actions-row-wrap">
                        {years.length > 1 && (
                            <select
                                value={year ?? ''}
                                onChange={(event) =>
                                    changeYear(event.target.value ? Number(event.target.value) : null)
                                }
                                aria-label={t('pages.tariffs.import.yearFilter')}
                                style={{ width: 'auto' }}
                            >
                                <option value="">{t('pages.tariffs.import.allYears')}</option>
                                {years.map((option) => (
                                    <option key={option} value={option}>
                                        {option}
                                    </option>
                                ))}
                            </select>
                        )}
                        <span className="muted">
                            {t('pages.tariffs.import.selectedCount', {
                                count: selected.size,
                                total: selectable.length,
                            })}
                        </span>
                        <button
                            className="button button-secondary"
                            type="button"
                            onClick={() => setSelected(recommendedKeys(visible))}
                        >
                            {t('pages.tariffs.import.selectRecommended')}
                        </button>
                        <button className="button button-secondary" type="button" onClick={() => setSelected(new Set())}>
                            {t('pages.tariffs.import.selectNone')}
                        </button>
                    </div>

                    {preview.elcom_references.filter(ref => year === null || ref.year === year).map(ref => (
                        <VseComparison
                            key={ref.year}
                            reference={ref}
                            candidates={visible}
                            selected={selected}
                        />
                    ))}

                    <p className="muted m-0">
                        {t('pages.tariffs.import.billingModeHint')}
                    </p>

                    {grouped.map((group) => (
                        <section key={group.category} className="card">
                            <h3 className="mt-0">{t(`pages.tariffs.categories.${group.category}`)}</h3>
                            <div className="data-table table-scroll">
                                <table>
                                    <thead>
                                        <tr>
                                            <th aria-label={t('pages.tariffs.import.columns.select')} />
                                            <SortableHeader {...sorting.header('tariff', group.candidates.length)}>{t('pages.tariffs.import.columns.tariff')}</SortableHeader>
                                            <SortableHeader {...sorting.header('price', group.candidates.length)} className="vse-import-price-heading">
                                                {t('pages.tariffs.import.columns.price')}
                                            </SortableHeader>
                                            <SortableHeader {...sorting.header('billingMode', group.candidates.length)}>{t('pages.tariffs.import.columns.billingMode')}</SortableHeader>
                                            <SortableHeader {...sorting.header('validity', group.candidates.length)}>{t('pages.tariffs.import.columns.validity')}</SortableHeader>
                                            <SortableHeader {...sorting.header('status', group.candidates.length)}>{t('pages.tariffs.import.columns.status')}</SortableHeader>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {group.candidates.map((candidate) => (
                                            <CandidateRow
                                                key={candidate.key}
                                                candidate={candidate}
                                                checked={selected.has(candidate.key)}
                                                onToggle={() => toggle(candidate.key)}
                                                billingMode={modeByKey[candidate.key] ?? candidate.billing_mode}
                                                product={productByKey[candidate.key] ?? ''}
                                                onProductChange={(product) => setProductByKey((current) => ({ ...current, [candidate.key]: product }))}
                                                onBillingModeChange={(mode) =>
                                                    setModeByKey((current) => ({ ...current, [candidate.key]: mode }))
                                                }
                                            />
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        </section>
                    ))}

                    <label className="checkbox-row">
                        <input
                            type="checkbox"
                            checked={rememberUrl}
                            onChange={(event) => setRememberUrl(event.target.checked)}
                        />
                        <span>{t('pages.tariffs.import.rememberUrl')}</span>
                    </label>

                    <div className="actions-row actions-row-end">
                        <button className="button button-secondary" type="button" onClick={reset}>
                            <FontAwesomeIcon icon={faArrowLeft} fixedWidth />
                            {t('pages.tariffs.import.back')}
                        </button>
                        <button
                            className="button button-primary"
                            type="button"
                            onClick={submitImport}
                            disabled={selected.size === 0 || applyMutation.isPending}
                        >
                            {applyMutation.isPending
                                ? t('pages.tariffs.import.applying')
                                : t('pages.tariffs.import.apply', { count: selected.size })}
                        </button>
                    </div>
                </div>
            )}

            {step === 'result' && result && (
                <div className="page-stack">
                    <ResultList title={t('pages.tariffs.import.result.created')} empty={t('pages.tariffs.import.result.none')}>
                        {result.created.map((item) => (
                            <li key={`${item.name}-${item.valid_from}`}>
                                {item.name} — {item.dynamic
                                    ? t('pages.tariffs.import.dynamicBadge')
                                    : t(`pages.tariffs.billingModes.${item.billing_mode}`)} —{' '}
                                {item.valid_from} … {item.valid_to ?? t('pages.tariffs.openEnded')}
                                {(item.dynamic_source_warnings ?? []).map((warning, index) => (
                                    <div className="warning-banner" key={index}><ImportDiagnostic text={warning} diagnostic={item.dynamic_source_warning_diagnostics?.[index]} fallback={t('importDiagnostics.importedWarningFallback')} /></div>
                                ))}
                            </li>
                        ))}
                    </ResultList>
                    {result.skipped.length > 0 && (
                        <ResultList title={t('pages.tariffs.import.result.skipped')}>
                            {result.skipped.map((item) => (
                                <li key={`${item.name}-${item.reason}`}>
                                    <strong>{item.name}</strong>: <ImportDiagnostic text={item.reason} diagnostic={item.reason_diagnostic} fallback={t('importDiagnostics.notImported')} />
                                </li>
                            ))}
                        </ResultList>
                    )}
                    {result.errors.length > 0 && (
                        <ResultList title={t('pages.tariffs.import.result.errors')}>
                            {result.errors.map((item) => (
                                <li key={`${item.name}-${item.error}`}>
                                    <strong>{item.name}</strong>: <ImportDiagnostic text={item.error} diagnostic={item.error_diagnostic} fallback={t('importDiagnostics.entryInvalid')} />
                                </li>
                            ))}
                        </ResultList>
                    )}
                    <div className="actions-row actions-row-end">
                        <button className="button button-primary" type="button" onClick={handleClose}>
                            {t('common.close')}
                        </button>
                    </div>
                </div>
            )}
        </FormModal>
    )
}

function ResultList({ title, empty, children }: { title: string; empty?: string; children: React.ReactNode }) {
    const hasItems = Array.isArray(children) ? children.length > 0 : Boolean(children)
    return (
        <section>
            <h3 className="mt-0">{title}</h3>
            {hasItems ? (
                <ul role="list" className="response-list">{children}</ul>
            ) : (
                <p className="muted m-0">{empty}</p>
            )}
        </section>
    )
}

function CandidateRow({
    candidate,
    checked,
    onToggle,
    billingMode,
    onBillingModeChange,
    product,
    onProductChange,
}: {
    candidate: VseTariffCandidate
    checked: boolean
    onToggle: () => void
    billingMode: string
    onBillingModeChange: (mode: string) => void
    product: string
    onProductChange: (product: string) => void
}) {
    const { t } = useTranslation()
    const selectable = isSelectable(candidate)

    return (
        <tr>
            <td>
                <label className="checkbox-target">
                    <input
                        type="checkbox"
                        checked={checked}
                        disabled={!selectable}
                        onChange={onToggle}
                        aria-label={candidate.name}
                    />
                </label>
            </td>
            <td>
                <div>
                    {candidate.name}
                    {candidate.standard_basegroup && (
                        <Badge tone="info" style={{ marginLeft: '0.5rem' }}>
                            {t('pages.tariffs.import.standardBadge')}
                        </Badge>
                    )}
                </div>
                {candidate.series_name !== candidate.name && (
                    <small className="muted" style={{ display: 'block' }}>
                        {t('pages.tariffs.import.addedToSeries', { name: candidate.series_name })}
                    </small>
                )}
                {candidate.source_customer_type && (
                    <small className="muted">{candidate.source_customer_type}</small>
                )}
                {candidate.warnings.map((warning, index) => (
                    <div key={index} className="muted">
                        <FontAwesomeIcon icon={faTriangleExclamation} fixedWidth /> <ImportDiagnostic text={warning} diagnostic={candidate.warning_diagnostics?.[index]} fallback={t('importDiagnostics.warningFallback')} />
                    </div>
                ))}
            </td>
            <td>
                <CandidatePrice candidate={candidate} />
                {candidate.dynamic_url && selectable && (
                    <label>
                        <span>{t('pages.tariffs.dynamicProduct')}</span>
                        <input value={product} maxLength={120} onChange={(event) => onProductChange(event.target.value)} />
                        <small className="muted">{t('pages.tariffs.dynamicProductHint')}</small>
                    </label>
                )}
            </td>
            <td>
                {canChooseBillingMode(candidate) ? (
                    <select
                        value={billingMode}
                        onChange={(event) => onBillingModeChange(event.target.value)}
                        aria-label={`${t('pages.tariffs.import.columns.billingMode')} — ${candidate.name}`}
                    >
                        {candidate.billing_mode_options.map((mode) => (
                            <option key={mode} value={mode}>
                                {t(`pages.tariffs.billingModes.${mode}`)}
                            </option>
                        ))}
                    </select>
                ) : (
                    <>
                        <span className="muted">{candidate.billing_mode === 'demand' && candidate.status === 'unsupported'
                            ? '—' : t(`pages.tariffs.billingModes.${candidate.billing_mode}`)}</span>
                        {/* Rendered as text rather than a disabled control: the
                            mode is settled, and a greyed-out picker reads as
                            something broken rather than something decided. */}
                        {candidate.billing_mode_options.length > 0 && candidate.status === 'new_version' && (
                            <small className="muted" style={{ display: 'block' }}>
                                {t('pages.tariffs.import.billingModeFixed')}
                            </small>
                        )}
                    </>
                )}
            </td>
            <td>
                {candidate.valid_from} … {candidateEnd(candidate) ?? t('pages.tariffs.openEnded')}
            </td>
            <td>
                <Badge status={candidate.status} domain="tariffImport">
                    {t(`pages.tariffs.import.status.${candidate.status}`)}
                </Badge>
                {candidate.detail && <div className="muted"><ImportDiagnostic text={candidate.detail} diagnostic={candidate.detail_diagnostic} fallback={t(candidate.status === 'unsupported' ? 'importDiagnostics.tariff_unsupported' : 'importDiagnostics.notImported')} /></div>}
            </td>
        </tr>
    )
}

function CandidatePrice({ candidate }: { candidate: VseTariffCandidate }) {
    const { t } = useTranslation()

    if (candidate.dynamic_url) {
        // No periods to list at all — the price lives in a time series
        // fetched from this URL after the tariff is created, not in this
        // document. See docs/specs/2026-09-dynamic-tariffs.md.
        return (
            <span>
                <Badge tone="tag">{t('pages.tariffs.import.dynamicBadge')}</Badge>
                <small className="muted" style={{ display: 'block' }}>{candidate.dynamic_url}</small>
            </span>
        )
    }
    if (candidate.billing_mode === 'demand') {
        return <span className="vse-import-rate">
            {candidate.price_chf_per_kw
                ? <strong>{Number(candidate.price_chf_per_kw)} CHF/kW/M</strong>
                : <strong>{t('pages.tariffs.demand.published')}</strong>}
            {Array.isArray(candidate.published_power) && candidate.published_power.map((entry, index) => {
                if (!entry || typeof entry !== 'object') return null
                const { price, priceUnit, from, to, months, weekdays } = entry
                const text = (value: unknown) => typeof value === 'string' || typeof value === 'number' ? String(value) : ''
                const times = [from, to].map(text).filter(Boolean).join('–')
                const window = [times, ...[months, weekdays].map(mask => Array.isArray(mask) ? mask.map(text).join(', ') : '')]
                return <small className="muted" key={index} style={{ display: 'block', overflowWrap: 'anywhere' }}>
                    {[candidate.price_chf_per_kw ? '' : [price, priceUnit].map(text).join(' '), ...window].filter(Boolean).join(' · ')}
                </small>
            })}
        </span>
    }
    if (candidate.billing_mode !== 'energy') {
        const fee = formatChfAmount(candidate.fixed_price_chf)
        if (fee === '—') return <span className="vse-import-rate-amount">{fee}</span>
        return (
            <span className="vse-import-rate">
                <small className="muted">{t('pages.tariffs.rateCard.perMonth')}</small>
                <span className="vse-import-rate-amount">{fee}</span>
            </span>
        )
    }
    const monthNames = MONTH_KEYS.map(key => t(`pages.tariffs.monthsShort.${key}`))
    const dayNames = WEEKDAY_KEYS.map(key => t(`pages.tariffs.weekdaysShort.${key}`))
    return (
        <span>
            {bandsForDisplay(candidate.periods).map((period, index) => {
                const price = trimPrice(period.price_chf_per_kwh)
                return (
                    <span key={`${period.period_type}-${period.time_from}-${index}`} className="vse-import-rate">
                        <span>
                            {formatBandApplies({ ...period, label: '' }, t, dayNames, monthNames)}
                            {price !== '—' && <small className="muted vse-import-rate-unit">{t('pages.tariffs.rateCard.perKwh')}</small>}
                        </span>
                        <span className="vse-import-rate-amount">{price}</span>
                    </span>
                )
            })}
        </span>
    )
}

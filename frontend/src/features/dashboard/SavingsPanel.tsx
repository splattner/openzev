import axios from 'axios'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { EmptyState } from '../../components/EmptyState'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { WrappingSelect } from '../../components/WrappingSelect'
import { isAccessLost } from '../../lib/api/errors'
import { fetchSavings, fetchSavingsOptions } from '../../lib/api/metering'
import { queryKeys } from '../../lib/api/queryKeys'
import { useAppSettings } from '../../lib/appSettings'
import { daysInPeriod } from '../../lib/dates'
import type { BillingRange } from '../../lib/billingPeriod'
import type { SavingsParams } from '../../types/api'
import { savingsMonth, type SavingsScope } from './dashboardShared'
import { SavingsPricePicker } from './SavingsPricePicker'
import { SavingsComparison } from './SavingsComparison'
import { participantSites } from './participantSites'

export function SavingsPanel({ userId, zevId, participants, canManage, period }: SavingsScope & { period: BillingRange }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const [participant, setParticipant] = useState(participants[0]?.id ?? '')
    const [source, setSource] = useState<string | null>(null)
    const [price, setPrice] = useState('')
    const [extra, setExtra] = useState('20')
    const [submitted, setSubmitted] = useState<SavingsParams | null>(null)
    const tooLong = daysInPeriod(period.from, period.to) > 366
    const range = { zev_id: zevId, date_from: period.from, date_to: period.to }
    const options = useQuery({
        queryKey: queryKeys.metering.savingsOptions(userId, canManage, range),
        queryFn: ({ signal }) => fetchSavingsOptions(range, signal),
        enabled: !tooLong,
        gcTime: 0,
        staleTime: Infinity,
        retry: false,
    })
    const ownIds = new Set(participants.map(p => p.id))
    const own = ownIds.has(participant)
    const available = (options.data?.participants ?? []).filter(row => canManage || ownIds.has(row.id))
    const choices = participantSites(available, canManage, settings, t).map(({ id, label }) => ({
        id, label: canManage && ownIds.has(id) ? `${label} (${t('pages.dashboard.youBadge')})` : label,
    }))
    const selected = choices.find(row => row.id === participant)
    const singleDefault = choices.length === 1 && selected?.id === participants[0]?.id ? selected : undefined
    const references = options.data?.references ?? []
    const reference = references.find(row => row.source === (source ?? 'H4'))
    if (submitted && (submitted.zev_id !== zevId || submitted.participant_id !== participant || Boolean(submitted.managed) !== !own || submitted.date_from !== period.from || submitted.date_to !== period.to || !selected)) {
        setSubmitted(null)
    }

    if (!tooLong && options.isPending) return <PageSkeleton variant="card" />
    if (options.isError && axios.isAxiosError(options.error) && options.error.response?.status === 404) {
        return <Notice tone="error">{t('savings.denied')}</Notice>
    }
    if (options.isError) return (
        <Notice tone="error" onRetry={() => void options.refetch()} isRetrying={options.isFetching}>
            {t('savings.optionsFailed')}
        </Notice>
    )
    if (!tooLong && !choices.length) return (
        <EmptyState titleKey="savings.empty" actions={canManage ? [{ labelKey: 'nav.participants', to: '/participants' }] : undefined} />
    )

    return (
        <>
            <section className="card page-stack">
                {tooLong && <Notice tone="warning">{t('savings.limit')}</Notice>}
                <form onChange={() => setSubmitted(null)} onSubmit={event => {
                    event.preventDefault()
                    if (!tooLong && selected) setSubmitted({
                        ...range, participant_id: participant, extra_local_pct: Number(extra),
                        ...(!own && { managed: true }),
                        ...(reference ? { reference: reference.source } : { grid_chf_per_kwh: price }),
                    })
                }}>
                    {!tooLong && canManage && singleDefault && (
                        <p className="m-0">{singleDefault.label}</p>
                    )}
                    {!tooLong && !singleDefault && (
                        <label>
                            <span>{t(canManage ? 'savings.participantSite' : 'savings.site')}</span>
                            <WrappingSelect name="participant_id" required value={selected?.id ?? ''} onChange={e => setParticipant(e.target.value)}
                                selectedLabel={selected?.label ?? t('savings.choose')}>
                                {(!selected || !participants.length) && <option value="">{t('savings.choose')}</option>}
                                {choices.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
                            </WrappingSelect>
                            {!own && <small className="muted">{t('savings.official')}</small>}
                        </label>
                    )}
                    <div className="form-grid form-grid--fit">
                        {!!references.length && (
                            <SavingsPricePicker references={references} selected={reference} onChange={value => {
                                setSource(value)
                                setSubmitted(null)
                            }} />
                        )}
                        {!reference && (
                            <label>
                                <span>{t('savings.price')}</span>
                                <input name="grid_chf_per_kwh" type="number" required min="0" max="99.99999" step="0.00001" inputMode="decimal"
                                    value={price} onChange={e => { setSource(''); setPrice(e.target.value) }} />
                                <small className="muted">
                                    {!tooLong && !references.length && <>{t('savings.noReference')}{' '}</>}
                                    {t('savings.priceHint')}
                                </small>
                            </label>
                        )}
                        <label>
                            <span>{t('savings.share')}</span>
                            <input name="extra_local_pct" type="number" required min="0" max="100" step="1"
                                value={extra} onChange={e => setExtra(e.target.value)} />
                            <small className="muted">{t('savings.shareHint')}</small>
                        </label>
                    </div>
                    <button type="submit" className="button button-primary" disabled={tooLong || !selected || !!submitted}>{t('savings.calculate')}</button>
                </form>
                <p className="muted form-section-note">
                    {reference && t('savings.profileHint')}{' '}
                    {t('savings.assumptions')}
                </p>
            </section>
            {submitted && <SavingsResults userId={userId} params={submitted} canManage={canManage} />}
        </>
    )
}

const unavailableTitles = {
    privacy: 'supply.privacy',
    no_readings: 'savings.noReadings',
    tariff: 'savings.tariff',
    allocation: 'savings.allocation',
} as const

function SavingsResults({ userId, params, canManage }: { userId: number; params: SavingsParams; canManage: boolean }) {
    const { t } = useTranslation()
    const query = useQuery({
        queryKey: [...queryKeys.metering.savings(userId, params), canManage],
        queryFn: async ({ signal }) => {
            const result = await fetchSavings(params, signal)
            // A manager can also hold a personal site. Keep personal solar history
            // where available and use the manager endpoint only for restricted periods.
            if (canManage && !params.managed && result.unavailable === 'privacy') {
                return fetchSavings({ ...params, managed: true }, signal)
            }
            return result
        },
        retry: false,
        gcTime: 0,
        staleTime: Infinity,
    })
    if (isAccessLost(query.error)) return <Notice tone="error">{t('savings.denied')}</Notice>
    if (query.isError) return (
        <Notice tone="error" onRetry={() => void query.refetch()} isRetrying={query.isFetching}>
            {t('savings.failed')}
        </Notice>
    )
    const result = query.data
    if (!result) return <PageSkeleton variant="table" />
    if (result.unavailable) return (
        <EmptyState titleKey={unavailableTitles[result.unavailable]}
            descriptionKey={result.missing_month ? 'savings.missingMonth' : undefined}
            descriptionOptions={result.missing_month ? { month: savingsMonth(result.missing_month) } : undefined}
            note={!canManage && result.unavailable === 'tariff' ? t('savings.contactManager') : undefined}
            actions={canManage ? [result.unavailable === 'tariff'
                ? { labelKey: 'nav.tariffs', to: '/tariffs' }
                : { labelKey: 'nav.meteringDataQuality', to: `/metering/quality?period_start=${params.date_from}&period_end=${params.date_to}` },
            ] : undefined} />
    )

    return <SavingsComparison result={result} params={params} />
}

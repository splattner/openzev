import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { CivilDateInput } from '../../components/CivilDateInput'
import { Disclosure } from '../../components/Disclosure'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { queryKeys } from '../../lib/api/queryKeys'
import { fetchElcomAdvisory } from '../../lib/api/tariffs'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { useAuth } from '../../lib/auth'
import { useCommunityAccess } from '../../lib/communityAccess'
import { useBusinessDate } from '../../lib/useBusinessDate'
import { useManagedZev } from '../../lib/managedZev'
import { formatChf, formatNumber, formatPercent } from '../../lib/numbers'
import type { ElcomAdvisory, Zev } from '../../types/api'

const source = 'https://energy.ld.admin.ch/elcom/electricityprice'

export function hasElcomSite(zev: Zev | null) {
    return !!zev?.grid_operator_elcom_id && !!zev.postal_code?.trim()
}

function rp(amount: string | null) {
    return amount === null ? '–' : formatNumber(Number(amount), { minDecimals: 3, maxDecimals: 3 })
}

function percent(amount: string) {
    return formatPercent(Number(amount), { maxDecimals: 2 })
}

function readProfile(key: string) {
    try { return sessionStorage.getItem(key) || 'H4' } catch { return 'H4' }
}

type Props = { zevId: string, previewDate?: string }

export function ElcomComparison({ zevId, previewDate }: Props) {
    const { t } = useTranslation()
    const { user } = useAuth()
    const { selectedZev } = useManagedZev()
    const { isZevScope, canWriteSelectedCommunity, shellRole } = useCommunityAccess()
    if (!user || !isZevScope || selectedZev?.id !== zevId) return null
    if (!selectedZev.grid_operator_elcom_id && !selectedZev.postal_code?.trim()) return null
    if (!hasElcomSite(selectedZev)) {
        return (
            <p className="muted m-0 grid-span-full">
                {t(canWriteSelectedCommunity ? 'elcom.setup' : 'elcom.askManager')}{' '}
                {!previewDate && canWriteSelectedCommunity && <Link className="text-link" to="/zev-settings">{t('nav.zevSettings')}</Link>}
            </p>
        )
    }
    const scope = [user.id, shellRole, zevId].join('.')
    return <Comparison key={scope} zevId={zevId} scope={scope} revision={selectedZev.updated_at} previewDate={previewDate} />
}

function Comparison({ zevId, previewDate, scope, revision }: Props & { scope: string, revision: string }) {
    const { t, i18n } = useTranslation()
    const lang = i18n.resolvedLanguage === 'it' || i18n.resolvedLanguage === 'fr' ? i18n.resolvedLanguage : 'de'
    const { settings } = useAppSettings()
    const profileKey = `openzev.elcom.${scope}`
    const client = useQueryClient()
    const [code, setCode] = useState(() => client.getQueryData<string>([profileKey]) ?? readProfile(profileKey))
    const [detailsOpen, setDetailsOpen] = useState<boolean | null>(null)
    const [date, setDate] = useState<string | null>(null)
    const today = useBusinessDate()
    const day = previewDate ?? date ?? today
    const query = useQuery({
        queryKey: [...queryKeys.tariffs.advisory(zevId), scope, revision, day],
        queryFn: () => fetchElcomAdvisory(zevId, day),
        retry: false,
    })
    // Keep keyboard focus on the profile picker during refresh. Only fresh
    // results may supply monetary values or warnings, including after offline pauses.
    const current = query.data?.as_of === day ? query.data : null
    const profiles = current?.profiles ?? []
    const hasProfile = profiles.some(p => p.code === code)
    const data = query.isSuccess && query.isFetchedAfterMount && query.fetchStatus === 'idle' ? current : null
    const selected = data?.profiles.find(p => p.code === code)
    const prices = data?.prices
    const year = day.slice(0, 4)
    const local = prices && rp(prices.local_rp) !== rp(prices.local_high_rp)
        ? t('elcom.range', { low: rp(prices.local_rp), high: rp(prices.local_high_rp) })
        : rp(prices?.local_rp ?? null)
    function chooseProfile(value: string) {
        setCode(value)
        setDetailsOpen(true)
        if (!previewDate) {
            try { sessionStorage.setItem(profileKey, value) } catch { client.setQueryData([profileKey], value) }
        }
    }

    return (
        <section className="elcom-comparison grid-span-full" aria-label={t('elcom.title')}>
            <div aria-live="polite">
                <strong>{t('elcom.title')}</strong>
                <span> · {formatShortDate(day, settings)}</span>
                {selected && selected.variable_rp !== null && (
                    <>
                        <span> · {t('elcom.summary', {
                            code, year, local, variable: rp(selected.variable_rp),
                        })} {selected.local_percent !== null && t('elcom.ratio', { ratio: percent(selected.local_percent) })}</span>
                        <p className="muted">{t('elcom.estimate')}</p>
                    </>
                )}
                {query.isFetching && <span> {t('common.loading')}</span>}
                {query.isPaused && <p>{t('elcom.offline')}</p>}
                {!query.isPaused && (query.isError || (query.isSuccess && !current)) &&
                    <Notice tone="warning" onRetry={() => void query.refetch()}>{t('elcom.failed')}</Notice>}
                {data && data.status !== 'ready' && (
                    <p>
                        {prices && selected && t(prices.local_reviewable ? 'elcom.dayOnly' : 'elcom.noCheck')}{' '}
                        {t(`elcom.status.${data.status}`, { year })}
                    </p>
                )}
                {data && prices && !selected && <p>{t('elcom.noProfile', { code, year })}</p>}
            </div>
            {selected?.review && (
                <Notice tone="warning">{t(`elcom.review.${selected.review}`, {
                    total: rp(selected.total_rp), example: rp(selected.example_rp),
                })}</Notice>
            )}
            {previewDate && <p className="muted">{t('elcom.preview')}</p>}
            <Disclosure summary={t('elcom.details')} open={detailsOpen ?? (profiles.length > 0 && !hasProfile)} onOpenChange={setDetailsOpen}>
                <div className="elcom-details">
                    <div className="elcom-controls">
                        {!previewDate && (
                            <label>
                                {t('elcom.date')}
                                <CivilDateInput value={day} onChange={setDate} clearable={false} ariaLabel={t('elcom.date')} />
                            </label>
                        )}
                        {profiles.length > 0 && (
                            <label>
                                {t('elcom.profile')}
                                <select value={hasProfile ? code : ''} onChange={event => chooseProfile(event.target.value)}>
                                    {!hasProfile && <option value="" disabled>{t('elcom.choose')}</option>}
                                    {profiles.map(p => (
                                        <option key={p.code} value={p.code}>
                                            {t('savings.profile', { code: p.code, kwh: p.annual_kwh })} · {t(`savings.profiles.${p.code}`)}
                                        </option>
                                    ))}
                                </select>
                                {selected && <small className="muted">{t(`savings.profiles.${selected.code}`)}</small>}
                            </label>
                        )}
                    </div>
                    {data && prices && (
                        <>
                            <p>{t('elcom.site', { name: data.operator_name, id: data.operator_id, municipality: data.municipality_id })}</p>
                            <p className="muted">{t(previewDate ? 'elcom.override' : 'elcom.default')}</p>
                            {selected && <PriceDetails data={data} profile={selected} />}
                            {prices.grid_names.length > 0 && <p>{t('elcom.gridLines', { names: prices.grid_names.join(', ') })}</p>}
                            {prices.local_names.length > 0 && <p>{t('elcom.lines', { names: prices.local_names.join(', ') })}</p>}
                            {prices.local_names.length > 0 && (prices.local_names.length > 1 || data.status === 'varying') &&
                                <p>{t('elcom.first')}</p>}
                            {prices.fixed_share && <p>{prices.cap_percent === null
                                ? t('elcom.uncapped') : t('elcom.capped', { percent: percent(prices.cap_percent) })}</p>}
                        </>
                    )}
                    <p>{t('elcom.scope')}</p>
                    <p>{t('elcom.actual')}</p>
                    <p>
                        <a className="text-link" href={source} target="_blank" rel="noreferrer">{t('elcom.source')}</a>
                        {' · '}
                        <a className="text-link" href={`https://www.fedlex.admin.ch/eli/cc/2017/763/${lang}#art_16_b`} target="_blank" rel="noreferrer">{t('elcom.law')}</a>
                    </p>
                </div>
            </Disclosure>
        </section>
    )
}

function PriceDetails({ data, profile }: { data: ElcomAdvisory, profile: ElcomAdvisory['profiles'][number] }) {
    const { t } = useTranslation()
    const prices = data.prices
    const vat = data.vat_percent
    return (
        <>
            <dl className="elcom-prices">
                <div><dt>{t('elcom.total')}</dt><dd>{rp(profile.total_net_rp)}</dd></div>
                <div><dt>{t('elcom.meter')}</dt><dd>{rp(profile.meter_net_rp)}</dd></div>
                <div><dt>{t('elcom.fixed')}</dt><dd>{formatChf(Number(profile.annual_net_chf), { maxDecimals: 3 })}</dd></div>
                <div><dt>{t('elcom.variable')}</dt><dd>{rp(profile.variable_net_rp)}</dd></div>
                {vat !== null && <>
                    <div><dt>{t('elcom.gross', { percent: percent(vat) })}</dt><dd>{rp(profile.total_rp)}</dd></div>
                    <div><dt>{t('elcom.example')}</dt><dd>{rp(profile.example_rp)}</dd></div>
                </>}
                {prices?.grid_base_rp != null && <div className="elcom-grid-base"><dt>{t('elcom.base')}</dt><dd>{rp(prices.grid_base_rp)}</dd></div>}
                {prices?.grid_rp != null && <div><dt>{t('elcom.grid')}</dt><dd>{rp(prices.grid_rp)}</dd></div>}
                {profile.grid_difference_rp !== null && <div><dt>{t('elcom.difference')}</dt><dd>{rp(profile.grid_difference_rp)}</dd></div>}
                {prices?.local_base_rp != null && <div><dt>{t('elcom.localBase')}</dt><dd>{rp(prices.local_base_rp)}</dd></div>}
            </dl>
            {vat !== null && <p>{t(`elcom.vat.${data.vat_mode}`, { percent: percent(vat) })}</p>}
            <p className="muted">{t('elcom.basis')}</p>
        </>
    )
}

export function ContractPreview({ zevId, title, onClose, onDownload }: {
    zevId: string, title: string, onClose: () => void, onDownload: () => void
}) {
    const { t } = useTranslation()
    const today = useBusinessDate()
    return (
        <FormModal isOpen title={title} onClose={onClose} size="md" dirty={false}>
            <form onSubmit={event => { event.preventDefault(); onClose(); onDownload() }}>
                <ElcomComparison zevId={zevId} previewDate={today} />
                <p className="muted">{t('elcom.reuse')}</p>
                <FormModalFooter onCancel={onClose} isPending={false} submitLabel={t('elcom.issue')} />
            </form>
        </FormModal>
    )
}

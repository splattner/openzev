import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { CivilDateInput } from '../../components/CivilDateInput'
import { ConfirmDialog, useConfirmDialog } from '../../components/ConfirmDialog'
import { Disclosure } from '../../components/Disclosure'
import { Notice } from '../../components/Notice'
import { fetchMissingSlotsCsv, fetchOperatingDay, saveOperatingDay } from '../../lib/api/metering'
import { readBlobError } from '../../lib/api/blobError'
import { queryKeys } from '../../lib/api/queryKeys'
import { useWriteScope } from '../../lib/useWriteScope'
import { businessDayStartMs, nextIsoDate } from '../../lib/dates'
import { downloadBlob } from '../../lib/downloadBlob'
import type { MeteringPoint, MeterOperatingDay } from '../../types/api'

function midnight(day: string) {
    const offset = (Date.parse(day) - businessDayStartMs(day)) / 3600000
    return `${day}T00:00:00+0${offset}:00`
}

function Boundary({ account, zev, point, day }: {
    account?: number; zev: string; point: string; day: string
}) {
    const { t } = useTranslation()
    const queryClient = useQueryClient()
    const [draft, setDraft] = useState<MeterOperatingDay>()
    const { confirm, dialog, handleCancel, handleConfirm, isLoading } = useConfirmDialog()
    const { scope, assertWritable } = useWriteScope({
        accountId: account, selectedZevId: zev, canWrite: true, scopeKey: point + day,
    }, t('common.error'))
    const query = useQuery({
        queryKey: queryKeys.metering.operatingDay(account, point, day),
        queryFn: ({ signal }) => fetchOperatingDay(point, day, signal),
        gcTime: 0, retry: false,
    })
    const write = useMutation({
        mutationFn: async (value: MeterOperatingDay | null) => {
            assertWritable(scope)
            await saveOperatingDay(point, day, value)
        },
        onSuccess: async () => {
            await Promise.all([
                queryClient.invalidateQueries({ queryKey: ['metering'] }),
                queryClient.invalidateQueries({ queryKey: ['invoices'] }),
            ])
            setDraft(undefined)
        },
    })
    if (query.isPending) return <p role="status">{t('common.loading')}</p>
    if (query.isError) return <Notice tone="error">{t('common.error')}</Notice>
    const stored = query.data?.start ? query.data : null
    const values = draft ?? stored ?? { start: midnight(day), end: midnight(nextIsoDate(day)), operator_ref: '' }
    return <form className="page-stack" onSubmit={event => {
        event.preventDefault()
        if (!write.isPending) write.mutate(values)
    }}>
        <p className="muted">{t('supply.windowHint')}</p>
        <div className="form-grid">
            {(['start', 'end', 'operator_ref'] as const).map(field => (
                <label key={field}>
                    <span>{t(`supply.${field}`)}</span>
                    <input required maxLength={100} value={values[field]} disabled={write.isPending}
                        placeholder={field === 'operator_ref' ? undefined : midnight(field === 'start' ? day : nextIsoDate(day))}
                        pattern={field === 'operator_ref' ? '.*\\S.*' : '.+T.+(Z|[+\\-][0-9]{2}:[0-9]{2})'}
                        onChange={event => setDraft({ ...values, [field]: event.target.value })} />
                </label>
            ))}
        </div>
        {write.isError && <Notice tone="error">{t('supply.windowError')}</Notice>}
        {write.isSuccess && !draft && <p role="status">{t('supply.saved')}</p>}
        <div className="actions-row actions-row-wrap">
            <button className="button button-primary" disabled={write.isPending}>{t('common.save')}</button>
            {stored && <button type="button" className="button button-secondary" disabled={write.isPending}
                onClick={() => confirm({ title: t('supply.remove'), message: t('supply.windowHint'),
                    isDangerous: true, onConfirm: () => write.mutate(null) })}>{t('supply.remove')}</button>}
        </div>
        {dialog && <ConfirmDialog {...dialog} onConfirm={handleConfirm} onCancel={handleCancel} isLoading={isLoading} />}
    </form>
}

export function ServiceWindows({ account, zev, points, from, to }: {
    account?: number; zev: string; points: MeteringPoint[]; from: string; to: string
}) {
    const { t } = useTranslation()
    const [point, setPoint] = useState('')
    const [day, setDay] = useState(from)
    const { scope, isCurrent } = useWriteScope({
        accountId: account, selectedZevId: zev, canWrite: true, scopeKey: from + to,
    }, t('common.error'))
    const [downloadError, setDownloadError] = useState('')
    const download = useMutation({
        onError: async (error) => {
            const payload = (error as { response?: { data?: unknown } }).response?.data
            const { code } = await readBlobError(payload)
            setDownloadError(code === 'missing_slots_limit' ? 'supply.downloadLimit' : 'common.error')
        },
        mutationFn: () => fetchMissingSlotsCsv(zev, from, to),
        onSuccess: data => {
            if (isCurrent(scope)) downloadBlob(data, `openzev-${from}-${to}.csv`)
        },
    })
    return <Disclosure summary={t('supply.windows')}>
        <div className="page-stack">
            <p>{t('supply.coverage')} {t('supply.redelivery')}</p>
            <div className="actions-row actions-row-wrap">
                <button type="button" className="button button-secondary" disabled={download.isPending}
                    onClick={() => download.mutate()}>{t('supply.download')}</button>
                <Link className="button button-secondary" to="/metering/imports">{t('pages.invoices.messages.importReadings')}</Link>
            </div>
            {download.isError && <Notice tone="error">{t(downloadError)}</Notice>}
            <div className="form-grid">
                <label>
                    <span>{t('meteringDataQuality.meterId')}</span>
                    <select value={point} onChange={event => setPoint(event.target.value)}>
                        <option value="">{t('pages.meteringData.selectMeteringPoint')}</option>
                        {points.map(mp => <option value={mp.id} key={mp.id}>{mp.meter_id}</option>)}
                    </select>
                </label>
                <div>
                    <span>{t('supply.day')}</span>
                    <CivilDateInput ariaLabel={t('supply.day')} clearable={false} value={day}
                        onChange={value => value && setDay(value)} minDate={from} maxDate={to} />
                </div>
            </div>
            {point && <Boundary key={point + day} account={account} zev={zev} point={point} day={day} />}
        </div>
    </Disclosure>
}

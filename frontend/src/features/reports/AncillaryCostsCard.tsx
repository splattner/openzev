import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CivilDateInput } from '../../components/CivilDateInput'
import { formatUtcIsoDate } from '../../lib/dates'
import { useAncillaryCostsDownload } from './useAncillaryCostsDownload'
import { YearDownloadCard } from './YearDownloadCard'

// The invoice overview and the workbook accept up to 1,830 inclusive civil days.
const MAX_SPAN = (1830 - 1) * 86_400_000

export function AncillaryCostsCard({ zevId, year }: { zevId: string; year: number }) {
    const { t } = useTranslation()
    const [custom, setCustom] = useState(false)
    const [from, setFrom] = useState(`${year}-01-01`)
    const [to, setTo] = useState(`${year}-12-31`)
    const { busy, error, download } = useAncillaryCostsDownload(custom
        ? { zev_id: zevId, period_start: from, period_end: to }
        : { zev_id: zevId, year })

    return (
        <YearDownloadCard
            id="billed-electricity-costs"
            titleKey="pages.reports.ancillary.title"
            descriptionKey="pages.reports.ancillary.description"
            busy={busy}
            error={error}
            onDownload={download}
            actionLabelKey="pages.reports.ancillary.download"
        >
            <label className="checkbox-row mb-1">
                <input type="checkbox" checked={custom} onChange={event => setCustom(event.target.checked)} />
                {t('pages.reports.ancillary.custom')}
            </label>
            {custom && (
                <div className="grid mb-1">
                    <div>
                        <span>{t('pages.reports.ancillary.from')}</span>
                        <CivilDateInput value={from} clearable={false} onChange={date => date && setFrom(date)}
                            ariaLabel={t('pages.reports.ancillary.from')}
                            minDate={formatUtcIsoDate(new Date(Date.parse(to) - MAX_SPAN))} maxDate={to} />
                    </div>
                    <div>
                        <span>{t('pages.reports.ancillary.to')}</span>
                        <CivilDateInput value={to} clearable={false} onChange={date => date && setTo(date)}
                            ariaLabel={t('pages.reports.ancillary.to')}
                            minDate={from} maxDate={formatUtcIsoDate(new Date(Date.parse(from) + MAX_SPAN))} />
                    </div>
                </div>
            )}
        </YearDownloadCard>
    )
}

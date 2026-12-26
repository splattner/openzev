import { useTranslation } from 'react-i18next'
import { CHART_GRID } from '../../lib/chartTokens'
import type { ParticipantDashboardSummary } from '../../types/api'
import { EnergyMixChart, type EnergyMixFormat } from './EnergyMixChart'

type ConsumptionSplitPoint = ParticipantDashboardSummary['timeline'][number] & {
    from_zev_rate: number | null
}

interface ConsumptionSplitCardProps extends EnergyMixFormat {
    data: ConsumptionSplitPoint[]
}

export function ConsumptionSplitCard({ data, ...format }: ConsumptionSplitCardProps) {
    const { t } = useTranslation()
    return (
        <section className="card chart-card">
            <h3>{t('pages.dashboard.consumptionSplit')}</h3>
            {data.length === 0 ? (
                <p className="muted">{t('pages.dashboard.noData')}</p>
            ) : (
                <EnergyMixChart
                    {...format}
                    data={data}
                    height={320}
                    local={{ dataKey: 'consumed_from_zev_kwh', name: t('pages.dashboard.chart.fromZev') }}
                    grid={{ dataKey: 'imported_from_grid_kwh', name: t('pages.dashboard.chart.fromGrid'), fill: CHART_GRID }}
                    share={{ dataKey: 'from_zev_rate', name: t('pages.dashboard.chart.fromZevPct') }}
                />
            )}
        </section>
    )
}

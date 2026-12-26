import { useTranslation } from 'react-i18next'
import { CHART_GRID, CHART_LABEL, FLOW_GRID_EXP } from '../../lib/chartTokens'
import type { ZevOwnerDashboardSummary } from '../../types/api'
import { EnergyMixChart, type EnergyMixFormat } from './EnergyMixChart'

type OwnerChartRow = ZevOwnerDashboardSummary['timeline'][number] & {
    locally_consumed: number
    locally_produced: number
    from_zev_rate: number | null
    self_consumption_rate: number | null
}

interface BalanceChartProps extends EnergyMixFormat {
    data: OwnerChartRow[]
    zevName?: string
    participantName?: string
}

export function BalanceChart({ data, zevName, participantName, ...format }: BalanceChartProps) {
    const { t } = useTranslation()
    return (
        <section className="card">
            <h3>
                {t('pages.dashboard.consumptionAndProduction')}
                {zevName ? ` — ${zevName}` : ''}
                {participantName ? ` — ${participantName}` : ''}
            </h3>
            {data.length === 0 ? (
                <p className="muted">{t('pages.dashboard.noData')}</p>
            ) : (
                <div className="balance-chart-grid">
                    <div>
                        <p className="balance-chart-label" style={{ color: CHART_LABEL }}>
                            {t('pages.dashboard.production')}
                        </p>
                        <EnergyMixChart
                            {...format}
                            data={data}
                            height={300}
                            local={{ dataKey: 'locally_produced', name: t('pages.dashboard.chart.usedLocally') }}
                            grid={{ dataKey: 'exported_kwh', name: t('pages.dashboard.chart.exported'), fill: FLOW_GRID_EXP }}
                            share={{ dataKey: 'self_consumption_rate', name: t('pages.dashboard.chart.selfConsumedPct') }}
                        />
                    </div>
                    <div>
                        <p className="balance-chart-label" style={{ color: CHART_LABEL }}>
                            {t('pages.dashboard.consumption')}
                        </p>
                        <EnergyMixChart
                            {...format}
                            data={data}
                            height={300}
                            local={{ dataKey: 'locally_consumed', name: t('pages.dashboard.chart.fromZev') }}
                            grid={{ dataKey: 'imported_kwh', name: t('pages.dashboard.chart.fromGrid'), fill: CHART_GRID }}
                            share={{ dataKey: 'from_zev_rate', name: t('pages.dashboard.chart.fromZevPct') }}
                        />
                    </div>
                </div>
            )}
        </section>
    )
}

import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { PERCENT_SUFFIX } from '../../lib/numbers'
import { AXIS_COLOR, CHART_GRIDLINE, CHART_LOCAL, CHART_RATIO } from '../../lib/chartTokens'
import { CHART_AXIS_TICK, CHART_TOOLTIP_STYLE } from '../../lib/chartTheme'
import { formatEnergyMixTooltip } from '../../lib/dashboardTooltips'

export interface EnergyMixFormat {
    formatBucketLabel: (value: string) => string
    formatBucketTooltipLabel: (label: unknown) => string
    kwhTick: (value: number) => string
}

interface Series {
    dataKey: string
    name: string
}

interface EnergyMixChartProps extends EnergyMixFormat {
    data: { bucket: string }[]
    height: number
    /** Energy that stayed in the community. */
    local: Series
    /** Energy from or to the grid, stacked on it. */
    grid: Series & { fill: string }
    /** The local part in percent, on the right-hand axis. */
    share: Series
}

/** Energy per bucket, split into the community's own and the grid's, with the community's share as a line. */
export function EnergyMixChart({
    data,
    height,
    local,
    grid,
    share,
    formatBucketLabel,
    formatBucketTooltipLabel,
    kwhTick,
}: EnergyMixChartProps) {
    return (
        <ResponsiveContainer width="100%" height={height}>
            <ComposedChart data={data} margin={{ top: 8, right: 4, bottom: 4, left: 0 }}>
                <CartesianGrid stroke={CHART_GRIDLINE} strokeDasharray="3 3" vertical={false} />
                <XAxis
                    dataKey="bucket" tick={CHART_AXIS_TICK} stroke={AXIS_COLOR}
                    tickFormatter={formatBucketLabel} minTickGap={12} interval="preserveStartEnd"
                />
                <YAxis
                    yAxisId="kwh" tick={CHART_AXIS_TICK} stroke={AXIS_COLOR}
                    unit=" kWh" width="auto" tickFormatter={kwhTick}
                />
                <YAxis yAxisId="pct" orientation="right" tick={CHART_AXIS_TICK} stroke={AXIS_COLOR} unit={PERCENT_SUFFIX} width={44} domain={[0, 100]} />
                <Tooltip
                    contentStyle={CHART_TOOLTIP_STYLE}
                    labelFormatter={formatBucketTooltipLabel}
                    formatter={(value, name, props) => formatEnergyMixTooltip(value, String(name), props?.dataKey === share.dataKey)}
                />
                <Legend itemSorter={null} />
                <Bar yAxisId="kwh" dataKey={local.dataKey} name={local.name} stackId="energy" fill={CHART_LOCAL} />
                <Bar yAxisId="kwh" dataKey={grid.dataKey} name={grid.name} stackId="energy" fill={grid.fill} radius={[3, 3, 0, 0]} />
                <Line
                    yAxisId="pct"
                    type="monotone"
                    dataKey={share.dataKey}
                    name={share.name}
                    className="chart-line-halo"
                    stroke={CHART_RATIO}
                    dot={false}
                    strokeWidth={2}
                    connectNulls
                />
            </ComposedChart>
        </ResponsiveContainer>
    )
}

import { useTranslation } from 'react-i18next'
import { formatShortDate } from '../../../lib/appSettings'
import { formatChf, formatChfAmount, formatNumber } from '../../../lib/numbers'
import type { AppSettings, TariffProgression } from '../../../types/api'
import { isZeroShare, kwhPricePrecision } from '../rateLines'
import { appliesAllHours, intervalOn, slotsOn, valueOf, type PriceBasis } from './progression'

type Props = {
    progression: TariffProgression
    day: string
    lineKey: string | null
    lineNames: Record<string, string>
    basis: PriceBasis
    settings: AppSettings
    onPickLine: (lineKey: string) => void
}

function price(value: string): string {
    return formatChfAmount(value, kwhPricePrecision)
}

function coveragePercent(fraction: string): string {
    const percent = Number(fraction) * 100
    const rounded = formatNumber(percent)
    if (percent < 100 && rounded === '100') return '< 100'
    if (percent > 0 && rounded === '0') return `< ${formatNumber(0.01)}`
    return rounded
}

/**
 * What one kWh costs on a day, per category and per tariff. It is also the
 * accessible equivalent of the chart: the same numbers as text.
 */
export function ProgressionComposition({ progression, day, lineKey, lineNames, basis, settings, onPickLine }: Props) {
    const { t } = useTranslation()
    const lines = slotsOn(progression, day)
    const selected = lines.find(slot => slot.line === lineKey) ?? lines[0]
    const interval = intervalOn(progression, day)
    const estimateOnly = interval && !interval.missing_categories.length && interval.incomplete.length > 0
        && interval.incomplete.every(item => item.reason === 'dynamic_partial')
    const total = !selected?.partial ? t('pages.tariffs.progression.composition.total')
        : estimateOnly ? t('pages.tariffs.progression.composition.estimatedTotal')
            : t('pages.tariffs.progression.composition.partialTotal')
    const onlyLine = lines.length === 1 ? progression.lines.find(line => line.key === lines[0].line) : undefined

    return (
        <section className="card tariff-progression-composition" aria-labelledby="tariff-progression-composition-title">
            <div className="card-header">
                <h2 id="tariff-progression-composition-title">
                    {t('pages.tariffs.progression.composition.title', { date: formatShortDate(day, settings) })}
                </h2>
                {onlyLine && !appliesAllHours(onlyLine.rules) && (
                    <span className="muted">{lineNames[onlyLine.key]}</span>
                )}
                {lines.length > 1 && (
                    <label className="tariff-progression-line-picker">
                        <span>{t('pages.tariffs.progression.composition.line')}</span>
                        <select value={selected.line} onChange={(event) => onPickLine(event.target.value)}>
                            {lines.map((slot) => (
                                <option key={slot.line} value={slot.line}>{lineNames[slot.line] ?? slot.line}</option>
                            ))}
                        </select>
                    </label>
                )}
            </div>

            {selected && progression.vat_mode === 'registered' && progression.energy_type === 'feed_in' && (
                <p className="muted">{t('pages.tariffs.progression.composition.feedInVat')}</p>
            )}
            {!selected ? (
                <p className="muted">{t('pages.tariffs.progression.composition.none')}</p>
            ) : (
                <div className="data-table">
                    <table>
                        <caption className="visually-hidden">
                            {t('pages.tariffs.progression.composition.caption', { line: lineNames[selected.line] ?? '' })}
                        </caption>
                        <thead>
                            <tr>
                                <th scope="col">{t('pages.tariffs.progression.composition.charge')}</th>
                                <th scope="col" className="numeric">{t('pages.tariffs.chfPerKwh')}</th>
                            </tr>
                        </thead>
                        {selected.categories.map((category) => (
                            <tbody key={category.category}>
                                <tr className="tariff-progression-subtotal">
                                    <th scope="rowgroup">{t(`pages.tariffs.categories.${category.category}` as Parameters<typeof t>[0])}</th>
                                    <td className="numeric">{price(valueOf(category, basis))}</td>
                                </tr>
                                {category.components.map((component) => (
                                    <tr key={component.tariff_id}>
                                        <td className="tariff-progression-component">
                                            {component.name}
                                            {component.dynamic && component.coverage !== null && (
                                                <span className="muted">
                                                    {t('pages.tariffs.progression.composition.dynamicAverage', {
                                                        coverage: coveragePercent(component.coverage),
                                                    })}
                                                </span>
                                            )}
                                            {isZeroShare(component.percentage) && (
                                                <span className="muted">{t('pages.tariffs.zeroShare')}</span>
                                            )}
                                            {component.percentage !== null && component.base_net !== null && (
                                                <span className="muted">
                                                    {t(basis === 'gross' ? 'pages.tariffs.progression.composition.percentageOfNet' : 'pages.tariffs.progression.composition.percentageOf', {
                                                        percentage: formatNumber(Number(component.percentage), { maxDecimals: 2 }),
                                                        base: formatChf(component.base_net, kwhPricePrecision),
                                                    })}
                                                </span>
                                            )}
                                        </td>
                                        <td className="numeric">{price(valueOf(component, basis))}</td>
                                    </tr>
                                ))}
                            </tbody>
                        ))}
                        <tfoot>
                            <tr>
                                <th scope="row">{total}</th>
                                <td className="numeric">{price(valueOf(selected, basis))}</td>
                            </tr>
                        </tfoot>
                    </table>
                </div>
            )}
        </section>
    )
}

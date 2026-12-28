import type { TFunction } from 'i18next'
import { useTranslation } from 'react-i18next'
import { Disclosure } from '../../components/Disclosure'
import { useAppSettings } from '../../lib/appSettings'
import { formatMeteringTimestamp } from '../../lib/meteringLabels'
import { formatKwh } from '../../lib/numbers'
import type { SelectedImportFile } from './importUtils'
import type { CsvFileUnits, CsvSeries, CsvUnit, CsvUnitHint, ImportPreviewResult } from '../../types/api'

function UnitSelect({ label, value, hint, inherit, onChange }: {
    label: string
    value?: CsvUnit
    hint?: CsvUnitHint
    inherit?: boolean
    onChange: (unit: CsvUnit | undefined) => void
}) {
    const { t } = useTranslation()
    return (
        <label>
            <span>{label}</span>
            <select value={value ?? ''} onChange={({ target: { value } }) => {
                onChange(value === 'average_kw' || value === 'interval_kwh' ? value : undefined)
            }}>
                <option value="">{t(inherit ? 'pages.imports.units.inherit' : 'pages.imports.units.choose')}</option>
                <option value="interval_kwh">{t('pages.imports.units.interval_kwh')}</option>
                <option value="average_kw">{t('pages.imports.units.average_kw')}</option>
            </select>
            {hint && <small className="muted">{t(`pages.imports.units.hint_${hint}`)}</small>}
        </label>
    )
}

export function CsvUnits({ selection, firstHint, onChange }: {
    selection: SelectedImportFile[]
    firstHint?: CsvUnitHint
    onChange: (index: number | null, units: CsvFileUnits) => void
}) {
    const { t } = useTranslation()
    return (
        <div className="form-section import-units">
            <p className="form-section-header">{t('pages.imports.units.title')}</p>
            <small className="muted">{t('pages.imports.units.help')}</small>
            {selection.map(({ file, id, units, result }, i) => {
                const series = result?.preview?.series ?? []
                const hints = new Set(series.map(s => s.header_unit))
                const hint = series.length ? (hints.size === 1 ? series[0].header_unit : null) : i === 0 ? firstHint : null
                return (
                    <div className="page-stack" key={id}>
                        <UnitSelect label={file.name} value={units.sourceUnit} hint={hint}
                            onChange={(sourceUnit) => onChange(i, { ...units, sourceUnit })} />
                        {i === 0 && units.sourceUnit && selection.some(item => item.units.sourceUnit !== units.sourceUnit) && (
                            <div className="actions-row">
                                <button type="button" className="button button-secondary"
                                    onClick={() => onChange(null, { sourceUnit: units.sourceUnit })}>
                                    {t('pages.imports.units.applyAll')}
                                </button>
                            </div>
                        )}
                        {series.length > 1 && (
                            <Disclosure summary={t('pages.imports.units.bySeries')}>
                                <div className="grid grid-2">
                                    {series.map(s => (
                                        <UnitSelect key={s.key} inherit hint={s.header_unit}
                                            label={`${s.meter_id} · ${t(`pages.imports.units.${s.direction ?? 'signed'}`)}`}
                                            value={units.seriesUnits?.[s.key]}
                                            onChange={(unit) => {
                                                const seriesUnits = { ...units.seriesUnits }
                                                if (unit) seriesUnits[s.key] = unit
                                                else delete seriesUnits[s.key]
                                                onChange(i, { ...units, seriesUnits })
                                            }} />
                                    ))}
                                </div>
                            </Disclosure>
                        )}
                    </div>
                )
            })}
        </div>
    )
}

function energyLabel(value?: string) {
    return formatKwh(Number(value), { maxDecimals: 4 })
}

function intervalLabel(minutes: number | null, t: TFunction) {
    // A civil day can last 23 or 25 hours.
    return minutes === 1440 ? t('pages.imports.wizard.intervalDaily') : t('pages.imports.units.duration', { minutes })
}

export function ConversionPreview({ preview }: { preview: ImportPreviewResult }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    if (!preview.confirmation || !preview.samples?.length) return null
    return (
        <div className="page-stack import-units">
            {(['in', 'out'] as const).map(d => (
                <strong key={d}>{t('pages.imports.units.total', {
                    direction: t(`pages.imports.units.${d}`), total: energyLabel(preview.total_kwh?.[d]), delta: energyLabel(preview.change_kwh?.[d]),
                })}</strong>
            ))}
            {preview.samples.map((sample, i) => (
                <p className="m-0" key={i}>{t('pages.imports.units.sample', {
                    meter: sample.meter_id, direction: t(`pages.imports.units.${sample.direction}`),
                    timestamp: formatMeteringTimestamp(sample.timestamp, settings),
                    value: sample.source, unit: t(`pages.imports.units.${sample.unit}`),
                    duration: intervalLabel(preview.interval_minutes, t), energy: energyLabel(sample.energy_kwh),
                })}</p>
            ))}
        </div>
    )
}

export function CsvDecisions({ series, minutes }: { series: CsvSeries[]; minutes?: number | null }) {
    const { t } = useTranslation()
    const title = t('pages.imports.units.title')
    const decisions = series.map(s => (
        <p key={s.key} className="m-0">
            {s.meter_id} · {t(`pages.imports.units.${s.direction ?? 'signed'}`)}
            {s.unit && <> · {t(`pages.imports.units.${s.unit}`)}</>}
            {minutes && <> · {intervalLabel(minutes, t)}</>}
        </p>
    ))
    if (series.length === 1) {
        return <div className="import-units"><strong>{title}</strong>{decisions}</div>
    }
    return <Disclosure className="import-units" summary={title}>{decisions}</Disclosure>
}

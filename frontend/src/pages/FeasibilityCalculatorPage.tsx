import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { EnergyFlowChart } from '../components/EnergyFlowChart'
import { StatCard } from '../components/StatCard'
import { FeasibilityCashflowChart } from '../features/feasibility/FeasibilityCashflowChart'
import { FeasibilityPriceSensitivityChart } from '../features/feasibility/FeasibilityPriceSensitivityChart'
import { FeasibilitySensitivityChart } from '../features/feasibility/FeasibilitySensitivityChart'
import { ParticipantResultsTable } from '../features/feasibility/ParticipantResultsTable'
import { ParticipantRowsEditor } from '../features/feasibility/ParticipantRowsEditor'
import { PrefillFromZevCard } from '../features/feasibility/PrefillFromZevCard'
import {
    applyPrefillToFormValues,
    convertedInternalPriceForMode,
    defaultFeasibilityFormValues,
    feasibilityFormSchema,
    hasNegativePrice,
    mapFormValuesToPayload,
    resolveAnnualProductionKwh,
    resolveInternalEnergyPriceChf,
    resolveParticipantTotals,
    type FeasibilityFormValues,
    type InternalEnergyPriceMode,
} from '../features/feasibility/useFeasibilityForm'
import { calculateFeasibility, fetchFeasibilityCalculatorEnabled } from '../lib/api/feasibility'
import { formatApiError } from '../lib/api/errors'
import { formatChf, formatChfAmount, formatKwh, formatNumber, formatPercentFigure } from '../lib/numbers'
import { queryKeys } from '../lib/api/queryKeys'
import { PageHeader } from '../components/PageHeader'
import { PageSkeleton } from '../components/PageSkeleton'
import { Notice } from '../components/Notice'

const DEBOUNCE_MS = 400

/** Keep form/submission hooks unmounted until enablement is confirmed. */
export function FeasibilityCalculatorPage() {
    const { t } = useTranslation()
    const enabledQuery = useQuery({
        queryKey: queryKeys.feasibility.enabled(),
        queryFn: fetchFeasibilityCalculatorEnabled,
    })

    if (enabledQuery.data !== true) {
        return (
            <div className="page-stack">
                <PageHeader
                    eyebrow={t('pages.feasibility.eyebrow')}
                    title={t('pages.feasibility.title')}
                    description={t('pages.feasibility.description')}
                />
                {enabledQuery.isLoading ? <PageSkeleton variant="card" /> : enabledQuery.isError ? (
                    <Notice tone="error" onRetry={() => void enabledQuery.refetch()} isRetrying={enabledQuery.isFetching}>
                        {t('pages.feasibility.checkFailed')}
                    </Notice>
                ) : <div className="card">
                    <p className="muted">
                        {t('pages.feasibility.disabled')}
                    </p>
                </div>}
            </div>
        )
    }

    return <FeasibilityCalculator />
}

function FeasibilityCalculator() {
    const { t } = useTranslation()
    const form = useForm<FeasibilityFormValues>({
        resolver: zodResolver(feasibilityFormSchema),
        defaultValues: defaultFeasibilityFormValues,
        mode: 'onChange',
    })

    const mutation = useMutation({ mutationFn: calculateFeasibility })
    // Destructure the stable `mutate` callback: the `useMutation` result object
    // is recreated on every render and mutation-state change, so depending on it
    // would re-arm the debounce timer and re-submit forever.
    const { mutate } = mutation

    // useWatch with no `name` is typed as a deep-partial value, but every field is
    // always present at runtime because defaultValues populates them all, so casting
    // to the full form type (matching the previous `form.watch()` return type) is safe.
    const watchedValues = useWatch<FeasibilityFormValues>({ control: form.control }) as FeasibilityFormValues

    // The first calculation runs on the defaults, not on typing, so it skips the debounce.
    const hasCalculatedRef = useRef(false)
    useEffect(() => {
        const timer = window.setTimeout(async () => {
            hasCalculatedRef.current = true
            const isValid = await form.trigger()
            if (isValid) {
                mutate(mapFormValuesToPayload(form.getValues()))
            }
        }, hasCalculatedRef.current ? DEBOUNCE_MS : 0)
        return () => window.clearTimeout(timer)
    }, [watchedValues, form, mutate])

    // A signed prefill is valid tariff data, but outside the planning model.
    const negativePrice = hasNegativePrice(watchedValues)
    const result = negativePrice ? undefined : mutation.data
    const currentRatePct = Number(watchedValues.self_consumption_rate_pct) || 0
    const participantTotals = resolveParticipantTotals(watchedValues)

    return (
        <div className="page-stack feasibility-page">
            <PageHeader
                eyebrow={t('pages.feasibility.eyebrow')}
                title={t('pages.feasibility.title')}
                description={t('pages.feasibility.description')}
            />

            <PrefillFromZevCard
                onPrefillLoaded={(prefill) => {
                    mutation.reset()
                    form.reset(applyPrefillToFormValues(prefill, form.getValues()))
                }}
            />

            <div
                className={
                    watchedValues.energy_input_mode === 'participants'
                        ? 'feasibility-layout feasibility-layout-wide'
                        : 'feasibility-layout'
                }
            >
                <form className="card page-stack" onSubmit={(event) => event.preventDefault()}>
                    <div className="card-header">
                        <h3>{t('pages.feasibility.form.systemTitle')}</h3>
                        <select
                            {...form.register('energy_input_mode')}
                            className="select-compact"
                            aria-label={t('pages.feasibility.form.energyInputModeLabel')}
                        >
                            <option value="aggregate">{t('pages.feasibility.form.energyInputModeAggregate')}</option>
                            <option value="participants">{t('pages.feasibility.form.energyInputModeParticipants')}</option>
                        </select>
                    </div>

                    {watchedValues.energy_input_mode === 'participants' ? (
                        <div>
                            <p className="muted mt-0 feasibility-hint">{t('pages.feasibility.form.participantsHint')}</p>
                            <ParticipantRowsEditor form={form} />
                            <p className="muted mt-05 feasibility-total">
                                {t('pages.feasibility.form.participantsTotal', {
                                    production: formatKwh(participantTotals.production, { maxDecimals: 0 }),
                                    consumption: formatKwh(participantTotals.consumption, { maxDecimals: 0 }),
                                })}
                            </p>
                        </div>
                    ) : (
                        <div>
                            <span className="feasibility-mode-label">
                                {t('pages.feasibility.form.annualProduction')}
                                <select
                                    {...form.register('annual_production_mode')}
                                    className="feasibility-mode-select"
                                >
                                    <option value="absolute">{t('pages.feasibility.form.annualProductionModeAbsolute')}</option>
                                    <option value="from_kwp">{t('pages.feasibility.form.annualProductionModeFromKwp')}</option>
                                </select>
                            </span>
                            {watchedValues.annual_production_mode === 'from_kwp' ? (
                                <>
                                    <div className="feasibility-kwp-grid aligned-fields">
                                        <label>
                                            <span className="muted feasibility-hint">{t('pages.feasibility.form.pvKwp')}</span>
                                            <input type="number" step="any" min="0" {...form.register('pv_kwp')} />
                                        </label>
                                        <label>
                                            <span className="muted feasibility-hint">{t('pages.feasibility.form.specificYield')}</span>
                                            <input type="number" step="any" min="0" {...form.register('specific_yield_kwh_per_kwp')} />
                                        </label>
                                    </div>
                                    <span className="muted feasibility-hint">
                                        {t('pages.feasibility.form.annualProductionComputed', {
                                            value: formatKwh(resolveAnnualProductionKwh(watchedValues), { maxDecimals: 0 }),
                                        })}
                                    </span>
                                </>
                            ) : (
                                <label>
                                    <input type="number" step="any" min="0" {...form.register('annual_production_kwh')} />
                                </label>
                            )}
                            <p className="muted feasibility-hint feasibility-yield-hint">{t('pages.feasibility.form.specificYieldHint')}</p>
                            <label>
                                <span>{t('pages.feasibility.form.annualConsumption')}</span>
                                <input type="number" step="any" min="0" {...form.register('annual_consumption_kwh')} />
                            </label>
                        </div>
                    )}

                    <label>
                        <span>{t('pages.feasibility.form.selfConsumptionRate')}</span>
                        <input type="number" step="any" min="0" max="100" {...form.register('self_consumption_rate_pct')} />
                        <span className="muted feasibility-hint">{t('pages.feasibility.form.selfConsumptionHint')}</span>
                    </label>

                    <h3>{t('pages.feasibility.form.tariffsTitle')}</h3>
                    <label>
                        <span>{t('pages.feasibility.form.retailPrice')}</span>
                        <input type="number" step="any" min="0" {...form.register('retail_price_chf_per_kwh')} />
                    </label>
                    <label>
                        <span>{t('pages.feasibility.form.feedInPrice')}</span>
                        <input type="number" step="any" min="0" {...form.register('feed_in_price_chf_per_kwh')} />
                    </label>
                    <label>
                        <span className="feasibility-mode-label">
                            {t('pages.feasibility.form.internalEnergyPrice')}
                            <select
                                {...form.register('internal_energy_price_mode')}
                                onChange={(event) => {
                                    // Convert the value so the effective price is preserved across the
                                    // switch, instead of revealing the other field's stale value.
                                    const newMode = event.target.value as InternalEnergyPriceMode
                                    const converted = convertedInternalPriceForMode(form.getValues(), newMode)
                                    if (converted) form.setValue(converted.field, converted.value)
                                    void form.register('internal_energy_price_mode').onChange(event)
                                }}
                                className="feasibility-mode-select"
                            >
                                <option value="absolute">{t('pages.feasibility.form.internalEnergyPriceModeAbsolute')}</option>
                                <option value="percentage_of_retail">{t('pages.feasibility.form.internalEnergyPriceModePercentage')}</option>
                            </select>
                        </span>
                        {watchedValues.internal_energy_price_mode === 'percentage_of_retail' ? (
                            <>
                                <input type="number" step="any" min="0" {...form.register('internal_energy_price_pct_of_retail')} />
                                <span className="muted feasibility-hint">
                                    {t('pages.feasibility.form.internalEnergyPriceComputed', {
                                        value: formatChf(resolveInternalEnergyPriceChf(watchedValues), { minDecimals: 3 }),
                                    })}
                                </span>
                            </>
                        ) : (
                            <input type="number" step="any" min="0" {...form.register('internal_energy_price_chf_per_kwh')} />
                        )}
                        <span className="muted feasibility-hint">{t('pages.feasibility.form.internalEnergyPriceHint')}</span>
                    </label>

                    <h3>{t('pages.feasibility.form.costsTitle')}</h3>
                    <label>
                        <span>{t('pages.feasibility.form.annualOpex')}</span>
                        <input type="number" step="any" min="0" {...form.register('annual_opex_chf')} />
                    </label>
                    <label>
                        <span>{t('pages.feasibility.form.capex')}</span>
                        <input type="number" step="any" min="0" {...form.register('capex_chf')} />
                    </label>
                    <label>
                        <span>{t('pages.feasibility.form.horizonYears')}</span>
                        <input type="number" step="1" min="1" max="50" {...form.register('horizon_years')} />
                    </label>
                    <label>
                        <span>{t('pages.feasibility.form.discountRate')}</span>
                        <input type="number" step="any" min="0" max="100" {...form.register('discount_rate_pct')} />
                    </label>
                </form>

                <div className="page-stack">
                    {negativePrice && <Notice tone="error">{t('pages.feasibility.form.negativePrice')}</Notice>}
                    {!negativePrice && mutation.isError && (
                        <Notice tone="error">{formatApiError(mutation.error, t('pages.feasibility.results.error'))}</Notice>
                    )}

                    {!negativePrice && !result && !mutation.isError && (
                        <p className="muted">{t('pages.feasibility.results.calculating')}</p>
                    )}

                    {result && (
                        <>
                            <section
                                className={`stat-grid feasibility-results${mutation.isPending ? ' feasibility-results--pending' : ''}`}
                            >
                                <StatCard label={t('pages.feasibility.results.annualNetBenefit')} value={formatChfAmount(Number(result.annual_net_benefit_chf))} currency="CHF" />
                                <StatCard
                                    label={t('pages.feasibility.results.payback')}
                                    value={result.payback_years !== null ? t('pages.feasibility.results.years', { count: formatNumber(Number(result.payback_years), { minDecimals: 1, maxDecimals: 1 }) }) : t('pages.feasibility.results.never')}
                                />
                                <StatCard
                                    label={t('pages.feasibility.results.roi')}
                                    value={result.roi !== null ? formatPercentFigure(Number(result.roi) * 100) : null}
                                    unit="%"
                                />
                                <StatCard label={t('pages.feasibility.results.npv')} value={formatChfAmount(Number(result.npv_chf))} currency="CHF" hint={t('pages.feasibility.results.npvHint')} />
                                <StatCard label={t('pages.feasibility.results.selfConsumed')} value={formatKwh(Number(result.self_consumed_kwh), { maxDecimals: 0 })} unit="kWh" />
                                <StatCard label={t('pages.feasibility.results.autarky')} value={formatPercentFigure(Number(result.autarky_rate) * 100, { maxDecimals: 0 })} unit="%" />
                            </section>

                            <section className="card page-stack">
                                <h3 className="mt-0">{t('pages.feasibility.results.splitTitle')}</h3>
                                <div className="feasibility-split">
                                    <div>
                                        <p className="eyebrow">{t('pages.feasibility.results.consumers')}</p>
                                        <p className="m-0">{t('pages.feasibility.results.baselineCost')}: {formatChf(Number(result.baseline_consumer_cost_chf))}</p>
                                        <p className="m-0">{t('pages.feasibility.results.vzevCost')}: {formatChf(Number(result.vzev_consumer_cost_chf))}</p>
                                        <p className="feasibility-split-total">{t('pages.feasibility.results.savings')}: {formatChf(Number(result.consumer_savings_chf))}</p>
                                    </div>
                                    <div>
                                        <p className="eyebrow">{t('pages.feasibility.results.producer')}</p>
                                        <p className="m-0">{t('pages.feasibility.results.baselineRevenue')}: {formatChf(Number(result.baseline_producer_revenue_chf))}</p>
                                        <p className="m-0">{t('pages.feasibility.results.vzevRevenue')}: {formatChf(Number(result.vzev_producer_revenue_chf))}</p>
                                        <p className="feasibility-split-total">{t('pages.feasibility.results.gain')}: {formatChf(Number(result.producer_gain_chf))}</p>
                                    </div>
                                </div>
                            </section>

                            {result.participants.length > 0 && (
                                <section className="card page-stack">
                                    <h3 className="mt-0">{t('pages.feasibility.results.participantsTitle')}</h3>
                                    <ParticipantResultsTable participants={result.participants} />
                                </section>
                            )}

                            {result.participants.length > 0 && (
                                <section className="card">
                                    <h3 className="mt-0">{t('pages.feasibility.results.topologyTitle')}</h3>
                                    <EnergyFlowChart
                                        totals={{
                                            produced_kwh: result.participants.reduce((sum, p) => sum + Number(p.annual_production_kwh), 0),
                                            consumed_kwh: result.participants.reduce((sum, p) => sum + Number(p.annual_consumption_kwh), 0),
                                            imported_kwh: Number(result.grid_import_kwh),
                                            exported_kwh: Number(result.grid_export_kwh),
                                        }}
                                        participantStats={result.participants.map((p) => ({
                                            participant_id: p.name,
                                            participant_name: p.name,
                                            total_consumed_kwh: Number(p.annual_consumption_kwh),
                                            total_produced_kwh: Number(p.annual_production_kwh),
                                            from_zev_kwh: Number(p.from_local_pool_kwh),
                                            from_grid_kwh: Number(p.from_grid_kwh),
                                        }))}
                                    />
                                </section>
                            )}

                            <section className="card">
                                <FeasibilitySensitivityChart
                                    sensitivity={result.sensitivity}
                                    currentRatePct={currentRatePct}
                                    currentNetBenefitChf={Number(result.annual_net_benefit_chf)}
                                    breakEvenRatePct={result.break_even_self_consumption_rate !== null ? Number(result.break_even_self_consumption_rate) * 100 : null}
                                />
                            </section>

                            <section className="card">
                                <FeasibilityPriceSensitivityChart
                                    priceSensitivity={result.price_sensitivity}
                                    retailPriceChfPerKwh={Number(watchedValues.retail_price_chf_per_kwh)}
                                    equalSplitPriceChfPerKwh={result.equal_split_price_chf_per_kwh !== null ? Number(result.equal_split_price_chf_per_kwh) : null}
                                    fairPriceRange={result.fair_price_range}
                                />
                            </section>

                            <section className="card">
                                <FeasibilityCashflowChart
                                    cashflowByYear={result.cashflow_by_year}
                                    paybackYears={result.payback_years !== null ? Number(result.payback_years) : null}
                                />
                            </section>
                        </>
                    )}
                </div>
            </div>
        </div>
    )
}

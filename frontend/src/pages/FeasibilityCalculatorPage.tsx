import { useMutation, useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useCommunityAccess } from '../lib/communityAccess'
import { EnergyFlowChart } from '../components/EnergyFlowChart'
import { StatCard } from '../components/StatCard'
import { FeasibilityCashflowChart } from '../features/feasibility/FeasibilityCashflowChart'
import { FeasibilityPriceSensitivityChart } from '../features/feasibility/FeasibilityPriceSensitivityChart'
import { FeasibilitySensitivityChart } from '../features/feasibility/FeasibilitySensitivityChart'
import { FeasibilityNumberInput } from '../features/feasibility/FeasibilityNumberInput'
import { ParticipantResultsTable } from '../features/feasibility/ParticipantResultsTable'
import { ParticipantRowsEditor } from '../features/feasibility/ParticipantRowsEditor'
import { PrefillFromZevCard } from '../features/feasibility/PrefillFromZevCard'
import {
    applyPrefillToFormValues,
    convertedInternalPriceForMode,
    defaultFeasibilityFormValues,
    feasibilityFormSchema,
    mapFormValuesToPayload,
    namedParticipants,
    participantResultRows,
    priceRangeError,
    resolveAnnualProductionKwh,
    resolveInternalEnergyPriceChf,
    resolveParticipantTotals,
    type FeasibilityFormValues,
    type InternalEnergyPriceMode,
} from '../features/feasibility/useFeasibilityForm'
import { calculateFeasibility, fetchFeasibilityCalculatorEnabled } from '../lib/api/feasibility'
import { formatApiError } from '../lib/api/errors'
import { formatChf, formatChfAmount, formatKwh, formatNumber, formatPercentFigure, parseChf } from '../lib/numbers'
import { retryTransient } from '../lib/api/retryTransient'
import { queryKeys } from '../lib/api/queryKeys'
import { PageHeader } from '../components/PageHeader'
import { PageSkeleton } from '../components/PageSkeleton'
import { Notice } from '../components/Notice'

const DEBOUNCE_MS = 400

function DisabledCalculator() {
    const { t } = useTranslation()
    const { isAdmin } = useCommunityAccess()
    return (
        <div className="card">
            <p className="muted m-0">
                {t('pages.feasibility.disabled')}{' '}
                {isAdmin && <Link to="/admin/system-settings?tab=features">{t('pages.adminOverview.health.supplementary.manage')}</Link>}
            </p>
        </div>
    )
}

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
                ) : <DisabledCalculator />}
            </div>
        )
    }

    return <FeasibilityCalculator />
}

function FeasibilityCalculator() {
    const { t } = useTranslation()
    const form = useForm<FeasibilityFormValues>({
        defaultValues: defaultFeasibilityFormValues,
    })

    const [rateRetained, setRateRetained] = useState(false)
    const rateEdited = form.formState.dirtyFields.self_consumption_rate_pct
    const mutation = useMutation({ mutationFn: calculateFeasibility })
    const { mutate } = mutation
    const watchedValues = useWatch({ control: form.control }) as FeasibilityFormValues
    // Compare the submitted inputs. Editing an ignored row must not clear the table or its sort.
    const payload = useWatch({
        control: form.control,
        compute: values => feasibilityFormSchema.safeParse(values).success ? mapFormValuesToPayload(values) : null,
    })
    const hasCalculatedRef = useRef(false)
    useEffect(() => {
        if (!payload) return
        const timer = window.setTimeout(() => {
            hasCalculatedRef.current = true
            mutate(payload)
        }, hasCalculatedRef.current ? DEBOUNCE_MS : 0)
        return () => window.clearTimeout(timer)
    }, [payload, mutate])

    const priceError = priceRangeError(watchedValues)
    const current = payload && mutation.variables === payload
    const result = current ? mutation.data : undefined
    const longFigures = result && [result.annual_net_benefit_chf, result.payback_years, result.npv_chf,
        Number(result.roi) * 100, result.self_consumed_kwh].some(value => Math.abs(Number(value)) >= 1_000_000)
    const failed = current && mutation.isError
    const participantRows = participantResultRows(result?.participants ?? [])
    const currentRatePct = Number(watchedValues.self_consumption_rate_pct) || 0
    const hasNamedRows = namedParticipants(watchedValues).length > 0
    const participantTotals = hasNamedRows ? resolveParticipantTotals(watchedValues) : null

    return (
        <div className="page-stack feasibility-page">
            <PageHeader
                eyebrow={t('pages.feasibility.eyebrow')}
                title={t('pages.feasibility.title')}
                description={t('pages.feasibility.description')}
            />

            <PrefillFromZevCard
                onPrefillLoaded={(prefill) => {
                    form.reset(applyPrefillToFormValues(prefill, form.getValues()))
                    setRateRetained(prefill.self_consumption_rate === null)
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

                    {watchedValues.energy_input_mode === 'participants' && (
                        <div>
                            <p className="muted mt-0 feasibility-hint">{t('pages.feasibility.form.participantsHint')}</p>
                            <ParticipantRowsEditor form={form} />
                            {participantTotals && (
                                <p className="muted mt-05 feasibility-total">
                                    {t('pages.feasibility.form.participantsTotal', {
                                        production: formatKwh(participantTotals.production, { maxDecimals: 0 }),
                                        consumption: formatKwh(participantTotals.consumption, { maxDecimals: 0 }),
                                    })}
                                </p>
                            )}
                        </div>
                    )}
                    {!hasNamedRows && (
                        <>
                            <div className="feasibility-field">
                                <div className="feasibility-mode-label">
                                    <span id="production-label">{t('pages.feasibility.form.annualProduction')}</span>
                                    <select
                                        aria-labelledby="production-label"
                                        {...form.register('annual_production_mode')}
                                        className="feasibility-mode-select"
                                    >
                                        <option id="production-unit" value="absolute">{t('pages.feasibility.form.annualProductionModeAbsolute')}</option>
                                        <option value="from_kwp">{t('pages.feasibility.form.annualProductionModeFromKwp')}</option>
                                    </select>
                                </div>
                                {watchedValues.annual_production_mode === 'from_kwp' ? (
                                    <>
                                        <div className="feasibility-kwp-grid aligned-fields">
                                            <label>
                                                <span className="muted feasibility-hint">{t('pages.feasibility.form.pvKwp')}</span>
                                                <FeasibilityNumberInput form={form} name="pv_kwp" />
                                            </label>
                                            <label>
                                                <span className="muted feasibility-hint">{t('pages.feasibility.form.specificYield')}</span>
                                                <FeasibilityNumberInput form={form} name="specific_yield_kwh_per_kwp" />
                                            </label>
                                        </div>
                                        {watchedValues.pv_kwp && watchedValues.specific_yield_kwh_per_kwp && (
                                            <span className="muted feasibility-hint">
                                                {t('pages.feasibility.form.annualProductionComputed', {
                                                    value: formatKwh(resolveAnnualProductionKwh(watchedValues), { maxDecimals: 0 }),
                                                })}
                                            </span>
                                        )}
                                        <p className="muted feasibility-hint m-0">{t('pages.feasibility.form.specificYieldHint')}</p>
                                    </>
                                ) : (
                                    <FeasibilityNumberInput form={form} aria-labelledby="production-label production-unit" name="annual_production_kwh" />
                                )}
                            </div>
                            <label>
                                <span>{t('pages.feasibility.form.annualConsumption')}</span>
                                <FeasibilityNumberInput form={form} name="annual_consumption_kwh" />
                            </label>
                        </>
                    )}

                    <label>
                        <span>{t('pages.feasibility.form.selfConsumptionRate')}</span>
                        <FeasibilityNumberInput form={form} name="self_consumption_rate_pct" />
                        <span className="muted feasibility-hint">{t('pages.feasibility.form.selfConsumptionHint')}</span>
                    </label>

                    {rateRetained && !rateEdited && (
                        <Notice tone="warning">{t('pages.feasibility.prefill.selfConsumptionRetained')}</Notice>
                    )}

                    <h3>{t('pages.feasibility.form.tariffsTitle')}</h3>
                    <label>
                        <span>{t('pages.feasibility.form.retailPrice')}</span>
                        <FeasibilityNumberInput form={form} name="retail_price_chf_per_kwh" />
                    </label>
                    <label>
                        <span>{t('pages.feasibility.form.feedInPrice')}</span>
                        <FeasibilityNumberInput form={form} name="feed_in_price_chf_per_kwh" />
                    </label>
                    <div className="feasibility-field">
                        <div className="feasibility-mode-label">
                            <span id="price-label">{t('pages.feasibility.form.internalEnergyPrice')}</span>
                            <select
                                aria-labelledby="price-label"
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
                                <option id="price-absolute" value="absolute">{t('pages.feasibility.form.internalEnergyPriceModeAbsolute')}</option>
                                <option id="price-percentage" value="percentage_of_retail">{t('pages.feasibility.form.internalEnergyPriceModePercentage')}</option>
                            </select>
                        </div>
                        {watchedValues.internal_energy_price_mode === 'percentage_of_retail' ? (
                            <>
                                <FeasibilityNumberInput form={form} aria-labelledby="price-label price-percentage" name="internal_energy_price_pct_of_retail" />
                                {watchedValues.internal_energy_price_pct_of_retail && watchedValues.retail_price_chf_per_kwh && (
                                    <p className="muted feasibility-hint m-0">
                                        {t('pages.feasibility.form.internalEnergyPriceComputed', {
                                            value: formatChf(resolveInternalEnergyPriceChf(watchedValues), { minDecimals: 3 }),
                                        })}
                                    </p>
                                )}
                            </>
                        ) : (
                            <FeasibilityNumberInput form={form} aria-labelledby="price-label price-absolute" name="internal_energy_price_chf_per_kwh" />
                        )}
                        <span className="muted feasibility-hint">{t('pages.feasibility.form.internalEnergyPriceHint')}</span>
                    </div>

                    {priceError && <Notice tone="error">{t(`pages.feasibility.form.${priceError}`)}</Notice>}
                    <h3>{t('pages.feasibility.form.costsTitle')}</h3>
                    <label>
                        <span>{t('pages.feasibility.form.annualOpex')}</span>
                        <FeasibilityNumberInput form={form} name="annual_opex_chf" />
                    </label>
                    <label>
                        <span>{t('pages.feasibility.form.capex')}</span>
                        <FeasibilityNumberInput form={form} name="capex_chf" />
                    </label>
                    <label>
                        <span>{t('pages.feasibility.form.horizonYears')}</span>
                        <FeasibilityNumberInput form={form} name="horizon_years" />
                    </label>
                    <label>
                        <span>{t('pages.feasibility.form.discountRate')}</span>
                        <FeasibilityNumberInput form={form} name="discount_rate_pct" />
                    </label>
                </form>

                <div className="page-stack">
                    {failed && (
                        <Notice tone="error" onRetry={payload && retryTransient(0, mutation.error) ? () => mutate(payload) : undefined}>
                            {formatApiError(mutation.error, t('pages.feasibility.results.error'))}
                        </Notice>
                    )}

                    {!result && !failed && !priceError && (
                        <p className="muted" role="status">
                            {t(payload ? 'pages.feasibility.results.calculating' : 'pages.feasibility.results.paused')}
                        </p>
                    )}

                    {result && (
                        <>
                            <section className={`stat-grid feasibility-results${longFigures ? ' feasibility-results--long' : ''}`}>
                                <StatCard label={t('pages.feasibility.results.annualNetBenefit')} value={formatChfAmount(result.annual_net_benefit_chf)} currency="CHF" />
                                <StatCard
                                    label={t('pages.feasibility.results.payback')}
                                    hint={result.payback_years !== null && parseChf(result.annual_net_benefit_chf) === 0
                                        ? t('pages.feasibility.results.subCentBenefit') : undefined}
                                    value={result.payback_years !== null ? t('pages.feasibility.results.years', { count: formatNumber(result.payback_years as `${number}`, { minDecimals: 1, maxDecimals: 1 }) }) : t('pages.feasibility.results.never')}
                                />
                                <StatCard
                                    label={t('pages.feasibility.results.roi')}
                                    value={result.roi !== null ? formatPercentFigure(Number(result.roi) * 100) : null}
                                    unit="%"
                                />
                                <StatCard label={t('pages.feasibility.results.npv')} value={formatChfAmount(result.npv_chf)} currency="CHF" hint={t('pages.feasibility.results.npvHint')} />
                                <StatCard label={t('pages.feasibility.results.selfConsumed')} value={formatKwh(Number(result.self_consumed_kwh), { maxDecimals: 0 })} unit="kWh" />
                                <StatCard label={t('pages.feasibility.results.autarky')} value={formatPercentFigure(Number(result.autarky_rate) * 100, { maxDecimals: 0 })} unit="%" />
                            </section>

                            <section className="card page-stack">
                                <h3 className="mt-0">{t('pages.feasibility.results.splitTitle')}</h3>
                                <div className="feasibility-split">
                                    <div>
                                        <p className="eyebrow">{t('pages.feasibility.results.consumers')}</p>
                                        <p className="m-0">{t('pages.feasibility.results.baselineCost')}: {formatChf(result.baseline_consumer_cost_chf)}</p>
                                        <p className="m-0">{t('pages.feasibility.results.vzevCost')}: {formatChf(result.vzev_consumer_cost_chf)}</p>
                                        <p className="feasibility-split-total">{t('pages.feasibility.results.savings')}: {formatChf(result.consumer_savings_chf)}</p>
                                    </div>
                                    <div>
                                        <p className="eyebrow">{t('pages.feasibility.results.producer')}</p>
                                        <p className="m-0">{t('pages.feasibility.results.baselineRevenue')}: {formatChf(result.baseline_producer_revenue_chf)}</p>
                                        <p className="m-0">{t('pages.feasibility.results.vzevRevenue')}: {formatChf(result.vzev_producer_revenue_chf)}</p>
                                        <p className="feasibility-split-total">{t('pages.feasibility.results.gain')}: {formatChf(result.producer_gain_chf)}</p>
                                    </div>
                                </div>
                            </section>

                            {result.participants.length > 0 && (
                                <section className="card page-stack">
                                    <h3 className="mt-0">{t('pages.feasibility.results.participantsTitle')}</h3>
                                    <ParticipantResultsTable participants={participantRows} />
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
                                        participantStats={participantRows.map((p) => ({
                                            participant_id: p.rowId,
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
                                    currentNetBenefitChf={parseChf(result.annual_net_benefit_chf)}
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

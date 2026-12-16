import type { BfeRmpTechnology, DynamicTariffSource, DynamicTariffType } from '../../types/api'

/** BFE's two published series — see docs/adr/0018-dynamic-tariff-price-series.md. */
export const BFE_RMP_URLS: Record<'quarterly' | 'monthly', string> = {
  quarterly: 'https://www.bfe-ogd.ch/ogd60_rmp_quartalspreise.csv',
  monthly: 'https://www.bfe-ogd.ch/ogd60_rmp_monatspreise.csv',
}

/** The technologies with a statutory minimum, so the only ones a premium is paid on (`bfe_rmp.PREMIUM_TECHNOLOGIES`). */
export const PREMIUM_TECHNOLOGIES: BfeRmpTechnology[] = ['pv', 'wasserkraft']

/**
 * The `energy_type` a tariff must carry to link to a source of this VSE
 * tariff type — mirrors `tariffs.models.ENERGY_TYPE_BY_DYNAMIC_TARIFF_TYPE`
 * on the backend, which is what `Tariff.clean()` actually enforces. Every
 * Billable types price grid consumption or ordinary feed-in compensation.
 */
const ENERGY_TYPE_BY_DYNAMIC_TARIFF_TYPE: Record<DynamicTariffType, 'grid' | 'feed_in' | null> = {
  electricity: 'grid',
  grid: 'grid',
  metering: 'grid',
  national_fees: 'grid',
  dso: 'grid',
  dso_complete: 'grid',
  integrated: 'grid',
  integrated_complete: 'grid',
  regional_fees: 'grid',
  feed_in: 'feed_in',
  refund: null,
}

export function impliedEnergyType(source: DynamicTariffSource): 'grid' | 'feed_in' | null {
  return ENERGY_TYPE_BY_DYNAMIC_TARIFF_TYPE[source.tariff_type]
}

/**
 * Sources the form's picker should offer.
 *
 * A brand-new tariff has not fixed its energy type yet, so every source is a
 * legitimate choice — picking one is what sets the type. An existing version
 * has already locked its energy type (identity fields don't change in place,
 * see TariffForm), so only sources that would still pass
 * `Tariff.clean()` are worth showing: offering one that would just fail on
 * save is worse than not offering it.
 */
export function dynamicSourceOptions(
  sources: DynamicTariffSource[],
  lockedEnergyType?: string | null,
): DynamicTariffSource[] {
  return sources.filter((source) => {
    const energyType = impliedEnergyType(source)
    return energyType !== null && (!lockedEnergyType || energyType === lockedEnergyType)
  })
}

/** BFE's market price: the only series a statutory premium tariff is priced from. */
export function isMarketPriceSource(source: DynamicTariffSource): boolean {
  return source.api_version === 'bfe_market_price'
}

/**
 * A quarterly BFE reference price a premium can be computed from — the same
 * identity `Tariff._feed_in_premium_errors()` requires of `rmp_source`.
 */
export function isQuarterlyReferenceSource(source: DynamicTariffSource): boolean {
  return source.api_version === 'bfe_rmp'
    && source.tariff_type === 'feed_in'
    && source.url === BFE_RMP_URLS.quarterly
    && (PREMIUM_TECHNOLOGIES as string[]).includes(source.tariff_name)
}

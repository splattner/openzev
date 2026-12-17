import type { BfeRmpTechnology, DynamicTariffSource, DynamicTariffType, FeedInRole, Tariff } from '../../types/api'

/** BFE's two published series — see docs/adr/0018-dynamic-tariff-price-series.md. */
export const BFE_RMP_URLS: Record<'quarterly' | 'monthly', string> = {
  quarterly: 'https://www.bfe-ogd.ch/ogd60_rmp_quartalspreise.csv',
  monthly: 'https://www.bfe-ogd.ch/ogd60_rmp_monatspreise.csv',
}

/** The technologies with a statutory minimum, so the only ones a premium is paid on (`bfe_rmp.PREMIUM_TECHNOLOGIES`). */
export const PREMIUM_TECHNOLOGIES = ['pv', 'wasserkraft'] as const satisfies readonly BfeRmpTechnology[]
export type PremiumTechnology = typeof PREMIUM_TECHNOLOGIES[number]

/** Mirrors ENERGY_TYPE_BY_DYNAMIC_TARIFF_TYPE in the tariff model. */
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

/** A new tariff infers its energy type from the source. A correction keeps its energy type. */
export function dynamicSourceOptions(
  sources: DynamicTariffSource[],
  lockedEnergyType?: string | null,
  currentSourceId?: string | null,
): DynamicTariffSource[] {
  return sources.filter((source) => {
    if (source.api_version === 'bfe_market_price' && !availableMarketPrice(source, currentSourceId)) return false
    const energyType = impliedEnergyType(source)
    return energyType !== null && (!lockedEnergyType || energyType === lockedEnergyType)
  })
}

/** BFE's market price: the only series a statutory premium tariff is priced from. */
export function isMarketPriceSource(source: DynamicTariffSource): boolean {
  return source.api_version === 'bfe_market_price' && source.tariff_type === 'feed_in'
}

function availableMarketPrice(source: DynamicTariffSource, currentSourceId?: string | null) {
  return isMarketPriceSource(source) && (source.enabled || source.id === currentSourceId)
}

/** Keep the saved and draft choices visible if the source list changes mid-edit. */
export function feedInChoices(
  sources: DynamicTariffSource[], premium: boolean, role: FeedInRole,
  original?: Tariff, retainedSourceId?: string | null,
) {
  const marketSources = sources.filter(source => availableMarketPrice(source, retainedSourceId))
  return {
    marketSources,
    offersPremium: marketSources.length > 0 || premium || original?.feed_in_pricing_mode === 'statutory_premium',
    offersRole: !premium && (marketSources.length > 0 || role === 'add_on' || original?.feed_in_role === 'add_on'),
  }
}

/**
 * A quarterly BFE reference price a premium can be computed from — the same
 * identity `Tariff._feed_in_premium_errors()` requires of `rmp_source`.
 */
export function isQuarterlyReferenceSource(source: DynamicTariffSource): source is DynamicTariffSource & { tariff_name: PremiumTechnology } {
  return source.api_version === 'bfe_rmp'
    && source.tariff_type === 'feed_in'
    && source.url === BFE_RMP_URLS.quarterly
    && PREMIUM_TECHNOLOGIES.some(technology => technology === source.tariff_name)
}

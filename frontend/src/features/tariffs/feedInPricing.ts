import type { PremiumTechnology } from './dynamicSources'

// Art. 12a EnV. Keep both thresholds and the division exact for decimal
// capacities. Round the suggested CHF/kWh once, half up, to the tariff's 5 places.
export function calculateMinimum(technology: PremiumTechnology, capacity: string, consumption: string) {
  if (!capacity) return { price: '' }
  if (!/^\d+([.,]\d+)?$/.test(capacity)) return { error: 'pages.tariffs.form.capacityInvalid' }
  const [whole, fraction = ''] = capacity.split(/[.,]/)
  const power = BigInt(whole + fraction)
  const scale = 10n ** BigInt(fraction.length)
  if (power === 0n) return { error: 'pages.tariffs.form.capacityInvalid' }
  if (power >= 150n * scale) return { error: 'pages.tariffs.form.capacityIneligible' }
  if (technology === 'wasserkraft') return { price: '0.12000' }
  if (power < 30n * scale) return { price: '0.06000' }
  if (!consumption) return { needsConsumption: true, price: '' }
  const units = (180000n * scale + power / 2n) / power
  return { needsConsumption: true, price: consumption === 'yes' ? '0.' + String(units).padStart(5, '0') : '0.06200' }
}

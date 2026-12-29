import type { TFunction } from 'i18next'
import { formatShortDate } from '../../lib/appSettings'
import type { AppSettings, SavingsParticipant } from '../../types/api'

export type ParticipantSite = Pick<SavingsParticipant, 'id' | 'name'> & Partial<Pick<SavingsParticipant, 'meters' | 'valid_from'>>

/** Keep site labels independent of assignment order and add detail only to ties. */
export function participantSites(rows: ParticipantSite[], managed: boolean, settings: AppSettings, t: TFunction) {
    const sites = rows.map(({ id, name, meters = [], valid_from }) => {
        const locations = [...new Set(meters.map(m => m.location.trim() || m.meter_id))].sort().join(', ')
        const label = managed && locations ? `${name} · ${locations}` : locations || name || id
        return { id, label, meters, valid_from }
    })
    function distinguish(detail: (site: typeof sites[number]) => string) {
        const counts = new Map<string, number>()
        for (const { label } of sites) counts.set(label, (counts.get(label) ?? 0) + 1)
        const candidates = sites.map(site => {
            const suffix = counts.get(site.label) === 1 ? '' : detail(site)
            return suffix ? `${site.label} · ${suffix}` : site.label
        })
        counts.clear()
        for (const label of candidates) counts.set(label, (counts.get(label) ?? 0) + 1)
        candidates.forEach((label, i) => {
            if (counts.get(label) === 1) sites[i].label = label
        })
    }
    distinguish(({ valid_from }) => valid_from ? formatShortDate(valid_from, settings) : '')
    distinguish(({ meters }) => meters.filter(m => m.location.trim()).map(m => m.meter_id).sort().join(', '))
    distinguish(({ id }) => t('pages.dashboard.participationId', { id: id.slice(0, 8) }))
    distinguish(({ id }) => t('pages.dashboard.participationId', { id }))
    return sites
}

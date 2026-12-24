import { isAxiosError } from 'axios'
import { useTranslation } from 'react-i18next'
import type { TeamAccessOffer } from '../types/api'
import { formatShortDate, useAppSettings } from './appSettings'
import { todayBusinessIso } from './dates'

/** Another administrator may have changed access since either side opened the page. */
export function isStaleTeamAccess(error: unknown) {
    return isAxiosError(error) && [403, 404, 409].includes(error.response?.status ?? 0)
}

/** Describe the same terms on the sending and receiving sides. */
export function useOfferTerms() {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const date = (value: string) => formatShortDate(value, settings)
    function terms(offer: TeamAccessOffer) {
        if (offer.organisation) return t('teams.roleTerms', { name: offer.organisation_name })
        return [
            t(`pages.zevSettings.access.level.${offer.role}`),
            offer.valid_from && offer.valid_from > todayBusinessIso()
                ? t('pages.zevSettings.access.starts', { date: date(offer.valid_from) }) : t('teams.onAcceptance'),
            offer.valid_to ? t('pages.zevSettings.access.until', { date: date(offer.valid_to) }) : t('teams.open'),
        ].join(' · ')
    }
    return { terms, expiry: (offer: TeamAccessOffer) => date(offer.expires_on) }
}

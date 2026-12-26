import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'

/** Carry the current period and participant over to My energy system. */
export function OwnSystemNote({ period, participantId }: { period?: { from: string; to: string }; participantId?: string }) {
    const { t } = useTranslation()
    const params = new URLSearchParams({ range: 'period' })
    if (period?.from && period.to) {
        params.set('period_start', period.from)
        params.set('period_end', period.to)
    }
    if (participantId) params.set('participant', participantId)
    return (
        <p className="muted">
            {t(participantId ? 'myEnergy.balanceNoteParticipant' : 'myEnergy.balanceNote')}{' '}
            <Link to={`/my-energy?${params.toString()}`}>{t('myEnergy.balanceNoteLink')}</Link>
        </p>
    )
}

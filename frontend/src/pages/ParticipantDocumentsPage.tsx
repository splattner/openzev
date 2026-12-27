import { useTranslation } from 'react-i18next'
import { Outbox } from '../features/inbox/Outbox'
import { ScopeGuard } from '../components/ScopeGuard'
import { PageHeader } from '../components/PageHeader'
import { useManagedZev } from '../lib/managedZev'
import { useCommunityAccess, useScopeNote } from '../lib/communityAccess'

/**
 * Issue and upload participant documents and review community deliveries (document inbox spec
 * §7.2).
 */
export function ParticipantDocumentsPage() {
    const { t } = useTranslation()
    const scopeNote = useScopeNote()
    const { selectedZev, selectedZevId } = useManagedZev()
    const { canWriteSelectedCommunity } = useCommunityAccess()

    return (
        <div className="page-stack">
            <PageHeader
                eyebrow={selectedZev?.name}
                communitySwitch
                scopeNote={scopeNote}
                title={t('nav.documents')}
                description={t(canWriteSelectedCommunity ? 'pages.participantDocuments.description' : 'pages.participantDocuments.descriptionReadOnly')}
            />
            <ScopeGuard>
                <Outbox key={`${selectedZevId}:${canWriteSelectedCommunity}`} />
            </ScopeGuard>
        </div>
    )
}

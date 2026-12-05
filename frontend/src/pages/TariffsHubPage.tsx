import { useTranslation } from 'react-i18next'
import { AppTabs } from '../components/AppTabs'
import { PageHeader } from '../components/PageHeader'
import { useScopeNote } from '../lib/communityAccess'
import { useManagedZev } from '../lib/managedZev'
import { usePageNavigation } from '../lib/usePageNavigation'
// Not lazy tabs: a nested lazy boundary holds the tab back for React's 300 ms
// fallback throttle before the tab's own requests can start.
import { TariffsPage } from './TariffsPage'
import { TariffProgressionPage } from './TariffProgressionPage'

export function TariffsHubPage({ tab }: { tab: 'components' | 'progression' }) {
    const { t } = useTranslation()
    const { selectedZev } = useManagedZev()
    const scopeNote = useScopeNote()
    const { navigateTab } = usePageNavigation()

    return (
        <div className="page-stack">
            <PageHeader
                eyebrow={selectedZev?.name}
                communitySwitch
                scopeNote={scopeNote}
                title={t('pages.tariffs.title')}
                documentTitle={`${t(`pages.tariffs.tabs.${tab}`)} · ${t('pages.tariffs.title')}`}
                description={t(tab === 'components' ? 'pages.tariffs.description' : 'pages.tariffs.progression.description')}
            />
            <AppTabs value={tab} keepMounted={false} onChange={(value) => {
                if (value === null || value === tab) return
                navigateTab(value === 'progression' ? '/tariffs/progression' : '/tariffs')
            }}>
                <AppTabs.List aria-label={t('pages.tariffs.title')}>
                    <AppTabs.Tab value="components">{t('pages.tariffs.tabs.components')}</AppTabs.Tab>
                    <AppTabs.Tab value="progression">{t('pages.tariffs.tabs.progression')}</AppTabs.Tab>
                </AppTabs.List>
                <AppTabs.Panel value="components">
                    <TariffsPage />
                </AppTabs.Panel>
                <AppTabs.Panel value="progression">
                    <TariffProgressionPage />
                </AppTabs.Panel>
            </AppTabs>
        </div>
    )
}

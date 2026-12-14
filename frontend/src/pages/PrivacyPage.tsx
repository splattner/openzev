import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { LanguageSelector } from '../components/LanguageSelector'
import { PageHeader } from '../components/PageHeader'
import { PrivacyNotice } from '../components/PrivacyNotice'

export function PrivacyPage() {
    const { t } = useTranslation()
    return (
        <div className="center-screen">
            <main className="card page-stack privacy-page">
                <PageHeader title={t('privacyNotice.title')} />
                <LanguageSelector />
                <PrivacyNotice standalone />
                <Link className="text-link" to="/">{t('app.title')}</Link>
            </main>
        </div>
    )
}

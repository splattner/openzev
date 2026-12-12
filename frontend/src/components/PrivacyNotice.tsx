import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { fetchPrivacyNotice } from '../lib/api/public'
import { queryKeys } from '../lib/api/queryKeys'
import { APP_LANGUAGES } from '../lib/options'
import type { PrivacyNotices } from '../types/api'
import { Notice } from './Notice'

/** Prefer the page's language, then the app fallback, then any published translation. */
function noticeLanguage(notices: PrivacyNotices, requested: string) {
    const base = requested.split('-')[0]
    const match = APP_LANGUAGES.find(lang => lang === base)
    return match && notices[match]?.trim() ? match : APP_LANGUAGES.find(lang => notices[lang]?.trim())
}

/** A failed notice request must never block sign-in or an invoice. */
export function PrivacyNotice({ language, standalone = false }: { language?: string; standalone?: boolean }) {
    const { t, i18n } = useTranslation(undefined, { lng: language })
    const query = useQuery({
        queryKey: queryKeys.public.privacyNotice(),
        queryFn: fetchPrivacyNotice,
        // Reuse the same notice when the loading card gives way to the document.
        staleTime: 60_000,
        retry: false,
    })
    const lang = query.data && noticeLanguage(query.data, language ?? i18n.language)

    return (
        <section className={standalone ? 'privacy-notice' : 'privacy-notice privacy-notice-inline'}>
            {!standalone && <h2>{t('privacyNotice.title')}</h2>}
            {query.isPending ? (
                <p className="muted">{t('common.loading')}</p>
            ) : query.isError ? (
                <Notice tone="error" language={language} onRetry={() => void query.refetch()} isRetrying={query.isFetching}>
                    {t('privacyNotice.loadError')}
                </Notice>
            ) : (
                <p lang={lang}>{lang ? query.data[lang] : t('privacyNotice.empty')}</p>
            )}
        </section>
    )
}

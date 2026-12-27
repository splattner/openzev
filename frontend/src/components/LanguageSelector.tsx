import { useTranslation } from 'react-i18next'
import { APP_LANGUAGES } from '../lib/options'

interface LanguageSelectorProps {
    variant?: 'sidebar' | 'menu'
}

export function LanguageSelector({ variant = 'sidebar' }: LanguageSelectorProps) {
    const { i18n, t } = useTranslation()
    const isMenu = variant === 'menu'

    return (
        <div className={`language-selector language-selector-${variant}`}>
            <span className={isMenu ? 'user-menu-section-title' : 'language-selector-label'}>{t('common.language')}</span>
            <div className="language-selector-options" role="group" aria-label={t('common.language')}>
                {APP_LANGUAGES.map((lang) => {
                    const current = i18n.language === lang
                    // Native disabled would blur the newly selected button and close the account menu.
                    return (
                        <button
                            key={lang}
                            type="button"
                            lang={lang}
                            aria-current={current || undefined}
                            aria-disabled={current || undefined}
                            tabIndex={current ? -1 : undefined}
                            onClick={current ? undefined : () => void i18n.changeLanguage(lang)}
                            className={`language-selector-button${current ? ' active' : ''}${isMenu ? ' menu' : ''}`}
                        >
                            {lang.toUpperCase()}
                        </button>
                    )
                })}
            </div>
        </div>
    )
}

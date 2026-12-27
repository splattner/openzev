import i18n, { type BackendModule, type ResourceKey } from 'i18next'
import { initReactI18next } from 'react-i18next'
import { APP_LANGUAGES as langs } from '../lib/options'
import { en } from './locales/en'

type Lang = (typeof langs)[number]

const normalize = (lang?: string | null): Lang => {
    const base = lang?.split('-')[0].toLowerCase()
    return langs.find(code => code === base) ?? 'en'
}

const initial = normalize(
    localStorage.getItem('openzev.language') ?? navigator.language,
)

// English is the fallback and ships in the entry; each other dictionary is a
// chunk of its own, loaded the first time its language is used.
const otherLocales: Record<string, () => Promise<ResourceKey>> = {
    de: () => import('./locales/de').then((m) => m.de),
    fr: () => import('./locales/fr').then((m) => m.fr),
    rm: () => import('./locales/rm').then((m) => m.rm),
    it: () => import('./locales/it').then((m) => m.it),
}

const localeChunks: BackendModule = {
    type: 'backend',
    callbackApi: false,
    init() {},
    read: (language) => otherLocales[language]?.() ?? {},
}

/** Resolves once the initial language's dictionary is loaded (English if it fails to). */
export const i18nReady = i18n.use(localeChunks).use(initReactI18next).init({
    resources: { en: { translation: en } },
    partialBundledLanguages: true,
    lng: initial,
    fallbackLng: 'en',
    supportedLngs: [...langs],
    interpolation: { escapeValue: false },
})

const setHtmlLang = (lang: string) => {
    document.documentElement.lang = `${normalize(lang)}-CH`
}

setHtmlLang(initial)

// Registered after the initial load: booting must not persist a language the user never chose.
void i18nReady.then(() => {
    i18n.on('languageChanged', (lang) => {
        const next = normalize(lang)
        localStorage.setItem('openzev.language', next)
        setHtmlLang(next)
    })
})

export default i18n

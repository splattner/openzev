import { it, expect, afterAll } from 'vitest'
import i18n, { i18nReady } from '../src/i18n'
import { de } from '../src/i18n/locales/de'
import { fr } from '../src/i18n/locales/fr'

// Only English (the fallback) is in the entry; another dictionary is loaded before its language shows.
afterAll(() => i18n.changeLanguage('en'))

it('loads a language chunk before switching to it, and only then', async () => {
    await i18nReady
    expect(i18n.hasResourceBundle('de', 'translation')).toBe(false)

    const switching = i18n.changeLanguage('de')
    expect(i18n.language).toBe('en') // no untranslated keys while German loads
    await switching
    expect(i18n.t('common.loading')).toBe(de.common.loading)
    expect(localStorage.getItem('openzev.language')).toBe('de')

    await i18n.loadLanguages('fr') // a fixed translator's language, without switching the app
    expect(i18n.getFixedT('fr')('common.loading')).toBe(fr.common.loading)
    expect(i18n.language).toBe('de')
})

it('loads Rumantsch Grischun for a document without persisting it until selected', async () => {
    await i18nReady
    await i18n.changeLanguage('en')
    await i18n.loadLanguages('rm')
    expect(i18n.getFixedT('rm')('common.language')).toBe('Lingua')
    expect(localStorage.getItem('openzev.language')).toBe('en')
    await i18n.changeLanguage('rm')
    expect(i18n.t('nav.meteringPoints')).toBe('Puncts da mesiraziun')
    expect(document.documentElement.lang).toBe('rm-CH')
    expect(localStorage.getItem('openzev.language')).toBe('rm')
})

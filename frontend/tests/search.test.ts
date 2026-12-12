import { expect, it } from 'vitest'
import { createSearch } from '../src/lib/search'

it.each(['', '  ', '\u0301', '\u0301 \u0300'])('ignores an empty normalized query %j', query => {
    const search = createSearch(query)
    expect(search.text).toBe('')
    expect(search.matches('Anna')).toBe(true)
})

it('matches all terms across fields of one record, regardless of case, accents, whitespace or order', () => {
    const search = createSearch('  ZURICH   béa  ')
    expect(search.matches('Beatrice', null, 'Zürich')).toBe(true)
    expect(search.matches('Zürich', 'Béatrice')).toBe(true)
    expect(search.matches('Beatrice', 'Bern')).toBe(false)
    expect(search.matches('Anna', 'Zürich')).toBe(false)
})

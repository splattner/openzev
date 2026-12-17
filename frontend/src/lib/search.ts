export function normalizeSearch(text: string): string {
    return text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').trim().replace(/\s+/g, ' ')
}

/** All terms must match the same record, in any order and across fields. */
export function createSearch(query: string) {
    const text = normalizeSearch(query)
    const terms = text.split(' ')
    function matches(...fields: (string | null | undefined)[]) {
        if (!text) return true
        const record = normalizeSearch(fields.join(' '))
        return terms.every(term => record.includes(term))
    }
    return { text, matches }
}

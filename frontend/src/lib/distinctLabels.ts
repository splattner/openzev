/** Compare names after collapsing whitespace as the accessibility tree does. */
export function qualifyDuplicates(labels: string[], qualify: (label: string, index: number) => string): string[] {
    const names = labels.map(label => label.trim().replace(/\s+/g, ' '))
    const seen = new Set<string>()
    const repeated = new Set<string>()
    for (const name of names) {
        if (seen.has(name)) repeated.add(name)
        seen.add(name)
    }
    return names.map((name, index) => repeated.has(name) ? qualify(name, index) : name)
}

/** Use display order for exact ties, even if a literal name already includes a number. */
export function numberDuplicates(labels: string[]): string[] {
    const numbered = qualifyDuplicates(labels, (name, index) => `${name} (${index + 1})`)
    return new Set(numbered).size === numbered.length
        ? numbered
        : labels.map((label, index) => `${index + 1}. ${label}`)
}

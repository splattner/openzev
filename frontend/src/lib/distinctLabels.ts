/** Collapse whitespace for comparison only. Displayed rates need their nonbreaking spaces. */
function labelKey(label: string): string {
    return label.trim().replace(/\s+/g, ' ')
}

export function qualifyDuplicates(labels: string[], qualify: (label: string, index: number) => string): string[] {
    const names = labels.map(labelKey)
    const seen = new Set<string>()
    const repeated = new Set<string>()
    for (const name of names) {
        if (seen.has(name)) repeated.add(name)
        seen.add(name)
    }
    return labels.map((label, index) => repeated.has(names[index]) ? qualify(label, index) : label)
}

/** Use display order for exact ties, even if a literal name already includes a number. */
export function numberDuplicates(labels: string[]): string[] {
    const numbered = qualifyDuplicates(labels, (name, index) => `${name} (${index + 1})`)
    return new Set(numbered.map(labelKey)).size === numbered.length
        ? numbered
        : labels.map((label, index) => `${index + 1}. ${label}`)
}

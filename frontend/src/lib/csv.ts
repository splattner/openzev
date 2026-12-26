export type CsvRow = readonly (string | number | null | undefined)[]

// Apply only to free text. Signed billing decimals must stay numeric.
// Spreadsheets can strip this prefix when saving a CSV again.
export function csvText(value: string): string {
    const needsPrefix = /^[\s\p{Cc}\p{Cf}]*[=+@＝＋－＠-]|^[\t\r\n]/u.test(value)
    return needsPrefix ? `'${value}` : value
}

function csvCell(value: CsvRow[number]): string {
    const text = String(value ?? '')
    return /[",;\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text
}

export function formatCsv(rows: CsvRow[]): string {
    return rows.map(row => row.map(csvCell).join(',')).join('\r\n') + '\r\n'
}

export function csvBlob(csv: string): Blob {
    return new Blob(['\uFEFF', csv], { type: 'text/csv;charset=utf-8' })
}

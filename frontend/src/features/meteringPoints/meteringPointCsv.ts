import { formatShortDate } from '../../lib/appSettings'
import type { AppSettings, MeteringPoint, MeteringPointAssignment } from '../../types/api'

function csvCell(value: string): string {
    // Quoting escapes delimiters but doesn't stop spreadsheet formula evaluation.
    // Also guard prefixes hidden behind whitespace or invisible control characters.
    const dangerous = /^[\s\p{Cc}\p{Cf}]*[=+@＝＋－＠-]|^[\t\r\n]/u.test(value)
    const text = dangerous ? `'${value}` : value
    return /[",;\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text
}

export function meteringPointCsv(
    points: MeteringPoint[],
    currentByPoint: Map<string, MeteringPointAssignment>,
    participantNameById: Map<string, string>,
    settings: AppSettings,
): string {
    const rows = ['meter_id,type,active,location,current_holder,valid_from,valid_to,allocation_mode']
    for (const point of points) {
        const current = currentByPoint.get(point.id)
        rows.push([
            point.meter_id,
            point.meter_type,
            String(point.is_active),
            point.location_description ?? '',
            current ? participantNameById.get(current.participant) ?? '' : '',
            current ? formatShortDate(current.valid_from, settings) : '',
            current?.valid_to ? formatShortDate(current.valid_to, settings) : '',
            current?.allocation_mode ?? '',
        ].map(csvCell).join(','))
    }
    return rows.join('\r\n') + '\r\n'
}

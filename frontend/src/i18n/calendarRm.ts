import type { Dayjs } from 'dayjs'

// Day.js and browsers with a limited ICU data set lack Romansh calendar names.
export const calendarRm = {
    name: 'rm',
    weekStart: 1,
    weekdays: ['dumengia', 'glindesdi', 'mardi', 'mesemna', 'gievgia', 'venderdi', 'sonda'],
    weekdaysShort: ['dum.', 'gli.', 'ma.', 'me.', 'gie.', 'ven.', 'son.'],
    weekdaysMin: ['du', 'gl', 'ma', 'me', 'gi', 've', 'so'],
    months: [
        'schaner', 'favrer', 'mars', 'avrigl', 'matg', 'zercladur',
        'fanadur', 'avust', 'settember', 'october', 'november', 'december',
    ],
    monthsShort: ['schan.', 'favr.', 'mars', 'avr.', 'matg', 'zercl.', 'fan.', 'avust', 'sett.', 'oct.', 'nov.', 'dec.'],
    formats: { LT: 'HH:mm', LTS: 'HH:mm:ss', L: 'DD.MM.YYYY', LL: 'D MMMM YYYY' },
    relativeTime: {},
}

// CLDR distinguishes standalone month labels from dates such as 5 d'avrigl.
const datedMonths = calendarRm.months.map(month => /^[ao]/.test(month) ? `d'${month}` : `da ${month}`)
export function monthRm(date: Dayjs, format: string) {
    return (/D\s+MMMM/.test(format) ? datedMonths : calendarRm.months)[date.month()]
}
// Day.js also reads these lists when parsing month names.
monthRm.s = calendarRm.months
monthRm.f = datedMonths

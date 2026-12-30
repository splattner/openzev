import { EMAIL_TEMPLATE_KEYS } from './emailTemplateFields'

export const PDF_TEMPLATE_TABS = ['invoice', 'contract', 'annual_statement', 'credit_note'] as const
export type PdfTemplateTab = (typeof PDF_TEMPLATE_TABS)[number]
export type AdminTemplatesTab = 'pdf' | 'email'

/** Both the hub and its draft guard must resolve missing or unknown template keys alike. */
export function selectedTemplate(tab: AdminTemplatesTab, params: URLSearchParams) {
    const options = tab === 'pdf' ? PDF_TEMPLATE_TABS : EMAIL_TEMPLATE_KEYS
    const requested = params.get('template')
    return options.find((key) => key === requested) ?? options[0]
}

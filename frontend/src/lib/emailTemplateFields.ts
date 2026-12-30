/** Email template route keys; field definitions come from the backend. */
export const EMAIL_TEMPLATE_KEYS = [
    'invoice_email',
    'participant_onboarding',
    'email_verification',
    'participant_magic_link',
    'team_invitation',
    'zev_access_invitation',
    'zev_access_granted',
    'document_delivered',
] as const

export type EmailTemplateKey = (typeof EMAIL_TEMPLATE_KEYS)[number]

export const EMAIL_SUBJECT_LIMIT = 500

/** Count Unicode code points like Django. */
export function emailSubjectLength(subject: string): number {
    return Array.from(subject).length
}

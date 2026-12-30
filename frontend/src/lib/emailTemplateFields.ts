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

export const EMAIL_TEMPLATE_LABEL_KEYS: Record<EmailTemplateKey, string> = {
    invoice_email: 'admin.emailTemplates.invoiceEmail',
    participant_onboarding: 'admin.emailTemplates.onboardingEmail',
    email_verification: 'admin.emailTemplates.verificationEmail',
    participant_magic_link: 'admin.emailTemplates.magicLinkEmail',
    team_invitation: 'teams.template',
    zev_access_invitation: 'admin.emailTemplates.zevAccessInvitationEmail',
    zev_access_granted: 'admin.emailTemplates.zevAccessGrantedEmail',
    document_delivered: 'admin.emailTemplates.documentDeliveredEmail',
}

export const EMAIL_SUBJECT_LIMIT = 500

/** Count Unicode code points like Django. */
export function emailSubjectLength(subject: string): number {
    return Array.from(subject).length
}

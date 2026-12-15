/** Platform role: an administrator, or not. Access to a community comes from `memberships` (#761). */
export type UserRole = 'admin' | 'user'

export interface ImpersonationResult {
    impersonated_user: User
    impersonator: User
}

export interface User {
    id: number
    username: string
    email: string
    first_name: string
    last_name: string
    role: UserRole
    must_change_password: boolean
    /** Account-level default community (ZEV id), always present; null = first managed by name. */
    preferred_zev: string | null
    /** From /auth/me: whether this account has a usable password. */
    has_usable_password?: boolean
    can_change_email?: boolean
    password_recovery_expires_at?: string | null
    /** Present when this session is an impersonation session. */
    impersonated_by?: User
    /** From /auth/me: every community the account relates to (#761). */
    memberships?: Membership[]
    /** From /auth/me: whether the account may set up a ZEV of its own. */
    may_create_zev?: boolean
}

/** Per-ZEV access an account holds through a grant (#761). */
export type ZevAccessRole = 'manager' | 'viewer'

/** One manager or viewer grant on a ZEV, as the access API returns it (#761).
 * Entries with `source: 'role'` are not grants: the account manages the ZEV
 * because its party is issuer or representative (read-only, ends with the role). */
export interface ZevAccessGrant {
    id: string
    zev: string
    role: ZevAccessRole
    valid_from: string
    valid_to: string | null
    is_active: boolean
    granted_by: { id: number; full_name: string } | null
    created_at: string
    user: { id: number; email: string; first_name: string; last_name: string; pending_invitation: boolean }
    source?: 'grant' | 'role'
    /** For `source: 'role'`: the role that gives the access, and whose it is. */
    party_role?: { role: 'issuer' | 'representative'; party: string; party_display_name: string }
}

/** POST /zev/zevs/{id}/access/ answers with the grant and whether its email went out. */
export interface ZevAccessGrantCreated extends ZevAccessGrant {
    email_sent: boolean
}

/** Give access to an email address or to a party of the ZEV (one of the two). */
export interface ZevAccessGrantInput {
    email?: string
    /** A party without a login is invited at its own email address and linked to the new account. */
    party?: string
    role: ZevAccessRole
    valid_to?: string | null
}

/** One participant row an account is linked to in a community. */
export interface MembershipParticipant {
    id: string
    valid_from: string
    valid_to: string | null
    /** The row is current: no end date, or it has not passed. */
    live: boolean
}

/** One community an account relates to: its grant there and its participant rows (/auth/me and the admin accounts list). */
export interface Membership {
    zev: string
    zev_name: string
    zev_disabled: boolean
    /** The community's billing interval, for views that read no ZEV record. */
    zev_billing_interval: 'monthly' | 'quarterly' | 'semi_annual' | 'annual'
    access: ZevAccessRole | null
    /** Roles that make the account a manager here today (issuer, representative). */
    roles?: Array<'issuer' | 'representative'>
    participants: MembershipParticipant[]
}

/** Where an account stands against `AppSettings.mfa_required`; `null` when the policy is off. */
export interface MfaCompliance {
    status: 'compliant' | 'grace' | 'overdue'
    /** ISO datetime: when enrolment stops being optional. */
    deadline: string
}

/** A user as the admin accounts list returns it: the account plus where it belongs and its second factors. */
export interface AdminUser extends User {
    is_active: boolean
    memberships: Membership[]
    mfa_methods: Array<'totp' | 'passkey'>
    mfa_compliance: MfaCompliance | null
    /** ISO datetime of the account's last completed sign-in (any door), or null if it has never signed in. */
    last_login: string | null
}

/** Admin: platform account creation payload (`POST /auth/users/`). No password field — the server always mints one for a console-created account. */
export interface CreateUserInput {
    username: string
    email: string
    first_name: string
    last_name: string
    role: UserRole
}

/** Admin: platform account creation response (`POST /auth/users/`). `generated_password` is present only once, in this response. */
export interface CreatedUser extends Pick<AdminUser, 'id' | 'username' | 'email' | 'first_name' | 'last_name' | 'role'> {
    generated_password?: string
}

export interface UserInput {
    username: string
    email: string
    first_name: string
    last_name: string
    role: UserRole
    must_change_password?: boolean
    is_active?: boolean
}

export type ShortDateFormat = 'dd.MM.yyyy' | 'dd/MM/yyyy' | 'MM/dd/yyyy' | 'yyyy-MM-dd'
export type LongDateFormat = 'd MMMM yyyy' | 'd. MMMM yyyy' | 'MMMM d, yyyy' | 'yyyy-MM-dd'
export type DateTimeFormat = 'dd.MM.yyyy HH:mm' | 'dd/MM/yyyy HH:mm' | 'MM/dd/yyyy HH:mm' | 'yyyy-MM-dd HH:mm'

export type PrivacyNotices = Record<'en' | 'de' | 'fr' | 'it', string>
export type PrivacySettings = Partial<Record<`privacy_notice_${keyof PrivacyNotices}` | 'map_tile_url' | 'map_tile_attribution', string>>

export interface MapTiles {
    url: string
    attribution: string
}

export interface AppSettings extends PrivacySettings {
    date_format_short: ShortDateFormat
    date_format_long: LongDateFormat
    date_time_format: DateTimeFormat
    /** Every account must hold a second factor (a passkey or TOTP). Admin-only. */
    mfa_required?: boolean
    mfa_grace_period_days?: number
    /** Participants needed on every day of a range before a participant sees ZEV-wide analytics totals; `null` follows the platform default. Admin-only. */
    analytics_min_participants_for_aggregate?: number | null
    /** What `null` resolves to (the environment's value, never below the floor). Admin-only, read-only. */
    analytics_min_participants_default?: number
    /** The lowest value that can be set. Admin-only, read-only. */
    analytics_min_participants_floor?: number
    updated_at: string
}

export interface AppSettingsInput extends PrivacySettings {
    date_format_short?: ShortDateFormat
    date_format_long?: LongDateFormat
    date_time_format?: DateTimeFormat
    mfa_required?: boolean
    mfa_grace_period_days?: number
    analytics_min_participants_for_aggregate?: number | null
}

/** Admin-only platform health snapshot (nav-regroup phase 3):
 * every probe is best-effort — "unknown" means the probe could not run
 * (e.g. no broker in this environment), not that the system is broken. */
export type SystemHealthStatus = 'ok' | 'degraded' | 'unknown'

export interface SystemHealth {
    database: {
        status: SystemHealthStatus
        engine: string
        size_bytes: number | null
    }
    celery: {
        status: SystemHealthStatus
        workers_responding: number | null
        queue_depth: number | null
        broker_configured: boolean
        detail?: string
    }
    /** ADR 0021: whether TOTP secrets can be encrypted at rest. "unknown"
     * means MFA_ENCRYPTION_KEYS is unset — expected on an instance that
     * hasn't opted into two-factor authentication, not a fault. */
    mfa: {
        status: SystemHealthStatus
        encryption_key_configured: boolean
    }
    email: {
        status: SystemHealthStatus
        mode: 'smtp' | 'console' | 'memory' | 'other'
        backend: string
    }
    /** Is the instance protected by a recent backup? "unknown": no destination is enabled. */
    backups: {
        status: SystemHealthStatus
        destinations_enabled?: number
        schedule_enabled?: boolean
        last_successful_at?: string | null
        age_hours?: number | null
        stale?: boolean
        encrypted?: boolean
        encryption_required?: boolean
        encryption_key_problem?: boolean
    }
    /** Supplementary energy data (Solar Manager): "unknown" while the feature flag is off. */
    supplementary: {
        status: SystemHealthStatus
        feature_enabled?: boolean
        encryption_key_configured?: boolean
        sources_by_status?: Record<string, number>
        stale_sources?: number
        oldest_last_success_at?: string | null
        /** Live energy data (SPEC-2026-live-energy-data §6.5); never degrades the status. */
        live_flag_enabled?: boolean
        live_sources?: number
        live_fresh?: number
    }
    checked_at: string
}

export interface VatRate {
    id: number
    rate: string
    valid_from: string
    valid_to?: string | null
    created_at: string
    updated_at: string
}

export interface VatRateInput {
    rate: string
    valid_from: string
    valid_to?: string | null
}

export interface FeatureFlag {
    id: number
    name: string
    description: string
    /** What the flag resolves to now (its default while `follows_default`). */
    enabled: boolean
    /** No admin has chosen a value: `enabled` is the instance's default, which may change with its configuration. */
    follows_default: boolean
    /** `FEATURE_<NAME>` is set on the server: it decides the flag, so the stored value has no effect. */
    controlled_by_env: boolean
    updated_at: string
}

export interface FeatureFlagInput {
    enabled: boolean
}

export interface Zev {
    id: string
    /** Server revision used to ignore list responses older than an accepted save. */
    updated_at: string
    name: string
    start_date: string
    /** Today's issuer of the ZEV's documents (#761), or null when none is set. */
    issuer?: { party: string; display_name: string } | null
    zev_type: 'zev' | 'vzev'
    /** Postal code of the grid connection — used only to suggest a grid operator, not an address. */
    postal_code?: string
    grid_operator: string
    grid_operator_elcom_id?: number | null
    tariff_source_url?: string
    grid_connection_point?: string
    billing_interval: string
    invoice_prefix?: string
    credit_note_prefix?: string
    invoice_language?: 'de' | 'fr' | 'it' | 'en'
    payment_term_days?: number
    bank_iban?: string
    scor_enabled?: boolean
    qr_creditor_number?: string
    bank_name?: string
    vat_mode?: 'not_registered' | 'registered' | 'inclusive'
    vat_number?: string
    /** Rounds the invoice total, the amount due and credit notes to 5 Rappen. */
    invoice_rounding?: 'none' | 'five_rappen'
    itemize_tariff_bands?: boolean
    participant_invoice_access?: boolean
    notes?: string
    email_subject_template?: string
    email_body_template?: string
    local_tariff_notes?: string
    additional_contract_notes?: string
    /** Set when disabled (retired, not deleted); null means active. */
    disabled_at?: string | null
    disabled_by?: number | null
    disabled_reason?: string
}

export interface ZevInput {
    name: string
    start_date: string
    zev_type: 'zev' | 'vzev'
    postal_code?: string
    grid_operator?: string
    grid_operator_elcom_id?: number | null
    tariff_source_url?: string
    grid_connection_point?: string
    billing_interval: 'monthly' | 'quarterly' | 'semi_annual' | 'annual'
    invoice_prefix?: string
    credit_note_prefix?: string
    invoice_language?: 'de' | 'fr' | 'it' | 'en'
    payment_term_days?: number
    bank_iban?: string
    scor_enabled?: boolean
    qr_creditor_number?: string
    bank_name?: string
    vat_mode?: 'not_registered' | 'registered' | 'inclusive'
    vat_number?: string
    /** Rounds the invoice total, the amount due and credit notes to 5 Rappen. */
    invoice_rounding?: 'none' | 'five_rappen'
    itemize_tariff_bands?: boolean
    participant_invoice_access?: boolean
    notes?: string
    email_subject_template?: string
    email_body_template?: string
    local_tariff_notes?: string
    additional_contract_notes?: string
}

export interface ZevOwnerInput {
    /** Id of an existing account to make the owner; its name and email are then used as they are and `username`, `first_name`, `last_name` and `email` are ignored. */
    account?: number
    username?: string
    title?: 'mr' | 'mrs' | 'ms' | 'dr' | 'prof' | ''
    first_name: string
    last_name: string
    email: string
    phone?: string
    address_line1?: string
    address_line2?: string
    postal_code?: string
    city?: string
}

export interface OwnerMeteringPointInput {
    meter_id: string
    meter_type: 'consumption' | 'production' | 'bidirectional'
    is_active?: boolean
    location_description?: string
}

export interface ZevWizardInput extends ZevInput {
    owner: ZevOwnerInput
    metering_points: OwnerMeteringPointInput[]
}

export interface RegisterInput {
    email: string
}

/** spec 2026-09-two-factor-authentication.md §4.1 — never carries the secret. */
export interface TotpDevice {
    id: string
    confirmed_at: string | null
    created_at: string
}

/** A registered WebAuthn credential (passkey). `credential_id` and
 * `public_key` are never sent to the client. */
export interface Passkey {
    id: string
    name: string
    aaguid: string
    transports: string[]
    created_at: string
    last_used_at: string | null
}

export interface MfaStatus {
    totp: TotpDevice | null
    passkeys: Passkey[]
    recovery_codes_remaining: number
    /** Whether AppSettings.mfa_required is on. */
    required: boolean
    /** ISO datetime after which enrolment is no longer optional; null when
     * no policy applies or the user already has a factor. */
    grace_until: string | null
}

/** POST /auth/me/passkeys/register/complete/ — `recovery_codes` is non-empty
 * only when this passkey is the account's first factor. */
export interface PasskeyRegistration {
    passkey: Passkey
    recovery_codes: string[]
}

/** Result of DELETE /auth/users/<id>/mfa/: what the admin's reset removed. */
export interface MfaResetResult {
    removed: { totp: number; passkeys: number; recovery_codes: number }
}

export interface TotpEnrolment {
    provisioning_uri: string
    /** Plain text, once — the user must be able to type it into an
     * authenticator that cannot scan a QR code. */
    secret: string
    qr_svg: string
}

/** POST /auth/token/ returns this instead of setting cookies when the
 * account has an active second factor. */
export interface MfaChallenge {
    mfa_required: true
    mfa_token: string
    methods: ('totp' | 'recovery_code')[]
}

export interface OAuthProvider {
    id: number
    name: string
    display_name: string
    enabled: boolean
}

export interface OAuthProviderConfig extends OAuthProvider {
    client_id: string
    has_client_secret: boolean
    authorization_url: string
    token_url: string
    userinfo_url: string
    redirect_url: string
    scope: string
    /** Spec 2026-09-two-factor-authentication.md §5.4 door 4: refuse login
     * unless the provider's userinfo response names an MFA method in its
     * amr claim. Opt-in; the IdP already owns authentication otherwise. */
    require_mfa_claim: boolean
    /** Permit new accounts through trusted providers that omit email_verified. */
    trust_missing_email_verified: boolean
    created_at: string
    updated_at: string
}

export interface OAuthProviderConfigInput {
    name: string
    display_name: string
    client_id: string
    client_secret?: string
    authorization_url: string
    token_url: string
    userinfo_url: string
    redirect_url: string
    scope: string
    enabled: boolean
    require_mfa_claim: boolean
    trust_missing_email_verified: boolean
}

export interface SocialAccount {
    id: number
    provider_name: string
    provider_display_name: string
    uid: string
    created_at: string
}

export interface ApiKey {
    id: string
    name: string
    prefix: string
    read_only: boolean
    created_at: string
    expires_at: string | null
    last_used_at: string | null
    is_expired: boolean
}

/** The one response that carries the secret. It is never retrievable again. */
export interface ApiKeyWithSecret extends ApiKey {
    key: string
}

/** A key as the admin console sees it: same fields, plus its owner. */
export interface AdminApiKey extends ApiKey {
    user: number
    username: string
    user_email: string
    user_role: string
    revoked_at: string | null
    is_revoked: boolean
}

export interface ApiKeyInput {
    name: string
    read_only: boolean
    expires_at?: string | null
}

/** The three bearer credentials OpenZEV issues (SPEC-2026-tokens-and-keys). */
export type CredentialKind = 'api_key' | 'analytics' | 'energy_push'

/** What a credential can do: an API key acts as its owner, the others are narrower. */
export type CredentialAccess = 'read_write' | 'read_only' | 'read' | 'write_readings'

export interface CredentialScope {
    zev: string | null
    zev_name: string | null
    participant: string | null
    participant_name: string | null
    metering_point: string | null
    meter_id: string | null
}

/** One row of the Tokens & keys list. Never carries a secret. */
export interface AccessCredential {
    kind: CredentialKind
    id: string
    name: string
    /** Namespace and prefix, e.g. `ozv_3f9a1c04b7e2`. */
    prefix: string
    access: CredentialAccess
    /** `zev`: the push token of a ZEV-held energy data source, shared by the ZEV's managers. */
    held_by: 'account' | 'zev'
    scope: CredentialScope
    created_at: string | null
    expires_at: string | null
    last_used_at: string | null
    status: 'active' | 'expired' | 'revoked'
    actions: Array<'revoke' | 'rotate'>
    /** Frontend path where the thing behind the credential is managed (energy data sources). */
    manage_url: string | null
}

export interface MyCredentialsResponse {
    credentials: AccessCredential[]
    can_create: { api_key: boolean; analytics: boolean }
}

/** A row as the admin console sees it: plus its owner and, for revoked ones, when. */
export interface AdminAccessCredential extends AccessCredential {
    /** `null` for a ZEV-held push token: it belongs to the ZEV, not to one account. */
    owner: { id: number; username: string; email: string } | null
    revoked_at: string | null
}

export interface AnalyticsTokenInput {
    name: string
    zev: string
    participant?: string | null
    expires_at?: string | null
}

/** The one response that carries the secret. It is never retrievable again. */
export interface AnalyticsTokenWithSecret {
    id: string
    name: string
    zev: string
    participant: string | null
    prefix: string
    expires_at: string | null
    token: string
}

export interface OAuthLoginInitiateResponse {
    redirect_url: string
}

export interface SelfSetupZevInput {
    name: string
    start_date: string
    zev_type: 'zev' | 'vzev'
    billing_interval: 'monthly' | 'quarterly' | 'semi_annual' | 'annual'
    postal_code?: string
    grid_operator?: string
    grid_operator_elcom_id?: number | null
    bank_iban?: string
    bank_name?: string
    owner_address_line1?: string
    owner_address_line2?: string
    owner_postal_code?: string
    owner_city?: string
}

export interface ZevWizardResult {
    zev: {
        id: string
        name: string
    }
    owner: {
        id: number
        username: string
        /** `null` when an existing account was made the owner: nothing was created, so there is nothing to hand over. */
        temporary_password: string | null
        existing_account: boolean
    }
    owner_participant_id: string
    metering_points: Array<{
        id: string
        meter_id: string
    }>
}

// The real OSM building footprint (its actual, possibly angled, outline) —
// GeoJSON coordinate order is always [longitude, latitude].
export interface BuildingFootprint {
    type: 'Polygon' | 'MultiPolygon'
    coordinates: number[][][] | number[][][][]
}

export type ParticipantOnboardingStatus = 'not_sent' | 'sent' | 'active' | 'revoked' | 'expired'

/** Whether a party is a person or an organisation (#761). */
export type PartyKind = 'person' | 'organisation'

/** A role a party holds in a ZEV for a dated window (#761). */
export type PartyRoleName = 'issuer' | 'representative' | 'landowner'

/** One of a party's roles as listed on the party or its participations (active today or later). */
export interface PartyRoleWindow {
    id: string
    role: PartyRoleName
    valid_from: string
    valid_to: string | null
}

/** GET /zev/parties/ — a person or organisation of a ZEV (#761, ADR 0028). */
export interface Party {
    id: string
    zev: string
    kind: PartyKind
    title: 'mr' | 'mrs' | 'ms' | 'dr' | 'prof' | ''
    first_name: string
    last_name: string
    organisation_name: string
    name_addition: string
    email: string
    phone: string
    address_line1: string
    address_line2: string
    postal_code: string
    city: string
    notes: string
    display_name: string
    participations: { id: string; valid_from: string; valid_to: string | null }[]
    roles: PartyRoleWindow[]
    /** The party's logins (its own, then its participations'); as issuer or representative each manages the ZEV. */
    accounts: { id: number; email: string; full_name: string; is_active: boolean }[]
    created_at: string
    updated_at: string
}

/** The editable fields of a party (POST/PATCH /zev/parties/). */
export type PartyInput = Pick<Party,
    'kind' | 'title' | 'first_name' | 'last_name' | 'organisation_name' | 'name_addition'
    | 'email' | 'phone' | 'address_line1' | 'address_line2' | 'postal_code' | 'city' | 'notes'>

/** GET /zev/party-roles/ — the issuer, representative and landowners of a ZEV, and since when. */
export interface ZevPartyRole {
    id: string
    zev: string
    party: string
    party_display_name: string
    role: PartyRoleName
    valid_from: string
    valid_to: string | null
    /** The building a landowner owns (#890); null is "not specified" and for other roles. */
    building: string | null
    building_name: string | null
    created_at: string
    updated_at: string
}

/** A site of a ZEV: where its metering points are (#890). */
export interface Building {
    id: string
    zev: string
    name: string
    address_line1: string
    address_line2: string
    postal_code: string
    city: string
    egid: number | null
    notes: string
    /** Where the plant is, for the production forecast (decimal degrees as strings; null: not set). */
    latitude: string | null
    longitude: string | null
    metering_point_count: number
    /** Cached OSM outline of the building, for the participants map (null: not located). */
    building_footprint: BuildingFootprint | null
    /** Participants with an assignment active today on the building's meters. */
    current_participants: { id: string; display_name: string }[]
    created_at: string
    updated_at: string
}

export type BuildingInput = Pick<
    Building,
    'zev' | 'name' | 'address_line1' | 'address_line2' | 'postal_code' | 'city' | 'egid' | 'notes'
> & Partial<Pick<Building, 'latitude' | 'longitude'>>

/** One roof plane of the plant behind a producing metering point (SPEC-2026-live-energy-data §4.3). */
export interface PvPlane {
    id: string
    metering_point: string
    label: string
    /** kWp, a decimal string. */
    peak_power_kwp: string
    /** 0 flat, 90 vertical. */
    tilt_deg: number
    /** 0 south, -90 east, 90 west, +-180 north. */
    azimuth_deg: number
    created_at: string
    updated_at: string
}

export interface PvPlaneInput {
    label: string
    peak_power_kwp: string
    tilt_deg: number
    azimuth_deg: number
}

export interface ParticipantAnonymization {
    id: string
    anonymized_at: string
    shared_party_preserved: boolean
    account_unlinked: boolean
    onboarding_links_revoked: number
    invoice_links_revoked: number
    participant_exports_revoked: number
    sources_disconnected: number
    retained: string
}

export interface Participant {
    id: string
    anonymized_at?: string | null
    deletion_blocker?: 'accounting_history' | 'participant_history' | 'already_anonymized' | null
    anonymization_blocker?: 'not_ended' | 'open_assignments' | 'open_invoices' | 'open_credits' | 'unbilled_periods' | 'unbilled_charges' | 'unverified_charges' | 'managing_role' | 'already_anonymized' | null
    has_issued_contract?: boolean
    zev: string
    user: number | null
    account_username?: string | null
    onboarding_status?: ParticipantOnboardingStatus
    /** ISO datetime of the latest non-revoked onboarding link, even when expired; null when never sent or revoked. */
    onboarding_link_expires_at?: string | null
    /** The participant's party (#761, ADR 0028): names, contact data and address are the party's and shared by every participation of it. */
    party?: string
    kind?: PartyKind
    /** The name the participant is billed under: the organisation's name, or the person's. */
    display_name?: string
    full_name?: string
    organisation_name?: string
    /** Second name line: another household member, "c/o …". */
    name_addition?: string
    title?: 'mr' | 'mrs' | 'ms' | 'dr' | 'prof' | ''
    first_name: string
    last_name: string
    email: string
    phone?: string
    address_line1?: string
    address_line2?: string
    postal_code?: string
    city?: string
    notes?: string
    valid_from: string
    valid_to?: string | null
    metering_points?: MeteringPoint[]
    has_metering_point_assignment?: boolean
    /** The party's roles active today or later. */
    roles?: PartyRoleWindow[]
    allocation_weight: string
}

export interface ParticipantOnboardingLinkResult {
    onboarding_url: string
    /** ISO datetime when the link in onboarding_url expires (always a live link). */
    onboarding_expires_at: string
    participant: Participant
}

export interface SendOnboardingLinkResult {
    detail: string
    onboarding_url: string
    /** ISO datetime when the link in onboarding_url expires (always a live link). */
    onboarding_expires_at: string
}

export interface ParticipantInput {
    zev: string
    /** On create: attach to this existing party (a second participation); its name and address are then kept. */
    party?: string
    kind?: PartyKind
    organisation_name?: string
    name_addition?: string
    title?: 'mr' | 'mrs' | 'ms' | 'dr' | 'prof' | ''
    first_name?: string
    last_name?: string
    email?: string
    valid_from: string
    valid_to?: string | null
    phone?: string
    city?: string
    postal_code?: string
    address_line1?: string
    address_line2?: string
    notes?: string
    allocation_weight?: string
}

/** Gross energy as the participant's own system measured it (Solar Manager, push or file), never used for billing.
 * Rates are percentages (one decimal) and null, with `rates_withheld_reason`, when coverage is below the minimum. */
export interface GrossEnergy {
    source_provider: SupplementaryProvider | null
    covered_from: string
    covered_to: string
    coverage_pct: number
    production_kwh: number
    consumption_kwh: number
    import_kwh: number
    export_kwh: number
    self_consumption_kwh: number
    self_consumption_rate: number | null
    self_sufficiency_rate: number | null
    rates_withheld_reason: 'low_coverage' | 'no_data' | null
    /** Only where a chart asks for it (participant dashboard, selected participant). Buckets match the dashboard's own. */
    timeline?: Array<{
        bucket: string
        production_kwh: number
        consumption_kwh: number
        import_kwh: number
        export_kwh: number
        self_consumption_kwh: number
    }>
}

export type SupplementaryProvider = 'solar_manager' | 'push' | 'forecast_solar'
export type SupplementaryStatus = 'pending' | 'ok' | 'error' | 'reconnect_required' | 'disabled'
export type SourceTarget = 'metering_point' | 'connection_point'
export type SourceHolder = 'participant' | 'zev'
export type SourceCapability = 'history' | 'live' | 'forecast'
/** Freshness of a live source; `null` when the source provides no live data. */
export type LiveState = 'fresh' | 'stale' | 'never'

/** How much of the ZEV the live values cover (SPEC-2026-live-energy-data §5.2): `none`, `production` only, or `exact`. */
export type LiveTier = 'none' | 'production' | 'exact'

/** The viewer's own live figures; the split is `null` below tier `exact`. */
export interface LiveOwn {
    consumption_w: number | null
    local_w: number | null
    grid_w: number | null
    production_w: number | null
    to_zev_w: number | null
    to_grid_w: number | null
    gross: { production_w: number | null; consumption_w: number | null }
    /** Every metering point the viewer holds personally reported a fresh value. */
    complete: boolean
    points: number
    points_fresh: number
    /** The split was withheld because its inputs contradict each other (timing between meters). */
    split_withheld_reason?: 'inconsistent'
}

/** One live source's latest value; only in the snapshot of a manager, viewer or admin. */
export interface LivePoint {
    metering_point_id: string | null
    target: SourceTarget
    meter_id: string | null
    meter_type: 'consumption' | 'production' | 'bidirectional' | null
    participant_name: string | null
    held_by: SourceHolder | null
    live_state: LiveState
    meter_power_w: number | null
    age_s: number | null
    source_id: string | null
}

/** The ZEV's live figures in W right now (measured only; `null` where the tier does not allow a figure). */
export interface LiveSnapshot {
    zev_id: string
    as_of: string | null
    tier: LiveTier
    consumption_basis: 'all_points' | 'connection_point' | null
    production_w: number | null
    consumption_w: number | null
    surplus_w: number | null
    grid_import_w: number | null
    local_share_pct: number | null
    coverage: {
        producing_points: number
        producing_fresh: number
        consuming_points: number
        consuming_fresh: number
        connection_point: LiveState | null
        /** Enabled live sources in the ZEV, the connection point included. Zero: nothing live to show. */
        live_sources: number
        /** Distinct active metering points (a bidirectional one counts once), and how many report live now. */
        points: number
        points_fresh: number
    }
    own: LiveOwn | null
    points?: LivePoint[]
    max_age_s: number
}

/** A 5-minute bucket of the day; a `none` bucket carries only `start` and `tier`. */
export interface LiveCurveBucket {
    start: string
    tier: LiveTier
    production_w?: number | null
    consumption_w?: number | null
    surplus_w?: number | null
    own_consumption_w?: number | null
    own_local_w?: number | null
    own_production_w?: number | null
    /** Manager, viewer and admin only. */
    points?: Array<{ metering_point_id: string | null; target: SourceTarget; meter_power_w: number | null }>
}

/** One 15-minute interval of the viewer's own system (stored history), as a mean power in W. */
export interface OwnHistoryRow {
    start: string
    consumption_w: number
    production_w: number
}

export interface LiveCurve {
    date: string
    bucket_s: number
    buckets: LiveCurveBucket[]
    /** The viewer's own history of the day (or the named participant's); stored data, never merged with `buckets` by the server. */
    own_history: OwnHistoryRow[]
    /** End of the last history interval of the own source(s): history is used before it, live buckets from it. */
    own_history_through: string | null
}

/** The own-system series of a participant for a civil range (`GET /metering/supplementary/zevs/{id}/own-series/`). */
export interface OwnSeries {
    participant_id: string | null
    date_from: string
    date_to: string
    bucket: 'quarter' | 'hour' | 'day'
    history_through: string | null
    /** `null` while no source of the participant expects data in the range. */
    gross: GrossEnergy | null
}

/** Result of the last comparison with the official meter. Purely diagnostic. */
export interface SupplementaryReconciliation {
    checked_at?: string
    days_compared?: number
    export_deviation_pct?: number | null
    import_deviation_pct?: number | null
    best_shift_intervals?: number
    state?: 'ok' | 'warn' | 'insufficient'
}

/** The connection between a metering point (or the ZEV's grid connection point) and an energy data system. Never carries a secret. */
export interface SupplementarySource {
    id: string
    zev: string
    target: SourceTarget
    held_by: SourceHolder
    /** `null` for the grid connection point. */
    metering_point: string | null
    metering_point_meter_id: string | null
    /** `null` for a ZEV-held source. */
    participant: string | null
    participant_name: string | null
    participant_anonymized_at?: string | null
    provides_history: boolean
    provides_live: boolean
    provides_forecast: boolean
    live_last_seen_at: string | null
    live_state: LiveState | null
    provider: SupplementaryProvider
    label: string
    external_id: string
    enabled: boolean
    status: SupplementaryStatus
    consented_at: string
    last_sync_at: string | null
    last_success_at: string | null
    last_error: string
    synced_through: string | null
    covers_from: string | null
    reconciliation: SupplementaryReconciliation
    has_credential: boolean
    push_token_prefix: string | null
    push_token_created_at: string | null
    push_token_last_used_at: string | null
    created_at: string
    updated_at: string
}

/** A create response: a push token is shown once and cannot be recovered. */
export type SupplementarySourceCreated = SupplementarySource & { push_token?: string }

export interface SupplementarySourceInput {
    metering_point?: string
    provider: SupplementaryProvider
    label?: string
    external_id?: string
    api_key?: string
    consent: boolean
    /** Create only. The grid connection point needs `zev` and no `metering_point`. */
    target?: SourceTarget
    held_by?: SourceHolder
    zev?: string
    provides_history?: boolean
    provides_live?: boolean
    provides_forecast?: boolean
}

export interface SupplementarySourceUpdate {
    label?: string
    enabled?: boolean
    external_id?: string
    api_key?: string
    provides_history?: boolean
    provides_live?: boolean
    provides_forecast?: boolean
    /** Needed when switching live data on. */
    consent?: boolean
}

/** A flagged metering point the signed-in user personally holds today, and its source if connected. */
export interface EligibleMeteringPoint {
    metering_point: string
    meter_id: string
    zev: string
    zev_name: string
    participant: string
    /** The history source id. */
    source: string | null
    /** Present while the live flag is on. */
    eligible_capabilities?: SourceCapability[]
    sources?: SourceIdsByCapability
}

export type SourceIdsByCapability = Record<SourceCapability, string | null>

/** A metering point nobody holds personally, as a manager sees it when connecting ZEV-operated meters. */
export interface ZevEligibleMeteringPoint {
    metering_point: string
    meter_id: string
    meter_type: 'consumption' | 'production' | 'bidirectional'
    eligible_capabilities: SourceCapability[]
    sources: SourceIdsByCapability
}

export interface ZevEligibleSources {
    zev: string
    metering_points: ZevEligibleMeteringPoint[]
    connection_point: { available: boolean; source: string | null }
}

export interface SupplementaryIngestResult {
    accepted: number
    updated: number
    rejected: Array<{ index: number; reason: string }>
    dropped_outside_assignment: number
}

export interface MeteringPoint {
    id: string
    zev: string
    meter_id: string
    /** Alternative identity of the same physical meter, e.g. a second SDAT-CH VSENationalID. */
    secondary_meter_id: string | null
    meter_type: 'consumption' | 'production' | 'bidirectional'
    is_active: boolean
    location_description?: string
    building: string
    building_name: string
    /** PV (or other generation) sits behind this meter: it records only the
     * surplus fed in and the residual grid draw (net / surplus metering). */
    has_behind_meter_generation: boolean
    /** True while billable or held history prevents type/community changes and deletion. */
    history_protected?: boolean
    /** Billable readings belonging to this metering point. */
    reading_count: number
    /** Assignment windows (any state) that a delete of this metering point would cascade-delete. */
    assignment_count: number
    first_reading_at: string | null
    last_reading_at: string | null
    /** Status of the energy data source on this meter; null without one, while the feature is off, or when the caller may not see it. */
    supplementary_source_status: SupplementaryStatus | null
    /** Freshness of the live source on this meter; null without one, while the live flag is off, or when the caller may not see it. */
    live_state: LiveState | null
}

export interface MeteringPointInput {
    zev: string
    meter_id: string
    /** Second VSENationalID of the same physical meter, if any. */
    secondary_meter_id?: string | null
    meter_type: 'consumption' | 'production' | 'bidirectional'
    is_active: boolean
    location_description?: string
    /** Omitted: the ZEV's only building (the backend asks for a choice when it has several). */
    building?: string
    has_behind_meter_generation?: boolean
}

export interface MeteringPointAssignment {
    id: string
    participant_anonymized_at?: string | null
    metering_point: string
    participant: string
    valid_from: string
    valid_to?: string | null
    created_at: string
    updated_at: string
    allocation_mode: 'personal' | 'community'
}

export interface MeteringPointAssignmentInput {
    metering_point: string
    participant: string
    valid_from: string
    valid_to?: string | null
    allocation_mode: 'personal' | 'community'
}

export type DataQualitySeverity = 'green' | 'yellow' | 'red'

export interface MeteringPointGap {
    start_date: string
    end_date: string
    duration_days: number
}

export interface MeteringPointDataQuality {
    id: string
    meter_id: string
    participant_name: string
    has_period_assignment: boolean
    severity: DataQualitySeverity
    data_completeness: number
    days_with_data: number
    total_days: number
    gaps: MeteringPointGap[]
    unassigned_days: number
    unassigned_readings: number
    assignment_overlap: boolean
}

export interface DataQualityStatusResponse {
    date_from: string
    date_to: string
    metering_points: MeteringPointDataQuality[]
}

export type TariffBillingMode = 'energy' | 'percentage_of_energy' | 'monthly_fee' | 'yearly_fee' | 'per_metering_point_monthly_fee' | 'per_metering_point_yearly_fee' | 'shared_monthly_fee' | 'shared_yearly_fee'

export interface DynamicPriceSummary {
    status: 'complete' | 'partial' | 'unavailable'
    /** Includes the quarter's premium for a statutory premium tariff. */
    average_chf_per_kwh: string | null
    reference_from: string | null
    reference_to: string | null
    /** Statutory premium tariffs only: the Zurich quarter the window lies in, `"2027-Q1"`. */
    quarter?: string | null
    /** Statutory premium tariffs only: that quarter's premium, whenever there is an average. */
    premium_chf_per_kwh?: string | null
}

export interface Tariff {
    id: string
    zev: string
    name: string
    category: 'energy' | 'grid_fees' | 'levies' | 'metering'
    billing_mode: TariffBillingMode
    energy_type?: 'local' | 'grid' | 'feed_in' | null
    fixed_price_chf?: string | null
    split_key: 'equal' | 'weight'
    valid_from: string
    valid_to?: string | null
    notes?: string
    /** Written by the Art. 7b importer; blank for tariffs entered by hand. */
    source_component?: 'base' | 'energy' | ''
    source_series_name?: string
    /** Set when this tariff is priced from a fetched series instead of bands. */
    dynamic_source?: string | null
    /** Floor or statutory minimum for a dynamic feed-in tariff. */
    minimum_price_chf_per_kwh?: string | null
    feed_in_pricing_mode?: 'floor' | 'statutory_premium'
    rmp_source?: string | null
    /** Feed-in energy only: `add_on` (e.g. HKN) credits beside the base remuneration. */
    feed_in_role?: FeedInRole
    feed_in_settlement_confirmed?: boolean
    /** Bounded, duration-weighted display summary for the fetched series. */
    dynamic_price_summary?: DynamicPriceSummary | null
    /** Shared document/display grid base at today clamped to this version's validity. */
    percentage_base_summary?: {
        price_chf_per_kwh: string | null
        dynamic_status: 'complete' | 'partial' | 'unavailable' | null
        reference_date: string
    } | null
}

export interface TariffInput {
    zev: string
    name: string
    category: 'energy' | 'grid_fees' | 'levies' | 'metering'
    billing_mode: TariffBillingMode
    energy_type?: 'local' | 'grid' | 'feed_in' | null
    fixed_price_chf?: string | null
    /**
     * Create-only, percentage-of-energy mode only: creates one flat band in
     * the same request. Ignored (and rejected) on update — bands are managed
     * from the tariff's own drawer once it exists.
     */
    initial_percentage?: string | null
    /**
     * Create-only, static `energy` tariff only: the tariff's bands, written
     * with it in one transaction (all or nothing). A 400 names the failing
     * band by its index: `{ initial_periods: [{}, { price_chf_per_kwh: [...] }] }`.
     * Sent for a percentage, fee or dynamic tariff, or on update, it is rejected.
     */
    initial_periods?: InitialTariffPeriodInput[]
    split_key?: 'equal' | 'weight'
    valid_from: string
    valid_to?: string | null
    notes?: string
    dynamic_source?: string | null
    minimum_price_chf_per_kwh?: string | null
    feed_in_pricing_mode?: 'floor' | 'statutory_premium'
    rmp_source?: string | null
    feed_in_role?: FeedInRole
    feed_in_settlement_confirmed?: boolean
}

/**
 * The VSE tariff types a dynamic price source can be fetched as. `integrated`
 * already combines `electricity` + `grid` — billing it beside a separate grid
 * fee or levy tariff double-counts, see `docs/specs/2026-09-dynamic-tariffs.md` §3.3.
 */
export type DynamicTariffType =
    | 'electricity' | 'grid' | 'metering' | 'national_fees' | 'regional_fees'
    | 'dso' | 'dso_complete' | 'integrated' | 'integrated_complete' | 'feed_in' | 'refund'

export type DynamicApiVersion = 'v1_0_5' | 'v2_0_0' | 'bfe_rmp' | 'bfe_market_price'

/** Whether a feed-in tariff pays the base remuneration or adds to it. */
export type FeedInRole = 'base' | 'add_on'

/** The technology column a BFE reference-market-price source reads. */
export type BfeRmpTechnology = 'pv' | 'wasserkraft' | 'windenergie' | 'biomasse'

export interface ApiDiagnostic {
    code: string
    params: Record<string, unknown>
}

/**
 * A shared price series, fetched from one operator endpoint. Global, not
 * scoped to any one ZEV — two communities on the same product share one
 * source and one fetch (ADR 0018).
 */
export interface DynamicTariffSource {
    id: string
    label: string
    url: string
    api_version: DynamicApiVersion
    tariff_type: DynamicTariffType
    tariff_name: string
    enabled: boolean
    last_fetch_status: 'pending' | 'ok' | 'failed'
    last_fetch_at: string | null
    last_success_at: string | null
    last_fetch_error: string
    last_fetch_diagnostics?: ApiDiagnostic[]
    /** Extent of the stored series; null before anything has been fetched. */
    covers_from: string | null
    covers_to: string | null
    /** Earliest range that a prior refresh could not fetch or store. */
    recovery_from?: string | null
    point_count: number
    linked_tariff_count: number
    linked_zev_count: number
    supports_backfill: boolean
    empty_on_not_found: boolean
    /** Leaf components this source's type already bundles (server-computed per API version). */
    aggregated_tariff_types: DynamicTariffType[]
    created_at: string
    updated_at: string
}

export interface DynamicTariffSourceInput {
    label: string
    url: string
    api_version: DynamicApiVersion
    tariff_type: DynamicTariffType
    tariff_name?: string
    enabled?: boolean
}

export interface DynamicSourceDiscovery {
    api_version: DynamicApiVersion
    version_detected: boolean
    components_discovered: boolean
    components: Array<{
        tariff_type: DynamicTariffType
        tariff_name: string
        aggregated_tariff_types: DynamicTariffType[]
    }>
}

export interface DynamicPricePoint {
    valid_from: string
    valid_to: string
    price_chf_per_kwh: string
}

export interface DynamicPriceHistory {
    source: string
    date_from: string
    date_to: string
    stats: {
        point_count: number
        minimum_chf_per_kwh: string | null
        maximum_chf_per_kwh: string | null
        average_chf_per_kwh: string | null
        negative_count: number
        gap_count: number
    }
    gaps: Array<{ from: string; to: string }>
    points: DynamicPricePoint[]
}

export interface DynamicSourceFetchResult {
    task_id: string
    correlation_id: string
    backfill: boolean
    queued_at: string
}

/**
 * `flat` prices every hour; `high`/`low` are the HT/NT pair a Swiss tariff
 * traditionally has and that the contract PDF and price chart name; `band` is
 * a tariff with three or more prices, whose bands the standard does not name.
 */
export type TariffPeriodType = 'flat' | 'high' | 'low' | 'band'

export interface TariffPeriod {
    id: string
    tariff: string
    period_type: TariffPeriodType
    /** Name for a `band`; blank falls back to its time window. */
    label?: string
    /** Required on a band of an energy tariff; null on a percentage tariff. */
    price_chf_per_kwh: string | null
    /** Required on a band of a percentage-of-energy tariff; null otherwise. */
    percentage?: string | null
    time_from?: string | null
    time_to?: string | null
    weekdays?: string
    /** Comma-separated month numbers 1-12; blank means every month. */
    months?: string
}

/** One version of a tariff, as returned nested inside a series. */
export interface TariffVersion extends Tariff {
    periods: TariffPeriod[]
}

/** An uncovered stretch between two versions. Both bounds inclusive. */
export interface TariffGap {
    start: string
    end: string
}

/**
 * Every tariff in a ZEV sharing a name, treated as versions of one tariff. The
 * identity fields are invariant across versions, so they live on the series.
 */
export interface TariffSeries {
    zev: string
    name: string
    category: Tariff['category']
    billing_mode: TariffBillingMode
    energy_type?: Tariff['energy_type']
    version_count: number
    /** `null` when today falls in a gap, or the tariff has been retired. */
    active_version_id: string | null
    gaps: TariffGap[]
    /** Newest first. */
    versions: TariffVersion[]
}

/** How the ZEV treats VAT; it decides whether a progression has a gross value. */
export type TariffProgressionVatMode = 'not_registered' | 'registered' | 'inclusive'
export type TariffProgressionEnergyType = 'grid' | 'local' | 'feed_in'
export type TariffProgressionIncompleteReason = 'dynamic_partial' | 'dynamic_no_data' | 'dynamic_base' | 'no_bands'

/** When a line applies: months, weekdays (0 = Monday) and windows (`from > to` wraps midnight). */
export interface TariffProgressionRule {
    months: number[]
    weekdays: number[]
    windows: Array<{ from: string, to: string }>
}

export interface TariffProgressionComponent {
    tariff_id: string
    name: string
    billing_mode: 'energy' | 'percentage_of_energy'
    /** Null for a dynamic tariff, which has no bands. */
    band_period_id: string | null
    net: string
    gross: string | null
    /** A dynamic tariff: a duration-weighted mean of the fetched prices in this slot. */
    dynamic: boolean
    /** Share of the slot's hours with a fetched price (0 to 1), on a dynamic component. */
    coverage: string | null
    /** Only on a percentage-of-energy component. */
    percentage: string | null
    base_net: string | null
}

export interface TariffProgressionSubtotal {
    category: Tariff['category']
    net: string
    gross: string | null
    components: TariffProgressionComponent[]
}

export interface TariffProgressionSlot {
    line: string
    net: string
    /** Null in not_registered mode. Registered feed-in has the same gross and net price. */
    gross: string | null
    categories: TariffProgressionSubtotal[]
}

export interface TariffProgressionInterval {
    from: string
    to: string
    vat_rate: string | null
    /** Categories with nothing in force: the total is understated. */
    missing_categories: Array<Tariff['category']>
    incomplete: Array<{ tariff_id: string, name: string, reason: TariffProgressionIncompleteReason }>
    /** Empty when nothing priceable is in force. */
    slots: TariffProgressionSlot[]
}

export interface TariffProgressionFixedFee {
    name: string
    category: Tariff['category']
    billing_mode: TariffBillingMode
    unit: 'month' | 'year'
    scope: 'participant' | 'metering_point' | 'community'
    split_key: 'equal' | 'weight' | null
    versions: Array<{
        tariff_id: string
        valid_from: string
        valid_to: string | null
        amount_net: string
        amount_gross: string | null
        vat_rate: string | null
    }>
}

/** `GET /tariffs/tariffs/progression/`: the combined per-kWh price over time. */
export interface TariffProgression {
    zev: string
    energy_type: TariffProgressionEnergyType
    vat_mode: TariffProgressionVatMode
    from: string
    to: string
    expected_categories: Array<Tariff['category']>
    lines: Array<{ key: string, rules: TariffProgressionRule[] }>
    intervals: TariffProgressionInterval[]
    fixed_fees: TariffProgressionFixedFee[]
}

/**
 * Body for new-version / duplicate. Prices are optional: omitting them copies
 * the source version's, which is what a pure validity shift wants.
 */
export interface TariffVersionInput {
    valid_from: string
    /** Set the BFE market price when switching a feed-in tariff to the premium. */
    dynamic_source?: string
    fixed_price_chf?: string | null
    minimum_price_chf_per_kwh?: string | null
    /** Omitted mode, reference source and role are copied from the source version. */
    feed_in_pricing_mode?: 'floor' | 'statutory_premium'
    rmp_source?: string | null
    feed_in_role?: FeedInRole
    feed_in_settlement_confirmed?: boolean
    periods?: Array<Omit<TariffPeriodInput, 'tariff'>>
}

export interface TariffPeriodInput extends InitialTariffPeriodInput {
    tariff: string
}

/** A band sent along with a new tariff: a `TariffPeriodInput` without the tariff it will belong to. */
export interface InitialTariffPeriodInput {
    period_type: TariffPeriodType
    label?: string
    price_chf_per_kwh?: string | null
    percentage?: string | null
    time_from?: string | null
    time_to?: string | null
    weekdays?: string
    months?: string
}

export interface GridOperator {
    id: number
    name: string
    uid: string
    website: string
    /** ElCom's registered address for this operator's machine-readable tariffs. A suggestion — fetch it before saving it as tariff_source_url. */
    tariff_url: string
    /** Whether tariff_url looks like the tariff file itself rather than a page about it. */
    tariff_url_is_direct: boolean
}

export interface GridOperatorList {
    source: string
    cube: string
    licence: string
    period: string
    fetched_on: string
    operators: GridOperator[]
}

export interface GridOperatorSuggestion {
    operators: GridOperator[]
}

export type InvoicePdfStatus = 'none' | 'pending' | 'ready' | 'failed'

/** One open reading-correction flag on an invoice (invoice-lifecycle spec §4.6).
 * `import_log` is the source import (SDAT-CH or CSV); null when the flag came from an
 * import deletion (whose logs are gone) — `evidence` always keeps the
 * delivery, filename or batch identity. */
export interface InvoiceReadingImpact {
    id: string
    import_log: string | null
    evidence: {
        source: 'sdat-import' | 'csv-import' | 'import-deletion' | 'csv-reanchor'
        filename?: string
        delivery_id?: string
        creation?: string
        change_count?: number
        kinds?: string[]
        day_from?: string
        day_to?: string
        deleted_batches?: string[]
        changed_readings?: number
        deleted_readings?: number
        [key: string]: unknown
    }
    created_at: string
    resolution: '' | 'regenerated' | 'cancelled'
    resolved_at: string | null
}

/** An invoice action the server offers the caller (`allowed_actions`); write endpoints recheck. */
export type InvoiceAction =
    | 'approve' | 'mark_sent' | 'send_email' | 'mark_paid' | 'record_payment' | 'correct' | 'adjust' | 'delete'

export interface InvoicePaymentError {
    code: 'payment_address' | 'invalid_payment_reference' | 'invalid_payment_data' | 'regenerate_invoice'
    role?: 'creditor' | 'debtor'
    field?: 'name' | 'street' | 'postal_code' | 'city'
    limit?: number | null
}

export interface BatchApprovalResult {
    approved: number
    blocked?: ({ invoice_number: string; reason: string } & Partial<InvoicePaymentError>)[]
}

export interface Invoice {
    id: string
    participant_anonymized_at?: string | null
    /** Server modification time, including payment changes, at microsecond precision. */
    updated_at?: string
    invoice_number: string
    zev: string
    zev_name: string
    participant: string
    participant_name: string
    period_start: string
    period_end: string
    due_date?: string | null
    payment_iban?: string
    payment_reference?: string
    reference_type?: 'NON' | 'QRR' | 'SCOR'
    subtotal_chf?: string
    vat_rate?: string
    vat_base_chf?: string | null
    vat_chf?: string
    /** 5-Rappen rounding inside `total_chf` (ZEV setting); `"0.00"` when the ZEV does not round. */
    rounding_chf?: string
    total_chf: string
    /** Credit notes set against this invoice at generation (#388); frozen as issued. */
    credit_applied_chf?: string
    /** 5-Rappen rounding of the amount due after credit. */
    due_rounding_chf?: string
    /** `max(total - credit applied, 0)` for an invoice that collects money; the total otherwise. */
    amount_due_chf?: string
    total_local_kwh?: string
    total_grid_kwh?: string
    total_feed_in_kwh?: string
    total_local_sold_kwh?: string
    local_sale_chf?: string
    /** What the locally sold kWh would have earned as feed-in; null when it could not be priced or on older invoices. */
    local_sale_feed_in_chf?: string | null
    status: string
    sent_at?: string | null
    /** Stamped on approval and never cleared: an issued invoice is never deleted (ADR 0037). */
    approved_at?: string | null
    /** Sum of the recorded payments. */
    paid_chf?: string
    /** What is still owed; `0.00` for a cancelled invoice. */
    outstanding_chf?: string
    /** Detail reads for the ZEV's managers and viewers; null for a participant. */
    payments?: Payment[] | null
    /** Credit notes issued for this invoice (#388); the participant sees them too. */
    credits?: Credit[]
    /** Credit notes used by this invoice, released ones included (detail only; the participant sees them too). */
    credit_applications?: InvoiceCreditApplication[]
    /** Cancelled invoices for the same participant and period this one took the place of, newest first (detail and period overview). */
    replaces?: InvoiceRef[]
    /** For a cancelled invoice: the newest invoice issued after it for the same participant and period. */
    replaced_by?: InvoiceRef | null
    pdf_url?: string | null
    /**
     * Where the document is, as distinct from the invoice's own `status`.
     *
     * `pdf_url` says whether one exists; this says whether one is coming. A
     * queued render and a failed one both leave `pdf_url` null.
     */
    pdf_status?: InvoicePdfStatus
    /** Status of the newest email attempt; present on list and detail. */
    last_email_status?: 'pending' | 'sent' | 'failed' | null
    items?: InvoiceItem[]
    email_logs?: EmailLog[]
    /** Detail reads only; never carries the secret (see InvoiceAccessLink). */
    access_link?: InvoiceAccessLink | null
    /** Id of the newest email attempt (list serializer annotation).
     * The retry endpoint is log-scoped, so the email-delivery tab needs the
     * log id to offer an inline retry off the list payload. */
    last_email_log_id?: string | null
    /** True while an open reading correction taints this invoice (list and detail). */
    needs_data_review?: boolean
    /** Number of open reading corrections (list and detail). */
    open_data_impact_count?: number
    /** Source evidence for callers with ZEV view access; empty without it (detail only). */
    data_impacts?: InvoiceReadingImpact[]
    /** The actions offered to the caller now (list and detail). */
    allowed_actions: InvoiceAction[]
}

export type CreditKind = 'reversal' | 'adjustment'

/** Recalculated totals without a stored invoice or reserved number. */
export type InvoiceCalculation = Required<Pick<Invoice,
    'total_chf' | 'total_local_kwh' | 'total_grid_kwh' | 'total_feed_in_kwh'
>>

/** Another invoice, by id and number only. */
export interface InvoiceRef {
    id: string
    invoice_number: string
}

/** The part of a credit note set against an invoice, seen from the invoice (#388). */
export interface InvoiceCreditApplication {
    id: string
    credit: string
    credit_number: string
    /** The invoice the credit note was issued for; null for a credit without one. */
    credit_source_invoice: string | null
    credit_source_invoice_number: string | null
    amount_chf: string
    /** Set once the invoice was cancelled and the credit freed again. */
    released_at: string | null
}

/** The part of a credit note set against an invoice, seen from the credit. */
export interface CreditApplication {
    id: string
    invoice: string
    invoice_number: string
    amount_chf: string
    released_at: string | null
}

export type CreditStatus = 'open' | 'used' | 'refunded'

/** A credit note (#388): money owed back for an invoice. */
export interface Credit {
    id: string
    credit_number: string
    zev: string
    participant: string
    participant_name: string
    kind: CreditKind
    source_invoice: string | null
    source_invoice_number: string | null
    reason: string
    /** Gross. */
    amount_chf: string
    vat_mode: 'not_registered' | 'registered' | 'inclusive'
    vat_rate: string
    vat_chf: string
    embedded_vat_chf: string | null
    /** 5-Rappen rounding inside `amount_chf`. */
    rounding_chf: string
    /** Amount less the active applications and what was refunded. */
    remaining_chf: string
    refunded_chf: string
    refunded_on: string | null
    refund_note: string
    /** `open` while money remains, then `used` (set against invoices) or `refunded`. */
    status: CreditStatus
    applications: CreditApplication[]
    pdf_url: string | null
    pdf_status: InvoicePdfStatus
    created_by_name: string | null
    created_at: string
    /** `refund` while the caller may pay out what remains. */
    allowed_actions: 'refund'[]
}

/** Answer of `POST invoices/{id}/correct/`. */
export interface CorrectInvoiceResponse {
    invoice: Invoice
    /** `null` when reversing an invoice settled by credit alone: nothing was paid, so nothing is credited. */
    credit: Credit | null
}

/** Money received for an invoice (#388). */
export interface Payment {
    id: string
    invoice: string
    amount_chf: string
    paid_on: string
    note: string
    source: 'manual' | 'mark_paid' | 'backfill'
    created_by_name: string | null
    created_at: string
}

/**
 * State of the QR link printed on one invoice.
 *
 * The `prefix` identifies the token but cannot open anything on its own — the
 * secret stays on the printed document — so this is safe to render.
 */
export interface InvoiceAccessLink {
    prefix: string
    created_at: string
    /** Stamped at most hourly, so it answers "opened at all?", not "how often". */
    last_used_at: string | null
}

/** Per-row generation eligibility for a viewed billing period: `eligible`
 * offers Generate, `blocked` links to the locking invoice, `covered` links
 * to the first invoice that already settles the period. */
export interface GenerationEligibility {
    state: 'eligible' | 'covered' | 'blocked'
    invoice_id: string | null
    invoice_number: string | null
}

export interface InvoicePeriodParticipantRow {
    participant_id: string
    participant_name: string
    participant_email?: string
    /** Whom the row bills (#761): an organisation or a person. */
    participant_kind: PartyKind
    /** Second name line, e.g. the other member of a joint household; '' when none. */
    participant_name_addition: string
    /** The participation's dates: a move in or out can fall inside the period. */
    participant_valid_from: string
    participant_valid_to: string | null
    /** The party behind the participation; one party can have several rows. */
    party_id: string
    /** Locations (else IDs) of the meters assigned during the period. */
    metering_point_labels: string[]
    invoice: Invoice | null
    /** Available for missing, draft or cancelled invoices of period members. */
    generation_eligibility: GenerationEligibility | null
    metering_data_complete: boolean
    metering_points_total: number
    metering_points_with_data: number
    missing_meter_ids: string[]
    missing_meter_details?: Array<{
        meter_id: string
        missing_days: number
    }>
}

export interface InvoicePeriodOverview {
    zev_id: string
    zev_name: string
    billing_interval: 'monthly' | 'quarterly' | 'semi_annual' | 'annual'
    period_start: string
    period_end: string
    rows: InvoicePeriodParticipantRow[]
}

/** The groups an invoice's lines fall under: the four tariff categories, plus the one-off charges (#924). */
export type InvoiceItemCategory = 'energy' | 'grid_fees' | 'levies' | 'metering' | 'other'

export interface InvoiceItem {
    id: string
    item_type: string
    tariff_category: InvoiceItemCategory
    description: string
    quantity_kwh: string
    unit: string
    unit_price_chf: string
    total_chf: string
    sort_order: number
}

export interface EmailLog {
    payment_error?: InvoicePaymentError | null
    id: string
    invoice: string
    recipient: string
    subject: string
    status: 'pending' | 'sent' | 'failed'
    error_message?: string
    sent_at?: string | null
    created_at: string
}

// ---------------------------------------------------------------------------
// Readiness / attention (nav-regroup phase 2)
// ---------------------------------------------------------------------------

export type ReadinessStepKey =
    | 'metering'
    | 'assignments'
    | 'tariffs'
    | 'data_corrections'
    | 'generated'
    | 'generation_conflicts'
    | 'charges'
    | 'approved'
    | 'sent'
    | 'paid'

export type ReadinessStepStatus = 'ok' | 'warn' | 'todo' | 'done'

export type ReadinessNextAction =
    | 'fix_metering'
    | 'fix_assignments'
    | 'fix_tariffs'
    | 'review_data_corrections'
    | 'generate'
    | 'review_generation_conflicts'
    | 'approve'
    | 'send'
    | 'track_payments'
    | 'none'

export interface ReadinessStepMeterGap {
    meter_id: string
    missing_days: number
    from: string
    to: string
}

export interface ReadinessStepDetailData {
    /** Drafts with invalid payment addresses. */
    missing_payment_addresses?: number
    /** null means the period has no assigned issuer; omitted when the issuer address is complete. */
    missing_issuer_address?: string | null
    missing_recipient_addresses?: string[]
    more_recipient_addresses?: number
    /** Drafts requiring new payment details. */
    drafts_to_regenerate?: number
    /** metering warn: days missing across the affected points. */
    missing_days?: number
    /** metering warn: affected meters (first three). */
    meters?: ReadinessStepMeterGap[]
    /** metering warn: how many further meters were cut off. */
    more_meters?: number
    /** assignments warn. */
    unassigned_readings?: number
    unassigned_days?: number
    /** tariffs warn: uncovered stretches (first four). */
    ranges?: Array<{ from: string; to: string }>
    more_ranges?: number
    price_issues?: Array<'tariff_missing' | 'dynamic_price_gap' | 'quarterly_rmp_missing' | 'bfe_publication_pending'
        | 'premium_reading_resolution' | 'premium_settlement_required'>
    premium_overlap?: { tariff_name: string; other_name: string; overlap_from: string }
    missing_feed_in_bands?: string
    /** generated todo. */
    missing?: number
    missing_participants?: string[]
    more_missing?: number
    /** generation_conflicts warn: participants blocked by overlapping invoices. */
    conflict_count?: number
    conflicts?: ReadinessConflict[]
    more_conflicts?: number
    /** data_corrections warn: invoices tainted by corrected metering data. */
    correction_count?: number
    corrections?: ReadinessDataCorrection[]
    more_corrections?: number
    /** paid todo: active invoices not yet paid. */
    unpaid?: number
    /** charges todo: drafts with outdated charge lines. */
    stale_drafts?: number
    /** charges warn: charges nobody can be billed for (first three descriptions). */
    unbilled_charges?: string[]
    more_unbilled?: number
}

/** One participant blocked by overlapping invoices. */
export interface ReadinessConflict {
    participant_id: string
    participant_name: string
    invoices: ReadinessConflictInvoice[]
}

export interface ReadinessConflictInvoice {
    id: string
    number: string
    status: string
    start: string
    end: string
}

/** One invoice tainted by a committed reading correction. */
export interface ReadinessDataCorrection {
    invoice_id: string
    invoice_number: string
    participant_name: string
    status: string
    /** Source delivery identity (empty for deletion-sourced flags). */
    delivery_id: string
    flagged_at: string
    correction_count: number
}

export interface ReadinessStep {
    key: ReadinessStepKey
    status: ReadinessStepStatus
    /** Invoices / readings / days affected. Data steps count affected points
     * (metering) or readings (assignments); generated counts participants
     * that have an invoice against `total` eligible ones; workflow steps
     * count invoices waiting at that step against `total` active ones. */
    count: number
    /** Denominator: eligible participants (generated) or active invoices. */
    total?: number
    /** Unresolved (not retried-to-success) email failures for the period. */
    failed?: number | null
    /** English API fallback — never rendered by the UI. */
    detail?: string | null
    /** Structured fields the UI localizes from (spec §7). */
    detail_data?: ReadinessStepDetailData
    /** Route to the page holding the step's action; absent while a
     * downstream step merely waits on an upstream one. */
    link?: string | null
}

export interface ReadinessSetupBlock {
    participants: number
    metering_points: number
    tariffs: number
    settings_complete: boolean
    /** False when participants/meters exist but no active participant holds a
     * current-or-future assignment (or when master data is empty). */
    complete: boolean
    reason: 'no_master_data' | 'no_billable_assignment' | null
    /** Assignment management destination, present when `complete` is false. */
    assignment_link: string | null
    /** Blank IBAN is advisory: reported here without failing `complete`. */
    billing_settings_complete: boolean
    billing_settings_link: string | null
    /** Advisory too: without an issuer today, or with its address incomplete,
     * invoices carry no QR bill. */
    issuer_complete: boolean
    issuer_missing: 'issuer' | 'address' | null
    issuer_link: string | null
}

export interface ReadinessResponse {
    zev_id: string
    period: {
        start: string
        end: string
        interval: 'monthly' | 'quarterly' | 'semi_annual' | 'annual'
    } | null
    steps: ReadinessStep[]
    next_action: ReadinessNextAction
    /** Included with the cockpit summary, even when it selects an open period. */
    setup?: ReadinessSetupBlock | null
    /** Master data exists but no billing period has ended yet. */
    awaiting_first_period?: boolean
    /** No ended period has open work; `period` is the most recent ended one
     * (its steps may still show trailing items like unpaid invoices). */
    caught_up?: boolean
}

/** One entry of the `periods=all` readiness list: like ReadinessResponse
 * without the top-level `zev_id` (it lives on the envelope), but the period
 * carries calendar-versus-invoice provenance — historical entries only keep
 * the configured interval when their exact dates align to it. */
export interface ReadinessPeriod {
    period: {
        start: string
        end: string
        interval: string | null
        source: 'calendar' | 'invoice'
        /** False while the period is still collecting data. */
        ended: boolean
    }
    steps: ReadinessStep[]
    next_action: ReadinessNextAction
    caught_up?: boolean
    setup?: ReadinessSetupBlock | null
}

/**
 * Cross-period attention items only (nav-regroup phase 2, spec §7): the types
 * the readiness cockpit cannot show as steps. Overview groups them by period
 * or into community notices; tariff/metering/assignment gaps and setup state are readiness
 * concerns and are not emitted here.
 */
export type AttentionItemType = 'email_failed' | 'invoice_overdue' | 'participant_validity'

export interface AttentionItem {
    /** UUID for concrete records; type-prefixed for aggregate items. */
    id: string
    type: AttentionItemType
    /** English fallback for API-only consumers; the UI localizes from the
     * structured fields below and never renders this. */
    label: string
    /** Period the item refers to, when item-scoped (interval echoes the ZEV's). */
    period?: { start: string; end: string; interval?: string } | null
    /** Invoice reference for invoice-scoped items. */
    invoice_id?: string | null
    /** In-app route to the page that resolves the item. */
    link: string
    // Structured fields the frontend localizes from:
    invoice_number?: string
    recipient?: string
    due_date?: string | null
    participant_id?: string
    participant_name?: string
    valid_to?: string
    expired?: boolean
}

export type AuditActionCategory =
    | 'auth'
    | 'governance'
    | 'participant'
    | 'metering'
    | 'tariff'
    | 'invoice'
    | 'import'
    | 'template'
    | 'system'

export type AuditEventStatus = 'started' | 'queued' | 'success' | 'failed' | 'denied'

export interface AuditEvent {
    id: string
    created_at: string
    actor_user: number | null
    actor_role_snapshot: string
    actor_display: string
    zev: string | null
    action_category: AuditActionCategory
    action_type: string
    target_type: string
    target_id: string
    target_display: string
    status: AuditEventStatus
    request_id: string | null
    correlation_id: string | null
    source: 'api' | 'api_key' | 'invoice_link' | 'onboarding_link' | 'celery' | 'system' | 'management_command' | 'mcp'
    ip_address: string | null
    user_agent: string
    summary: string
    reason: string
    changes_json: Record<string, unknown>
    metadata_json: Record<string, unknown>
}

export interface AuditEventFilters {
    page?: number
    actor_user?: number
    zev?: string
    action_category?: AuditActionCategory
    action_type?: string
    target_type?: string
    target_id?: string
    status?: AuditEventStatus
    date_from?: string
    date_to?: string
    q?: string
}

export interface AuditFilterOption {
    id: string
    name: string
}

export interface AuditActorOption {
    id: number
    username: string
}

export interface AuditFilterOptions {
    zevs: AuditFilterOption[]
    actors: AuditActorOption[]
}

export interface PaginatedResponse<T> {
    count: number
    next: string | null
    previous: string | null
    results: T[]
}

/** Zone offset-less import timestamps are read in (ADR 0026). */
export type ImportTimestampTimezone = 'Europe/Zurich' | 'UTC'

export interface ImportLog {
    id: string
    batch_id?: string
    zev?: string
    zev_name?: string | null
    imported_by?: number | null
    imported_by_display?: string | null
    filename: string
    rows_total?: number
    rows_imported: number
    rows_overwritten: number
    rows_skipped: number
    source: string
    errors?: Array<{ row: number | null; error: string; meter_id?: string | null }>
    warnings?: Array<{ row?: number | null; warning: string }>
    /** '' for batches imported before ADR 0026 (offset-less values read as UTC). */
    timestamp_timezone?: ImportTimestampTimezone | ''
    created_at: string
    /** Machine-readable SDAT-CH outcome; blank for CSV/manual imports. */
    result_status?: '' | SdatResultStatus
    /** Typed SDAT-CH observation accounting (created/overwritten/held/promoted/duplicate/stale/excluded/rejected, ...). */
    result_counts?: SdatResultCounts
    /** Structured SDAT-CH issues with stable codes; no prose parsing needed. */
    issues?: SdatIssue[]
    /** Committed billable-slot changes for invoice-impact consumers. Empty unless the import committed writes. */
    reading_changes?: SdatReadingChange[]
    /** SDAT-CH delivery identity (delivery vs block identity, creation, reason, sender/receiver). */
    source_delivery?: SdatDelivery
    /** False when the import replaced prior billable or held values and is protected from deletion. */
    deletable?: boolean
    /** Stable protection code when `deletable` is false; null when deletable. */
    deletion_protection_code?: 'overwrite_import_protected' | 'quarantine_replace_protected' | null
}

/** Machine-readable outcome of an SDAT-CH file import. */
export type SdatResultStatus = 'accepted' | 'held' | 'unchanged' | 'rejected'

export interface SdatResultCounts {
    created: number
    overwritten: number
    held: number
    promoted: number
    duplicate: number
    /** Original deliveries skipped because a reading already exists. Absent on older logs. */
    original_existing?: number
    stale: number
    excluded: number
    rejected: number
    /** Existing quarantine rows updated (replacement protection evidence). */
    quarantine_overwritten: number
    reading_changes_truncated?: boolean
    [key: string]: number | boolean | undefined
}

export interface SdatIssue {
    /** Optional diagnostic subtype; older logs retain the general issue code. */
    detail_code?: string
    code: string
    severity: 'error' | 'info'
    message: string
    meter_id?: string | null
    block_id?: string | null
    [key: string]: unknown
}

export interface SdatReadingChange {
    metering_point: string
    meter_id: string
    timestamp: string
    direction: 'in' | 'out'
    /** availability = slot created, value = energy or resolution changed, metadata = provenance-only refresh. */
    kind: 'availability' | 'value' | 'metadata'
    old_energy: string | null
    new_energy: string
    old_resolution?: string
    new_resolution?: string
    promoted: boolean
    source_document_id: string
}

export interface SdatDelivery {
    delivery_id: string
    creation: string
    status: string
    reason: string
    sender_id: string
    sender_role: string
    receiver_id: string
    receiver_role: string
}

export interface ImportDeletionResult {
    deleted_logs: number
    deleted_readings: number
    /** Held (quarantine) readings removed alongside the billable ones. */
    deleted_quarantined_readings?: number
    /** True when the audit slot evidence was capped. */
    deleted_slots_truncated?: boolean
    mode?: 'all' | 'period'
    timezone?: 'Europe/Zurich'
}

export interface ImportPreviewRow {
    row: number
    meter_id: string | null
    metering_point_exists: boolean
    meter_type?: string | null
    timestamp?: string | null
    energy?: string | null
    existing_data?: boolean
    /** Reading directions this row would import ('in' / 'out'). */
    directions?: string[]
    interval_minutes?: number
    values_count?: number
}

/** Import settings the backend suggests from a CSV/Excel file's content. */
export interface CsvDetectResult {
    /** False when the file cannot be mapped without manual settings. */
    detected: boolean
    /** Settings that need manual input, including a known unsupported interval. */
    undetected: string[]
    unsupported_interval_minutes?: number
    settings: {
        has_header: boolean
        delimiter: string
        format_profile: 'standard' | 'daily_15min'
        timestamp_format: string
        timestamp_timezone: ImportTimestampTimezone
        interval_minutes: number | null
        values_count: number
        column_map: {
            meter_id: string | null
            timestamp: string | null
            energy_kwh: string | null
            direction: string | null
            energy_start: string | null
        }
    }
}

export interface ImportPreviewResult {
    rows_total: number
    preview_rows: ImportPreviewRow[]
    summary: {
        existing_metering_points: number
        missing_metering_points: number
        rows_previewed: number
        rows_skipped_existing: number
        readings_existing: number
    }
    missing_meter_ids: string[]
    errors: Array<{ row: number | null; error: string }>
    timestamp_timezone: ImportTimestampTimezone
    /** Zero-energy rows at a time that does not exist in Swiss time (DST start); skipped, not errors. */
    rows_skipped_dst_gap: number
}

export interface ChartDataPoint {
    bucket: string
    in_kwh: number
    out_kwh: number
}

export interface RawMeteringReading {
    timestamp: string
    direction: 'in' | 'out'
    energy_kwh: number
    resolution: string
    import_source: string
    /** SDAT-CH Condition: '' = unflagged, '56' = estimated. */
    condition: string
}

/** A held (quarantined) observation, excluded from accepted-energy totals. */
export interface HeldMeteringReading {
    id: string
    metering_point: string
    meter_id: string
    timestamp: string
    direction: 'in' | 'out'
    energy_kwh: string
    resolution: string
    /** SDAT-CH Condition: '21' = temporary, '56' = estimated, '' = unflagged. */
    condition: string
    business_reason: string
    import_source: string
    import_batch: string | null
    source_document_id: string
    source_delivery_id: string
    source_creation: string | null
    source_product: string
    source_unit: string
    source_meter_id: string
    created_at: string
    /** Current accepted energy for that interval; null when none exists. */
    accepted_energy_kwh: string | null
}

export interface HeldMeteringPage extends PaginatedResponse<HeldMeteringReading> {
    page_size: number
}

export interface RawMeteringDailyRow {
    date: string
    in_kwh: number
    out_kwh: number
    readings_count: number
}

export interface DashboardStats {
    zevs: {
        total: number
    }
    participants: {
        total: number
    }
    invoices: {
        draft: number
        approved: number
        sent: number
        paid: number
        cancelled: number
        total_revenue: number
    }
    emails: {
        total: number
        sent: number
        failed: number
        pending: number
    }
    recent_invoices: Array<{
        invoice_number: string
        participant_name: string
        zev_name: string
        total_chf: number
        status: string
        created_at: string
    }>
}

export interface TemplateField {
    variable: string
    description_key: string
    /** Example value resolved from the backend sample context, when one exists. */
    example: string | null
}

export interface TemplateFieldGroup {
    group_key: string
    group_title_key: string | null
    fields: TemplateField[]
}

export interface PdfTemplateResponse {
    template_name: string
    content: string
    is_customized: boolean
    is_stale?: boolean
    detail?: string
    fields: TemplateFieldGroup[]
}

/** Template mutations return the saved state; the field catalog remains unchanged. */
export type PdfTemplateMutationResponse = Omit<PdfTemplateResponse, 'fields'> & { detail: string }

export interface EmailTemplateResponse {
    template_key: string
    subject: string
    body: string
    is_customized: boolean
    detail?: string
    fields: TemplateFieldGroup[]
}

export type EmailTemplateMutationResponse = Omit<EmailTemplateResponse, 'fields'> & { detail: string }

export interface ZevOwnerDashboardSummary {
    summary_kind: 'zev'
    bucket: 'day' | 'hour' | 'month'
    selected_participant_id?: string | null
    selected_participant_name?: string | null
    totals: {
        produced_kwh: number
        consumed_kwh: number
        imported_kwh: number
        exported_kwh: number
    }
    zev_totals: {
        produced_kwh: number
        consumed_kwh: number
        imported_kwh: number
        exported_kwh: number
    }
    timeline: Array<{
        bucket: string
        produced_kwh: number
        consumed_kwh: number
        imported_kwh: number
        exported_kwh: number
    }>
    participant_stats: Array<{
        participant_id: string
        participant_name: string
        total_consumed_kwh: number
        total_produced_kwh: number
        from_zev_kwh: number
        from_grid_kwh: number
        /** Personally holds a metering point with generation behind it for at least one reading in the window: no self-sufficiency rate is shown for this participant. */
        has_behind_meter_generation: boolean
        /** The participant's own-system figures for the window; null without a source or while the feature is off. */
        gross_energy?: GrossEnergy | null
    }>
    /** The selected participant's own-system figures, with a timeline. */
    selected_gross_energy: GrossEnergy | null
    /** The signed-in manager's own figures as a participant of this ZEV (with a timeline), whoever is selected. */
    own_gross_energy: GrossEnergy | null
    /** Any metering point with readings in this window is flagged (has generation behind it). */
    zev_has_behind_meter_generation: boolean
}

export interface ParticipantDashboardSummary {
    summary_kind: 'participant'
    bucket: 'day' | 'hour' | 'month'
    totals: {
        consumed_from_zev_kwh: number
        imported_from_grid_kwh: number
        total_consumed_kwh: number
    }
    timeline: Array<{
        bucket: string
        consumed_from_zev_kwh: number
        imported_from_grid_kwh: number
        total_consumed_kwh: number
    }>
    zev_totals: {
        produced_kwh: number
        consumed_kwh: number
        imported_kwh: number
        exported_kwh: number
    }
    zev_participant_stats: Array<{
        participant_id: string
        participant_name: string
        total_consumed_kwh: number
        total_produced_kwh: number
        from_zev_kwh: number
        from_grid_kwh: number
        has_behind_meter_generation: boolean
    }>
    current_participant_id: string | null
    /** The signed-in participant's own-system figures, with a timeline; null without a source or while the feature is off. */
    gross_energy: GrossEnergy | null
    /** The current participant is net-metered (personally holds a flagged meter) in this window. */
    has_behind_meter_generation: boolean
    /** Any metering point with readings in this window is flagged. */
    zev_has_behind_meter_generation: boolean
}

export type MeteringDashboardSummary = ZevOwnerDashboardSummary | ParticipantDashboardSummary

/** A ZEV's energy balance over a period, with the two rates derived from it. Rates are percentages (one decimal), null when undefined. */
export interface AnnualReportBalance {
    produced_kwh: number
    consumed_kwh: number
    imported_kwh: number
    exported_kwh: number
    self_consumed_kwh: number
    self_consumption_rate: number | null
    self_sufficiency_rate: number | null
}

export interface AnnualReportMonth extends AnnualReportBalance {
    /** Calendar month, 1–12. */
    month: number
    previous_self_consumption_rate: number | null
    previous_self_sufficiency_rate: number | null
}

/** Same shape and strings as the annual statement's savings box. */
export interface AnnualReportSavings {
    local_kwh: string
    local_chf: string
    local_rp: string
    grid_rp: string
    hypothetical_chf: string
    saved_chf: string
}

/**
 * What a producer's local sales earned over feeding the grid, summed from the
 * engine's per-invoice figures. Signed: a ZEV price below the feed-in tariff
 * gives a negative `uplift_chf`.
 */
export interface AnnualReportUplift {
    local_sold_kwh: string
    local_chf: string
    local_rp: string
    feed_in_chf: string
    feed_in_rp: string
    uplift_chf: string
}

export interface AnnualReportParticipant {
    participant_id: string
    participant_name: string
    consumed_kwh: number
    produced_kwh: number
    from_zev_kwh: number
    from_grid_kwh: number
    self_sufficiency_rate: number | null
    /** Personally holds a metering point with generation behind it for at least one reading in the year: `self_sufficiency_rate` is null. */
    has_behind_meter_generation: boolean
    /** The participant's own-system figures for the year (no timeline); null without a source or while the feature is off. */
    gross_energy: GrossEnergy | null
    savings: AnnualReportSavings | null
    /** Null for a non-producer, or when the feed-in comparison is unknown for any invoice of the year. */
    uplift: AnnualReportUplift | null
}

export interface AnnualReport {
    zev_id: string
    year: number
    has_data: boolean
    /** Any metering point with generation behind it had readings in the year. */
    has_behind_meter_generation: boolean
    totals: AnnualReportBalance
    previous_totals: AnnualReportBalance | null
    /** Always twelve entries, January first. */
    months: AnnualReportMonth[]
    participants: AnnualReportParticipant[]
    savings_total_chf: string | null
    uplift_total_chf: string | null
}

/** Analytics uses consumption plus recorded exports for the community view. */
export type AnalysisScope = 'zev' | 'participant'

export type AnalysisRow = {
    bucket_start: string
    participant_id: string | null
    total_kwh: number
} & (
    | { direction: 'in'; local_kwh: number; grid_kwh: number }
    | { direction: 'out'; feed_in_kwh: number }
)

export interface AnalysisSeries {
    meta: {
        zev: string
        scope: AnalysisScope
        group_by: AnalysisScope
        from: string
        to: string
        granularity: 'hour' | 'day'
    }
    results: AnalysisRow[]
}

export interface HourlyProfileEntry {
    hour: number
    from_zev_kwh: number
    from_grid_kwh: number
    /** Average consumption of this hour as the participant's own system reports it (not the meter); absent without usable data. */
    own_system_consumption_kwh?: number
}

export interface HourlyProfileResponse {
    hourly_profile: HourlyProfileEntry[] | null
}

export interface FeasibilityParticipantInput {
    name: string
    annual_production_kwh?: string
    annual_consumption_kwh?: string
}

export interface FeasibilityInput {
    annual_production_kwh: string
    annual_consumption_kwh: string
    self_consumption_rate: string
    retail_price_chf_per_kwh?: string
    feed_in_price_chf_per_kwh?: string
    internal_energy_price_chf_per_kwh?: string
    annual_opex_chf?: string
    capex_chf?: string
    horizon_years?: number
    discount_rate?: string
    /** Listed production and consumption must each fit within the community totals. */
    participants?: FeasibilityParticipantInput[]
}

export interface FeasibilitySensitivityPoint {
    self_consumption_rate: string
    annual_net_benefit_chf: string
}

export interface FeasibilityPriceSensitivityPoint {
    internal_price_pct_of_retail: string
    internal_price_chf_per_kwh: string
    producer_gain_chf: string
    consumer_savings_chf: string
}

export interface FeasibilityFairPriceRange {
    low_chf_per_kwh: string
    high_chf_per_kwh: string
}

export interface FeasibilityParticipantResult {
    name: string
    annual_production_kwh: string
    annual_consumption_kwh: string
    self_consumed_from_own_production_kwh: string
    exported_kwh: string
    from_local_pool_kwh: string
    from_grid_kwh: string
    producer_gain_chf: string
    consumer_savings_chf: string
    net_benefit_chf: string
}

export interface FeasibilityResult {
    self_consumed_kwh: string
    grid_import_kwh: string
    grid_export_kwh: string
    autarky_rate: string
    baseline_consumer_cost_chf: string
    baseline_producer_revenue_chf: string
    vzev_consumer_cost_chf: string
    vzev_producer_revenue_chf: string
    consumer_savings_chf: string
    producer_gain_chf: string
    annual_gross_benefit_chf: string
    annual_net_benefit_chf: string
    payback_years: string | null
    roi: string | null
    npv_chf: string
    cashflow_by_year: string[]
    sensitivity: FeasibilitySensitivityPoint[]
    break_even_self_consumption_rate: string | null
    price_sensitivity: FeasibilityPriceSensitivityPoint[]
    equal_split_price_chf_per_kwh: string | null
    fair_price_range: FeasibilityFairPriceRange | null
    participants: FeasibilityParticipantResult[]
}

export interface FeasibilityPrefillParticipant {
    name: string
    annual_production_kwh: string
    annual_consumption_kwh: string
    has_metering_data: boolean
}

export interface FeasibilityPrefill {
    participants: FeasibilityPrefillParticipant[]
    self_consumption_rate: string | null
    retail_price_chf_per_kwh: string | null
    feed_in_price_chf_per_kwh: string | null
    internal_energy_price_chf_per_kwh: string | null
}

/**
 * VSE/AES tariff import (Art. 7b StromVV).
 *
 * A candidate is a tariff the import *would* create — it carries the status it
 * would have against this ZEV's existing tariffs, plus everything that could
 * not be represented, so the user decides before anything is written.
 */
export interface VseTariffPeriodPreview {
    period_type: TariffPeriodType
    label: string
    price_chf_per_kwh: string
    time_from: string | null
    time_to: string | null
    weekdays: string
    months: string
}

export type VseTariffCandidateStatus = 'new' | 'new_version' | 'duplicate' | 'conflict' | 'unsupported'

export interface VseTariffCandidate {
    key: string
    name: string
    category: 'energy' | 'grid_fees' | 'levies' | 'metering'
    billing_mode: string
    /** Modes the user may pick instead; empty when there is nothing to choose. */
    billing_mode_options: string[]
    energy_type: string | null
    fixed_price_chf: string | null
    valid_from: string
    valid_to: string | null
    notes: string
    periods: VseTariffPeriodPreview[]
    source_tariff_name: string
    source_tariff_type: string
    source_customer_type: string
    source_voltage_level: number | null
    standard_basegroup: boolean
    /** Set only for a dynamic-tariff candidate: the URL its price would be
     *  fetched from. Blank for every static candidate. */
    dynamic_url: string
    /** Name the created tariff takes; differs from `name` when the series was
     *  matched on provenance and has been renamed since. */
    series_name: string
    status: VseTariffCandidateStatus
    detail: string
    detail_diagnostic?: ApiDiagnostic | null
    warnings: string[]
    warning_diagnostics?: Array<ApiDiagnostic | null>
    recommended: boolean
    effective_valid_to: string | null
}

export interface VseTariffImportPreview {
    dso_name: string
    dso_number: number | null
    source_url: string
    document_digest: string
    candidates: VseTariffCandidate[]
    errors: Array<{ tariff: string; error: string; error_diagnostic?: ApiDiagnostic | null }>
}

/** One ticked preview row, with the user's answer to how it should be billed. */
export interface VseTariffImportSelection {
    key: string
    billing_mode?: string
    dynamic_tariff_name?: string
}

export interface VseTariffImportResult {
    created: Array<{
        name: string
        category: string
        billing_mode: string
        valid_from: string
        valid_to: string | null
        /** Whether this tariff was linked to a dynamic price source. */
        dynamic: boolean
        dynamic_source_warnings: string[]
        dynamic_source_warning_diagnostics?: Array<ApiDiagnostic | null>
    }>
    skipped: Array<{ name: string; reason: string; reason_diagnostic?: ApiDiagnostic | null }>
    errors: Array<{ name: string; error: string; error_diagnostic?: ApiDiagnostic | null }>
}

export type TransferSectionName = 'zev' | 'participants' | 'metering_points' | 'tariffs' | 'charges' | 'readings' | 'supplementary_data' | 'invoices' | 'invoice_pdfs' | 'delivered_documents'

export interface ZevArchiveImportResult {
    zev_id: string
    zev_name: string
    sections: TransferSectionName[]
    counts: Record<string, number>
    warnings: string[]
    warning_diagnostics?: Array<ApiDiagnostic | null>
}

/** One line on a publicly-viewable invoice (see `PublicInvoice`). */
export interface PublicInvoiceItem {
    category: InvoiceItemCategory
    description: string
    quantity: string
    unit: string
    total_chf: string
}

/**
 * One invoice, as served to the bearer of the link printed on it.
 *
 * Deliberately narrow: no contact detail, no other invoice, no other
 * participant, no ZEV-wide figure. That narrowness is the reason the endpoint
 * needs no login at all — see the backend's `views_public` docstring before
 * widening this type to match a wider payload.
 */
export interface PublicInvoice {
    invoice_number: string
    zev_name: string
    /**
     * The language the invoice was issued in — not a reader preference.
     *
     * The line items and the chart labels are already written in it, so the
     * page renders itself in it too rather than in the browser's locale.
     */
    language: string
    participant_name: string
    period_start: string
    period_end: string
    status: string
    is_paid: boolean
    /** On the paper already; tells "payment due" from "overdue". */
    due_date: string | null
    total_chf: string
    credit_applied_chf: string
    amount_due_chf: string
    currency: string
    /** Null when the invoice has no consumption — then no QR was printed either. */
    energy_summary: {
        local_kwh: string
        grid_kwh: string
        total_kwh: string
        local_share_pct: string
    } | null
    items: PublicInvoiceItem[]
    has_pdf: boolean
}

export type ExportJobStatus = 'queued' | 'running' | 'completed' | 'failed'

interface ExportJobBase {
    id: string
    zev_id: string
    status: ExportJobStatus
    created_at: string
    started_at: string | null
    completed_at: string | null
    file_expires_at: string | null
    generated_count: number | null
    omitted_count: number | null
    omitted_participant_ids: string[]
    error_message: string
    expired: boolean
}

export interface AnnualStatementsExportJob extends ExportJobBase {
    export_type: 'annual_statements'
    params: { year: number }
}

export interface ParticipantDataExportJob extends ExportJobBase {
    export_type: 'participant_data'
    redacted_count: number
    error_code: '' | 'access_lost' | 'participant_unavailable' | 'overlap' | 'invalid_reading' | 'size_limit'
    params: { participant_id: string }
}

export type ExportJob = AnnualStatementsExportJob | ParticipantDataExportJob

// ── Backups (SPEC-2026-09-backup-and-restore) ────────────────────────────────

export type BackupDestinationKind = 'local' | 's3'
/** Where an S3 destination's credentials come from, in order of precedence. */
export type BackupCredentialMode = 'environment' | 'stored' | 'instance_role'
export type BackupJobScope = 'instance' | 'zev'
export type BackupJobTrigger = 'manual' | 'scheduled' | 'pre_restore'
export type BackupJobStatus = 'queued' | 'running' | 'completed' | 'failed'

export interface BackupDestination {
    id: string
    name: string
    kind: BackupDestinationKind
    enabled: boolean
    path: string
    bucket: string
    prefix: string
    region: string
    endpoint_url: string
    access_key_id: string
    /** `''` disables server-side encryption for stores that lack it. */
    server_side_encryption: string
    /** How many backups of each kind to keep here; `0` keeps them all. */
    retention_count: number
    credential_mode: BackupCredentialMode
    /** The secret is never returned; this reports whether one is stored. */
    has_secret_access_key: boolean
    created_at: string
    updated_at: string
}

export interface BackupDestinationInput {
    name: string
    kind: BackupDestinationKind
    enabled: boolean
    path: string
    bucket: string
    prefix: string
    region: string
    endpoint_url: string
    access_key_id: string
    server_side_encryption: string
    retention_count: number
    /** Absent leaves a stored secret untouched; `''` clears it. */
    secret_access_key?: string
}

export interface BackupManifestMedia {
    files: number
    bytes: number
    /** Referenced by the database but absent from storage, so not in the archive. */
    missing: string[]
    unsafe: string[]
}

export interface BackupManifestZev {
    id: string
    name: string
    counts: Record<string, number>
    media: BackupManifestMedia
}

export interface BackupManifest {
    kind: 'backup'
    format_version: number
    created_at: string
    instance_name: string
    openzev_version: string
    scope: BackupJobScope
    zev_id: string | null
    counts: Record<string, number>
    zevs: BackupManifestZev[]
    encryption: { algorithm: string; key_fingerprint: string } | null
}

export interface BackupJob {
    id: string
    scope: BackupJobScope
    zev_id: string | null
    zev_name: string
    trigger: BackupJobTrigger
    destination_id: string | null
    destination_name: string
    status: BackupJobStatus
    created_at: string
    started_at: string | null
    completed_at: string | null
    archive_name: string
    /** An absolute path, or `s3://bucket/key`. */
    archive_location: string
    archive_bytes: number | null
    archive_sha256: string
    encrypted: boolean
    encryption_key_fingerprint: string
    /** Empty until the job completes. */
    manifest_json: BackupManifest | Record<string, never>
    error_message: string
    /** Only a safety backup expires by date. */
    file_expires_at: string | null
    /** The row outlives its file; set once retention, expiry or an administrator removed it. */
    artifact_deleted_at: string | null
    artifact_deleted_reason: '' | 'retention' | 'expired' | 'manual'
    /** A finished backup whose file has not been deleted. */
    artifact_available: boolean
    /** A check of the stored file is running. */
    verifying: boolean
    verified_at: string | null
    /** `null`: never checked. */
    verification_ok: boolean | null
    verification_message: string
}

export interface BackupJobInput {
    scope: BackupJobScope
    zev_id?: string
    destination_id: string
}

export interface BackupStatus {
    /** Whether a usable encryption key is configured (not whether the last archive used it). */
    encrypted: boolean
    /** Whether the server refuses to create unencrypted backups. */
    encryption_required: boolean
    encryption_key_fingerprint: string
    /** Set when a key is configured but unusable, so it is not mistaken for "no key". */
    encryption_key_problem: string
    /** S3 credentials come from the server environment and override any stored ones. */
    environment_credentials: boolean
    destinations_enabled: number
    last_successful: BackupJob | null
    last_failed: BackupJob | null
    age_hours: number | null
    /** The schedule has fallen behind: no backup for twice its interval (or ever). */
    stale: boolean
    schedule_enabled: boolean
    schedule_interval_hours: number | null
}

export type BackupScheduleFrequency = 'daily' | 'weekly'

export interface BackupSchedule {
    enabled: boolean
    frequency: BackupScheduleFrequency
    hour: number
    minute: number
    /** Cron numbering: 0 is Sunday. Only meaningful when weekly. */
    day_of_week: number
    /** The server's time zone, which `hour` and `minute` are in. */
    timezone: string
    interval_hours: number
    last_run_at: string | null
}

export type BackupScheduleInput = Pick<BackupSchedule, 'enabled' | 'frequency' | 'hour' | 'minute' | 'day_of_week'>

// ── Per-ZEV restore (SPEC-2026-09-backup-and-restore §6.6) ───────────────────

export type RestoreConflictKind =
    | 'sent_invoice_deleted'
    | 'sent_invoice_reverted'
    | 'contract_issue_deleted'
    | 'delivered_document_deleted'
    | 'meter_id_owned_by_other_zev'
    | 'referenced_row_missing'
    | 'export_in_progress'
    | 'restore_in_progress'
    | 'login_setup_required'

export interface RestoreConflict {
    kind: RestoreConflictKind
    /** A business identifier or a count line ("and 5 more"), safe to show. */
    detail: string
    /** `true` needs `force`; `false` can never be forced past. */
    overridable: boolean
}

export interface RestorePlanSection {
    /** Rows in the backup. */
    backup: number
    /** Rows now. */
    current: number
    /** The audit trail: never restored, so never replaced. */
    kept: boolean
}

export interface RestorePlan {
    zev: { id: string; name: string; exists_now: boolean; current_name: string }
    backup: { created_at: string; scope: BackupJobScope; instance_name: string; openzev_version: string }
    sections: Record<string, RestorePlanSection>
    accounts: { relink: number; missing: string[] }
    media: { files: number; missing: number }
    conflicts: RestoreConflict[]
    blocked: boolean
    safety_backup_id: string | null
    /** Rows written per model; `null` for a preview. */
    restored: Record<string, number> | null
}

export interface RestoreJob {
    id: string
    target_zev_id: string
    target_zev_name: string
    source_backup_id: string | null
    source_archive_name: string
    source_created_at: string | null
    source_description: string
    dry_run: boolean
    force: boolean
    status: BackupJobStatus
    /** `{}` until the job finishes; the plan, or `{verification_failures}` for a damaged archive. */
    plan_json: RestorePlan | { verification_failures?: string[] } | Record<string, never>
    safety_backup_id: string | null
    created_at: string
    started_at: string | null
    completed_at: string | null
    error_message: string
}

export interface RestoreJobInput {
    source_backup_id: string
    target_zev_id: string
    dry_run: boolean
    force?: boolean
    safety_destination_id?: string
}

// ---------------------------------------------------------------------------
// One-off charges (#924)
// ---------------------------------------------------------------------------

export type ChargeAllocation = 'all_participants' | 'selected_participants'
export type ChargeSplitKey = 'equal' | 'weight'
export type ChargeVatTreatment = 'taxable' | 'pass_through'

export interface Charge {
    id: string
    zev: string
    description: string
    amount_chf: string
    charge_date: string
    allocation: ChargeAllocation
    split_key: ChargeSplitKey
    vat_treatment: ChargeVatTreatment
    /** Ids of the participants who bear it; empty unless `allocation` is `selected_participants`. */
    participants: string[]
    /** An issued invoice carries (or can no longer pick up) the charge: it cannot be changed or deleted. */
    is_locked: boolean
    created_at: string
    updated_at: string
}

export type ChargeInput = Omit<Charge, 'id' | 'is_locked' | 'created_at' | 'updated_at'>

export interface ChargePreview {
    bearers: Array<{ participant: string; name: string; share_chf: string }>
    total_billed_chf: string
    /** What the split leaves over after rounding each share to the centime. */
    unrecovered_chf: string
}

export interface MeteringReadingsDeletionResult {
    /** Legacy alias of deleted_readings; excludes held observations. */
    deleted_count: number
    deleted_readings: number
    deleted_quarantined_readings: number
}

/** One hour of expected production (UTC start). The band is only there when every plant behind the sum gives one. */
export interface ForecastHour {
    start: string
    power_w: number
    min_w: number | null
    max_w: number | null
}

/** The hours around a civil day's highest production: production only, never a claim that power is spare. */
export interface ForecastPeakWindow {
    date: string
    from: string
    to: string
    peak_w: number
}

export interface ProductionForecast {
    zev_id: string
    horizon_h: number
    /** False when a producing metering point has no forecast: the sum covers only some plants. */
    complete: boolean
    plants: number
    plants_with_forecast: number
    fetched_at: string | null
    hours: ForecastHour[]
    peak_windows: ForecastPeakWindow[]
    /** Managers, viewers and admins only. */
    per_plant?: { metering_point_id: string; meter_id: string; hours: ForecastHour[] }[]
}

// ── Notification center (SPEC-2026-11-notification-center) ──
export type NotificationType =
    | 'invoice.sent'
    | 'document.delivered'
    | 'invoice.paid'
    | 'metering.data'
    | 'import.finished'
    | 'import.failed'
    | 'invoices.generated'
    | 'invoices.generation_failed'

export type NotificationAudience = 'manager' | 'participant'

export type NotificationTargetType = 'invoice' | 'document' | 'metering_point' | 'import_log' | 'period' | ''

/** Ids, dates and counts only; the server never puts amounts or names in a payload. */
export type NotificationPayload = Record<string, string | number | null>

export interface Notification {
    id: string
    /** A `NotificationType`, or a newer server's type this build does not know. */
    type: string
    audience: NotificationAudience
    zev: string
    zev_name: string
    payload: NotificationPayload
    target_type: NotificationTargetType | string
    target_id: string
    created_at: string
    read_at: string | null
}

/** Additive diagnostics on tariff API errors; legacy field/message trees remain present. */
export interface TariffValidationError {
    code: string
    field: string | null
    path: Array<string | number>
    params: Record<string, unknown>
    message: string
}

export interface TariffErrorResponse {
    validation_errors: TariffValidationError[]
    [field: string]: unknown
}

// ── Participant document inbox (SPEC-2026-11-participant-document-inbox) ──

export type DocumentKind =
    | 'invoice' | 'contract' | 'annual_statement'
    | 'financial_summary' | 'tariff_overview' | 'credit_note' | 'operator'

export interface DeliveredDocument {
    id: string
    zev: string | null
    zev_name: string
    participant: string | null
    /** The caller's own name for a participant; the addressee for a manager. */
    participant_name: string | null
    kind: DocumentKind
    title: string
    document_number: string
    period_start: string | null
    period_end: string | null
    file_name: string
    size_bytes: number | null
    sha256: string
    delivered_at: string
    delivered_by_name: string | null
    superseded_at: string | null
    superseded_by: string | null
    withdrawn_at: string | null
    batch_id: string | null
    invoice: string | null
    /** The source invoice's raw status, so a cancelled invoice reads as cancelled. */
    invoice_status: string | null
    /** Read live from the invoice (the file is a copy): what it comes to and where it stands. */
    invoice_figures: InvoiceFigures | null
    /** Read live from the credit note, found by its number; `null` for any other kind. */
    credit_figures: CreditFigures | null
    contract_issue: string | null
}

export interface InvoiceFigures {
    status: string
    due_date: string | null
    total_chf: string
    credit_applied_chf: string
    amount_due_chf: string
    paid_chf: string
    outstanding_chf: string
    /** Open reading corrections that may have outdated the invoice; their evidence is for managers. */
    open_data_impact_count: number
}

export interface CreditFigures {
    amount_chf: string
    remaining_chf: string
    status: CreditStatus
    source_invoice_number: string | null
    applied_to: { invoice_number: string; amount_chf: string }[]
}

export interface DeliveryResult {
    batch_id: string
    delivered: number
    without_account: number
    /** Emails queued, and recipients skipped for want of an address; 0 unless `notify` was set. */
    emailed: number
    without_email: number
    documents: DeliveredDocument[]
}

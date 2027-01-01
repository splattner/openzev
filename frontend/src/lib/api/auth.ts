import type {
  ApiKeyInput,
  ApiKeyWithSecret,
  AppSettings,
  AppSettingsInput,
  FeatureFlag,
  FeatureFlagInput,
  InstallationStatisticsPreview,
  MfaResetResult,
  MfaChallenge,
  MfaStatus,
  Passkey,
  PasskeyRegistration,
  OAuthLoginInitiateResponse,
  OAuthProvider,
  OAuthProviderConfig,
  OAuthProviderConfigInput,
  RegisterInput,
  ReauthChallenge,
  SocialAccount,
  SessionInspection,
  SystemHealth,
  TotpEnrolment,
  AdminUser,
  CreatedUser,
  CreateUserInput,
  User,
  UserInput,
  VatRate,
  VatRateInput,
} from '../../types/api'
import { api, sessionEnded, postSession, sessionTimeout } from './client'
import type { CreationOptionsJSON, RequestOptionsJSON } from '../webauthn'
import { fetchAllPages } from './pagination'

/** Either a completed login (cookies already set by the backend) or a
 * second-factor challenge to complete with submitMfaChallenge(). */
export type LoginResult = { mfaRequired: false } | ReturnType<typeof mfaChallenge>

export function mfaChallenge(data: MfaChallenge) {
  return { mfaRequired: true as const, mfaToken: data.mfa_token, methods: data.methods }
}

export async function requestLogin(url: string, payload: object): Promise<LoginResult> {
  const { data } = await postSession<MfaChallenge | { mfa_required?: false }>(url, payload)
  return data?.mfa_required ? mfaChallenge(data) : { mfaRequired: false }
}

export function login(email: string, password: string): Promise<LoginResult> {
  return requestLogin('/auth/token/', { email, password })
}

/** Second step of a two-factor login: exchanges the challenge token from
 * login() plus a TOTP or recovery code for a session. */
export async function submitMfaChallenge(mfaToken: string, code: string): Promise<void> {
  await postSession('/auth/token/mfa/', { mfa_token: mfaToken, code })
}

type Verification =
  | { method: 'password'; password: string; code?: string }
  | { method: 'email'; email_code: string; code?: string }
  | { method: 'passkey'; credential: Record<string, unknown> }

export async function reauthenticate({ challenge }: ReauthChallenge, input: Verification) {
  const { data } = await api.post<{ proof: string }>('/auth/me/reauth/', { challenge, ...input }, { skipAuthReplay: true })
  return data.proof
}

export async function beginReauthPasskey({ challenge }: ReauthChallenge) {
  const { data } = await api.post<RequestOptionsJSON>('/auth/me/reauth/', { challenge, method: 'begin_passkey' }, { skipAuthReplay: true })
  return data
}

export async function sendReauthCode({ challenge }: ReauthChallenge) {
  await api.post('/auth/me/reauth/', { challenge, method: 'send_email' }, { skipAuthReplay: true })
}

export async function logout(context?: string): Promise<void> {
  // Never retry a global logout against whichever cookies happen to be present.
  if (!context) throw new Error('Missing session context')
  await postSession('/auth/logout/', undefined, 'complete', context)
}

export async function fetchMe(): Promise<User> {
  const started = Date.now()
  const { data } = await api.get<User>('/auth/me/', { timeout: sessionTimeout })
  if (data.session_remaining_seconds === undefined) return data
  const remaining = Math.max(0, data.session_remaining_seconds - (Date.now() - started) / 1000)
  return { ...data, session_remaining_seconds: remaining }
}

// ── Two-factor authentication (TOTP and passkeys) ─────────────────────────
// Spec 2026-09-two-factor-authentication.md §5.

export async function fetchMfaStatus(): Promise<MfaStatus> {
  const { data } = await api.get<MfaStatus>('/auth/me/mfa/')
  return data
}

/** Begins TOTP enrolment. Returns the secret in plain text — the only time
 * it ever is — so it can be typed into an authenticator that cannot scan a
 * QR code. Replaces any previous unconfirmed attempt. */
export async function beginTotpEnrolment(): Promise<TotpEnrolment> {
  const { data } = await api.post<TotpEnrolment>('/auth/me/mfa/totp/')
  return data
}

/** Activates the pending device and returns ten recovery codes, shown once. */
export async function confirmTotpEnrolment(code: string): Promise<{ recovery_codes: string[] }> {
  const { data } = await api.post<{ recovery_codes: string[] }>('/auth/me/mfa/totp/confirm/', { code })
  return data
}

export async function removeTotp(): Promise<boolean> {
  return sessionEnded(await api.delete('/auth/me/mfa/totp/'))
}

/** Regenerates all ten recovery codes, returned once. Invalidates the old set. */
export async function regenerateRecoveryCodes(): Promise<{ recovery_codes: string[] }> {
  const { data } = await api.post<{ recovery_codes: string[] }>('/auth/me/mfa/recovery-codes/')
  return data
}

/** Options for navigator.credentials.create(), in the backend's JSON form. */
export async function passkeyRegisterBegin(): Promise<CreationOptionsJSON> {
  const { data } = await api.post<CreationOptionsJSON>('/auth/me/passkeys/register/begin/')
  return data
}

/** `recovery_codes` is non-empty only when this is the account's first factor. */
export async function passkeyRegisterComplete(
  credential: Record<string, unknown>,
  name: string,
): Promise<PasskeyRegistration> {
  const { data } = await api.post<PasskeyRegistration>('/auth/me/passkeys/register/complete/', { credential, name })
  return data
}

export async function renamePasskey(id: string, name: string): Promise<Passkey> {
  const { data } = await api.patch<Passkey>(`/auth/me/passkeys/${id}/`, { name })
  return data
}

export async function removePasskey(id: string): Promise<boolean> {
  return sessionEnded(await api.delete(`/auth/me/passkeys/${id}/`))
}

/** Options for navigator.credentials.get(). `email` only narrows the allowed
 * credentials as a hint; it is never required (discoverable credentials). */
export async function passkeyAuthenticateBegin(email?: string): Promise<RequestOptionsJSON> {
  const { data } = await postSession<RequestOptionsJSON>('/auth/passkeys/authenticate/begin/', email ? { email } : {}, 'begin')
  return data
}

/** Verifies the assertion and sets the session cookies — no password. */
export async function passkeyAuthenticateComplete(credential: Record<string, unknown>): Promise<void> {
  await postSession('/auth/passkeys/authenticate/complete/', { credential })
}

/** Admin-only: remove every second factor and recovery code for a user. */
export async function resetUserMfa(userId: number): Promise<MfaResetResult> {
  const { data } = await api.delete<MfaResetResult>(`/auth/users/${userId}/mfa/`)
  return data
}

export async function fetchAppSettings(): Promise<AppSettings> {
  const { data } = await api.get<AppSettings>('/auth/app-settings/')
  return data
}

export async function fetchInstallationStatisticsPreview(signal: AbortSignal): Promise<InstallationStatisticsPreview> {
  const { data } = await api.get<InstallationStatisticsPreview>('/auth/installation-statistics/preview/', { signal })
  return data
}

export async function fetchSystemHealth(): Promise<SystemHealth> {
  const { data } = await api.get<SystemHealth>('/auth/system-health/')
  return data
}

export async function updateAppSettings(payload: AppSettingsInput): Promise<AppSettings> {
  const { data } = await api.patch<AppSettings>('/auth/app-settings/', payload)
  return data
}

export async function fetchVatRates(): Promise<VatRate[]> {
  return fetchAllPages<VatRate>('/auth/vat-rates/')
}

export async function createVatRate(payload: VatRateInput): Promise<VatRate> {
  const { data } = await api.post<VatRate>('/auth/vat-rates/', payload)
  return data
}

export async function updateVatRate(id: number, payload: Partial<VatRateInput>): Promise<VatRate> {
  const { data } = await api.patch<VatRate>(`/auth/vat-rates/${id}/`, payload)
  return data
}

export async function deleteVatRate(id: number): Promise<void> {
  await api.delete(`/auth/vat-rates/${id}/`)
}

export async function fetchFeatureFlags(): Promise<FeatureFlag[]> {
  const { data } = await api.get<FeatureFlag[]>('/auth/feature-flags/')
  return data
}

export async function fetchRegistrationEnabled(): Promise<boolean> {
  const { data } = await api.get<{ enabled: boolean }>('/auth/registration-enabled/')
  return data.enabled
}

export async function updateFeatureFlag(id: number, payload: FeatureFlagInput): Promise<FeatureFlag> {
  const { data } = await api.patch<FeatureFlag>(`/auth/feature-flags/${id}/`, payload)
  return data
}

export async function fetchUsers(): Promise<AdminUser[]> {
  return fetchAllPages<AdminUser>('/auth/users/')
}

/** Admin: create an account. The server always generates the password (never sent by the console) and forces a change at first sign-in. */
export async function createUser(payload: CreateUserInput): Promise<CreatedUser> {
  const { data } = await api.post<CreatedUser>('/auth/users/', payload)
  return data
}

export async function impersonateParticipant(userId: number): Promise<string | undefined> {
  const response = await api.post(`/auth/users/${userId}/impersonate/`, null, { sessionWrite: 'switch' })
  return response.headers['x-openzev-session']
}

export async function stopImpersonation(): Promise<string | undefined> {
  const response = await api.post('/auth/users/stop-impersonation/', null, { sessionWrite: 'switch' })
  return response.headers['x-openzev-session']
}

export async function updateUser(userId: number, payload: Partial<UserInput>): Promise<User> {
  const { data } = await api.patch<User>(`/auth/users/${userId}/`, payload)
  return data
}

export async function deleteUser(userId: number): Promise<void> {
  await api.delete(`/auth/users/${userId}/`)
}

/**
 * Self-service profile edit. Only these fields: the email has its own verified
 * flow (`requestEmailChange`) and the server rejects a changed email, role,
 * username, `is_active` or `must_change_password` here.
 */
export async function updateProfile(
  payload: Partial<Pick<User, 'first_name' | 'last_name' | 'preferred_zev'>>,
): Promise<User> {
  const { data } = await api.patch<User>('/auth/me/', payload)
  return data
}

/** Ask for a confirmation link to be sent to `newEmail`. Nothing changes until it is opened. */
export async function requestEmailChange(newEmail: string, currentPassword: string): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>('/auth/me/email-change/', {
    new_email: newEmail,
    current_password: currentPassword,
  })
  return data
}

/** Apply an emailed email-change link. Unauthenticated: the token is the authority. */
export async function confirmEmailChange(token: string): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>('/auth/confirm-email-change/', { token })
  return data
}

/** Ask for a password-reset mail. The answer is the same whether or not the address has an account. */
export async function requestPasswordReset(email: string): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>('/auth/password-reset/', { email })
  return data
}

/** Set a new password with an emailed link. Unauthenticated: the token is the authority; no session is started. */
export async function confirmPasswordReset(token: string, newPassword: string): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>('/auth/password-reset/confirm/', { token, new_password: newPassword })
  return data
}

export async function inspectSessions(input: { password: string } | { credential: Record<string, unknown> }) {
  const { data } = await api.post<SessionInspection>('/auth/me/sessions/inspect/', input)
  return data
}

export async function beginSessionPasskey() {
  const { data } = await api.post<RequestOptionsJSON>('/auth/me/sessions/inspect/', { begin_passkey: true })
  return data
}

export async function revokeOtherSessions(proof: string) {
  await api.post('/auth/me/sessions/revoke/', { proof }, { sessionWrite: 'replace' })
}

export async function revokeSession(id: string, proof: string) {
  await api.post(`/auth/me/sessions/${id}/revoke/`, { proof }, { sessionWrite: 'replace' })
}

/** Admin: sign an account out of every session it holds. */
export async function revokeUserSessions(userId: number): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>(`/auth/users/${userId}/revoke-sessions/`)
  return data
}

export async function changePassword(oldPassword: string, newPassword: string): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>('/auth/me/change-password/', {
    old_password: oldPassword,
    new_password: newPassword,
  }, { sessionWrite: 'replace' })
  return data
}

export async function resetPassword(newPassword: string): Promise<void> {
  await api.post('/auth/me/reset-password/', { new_password: newPassword }, { sessionWrite: 'replace' })
}

export async function register(payload: RegisterInput): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>('/auth/register/', payload)
  return data
}

/** Which kind of link was used: a self-registration or a ZEV-access invitation (#761). */
export type VerificationPurpose = 'signup' | 'invitation'

type VerificationResult = { purpose: VerificationPurpose } & LoginResult

export async function verifyEmail(token: string): Promise<VerificationResult> {
  type VerificationResponse = { purpose?: VerificationPurpose } & (MfaChallenge | { mfa_required?: false })
  const { data } = await postSession<VerificationResponse>('/auth/verify-email/', { token })
  const purpose = data.purpose ?? 'signup'
  return data.mfa_required ? { purpose, ...mfaChallenge(data) } : { purpose, mfaRequired: false }
}

export async function setInitialPassword(newPassword: string): Promise<void> {
  await api.post('/auth/me/set-initial-password/', { new_password: newPassword }, { sessionWrite: 'replace' })
}

export async function fetchOAuthProviders(): Promise<OAuthProvider[]> {
  const { data } = await api.get<OAuthProvider[]>('/auth/oauth/providers/')
  return data
}

export async function oauthLoginInitiate(providerSlug: string): Promise<OAuthLoginInitiateResponse> {
  const { data } = await postSession<OAuthLoginInitiateResponse>(`/auth/oauth/login/${providerSlug}/`, {}, 'begin')
  return data
}

export async function oauthLinkInitiate(providerSlug: string): Promise<OAuthLoginInitiateResponse> {
  const { data } = await api.post<OAuthLoginInitiateResponse>(`/auth/oauth/link/${providerSlug}/`)
  return data
}

export async function oauthTokenExchange(code: string): Promise<LoginResult> {
  return requestLogin('/auth/oauth/token-exchange/', { code })
}

export async function fetchSocialAccounts(): Promise<SocialAccount[]> {
  const { data } = await api.get<SocialAccount[]>('/auth/me/social-accounts/')
  return data
}

export async function deleteSocialAccount(id: number): Promise<void> {
  await api.delete(`/auth/me/social-accounts/${id}/`)
}

export async function fetchOAuthProviderConfigs(): Promise<OAuthProviderConfig[]> {
  return fetchAllPages<OAuthProviderConfig>('/auth/oauth/providers/config/')
}

export async function createOAuthProviderConfig(payload: OAuthProviderConfigInput): Promise<OAuthProviderConfig> {
  const { data } = await api.post<OAuthProviderConfig>('/auth/oauth/providers/config/', payload)
  return data
}

export async function updateOAuthProviderConfig(id: number, payload: Partial<OAuthProviderConfigInput>): Promise<OAuthProviderConfig> {
  const { data } = await api.patch<OAuthProviderConfig>(`/auth/oauth/providers/config/${id}/`, payload)
  return data
}

export async function deleteOAuthProviderConfig(id: number): Promise<void> {
  await api.delete(`/auth/oauth/providers/config/${id}/`)
}

/**
 * Creates a key and returns it *with* its secret.
 *
 * This is the only time the secret exists outside the caller's machine — the
 * backend stores a hash. Show it once; do not cache it.
 */
export async function createApiKey(payload: ApiKeyInput): Promise<ApiKeyWithSecret> {
  const { data } = await api.post<ApiKeyWithSecret>('/auth/me/api-keys/', payload)
  return data
}

export async function revokeApiKey(id: string): Promise<void> {
  await api.delete(`/auth/me/api-keys/${id}/`)
}

/** Revoke any user's key. Admin only; takes effect on the key's next request. */
export async function revokeAnyApiKey(id: string): Promise<void> {
  await api.delete(`/auth/api-keys/${id}/`)
}

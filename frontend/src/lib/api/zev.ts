import axios from 'axios'
import type { MeteringReadingsDeletionResult } from '../../types/api'
import type {
  Building,
  BuildingInput,
  MapTiles,
  PvPlane,
  PvPlaneInput,
  GridOperatorList,
  Party,
  PartyInput,
  PartyRoleName,
  ZevPartyRole,
  ZevAccessGrant,
  ZevAccessGrantCreated,
  ZevAccessGrantInput,
  ZevAccessRole,
  GridOperatorSuggestion,
  MeteringPoint,
  MeteringPointAssignment,
  MeteringPointAssignmentInput,
  MeteringPointInput,
  NonImportedMeterId,
  Participant,
  ParticipantAnonymization,
  ParticipantCsvPreview,
  ParticipantCsvResult,
  ParticipantHistory,
  ParticipantInput,
  ParticipantOnboardingLinkResult,
  SelfSetupZevInput,
  SendOnboardingLinkResult,
  Zev,
  ZevInput,
  ZevWizardInput,
  ZevWizardResult,
} from '../../types/api'
import { api } from './client'
import { downloadBlob } from '../downloadBlob'
import { fetchAllPages } from './pagination'

export async function createSelfSetupZev(
  payload: SelfSetupZevInput,
): Promise<{ zev: { id: string; name: string }; owner_participant_id: string }> {
  const { data } = await api.post('/zev/zevs/self-setup/', payload)
  return data
}

export async function fetchZevs(): Promise<Zev[]> {
  return fetchAllPages<Zev>('/zev/zevs/')
}

export async function createZevWithOwner(payload: ZevWizardInput): Promise<ZevWizardResult> {
  const { data } = await api.post<ZevWizardResult>('/zev/zevs/create-with-owner/', payload)
  return data
}

export async function updateZev(id: string, payload: Partial<ZevInput>): Promise<Zev> {
  const { data } = await api.patch<Zev>(`/zev/zevs/${id}/`, payload)
  return data
}

/** Managers and admins can disable a ZEV without losing its data. */
export async function disableZev(id: string, reason?: string): Promise<Zev> {
  const { data } = await api.post<Zev>(`/zev/zevs/${id}/disable/`, { reason: reason ?? '' })
  return data
}

/** Only admins can re-enable a ZEV. */
export async function enableZev(id: string): Promise<Zev> {
  const { data } = await api.post<Zev>(`/zev/zevs/${id}/enable/`)
  return data
}

export interface ZevPurgeResult {
  detail: string
  deleted_counts: Record<string, number>
  media_files_deleted: number
}

/** Admins must confirm the disabled ZEV’s exact name. Purging is irreversible. */
export async function purgeZev(id: string, confirmName: string): Promise<ZevPurgeResult> {
  const { data } = await api.post<ZevPurgeResult>(`/zev/zevs/${id}/purge/`, { confirm_name: confirmName })
  return data
}

export async function fetchParticipants(zevId: string): Promise<Participant[]> {
  const load = () => fetchAllPages<Participant>('/zev/participants/', { zev_id: zevId })
  try {
    return await load()
  } catch (error) {
    // A concurrent deletion can remove the last page between requests.
    // Restart once, without treating a missing first page as a pagination race.
    if (axios.isAxiosError(error) && error.response?.status === 404 && /[?&]page=\d+/.test(error.config?.url ?? '')) {
      return load()
    }
    throw error
  }
}

export async function previewParticipantCsv(zevId: string, file: File): Promise<ParticipantCsvPreview> {
  const body = new FormData()
  body.append('file', file)
  const { data } = await api.post<ParticipantCsvPreview>('/zev/participants/import-preview/', body, {
    params: { zev_id: zevId },
  })
  return data
}

export async function confirmParticipantCsv(zevId: string, file: File, token: string): Promise<ParticipantCsvResult> {
  const body = new FormData()
  body.append('file', file)
  body.append('token', token)
  const { data } = await api.post<ParticipantCsvResult>('/zev/participants/import-confirm/', body, {
    params: { zev_id: zevId }, skipAuthReplay: true,
  })
  return data
}

export async function fetchParticipantHistory(zevId: string, id: string, signal: AbortSignal): Promise<ParticipantHistory> {
  const { data } = await api.get<ParticipantHistory>(`/zev/participants/${id}/history/`, { params: { zev_id: zevId }, signal })
  return data
}

export async function createParticipant(payload: ParticipantInput): Promise<Participant> {
  const { data } = await api.post<Participant>('/zev/participants/', payload)
  return data
}

export async function updateParticipant(id: string, payload: Partial<ParticipantInput>): Promise<Participant> {
  const { data } = await api.patch<Participant>(`/zev/participants/${id}/`, payload)
  return data
}

export async function anonymizeParticipant(id: string, confirmName: string): Promise<ParticipantAnonymization> {
  const { data } = await api.post<ParticipantAnonymization>(`/zev/participants/${id}/anonymize/`, { confirm_name: confirmName })
  return data
}

export async function deleteParticipant(id: string): Promise<void> {
  await api.delete(`/zev/participants/${id}/`)
}

/** Email the onboarding link to the address on the participant's record. */
export async function sendOnboardingLink(id: string): Promise<SendOnboardingLinkResult> {
  const { data } = await api.post<SendOnboardingLinkResult>(`/zev/participants/${id}/send-onboarding-link/`)
  return data
}

/**
 * Ensure an account and onboarding link exist, without emailing it.
 *
 * Backs "copy onboarding link" on the Participants page — no address required,
 * since nothing is sent.
 */
export async function getOnboardingLink(id: string): Promise<ParticipantOnboardingLinkResult> {
  const { data } = await api.post<ParticipantOnboardingLinkResult>(`/zev/participants/${id}/onboarding-link/`)
  return data
}

export async function revokeOnboardingLink(id: string): Promise<Participant> {
  const { data } = await api.post<Participant>(`/zev/participants/${id}/revoke-onboarding-link/`)
  return data
}

export async function linkParticipantAccount(participantId: string, userId: number): Promise<Participant> {
  const { data } = await api.post<Participant>(`/zev/participants/${participantId}/link-account/`, { user_id: userId })
  return data
}

export async function unlinkParticipantAccount(participantId: string): Promise<Participant> {
  const { data } = await api.post<Participant>(`/zev/participants/${participantId}/unlink-account/`)
  return data
}


// POST, not GET: this issues the contract (mints a document number, writes a
// ContractIssue and an audit event). The backend keeps GET as a pure read of
// an already-issued snapshot, so the write stays under CSRF protection.
export async function downloadParticipantContractPdf(participantId: string, filename: string): Promise<void> {
  const response = await api.post(`/zev/participants/${participantId}/contract-pdf/`, null, { responseType: 'blob' })
  downloadBlob(response.data as Blob, filename)
}

/** The latest already-issued contract, without issuing a new version — what a
 * viewer may download (#761). The backend answers 404 before the first issue. */
export async function downloadIssuedParticipantContractPdf(participantId: string, filename: string): Promise<void> {
  const response = await api.get(`/zev/participants/${participantId}/contract-pdf/`, { responseType: 'blob' })
  downloadBlob(response.data as Blob, filename)
}

export async function fetchContractVersion(zevId: string, id: string, version: number): Promise<Blob> {
  const { data } = await api.get<Blob>(`/zev/participants/${id}/contract-versions/${version}/`, {
    params: { zev_id: zevId }, responseType: 'blob',
  })
  return data
}

export type BuildingMapTiles = MapTiles & { host: string }

/** Never guess a provider while settings are unavailable or the map is disabled. */
export async function fetchBuildingMapTiles(): Promise<BuildingMapTiles | null> {
  const { data } = await api.get<{ enabled: boolean; tiles?: MapTiles }>('/zev/participants/geocoding-enabled/')
  const tiles = data.tiles
  if (data.enabled !== true || !tiles?.url?.startsWith('https://') || typeof tiles.attribution !== 'string') return null
  try {
    const { host } = new URL(tiles.url.replace(/^https:\/\/\{s\}\./, 'https://'))
    return { ...tiles, host }
  } catch {
    return null
  }
}

export async function fetchGridOperators(): Promise<GridOperatorList> {
  const { data } = await api.get<GridOperatorList>('/zev/grid-operators/')
  return data
}

/**
 * Uses the same data as `fetchGridOperators`. Unknown or foreign postal codes
 * return `{ operators: [] }`.
 */
export async function fetchGridOperatorSuggestions(postalCode: string): Promise<GridOperatorSuggestion> {
  const { data } = await api.get<GridOperatorSuggestion>('/zev/grid-operators/suggest/', {
    params: { postal_code: postalCode },
  })
  return data
}

export async function fetchMeteringPoints(zevId?: string): Promise<MeteringPoint[]> {
  const params = zevId ? { zev_id: zevId } : {}
  return fetchAllPages<MeteringPoint>('/zev/metering-points/', params)
}

export async function fetchNonImportedMeterIds(zevId: string): Promise<NonImportedMeterId[]> {
  return fetchAllPages<NonImportedMeterId>('/zev/non-imported-meter-ids/', { zev_id: zevId })
}

export async function createNonImportedMeterId(zevId: string, meterId: string): Promise<NonImportedMeterId> {
  const { data } = await api.post<NonImportedMeterId>('/zev/non-imported-meter-ids/', { zev: zevId, meter_id: meterId })
  return data
}

export async function deleteNonImportedMeterId(id: string): Promise<void> {
  await api.delete(`/zev/non-imported-meter-ids/${id}/`)
}

export async function createMeteringPoint(payload: MeteringPointInput): Promise<MeteringPoint> {
  const { data } = await api.post<MeteringPoint>('/zev/metering-points/', payload)
  return data
}

export async function updateMeteringPoint(id: string, payload: Partial<MeteringPointInput>): Promise<MeteringPoint> {
  const { data } = await api.patch<MeteringPoint>(`/zev/metering-points/${id}/`, payload)
  return data
}

export async function updateMeteringPointStatus(id: string, zevId: string, isActive: boolean): Promise<void> {
  await api.patch(`/zev/metering-points/${id}/`, { is_active: isActive }, {
    params: { zev_id: zevId },
    skipAuthReplay: true,
  })
}

export async function deleteMeteringPoint(id: string): Promise<void> {
  await api.delete(`/zev/metering-points/${id}/`)
}

export async function deleteMeteringPointReadings(
  id: string,
  payload: { delete_all: boolean; date_from?: string; date_to?: string },
): Promise<MeteringReadingsDeletionResult> {
  const { data } = await api.post<MeteringReadingsDeletionResult>(`/zev/metering-points/${id}/delete-readings/`, payload)
  return data
}

/** One metering point, or a whole community. */
export type AssignmentFilter = { metering_point: string } | { zev_id: string }

export async function fetchMeteringPointAssignments(filter: AssignmentFilter): Promise<MeteringPointAssignment[]> {
  return fetchAllPages<MeteringPointAssignment>('/zev/metering-point-assignments/', filter)
}

export async function createMeteringPointAssignment(payload: MeteringPointAssignmentInput): Promise<MeteringPointAssignment> {
  const { data } = await api.post<MeteringPointAssignment>('/zev/metering-point-assignments/', payload)
  return data
}

export async function updateMeteringPointAssignment(id: string, payload: Partial<MeteringPointAssignmentInput>): Promise<MeteringPointAssignment> {
  const { data } = await api.patch<MeteringPointAssignment>(`/zev/metering-point-assignments/${id}/`, payload)
  return data
}

export async function deleteMeteringPointAssignment(id: string): Promise<void> {
  await api.delete(`/zev/metering-point-assignments/${id}/`)
}

// ── Access to a ZEV (#761) ────────────────────────────────────────────────

export async function fetchZevAccess(zevId: string, { includeEnded = false } = {}): Promise<ZevAccessGrant[]> {
  const { data } = await api.get<ZevAccessGrant[]>(`/zev/zevs/${zevId}/access/`, {
    params: includeEnded ? { include_ended: 'true' } : undefined,
  })
  return data
}

export async function createZevAccess(zevId: string, input: ZevAccessGrantInput): Promise<ZevAccessGrantCreated> {
  const { data } = await api.post<ZevAccessGrantCreated>(`/zev/zevs/${zevId}/access/`, input)
  return data
}

export async function updateZevAccess(
  zevId: string,
  grantId: string,
  input: { role?: ZevAccessRole; valid_to?: string | null; start_today?: boolean },
): Promise<ZevAccessGrantCreated> {
  const { data } = await api.patch<ZevAccessGrantCreated>(`/zev/zevs/${zevId}/access/${grantId}/`, input)
  return data
}

export async function revokeZevAccess(zevId: string, grantId: string): Promise<void> {
  await api.delete(`/zev/zevs/${zevId}/access/${grantId}/`)
}

export async function resendZevInvitation(zevId: string, grantId: string): Promise<{ email_sent: boolean }> {
  const { data } = await api.post<{ email_sent: boolean }>(`/zev/zevs/${zevId}/access/${grantId}/resend-invitation/`)
  return data
}

// ── Parties and their dated roles (#761, SPEC-2026-10-zev-parties §5.2–5.3) ──

export async function fetchParties(zevId: string): Promise<Party[]> {
  return fetchAllPages<Party>('/zev/parties/', { zev_id: zevId })
}

export async function createParty(input: PartyInput & { zev: string }): Promise<Party> {
  const { data } = await api.post<Party>('/zev/parties/', input)
  return data
}

export async function updateParty(id: string, input: Partial<PartyInput> & { team?: null }): Promise<Party> {
  const { data } = await api.patch<Party>(`/zev/parties/${id}/`, input)
  return data
}

export async function deleteParty(id: string): Promise<void> {
  await api.delete(`/zev/parties/${id}/`)
}

export async function fetchPartyRoles(zevId: string, { includeEnded = false } = {}): Promise<ZevPartyRole[]> {
  return fetchAllPages<ZevPartyRole>('/zev/party-roles/', {
    zev_id: zevId,
    ...(includeEnded ? { include_ended: 'true' } : {}),
  })
}

export async function assignPartyRole(input: {
  zev: string
  party: string
  role: PartyRoleName
  valid_from: string
  valid_to?: string | null
  building?: string | null
}): Promise<ZevPartyRole> {
  const { data } = await api.post<ZevPartyRole>('/zev/party-roles/', input)
  return data
}

/** Ends the role on ``lastDay``; ``null`` when that removed a role that had not started yet. */
export async function endPartyRole(id: string, lastDay: string): Promise<ZevPartyRole | null> {
  const response = await api.post<ZevPartyRole>(`/zev/party-roles/${id}/end/`, { last_day: lastDay })
  return response.status === 204 ? null : response.data
}

/** Points a landowner role at the building it owns; ``null`` clears it. */
export async function setPartyRoleBuilding(id: string, building: string | null): Promise<ZevPartyRole> {
  const { data } = await api.post<ZevPartyRole>(`/zev/party-roles/${id}/building/`, { building })
  return data
}

// ── Buildings (#890, SPEC-2026-10-buildings-and-sites §5.1) ──

export async function fetchBuildings(zevId: string): Promise<Building[]> {
  return fetchAllPages<Building>('/zev/buildings/', { zev_id: zevId })
}

export async function createBuilding(input: BuildingInput): Promise<Building> {
  const { data } = await api.post<Building>('/zev/buildings/', input)
  return data
}

export async function updateBuilding(id: string, input: Partial<BuildingInput>): Promise<Building> {
  const { data } = await api.patch<Building>(`/zev/buildings/${id}/`, input)
  return data
}

export async function deleteBuilding(id: string): Promise<void> {
  await api.delete(`/zev/buildings/${id}/`)
}

/** The coordinates of an address (centre of the mapped building outline), for the building form. Saves nothing. */
export async function locateBuilding(address: { address_line1: string; postal_code: string; city: string }): Promise<{ latitude: number; longitude: number }> {
  const { data } = await api.post<{ latitude: number; longitude: number }>('/zev/buildings/locate/', address)
  return data
}

// ── PV roof planes (SPEC-2026-live-energy-data §4.3) ──

const planesPath = (meteringPointId: string) => `/zev/metering-points/${meteringPointId}/pv-planes/`

export async function fetchPvPlanes(meteringPointId: string): Promise<PvPlane[]> {
  return fetchAllPages<PvPlane>(planesPath(meteringPointId))
}

export async function createPvPlane(meteringPointId: string, input: PvPlaneInput): Promise<PvPlane> {
  const { data } = await api.post<PvPlane>(planesPath(meteringPointId), input)
  return data
}

export async function updatePvPlane(meteringPointId: string, id: string, input: Partial<PvPlaneInput>): Promise<PvPlane> {
  const { data } = await api.patch<PvPlane>(`${planesPath(meteringPointId)}${id}/`, input)
  return data
}

export async function deletePvPlane(meteringPointId: string, id: string): Promise<void> {
  await api.delete(`${planesPath(meteringPointId)}${id}/`)
}

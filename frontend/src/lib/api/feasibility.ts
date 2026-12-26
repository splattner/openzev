import type { FeasibilityInput, FeasibilityPrefill, FeasibilityResult } from '../../types/api'
import { api } from './client'

/**
 * Any signed-in user can read the calculator flag. The server also enforces it on calculations
 * and prefill requests.
 */
export async function fetchFeasibilityCalculatorEnabled(): Promise<boolean> {
  const { data } = await api.get<{ enabled: boolean }>('/feasibility/enabled/')
  return data.enabled
}

export async function calculateFeasibility(payload: FeasibilityInput): Promise<FeasibilityResult> {
  const { data } = await api.post<FeasibilityResult>('/feasibility/calculate/', payload)
  return data
}

export async function fetchFeasibilityPrefill(zevId: string): Promise<FeasibilityPrefill> {
  const { data } = await api.get<FeasibilityPrefill>(`/feasibility/prefill/${zevId}/`)
  return data
}

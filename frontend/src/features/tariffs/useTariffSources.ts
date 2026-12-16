import { useQuery } from '@tanstack/react-query'
import { queryKeys } from '../../lib/api/queryKeys'
import { fetchDynamicTariffSources } from '../../lib/api/tariffs'

export function useTariffSources(enabled = true) {
  return useQuery({
    queryKey: queryKeys.tariffs.dynamicSources(),
    queryFn: fetchDynamicTariffSources,
    staleTime: 5 * 60 * 1000,
    enabled,
  })
}

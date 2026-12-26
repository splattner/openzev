import { useMemo } from 'react'
import { Autocomplete } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { fetchGridOperators } from '../../lib/api/zev'
import { queryKeys } from '../../lib/api/queryKeys'

type GridOperatorFieldProps = {
  /** The operator name as stored on the ZEV — free text, not an id. */
  value: string
  /** ElCom id when the name came from the list, null when it was typed. */
  elcomId?: number | null
  onChange: (next: { grid_operator: string; grid_operator_elcom_id: number | null }) => void
  label: string
  disabled?: boolean
  error?: string
  errorId?: string
}

/**
 * Allow free text for utilities missing from the ElCom list. Derive the ID on every change so
 * editing a suggested name clears a stale match.
 */
export function GridOperatorField({ value, elcomId, onChange, label, disabled = false, error, errorId }: GridOperatorFieldProps) {
  const { t } = useTranslation()

  const operatorsQuery = useQuery({
    queryKey: queryKeys.zev.gridOperators(),
    queryFn: fetchGridOperators,
    // The ElCom fixture changes annually, so cache it for the session.
    staleTime: Infinity,
    gcTime: Infinity,
    retry: false,
  })

  const idsByName = useMemo(() => {
    const map = new Map<string, number>()
    for (const operator of operatorsQuery.data?.operators ?? []) {
      map.set(operator.name, operator.id)
    }
    return map
  }, [operatorsQuery.data])

  const names = useMemo(
    () => (operatorsQuery.data?.operators ?? []).map((operator) => operator.name),
    [operatorsQuery.data],
  )

  return (
    <Autocomplete
      label={label}
      value={value}
      data={names}
      limit={20}
      disabled={disabled}
      error={error}
      errorProps={errorId ? { id: errorId, className: 'field-error', role: 'alert' } : undefined}
      // The list load is best-effort: if it fails the field keeps working as
      // the plain text input it replaced, which is what a ZEV wizard needs.
      description={
        operatorsQuery.isError
          ? t('pages.zevSettings.fields.gridOperatorUnavailable')
          : elcomId != null
            ? t('pages.zevSettings.fields.gridOperatorMatched')
            : t('pages.zevSettings.fields.gridOperatorHint')
      }
      onChange={(next) =>
        onChange({ grid_operator: next, grid_operator_elcom_id: idsByName.get(next) ?? null })
      }
    />
  )
}

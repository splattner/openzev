import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { FormFieldError } from '../../components/FormFieldError'
import type { FormFieldFeedback } from '../../components/useFormErrors'
import { queryKeys } from '../../lib/api/queryKeys'
import { fetchTeams } from '../../lib/api/teams'
import { useAuth } from '../../lib/auth'
import type { Team } from '../../types/api'

export type TeamOption = Pick<Team, 'id' | 'name'>

export function sharedTeamId(value: string) {
    try {
        const url = new URL(value)
        if (url.origin === window.location.origin && url.pathname === '/zev-settings/people') {
            return url.searchParams.get('team') ?? value
        }
    } catch {
        // A plain team ID needs no URL parsing.
    }
    return value
}

export function teamIdError(value: string) {
    if (!value.trim()) return 'teams.chooseOrEnter'
    if (!/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value.trim())) return 'teams.invalidId'
}

interface Props {
    knownTeams: TeamOption[]
    value: string
    onChange: (id: string) => void
    field: FormFieldFeedback
    exclude?: string[]
}

/** Only use names already visible through this ZEV or the signed-in account. */
export function TeamPicker({ knownTeams, value, onChange, field, exclude = [] }: Props) {
    const { t } = useTranslation()
    const { user } = useAuth()
    const [manual, setManual] = useState(false)
    const teams = useQuery({ queryKey: queryKeys.teams(user?.id), queryFn: fetchTeams })
    const choices = new Map<string, string>()
    for (const { id, name } of [...knownTeams, ...(teams.data ?? [])]) {
        if (!exclude.includes(id)) choices.set(id, name)
    }
    const options = [...choices].sort(([, a], [, b]) => a.localeCompare(b))
    const duplicates = new Set(options
        .filter(([, name], index) => options[index - 1]?.[1] === name)
        .map(([, name]) => name))
    const enterId = manual || choices.size === 0 || (!!value && !choices.has(value))
    return (
        <>
            {choices.size > 0 && (
                <label className="grid-span-full">
                    <span>{t('teams.team')}</span>
                    <select value={enterId ? 'manual' : value} {...(enterId ? {} : field.controlProps)}
                        onChange={event => {
                            const id = event.target.value
                            setManual(id === 'manual')
                            onChange(id === 'manual' ? '' : id)
                        }}>
                        <option value="">{t('teams.choose')}</option>
                        {options.map(([id, name]) => (
                            <option key={id} value={id}>
                                {duplicates.has(name) ? `${name} · ${id}` : name}
                            </option>
                        ))}
                        <option value="manual">{t('teams.byId')}</option>
                    </select>
                    {!enterId && <FormFieldError {...field} />}
                </label>
            )}
            {enterId && (
                <label className="grid-span-full">
                    <span>{t('teams.id')}</span>
                    <input value={value} autoComplete="off" {...field.controlProps}
                        onChange={event => { setManual(true); onChange(sharedTeamId(event.target.value)) }} />
                    {!field.error && !value && <small className="muted">{t('teams.idHint')}</small>}
                    <FormFieldError {...field} />
                </label>
            )}
        </>
    )
}

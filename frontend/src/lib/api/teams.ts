import type { Team, TeamAccessOffer, TeamMember, TeamRole } from '../../types/api'
import { api } from './client'

const base = '/zev/teams/'

export async function fetchTeams(): Promise<Team[]> {
    return (await api.get<Team[]>(base)).data
}

export async function fetchTeamOffers(zev: string) {
    return (await api.get<TeamAccessOffer[]>(`/zev/zevs/${zev}/team-offers/`)).data
}

export async function closeOffer(team: string, offer: string) {
    await api.delete(`${base}${team}/offers/${offer}/`)
}

export async function endTeamAccess(team: string, zev: string) {
    await api.delete(`${base}${team}/communities/${zev}/`)
}

export type TeamChange =
    | { action: 'accept' | 'decline'; team: string; offer: string }
    | { action: 'disconnect'; team: string; zev: string }
    | { action: 'create'; name: string; admin_email: string }
    | { action: 'rename'; team: string; name: string }
    | { action: 'delete'; team: string }
    | { action: 'invite'; team: string; email: string; role: TeamRole }
    | { action: 'role'; team: string; member: string; role: TeamRole }
    | { action: 'remove' | 'resend'; team: string; member: string }

export async function changeTeam(change: TeamChange): Promise<{ email_sent?: boolean }> {
    if (change.action === 'create') {
        return (await api.post<Team & { email_sent: boolean }>(base, {
            name: change.name, admin_email: change.admin_email,
        })).data
    }
    const url = `${base}${change.team}/`
    switch (change.action) {
        case 'accept':
            await api.post(`${url}offers/${change.offer}/`)
            break
        case 'decline':
            await closeOffer(change.team, change.offer)
            break
        case 'disconnect':
            await endTeamAccess(change.team, change.zev)
            break
        case 'rename':
            await api.patch(url, { name: change.name })
            break
        case 'delete':
            await api.delete(url)
            break
        case 'invite':
            return (await api.post<TeamMember & { email_sent: boolean }>(`${url}members/`, {
                email: change.email, role: change.role,
            })).data
        case 'remove':
            await api.delete(`${url}members/${change.member}/`)
            break
        case 'role':
            await api.patch(`${url}members/${change.member}/`, { role: change.role })
            break
        case 'resend':
            return (await api.post<{ email_sent: boolean }>(`${url}members/${change.member}/resend-invitation/`)).data
    }
    return {}
}

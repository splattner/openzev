import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { MantineProvider } from '@mantine/core'
import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { role: 'user' } }) }))
let selectedZevId = 'z1'
vi.mock('../src/lib/managedZev', () => {
    const context = { useManagedZev: () => ({ selectedZevId, selectedZev: { id: selectedZevId, name: 'Sonnenhof' }, relation: 'manager' }) }
    return { ...context, useOptionalManagedZev: context.useManagedZev }
})
let canWrite = true
vi.mock('../src/lib/communityAccess', () => ({
    useCommunityAccess: () => ({ canWriteSelectedCommunity: canWrite, isZevScope: true }),
    useScopeNote: () => undefined,
}))
vi.mock('../src/features/inbox/Outbox', () => ({ Outbox: () => createElement('div', { 'data-testid': 'outbox' }) }))

import { ParticipantDocumentsPage } from '../src/pages/ParticipantDocumentsPage'

const cleanups: Array<() => void> = []
afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => cleanup())
    canWrite = true
    selectedZevId = 'z1'
})

describe('ParticipantDocumentsPage', () => {
    it('is a page of its own: the community, a title and the outbox, with no billing tabs', () => {
        const container = document.createElement('div')
        document.body.appendChild(container)
        const root = createRoot(container)
        act(() => root.render(createElement(MemoryRouter, null, createElement(MantineProvider, null, createElement(ParticipantDocumentsPage)))))
        cleanups.push(() => { act(() => root.unmount()); container.remove() })

        expect(container.querySelector('h1')?.textContent).toBe('nav.documents')
        expect(container.textContent).toMatch(/pages\.participantDocuments\.description(?!ReadOnly)/)
        expect(container.textContent).toContain('Sonnenhof')
        expect(container.querySelector('[data-testid="outbox"]')).not.toBeNull()
        expect(container.querySelector('[role="tablist"]')).toBeNull()
    })

    it('resets the outbox on a switch of community or write access', () => {
        const container = document.createElement('div')
        const root = createRoot(container)
        const render = () => {
            act(() => root.render(createElement(MemoryRouter, null, createElement(MantineProvider, null, createElement(ParticipantDocumentsPage)))))
            return container.querySelector('[data-testid="outbox"]')
        }
        cleanups.push(() => act(() => root.unmount()))
        const first = render()
        expect(first).toBeTruthy()
        expect(render()).toBe(first)
        selectedZevId = 'z2'
        const second = render()
        expect(second).not.toBe(first)
        canWrite = false
        expect(render()).not.toBe(second)
    })

    it('describes only what is listed to a role that cannot issue or upload', () => {
        canWrite = false
        const container = document.createElement('div')
        document.body.appendChild(container)
        const root = createRoot(container)
        act(() => root.render(createElement(MemoryRouter, null, createElement(MantineProvider, null, createElement(ParticipantDocumentsPage)))))
        cleanups.push(() => { act(() => root.unmount()); container.remove() })

        expect(container.textContent).toContain('pages.participantDocuments.descriptionReadOnly')
        expect(container.textContent).not.toMatch(/pages\.participantDocuments\.description(?!ReadOnly)/)
    })
})

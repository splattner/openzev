import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import i18next from 'i18next'
import { describe, expect, it } from 'vitest'
import { de } from '../src/i18n/locales/de'
import { en } from '../src/i18n/locales/en'
import { fr } from '../src/i18n/locales/fr'
import { it as italian } from '../src/i18n/locales/it'
import { auditActionLabel, auditActorLabel, auditTargetLabel } from '../src/features/audit/auditEventText'
import type { AppSettings } from '../src/types/api'

const locales = { de, en, fr, it: italian }
const BACKEND = resolve(__dirname, '..', '..', 'backend')

async function translator(lng: keyof typeof locales) {
    const instance = i18next.createInstance()
    await instance.init({ lng, resources: { [lng]: { translation: locales[lng] } }, interpolation: { escapeValue: false } })
    return instance.t.bind(instance)
}

function backendActionTypes(root = BACKEND): Set<string> {
    const found = new Set<string>()
    const walk = (dir: string) => {
        for (const entry of readdirSync(dir, { withFileTypes: true })) {
            if (entry.name.startsWith('.')) continue
            const path = join(dir, entry.name)
            if (entry.isDirectory()) {
                if (['migrations', 'tests', 'testing', 'testdata', '__pycache__', 'site-packages'].includes(entry.name)) continue
                // Nested namespaces need no package marker.
                if (dir === root && !existsSync(join(path, '__init__.py')) && !existsSync(join(path, 'apps.py'))) continue
                if (!existsSync(join(path, 'pyvenv.cfg'))) walk(path)
                continue
            }
            if (!entry.isFile() || !entry.name.endsWith('.py')) continue
            if (/^test|tests\.py$|fixtures\.py$/.test(entry.name) || ['conftest.py', 'seed_demo.py'].includes(entry.name)) continue
            const source = readFileSync(path, 'utf8')
            // The team helpers use a summary table keyed by the action they pass to the audit writer.
            if (entry.name === 'views_teams.py') {
                for (const match of source.matchAll(/"(team\.[a-z_]+)":/g)) found.add(match[1])
            }
            for (const match of source.matchAll(/\baction_type=["']([a-z_.]+)["']/g)) found.add(match[1])
            for (const match of source.matchAll(/\b(?:audit_action_type|ACTION_[A-Z_]+) = ["']([a-z_.]+)["']/g)) {
                found.add(match[1])
                // AuditedCreateDestroyMixin derives the create and delete types from the update type.
                if (match[1].endsWith('.update') && source.includes('AuditedCreateDestroyMixin')) {
                    const prefix = match[1].slice(0, -'.update'.length)
                    found.add(`${prefix}.create`)
                    found.add(`${prefix}.delete`)
                }
            }
        }
    }
    walk(root)
    return found
}

describe('audit event names', () => {
    it('finds nested project actions and skips virtual environments', ({ onTestFinished }) => {
        const root = mkdtempSync(join(tmpdir(), 'openzev-audit-'))
        onTestFinished(() => rmSync(root, { recursive: true, force: true }))
        const write = (file: string, content = '') => {
            const path = join(root, file)
            mkdirSync(dirname(path), { recursive: true })
            writeFileSync(path, content)
        }
        write('metering/__init__.py')
        write('metering/supplementary/views.py', 'record_audit_event(action_type="supplementary_source.sync")')
        write('scratch/views.py', 'action_type="unrelated.action"')
        write('.venv/pyvenv.cfg')
        write('.venv/lib/python3.15/site-packages/django/contrib/admin/helpers.py', 'ACTION_CHECKBOX_NAME = "_selected_action"')
        write('metering/.cache/vendor.py', 'action_type="vendor.hidden"')
        write('metering/Lib/site-packages/vendor.py', 'action_type="vendor.installed"')
        write('metering/toolchain/pyvenv.cfg')
        write('metering/toolchain/bin/script.py', 'action_type="vendor.nested"')

        expect(backendActionTypes(root)).toEqual(new Set(['supplementary_source.sync']))
    })

    it('labels every discovered action in all four languages', () => {
        // The runtime scan excludes migrations, including the legacy invoice link cleanup.
        const types = [...backendActionTypes(), 'invoice_link.legacy_retired']
        expect(types).toEqual(expect.arrayContaining([
            'audit.export', 'privacy.swept', 'team.create', 'participant.create', 'participant.delete',
            'auth.refresh.reuse', 'auth.sessions.retired',
            'auth.password.recovered', 'auth.mfa.key_rotated', 'import.readings_reanchored', 'supplementary_source.key_rotated',
        ]))
        const missing: string[] = []
        for (const type of types) {
            if (type === 'revoke') continue // The analytics token helper adds its own prefix.
            for (const [lng, locale] of Object.entries(locales)) {
                const label = type.split('.').reduce<unknown>((node, part) => (node as Record<string, unknown> | undefined)?.[part], (locale.pages as { auditLogs: { events: unknown } }).auditLogs.events)
                if (typeof label !== 'string' || !label) missing.push(`${lng}: ${type}`)
            }
        }
        expect(missing).toEqual([])
    })

    it('names an event in the reader\'s language, not in the stored English sentence', async () => {
        const event = { action_type: 'invoice.approve', summary: 'Participant tried to approve an invoice.' }
        expect(auditActionLabel(await translator('de'), event)).toBe('Rechnung freigeben')
        expect(auditActionLabel(await translator('fr'), event)).toBe('Approuver une facture')
    })

    it('falls back to the stored sentence for a type it has no name for, never to the code', async () => {
        const event = { action_type: 'future.thing', summary: 'Did a future thing.' }
        expect(auditActionLabel(await translator('de'), event)).toBe('Did a future thing.')
    })

    it('says who acted when no person did', async () => {
        const t = await translator('de')
        expect(auditActorLabel(t, { actor_display: 'owner@example.com', source: 'api' })).toBe('owner@example.com')
        expect(auditActorLabel(t, { actor_display: '', source: 'celery' })).toBe('System')
        expect(auditActorLabel(t, { actor_display: '', source: 'invoice_link' })).toBe('Rechnungslink')
        expect(auditActorLabel(t, { actor_display: '', source: 'api' })).toBe('Nicht angemeldet')
    })

    it('names a batch run by its period instead of an internal type', () => {
        const settings = { date_format_short: 'dd.MM.yyyy' } as AppSettings
        expect(auditTargetLabel({ target_display: 'INV-00006', metadata_json: {} }, settings)).toBe('INV-00006')
        expect(auditTargetLabel({ target_display: '', metadata_json: { period_start: '2026-07-01', period_end: '2026-09-30' } }, settings))
            .toBe('01.07.2026 – 30.09.2026')
        expect(auditTargetLabel({ target_display: '', metadata_json: {} }, settings)).toBe('')
    })
})

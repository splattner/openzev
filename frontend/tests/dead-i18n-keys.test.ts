import { describe, it, expect } from 'vitest'
import { readFileSync, readdirSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { en } from '../src/i18n/locales/en'

/**
 * Check locale keys against source, tests, screenshots and the backend field catalog. Accept
 * exact matches, i18next plural variants and keys with a dynamic translation prefix, including
 * template literals passed through variables.
 *
 * Use the full literal prefix of each dynamic call. Shortening auth.oauth.errors. to auth. would
 * hide unrelated dead keys. Remove unused keys from every locale or make a missed usage
 * explicit.
 */

const ROOT = resolve(__dirname, '..')
const SRC = join(ROOT, 'src')
const BACKEND_FIELD_CATALOG_DATA = resolve(ROOT, '..', 'backend', 'invoices', 'field_catalog_data.py')

function sourceFiles(dir: string): string[] {
    return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
        const p = join(dir, entry.name)
        if (entry.isDirectory()) return sourceFiles(p)
        // skip locale data and this test's own doc comments
        return /\.(tsx?|ts)$/.test(entry.name) && !p.includes('i18n/locales') && !p.endsWith('dead-i18n-keys.test.ts') ? [p] : []
    })
}

const backendKeys = [...readFileSync(BACKEND_FIELD_CATALOG_DATA, 'utf8')
    .matchAll(/"(?:description_key|group_title_key)":\s*"([^"]+)"/g)].map((m) => m[1])

const corpus = [
    ...sourceFiles(SRC),
    ...sourceFiles(join(ROOT, 'tests')),
    ...sourceFiles(join(ROOT, 'screenshots')),
]
    .map((f) => readFileSync(f, 'utf8'))
    .join('\n') + '\n' + backendKeys.join('\n')

function flatten(obj: Record<string, unknown>, prefix = ''): string[] {
    return Object.entries(obj).flatMap(([k, v]) => {
        const kp = prefix ? `${prefix}.${k}` : k
        return v && typeof v === 'object' ? flatten(v as Record<string, unknown>, kp) : [kp]
    })
}

function localeKeys(): string[] {
    return flatten(en as Record<string, unknown>)
}

const dynamicPrefixes: Record<string, true> = {}
function addPrefixes(literalHead: string): void {
    const p = literalHead.endsWith('.') ? literalHead : `${literalHead}.`
    dynamicPrefixes[p] = true
}
// Match direct calls with optional casts and translation options. Require a word boundary and a
// key-shaped prefix to exclude URL paths in test() and post().
const KEY_HEAD = /^[a-z][a-zA-Z0-9]*(\.[a-zA-Z0-9_]+)*\.?$/
for (const m of corpus.matchAll(/(^|[^a-zA-Z0-9_])t\(`([^`]*?)\$\{[^}]*\}[^`]*`[^)]*\)/g)) {
    if (KEY_HEAD.test(m[2])) addPrefixes(m[2])
}
// indirect: ... = `prefix.${expr}` (variable later passed to t)
for (const m of corpus.matchAll(/[=:]\s*`([a-z][a-zA-Z0-9]*(?:\.[a-zA-Z0-9_]+)*)\.\$\{[^}]*\}[^`]*`/g)) addPrefixes(m[1])

/** Tokenize once instead of rescanning the entire corpus for every locale key.
 * A dot is allowed after a match, but never before one (the existing boundary
 * contract), so full tokens and their dotted prefixes are exact candidates. */
function collectUsedKeys(source: string): Set<string> {
    const keys = new Set<string>()
    for (const [token] of source.matchAll(/[a-zA-Z0-9_.]+/g)) {
        keys.add(token)
        for (let index = token.indexOf('.'); index >= 0; index = token.indexOf('.', index + 1)) {
            keys.add(token.slice(0, index))
        }
    }
    return keys
}

const usedKeys = collectUsedKeys(corpus)

function used(k: string): boolean {
    return usedKeys.has(k)
}

function isLive(key: string): boolean {
    if (used(key)) return true
    const base = key.replace(/_(one|other|zero|two|few|many)$/, '')
    if (base !== key && used(base)) return true
    for (const p of Object.keys(dynamicPrefixes)) if (key.startsWith(p)) return true
    return false
}

describe('i18n locale keys', () => {
    it('are all reachable from code (no dead keys)', () => {
        // Catch catalog format changes before they mark every backend key as unused.
        expect(backendKeys.length).toBeGreaterThan(100)
        const dead = localeKeys().filter((k) => !isLive(k))
        expect(dead).toEqual([])
    })

    it('flags a planted unreachable key as dead (negative path)', () => {
        expect(corpus).not.toContain('__probe__')
        const [probe] = flatten({ __probe__: { plantedKey: 'x' } })
        expect(probe).toBe('__probe__.plantedKey')
        expect(isLive(probe)).toBe(false)
    })

    it('does not mark whole trees live from plain strings', () => {
        expect(corpus).toContain('admin')
        expect(dynamicPrefixes['admin.']).toBeUndefined()
        expect(isLive('admin.__deadPrefixProbe__')).toBe(false)
    })

    it('preserves exact-key boundaries when indexing the corpus', () => {
        const keys = collectUsedKeys("'common.retry' common.child.deep common.retries common.retry_other xcommon.retry .common.hidden")
        expect(keys.has('common.retry')).toBe(true)
        expect(keys.has('common.child')).toBe(true)
        expect(keys.has('common.retr')).toBe(false)
        expect(keys.has('common.hidden')).toBe(false)
        expect(collectUsedKeys('xcommon.retry common.retry_other').has('common.retry')).toBe(false)
    })
})

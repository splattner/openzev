#!/usr/bin/env node
// Write the hand-written release notes followed by release-please's change list to stdout.
// Usage: node scripts/release-notes-body.mjs <version> --generated <file> [--repo owner/name]

import fs from 'fs'
import path from 'path'

const args = process.argv.slice(2)
const version = args[0]
const flag = (name, fallback) => {
  const i = args.indexOf(`--${name}`)
  return i === -1 ? fallback : args[i + 1]
}

if (!version || version.startsWith('--')) {
  console.error('usage: release-notes-body.mjs <version> --generated <file> [--repo owner/name]')
  process.exit(2)
}

const repo = flag('repo', 'splattner/openzev')
const generatedPath = flag('generated')
const tag = `v${version}`
const notesDir = path.join('docs', 'release-notes')
const notesPath = path.join(notesDir, `${version}.md`)

if (!fs.existsSync(notesPath)) {
  console.error(`No draft at ${notesPath}. Run the release-notes skill in draft mode first.`)
  process.exit(1)
}
if (!generatedPath || !fs.existsSync(generatedPath)) {
  console.error('--generated must point at a file holding release-please\'s generated body.')
  process.exit(1)
}

let notes = fs.readFileSync(notesPath, 'utf8')

// The state block lets authors resume a draft. Keep it out of the published notes.
notes = notes.replace(/\n*<!--\s*release-notes-state[\s\S]*?-->\s*$/, '\n')

// Release bodies resolve relative images from the repository root, while drafts
// resolve them from the notes directory. Resolve .. before building the URL
// so it cannot remove the release tag from the path.
const missing = []
notes = notes.replace(/!\[([^\]]*)\]\(([^)\s]+)(\s+"[^"]*")?\)/g, (match, alt, target, title) => {
  if (/^(https?:)?\/\//.test(target) || target.startsWith('data:')) return match
  const repoRelative = path.posix.normalize(path.posix.join(notesDir, target))
  if (!fs.existsSync(repoRelative)) missing.push(`${target} (resolved to ${repoRelative})`)
  return `![${alt}](https://raw.githubusercontent.com/${repo}/${tag}/${repoRelative}${title ?? ''})`
})

if (missing.length) {
  console.error(`Referenced image(s) not found under ${notesDir}:`)
  for (const m of missing) console.error(`  - ${m}`)
  process.exit(1)
}

const generated = fs.readFileSync(generatedPath, 'utf8').trim()
process.stdout.write(`${notes.trimEnd()}\n\n## Full change list\n\n${generated}\n`)

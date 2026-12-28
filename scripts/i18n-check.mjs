// Lists interface strings that have no French or Arabic translation. Usage: node scripts/i18n-check.mjs
import { readdirSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
const src = path.join(path.dirname(fileURLToPath(import.meta.url)), '../frontend/src')
const files = readdirSync(src, { recursive: true }).map(String).filter(f => /\.tsx?$/.test(f) && !f.endsWith('dict.ts'))
const keys = new Set()
const add = s => { const v = s.replace(/\\'/g, "'"); if (/\p{L}/u.test(v) && !/^[a-z]+(_[a-z]+)+$/.test(v)) keys.add(v) }
for (const f of files) {
  const s = readFileSync(path.join(src, f), 'utf8')
  for (const x of s.matchAll(/(?<![\w.$])(?:h\.)?(?:t|tr|m)\(/g)) {
    let i = x.index + x[0].length, d = 1
    const st = i
    while (d && i < s.length) { const c = s[i]; if (c === "'" || c === '"' || c === '`') { const q = c; i++; while (s[i] !== q) i += s[i] === '\\' ? 2 : 1 } else if ('([{'.includes(c)) d++; else if (')]}'.includes(c)) d--; i++ }
    const body = s.slice(st, i - 1).replace(/,\s*\{[\s\S]*$/, '').replace(/[!=]==\s*'[^']*'/g, '').replace(/\[[^\]]*\]/g, '')
    for (const y of body.matchAll(/'((?:[^'\\]|\\.)*)'|"([^"]*)"/g)) add(y[1] ?? y[2])
  }
  for (const y of s.matchAll(/<Row k="([^"]+)"/g)) add(y[1])
}
const dict = (await import('../frontend/src/lib/dict.ts')).default
const missing = [...keys].filter(k => !dict[k])
console.log(missing.length ? missing.sort().join('\n') : `All ${keys.size} strings are translated.`)
process.exitCode = missing.length ? 1 : 0

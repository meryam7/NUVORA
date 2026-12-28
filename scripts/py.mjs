// Runs the backend virtualenv's Python on any OS.
import { spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const exe = [path.join(root, 'backend/.venv/Scripts/python.exe'), path.join(root, 'backend/.venv/bin/python')].find(existsSync)
if (!exe) { console.error('Python environment missing. Run: npm run setup'); process.exit(1) }
process.exit(spawnSync(exe, process.argv.slice(2), { stdio: 'inherit', cwd: root }).status ?? 1)

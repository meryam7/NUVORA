// Local Postgres for development only. Not needed once DATABASE_URL points to Supabase.
import EmbeddedPostgres from 'embedded-postgres'
import { existsSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
const databaseDir = path.join(process.env.LOCALAPPDATA || os.homedir(), 'nuvora-postgres')
const pg = new EmbeddedPostgres({ databaseDir, user: 'postgres', password: 'postgres', port: 54329, persistent: true,
  initdbFlags: ['--encoding=UTF8', '--locale=C'], onLog: () => {}, onError: (e) => e && console.error(String(e)) })
const fresh = !existsSync(path.join(databaseDir, 'PG_VERSION'))
if (fresh) await pg.initialise()
await pg.start()
if (fresh) { await pg.createDatabase('nuvora'); await pg.createDatabase('nuvora_test') }
console.log('Local Postgres ready on localhost:54329 (databases: nuvora, nuvora_test)')
for (const s of ['SIGINT', 'SIGTERM']) process.on(s, async () => { await pg.stop(); process.exit(0) })
setInterval(() => {}, 1 << 30)

import { useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { qs, useGet } from '../lib/api'
import { m, useI18n } from '../lib/i18n'
import { ErrorBox, Loading, Pager, Panel, SearchBox } from '../ui/kit'
import { Page } from './Shell'

export const words = (s: string) => { const x = s.replace(/_/g, ' '); return x[0].toUpperCase() + x.slice(1) }
const show = (v: any): string => (v == null || v === '' ? '–' : typeof v === 'object' ? JSON.stringify(v).slice(0, 160) : v === true ? 'yes' : v === false ? 'no' : String(v).slice(0, 160))
export function AuditEntry({ r, full }: { r: any; full?: boolean }) {
  const { t, time } = useI18n(), keys = [...new Set([...Object.keys(r.before ?? {}), ...Object.keys(r.after ?? {})])]
  const head = <span className="flex flex-wrap items-baseline justify-between gap-x-4"><span><strong className="font-medium text-navy">{t(words(r.action))}</strong>{r.entity && <span> · {t(words(r.entity))}</span>}{r.entity_label && <span className="text-mute"> {r.entity_label}</span>}</span><span className="text-mute">{time(r.created_at)}</span><span className="basis-full text-mute">{r.user_label}{full && `, ${t(words(r.role))}`}</span></span>
  return <li className="border-b border-line/60 px-5 py-3 text-sm last:border-0">{keys.length ? <details><summary className="flex items-start gap-2"><ChevronDown aria-hidden className="mt-0.5 size-4 shrink-0 text-mute" /><span className="flex-1">{head}</span></summary><table className="mt-2 w-full text-start"><tbody>{keys.map(k => <tr key={k} className="border-t border-line/50 align-top"><th className="w-1/4 py-1.5 pe-3 text-start font-normal text-mute">{words(k)}</th>{r.before && Object.keys(r.before).length > 0 && <td className="py-1.5 pe-3 break-all text-mute line-through decoration-mute/40">{show(r.before[k])}</td>}<td className="py-1.5 break-all">{r.after ? show(r.after[k]) : ''}</td></tr>)}</tbody></table></details> : head}</li>
}
export default function Audit() {
  const { t } = useI18n(), [f, set] = useState<any>({ page: 1 }), up = (p: any) => set({ ...f, page: 1, ...p }), { data, error } = useGet('/api/staff/admin/audit?' + qs(f), { live: true })
  return <Page title={t('Activity log')} text={t('Who did what, and when. Open an entry to see the previous and new values.')}><Panel pad={false}><div className="flex flex-wrap gap-3 border-b border-line p-4"><SearchBox value={f.q ?? ''} onChange={q => up({ q })} placeholder={t('Person or record')} />{([['entity', m('All records'), data?.entities], ['action', m('All actions'), data?.actions], ['role', m('All roles'), ['admin', 'manager', 'client', 'guest', 'system']]] as const).map(([k, l, o]) => <select key={k} aria-label={t(l)} className="input w-auto" value={f[k] ?? ''} onChange={e => up({ [k]: e.target.value })}><option value="">{t(l)}</option>{o?.map((x: string) => <option key={x} value={x}>{t(words(x))}</option>)}</select>)}<input type="date" aria-label={t('From')} className="input w-auto" value={f.from ?? ''} onChange={e => up({ from: e.target.value })} /><input type="date" aria-label={t('To')} className="input w-auto" value={f.to ?? ''} onChange={e => up({ to: e.target.value })} /></div>
    {error ? <ErrorBox error={error} /> : !data ? <Loading /> : <><ul>{data.rows.map((r: any) => <AuditEntry key={r.id} r={r} full />)}</ul>{!data.rows.length && <p className="p-10 text-center text-mute">{t('Nothing matches these filters.')}</p>}<Pager {...data} onPage={page => set({ ...f, page })} /></>}</Panel></Page>
}

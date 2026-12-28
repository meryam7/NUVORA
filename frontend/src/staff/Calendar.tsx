import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Fragment, useState } from 'react'
import { Link } from 'react-router-dom'
import { useGet } from '../lib/api'
import { addDays, isoDate, nightsBetween, useI18n } from '../lib/i18n'
import { Button, cx, ErrorBox, IconButton, Loading, Panel } from '../ui/kit'
import { Page } from './Shell'

export default function Calendar() {
  const { t, date, rtl } = useI18n(), today = isoDate(new Date()), [start, set] = useState(addDays(today, -1)), [days, setDays] = useState(14)
  const { data: d, error, refetch } = useGet(`/api/staff/calendar?start=${start}&days=${days}`, { live: true })
  const [P, N] = rtl ? [ChevronRight, ChevronLeft] : [ChevronLeft, ChevronRight]
  const col = `9rem repeat(${days}, minmax(${days > 20 ? 2.4 : 3.6}rem, 1fr))`
  const bar = (s: any) => { const a = Math.max(0, nightsBetween(d.start, s.check_in)), b = Math.min(days, nightsBetween(d.start, s.check_out)); return { gridColumn: `${a + 2} / ${b + 2}` } }
  const Bar = ({ s, row }: { s: any; row?: number }) => <Link to={`/staff/reservations/${s.id}`} title={`${s.reference} · ${s.contact_name} · ${date(s.check_in)} – ${date(s.check_out)}`} style={{ ...bar(s), gridRow: row ?? 1 }} className={cx('z-10 my-1 truncate rounded-sm px-2 text-xs leading-7 hover:opacity-85', s.status === 'completed' ? 'bg-[#cfc6b5] text-ink' : s.checked_in_at ? 'bg-sage-dark text-white' : 'bg-navy text-ivory')}>{s.contact_name}</Link>
  return <Page title={t('Calendar')} actions={<><Button variant="outline" onClick={() => set(addDays(today, -1))}>{t('Today')}</Button><input type="date" aria-label={t('Start date')} className="input w-auto" value={start} onChange={e => e.target.value && set(e.target.value)} /><select aria-label={t('Period')} className="input w-auto" value={days} onChange={e => setDays(+e.target.value)}>{[7, 14, 30].map(n => <option key={n} value={n}>{t('{n} days', { n })}</option>)}</select><IconButton label={t('Earlier')} onClick={() => set(addDays(start, -days))}><P /></IconButton><IconButton label={t('Later')} onClick={() => set(addDays(start, days))}><N /></IconButton></>}>
    <ul className="mb-3 flex flex-wrap gap-5 text-sm text-mute">{[['bg-navy', 'Confirmed'], ['bg-sage-dark', 'In house'], ['bg-[#cfc6b5]', 'Completed']].map(([c, l]) => <li key={l} className="flex items-center gap-2"><span className={cx('h-3 w-5 rounded-sm', c)} />{t(l)}</li>)}</ul>
    {error ? <ErrorBox error={error} retry={refetch} /> : !d ? <Loading /> : <Panel pad={false}><div className="overflow-x-auto"><div className="min-w-max text-sm">
      <div className="grid border-b border-line" style={{ gridTemplateColumns: col }}><div className="sticky start-0 z-20 bg-white px-3 py-2 text-mute">{t('Room')}</div>{d.days.map((x: string) => <div key={x} className={cx('py-2 text-center', x === today && 'bg-gold/25 font-semibold')}><span className="block text-xs text-mute">{date(x, { weekday: 'short' })}</span>{date(x, { day: 'numeric' })}</div>)}</div>
      {d.categories.map((c: any) => { const rooms = d.rooms.filter((r: any) => r.category_id === c.id), loose = d.stays.filter((s: any) => s.category_id === c.id && s.room_ids.length < s.quantity)
        return <Fragment key={c.id}><div className="grid border-b border-line bg-ivory" style={{ gridTemplateColumns: col }}><div className="sticky start-0 z-20 truncate bg-ivory px-3 py-2 font-medium text-navy">{t(c.name)}</div>{c.taken.map((n: number, i: number) => <div key={i} title={t('{n} rooms available', { n: Math.max(0, c.total - n) })} className={cx('tnum py-2 text-center text-xs', c.total - n <= 0 ? 'font-semibold text-danger' : 'text-mute')}>{Math.max(0, c.total - n)}/{c.total}</div>)}</div>
          {loose.length > 0 && <div className="grid border-b border-line/60" style={{ gridTemplateColumns: col }}><div className="sticky start-0 z-20 bg-white px-3 py-2 text-warn">{t('No room yet')}</div>{loose.map((s: any, k: number) => <Bar key={s.item_id} s={s} row={k + 1} />)}</div>}
          {rooms.map((r: any) => <div key={r.id} className="grid min-h-9 border-b border-line/60" style={{ gridTemplateColumns: col }}><div className="sticky start-0 z-20 row-start-1 flex items-center justify-between bg-white px-3"><span className="tnum">{r.number}</span>{r.status !== 'active' && <span className="text-xs text-warn">{t(r.status === 'maintenance' ? 'Maintenance' : 'Inactive')}</span>}</div>{d.days.map((x: string, i: number) => <div key={x} style={{ gridColumn: i + 2, gridRow: 1 }} className={cx('border-s border-line/50', x === today && 'bg-gold/12')} />)}{d.stays.filter((s: any) => s.room_ids.includes(r.id)).map((s: any) => <Bar key={s.item_id} s={s} />)}</div>)}</Fragment> })}
    </div></div></Panel>}<p className="mt-3 text-sm text-mute">{t('Numbers show free rooms out of the total for each night.')}</p></Page>
}

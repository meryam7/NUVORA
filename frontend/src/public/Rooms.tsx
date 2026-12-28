import { BedDouble, Check, Maximize, Users } from 'lucide-react'
import { useState } from 'react'
import { Link, Navigate, useOutletContext, useParams } from 'react-router-dom'
import { useAvailability, type Category, type Site } from '../lib/booking'
import { addDays, useI18n } from '../lib/i18n'
import { cx, LinkButton } from '../ui/kit'

export function RoomFacts({ r }: { r: Category }) {
  const { t } = useI18n()
  return <ul className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-mute"><li className="flex items-center gap-2"><Users size={16} />{t('Up to {n} guests', { n: r.max_occupancy })}</li><li className="flex items-center gap-2"><BedDouble size={16} />{t(r.beds)}</li><li className="flex items-center gap-2"><Maximize size={16} />{r.size_m2} m²</li></ul>
}
function Dates({ site, a, b, set }: { site: Site; a: string; b: string; set: (a: string, b: string) => void }) {
  const { t } = useI18n()
  return <div className="flex flex-wrap gap-3">
    <label className="text-sm text-mute">{t('Check-in')}<input className="input mt-1" type="date" min={site.today} value={a} onChange={e => e.target.value && set(e.target.value, e.target.value >= b ? addDays(e.target.value, 1) : b)} /></label>
    <label className="text-sm text-mute">{t('Check-out')}<input className="input mt-1" type="date" min={addDays(a, 1)} value={b} onChange={e => e.target.value && set(a, e.target.value)} /></label></div>
}
export function Free({ n }: { n?: number }) {
  const { t } = useI18n()
  if (n == null) return null
  return <span className={cx('text-sm', n === 0 ? 'text-danger' : n <= 2 ? 'text-warn' : 'text-ok')}>{n === 0 ? t('Fully booked on these dates') : n === 1 ? t('Last room on these dates') : t('{n} rooms available', { n })}</span>
}

export default function Rooms() {
  const site = useOutletContext<Site>()
  const { t, loc, money } = useI18n()
  const [[a, b], set] = useState([addDays(site.today, 7), addDays(site.today, 10)])
  const { data } = useAvailability(a, b)
  return <div className="wrap py-14 lg:py-20">
    <div className="flex flex-wrap items-end justify-between gap-8"><div><h1 className="font-display text-5xl text-navy sm:text-6xl">{t('Rooms and suites')}</h1><p className="mt-3 max-w-xl text-mute">{t('Pick your dates to see prices and availability.')}</p></div><Dates site={site} a={a} b={b} set={(x, y) => set([x, y])} /></div>
    <div className="mt-14 space-y-16">{site.categories.map(r => {
      const v = data?.categories[r.id]
      return <article key={r.id} className="grid gap-6 lg:grid-cols-[7fr_5fr] lg:gap-14"><Link to={`/rooms/${r.slug}`} className="block overflow-hidden"><img src={r.images[0]} alt={loc(r, 'name')} loading="lazy" className="aspect-[3/2] w-full object-cover transition-transform duration-700 ease-out hover:scale-[1.02]" /></Link>
        <div className="flex flex-col justify-center"><h2 className="font-display text-3xl text-navy"><Link to={`/rooms/${r.slug}`}>{loc(r, 'name')}</Link></h2><p className="mt-3 mb-5 max-w-prose leading-relaxed">{loc(r, 'description')}</p><RoomFacts r={r} />
          <div className="mt-6 flex flex-wrap items-end justify-between gap-4 border-t border-line pt-5"><div><p><span className="tnum font-display text-2xl text-navy">{money(Math.round(v?.average ?? r.base_price))}</span> <span className="text-sm text-mute">{t('per night')}</span></p><Free n={v?.free} /></div>
            <div className="flex gap-2"><LinkButton variant="ghost" to={`/rooms/${r.slug}`}>{t('Details')}</LinkButton>{v?.free !== 0 && <LinkButton to={`/book?room=${r.slug}&in=${a}&out=${b}`}>{t('Choose')}</LinkButton>}</div></div></div></article>
    })}</div></div>
}

export function RoomDetail() {
  const site = useOutletContext<Site>()
  const { slug } = useParams()
  const { t, loc, money } = useI18n()
  const [img, setImg] = useState(0)
  const [[a, b], set] = useState([addDays(site.today, 7), addDays(site.today, 10)])
  const { data } = useAvailability(a, b)
  const r = site.categories.find(c => c.slug === slug)
  if (!r) return <Navigate to="/rooms" replace />
  const v = data?.categories[r.id]
  return <div className="wrap py-10 lg:py-14">
    <Link to="/rooms" className="inline-block py-2 text-sm text-mute hover:underline">{t('All rooms')}</Link>
    <h1 className="mt-2 font-display text-5xl text-navy sm:text-6xl">{loc(r, 'name')}</h1>
    <div className="mt-8 grid gap-10 lg:grid-cols-[1fr_22rem] lg:gap-14">
      <div className="min-w-0"><img src={r.images[img] ?? r.images[0]} alt={loc(r, 'name')} className="aspect-[3/2] w-full object-cover" />
        {r.images.length > 1 && <div className="mt-3 flex gap-3">{r.images.map((s, i) => <button key={s} onClick={() => setImg(i)} aria-label={t('Photo {n}', { n: i + 1 })} aria-pressed={i === img} className={cx('border-2', i === img ? 'border-gold' : 'border-transparent')}><img src={s} alt="" className="h-20 w-28 object-cover" /></button>)}</div>}
        <p className="mt-8 max-w-[62ch] text-lg leading-relaxed">{loc(r, 'description')}</p><div className="mt-6"><RoomFacts r={r} /></div>
        <h2 className="mt-12 font-display text-2xl text-navy">{t('In your room')}</h2><ul className="mt-4 grid gap-x-8 sm:grid-cols-2">{r.amenities.map(x => <li key={x} className="flex items-center gap-3 border-b border-line py-3"><Check size={16} className="text-sage-dark" />{t(x)}</li>)}</ul>
        <h2 className="mt-12 font-display text-2xl text-navy">{t('Add to your stay')}</h2><ul className="mt-4 grid gap-x-8 sm:grid-cols-2">{site.services.slice(0, 8).map(s => <li key={s.id} className="flex justify-between gap-4 border-b border-line py-3"><span>{loc(s, 'name')}</span><span className="tnum shrink-0 text-mute">{s.price ? money(s.price) : t('Free')}</span></li>)}</ul></div>
      <aside className="h-fit border border-line bg-white p-6 lg:sticky lg:top-24"><p><span className="tnum font-display text-3xl text-navy">{money(Math.round(v?.average ?? r.base_price))}</span> <span className="text-sm text-mute">{t('per night')}</span></p><div className="my-5"><Dates site={site} a={a} b={b} set={(x, y) => set([x, y])} /></div>
        {v && <p className="flex justify-between border-t border-line py-3"><span>{t('Room, {n} nights', { n: data.nights })}</span><span className="tnum">{money(v.total)}</span></p>}<Free n={v?.free} />
        {v?.free === 0 ? <p className="mt-4 text-sm text-mute">{t('Try other dates or another room.')}</p> : <LinkButton className="mt-5 w-full" to={`/book?room=${r.slug}&in=${a}&out=${b}`}>{t('Book this room')}</LinkButton>}</aside>
    </div></div>
}

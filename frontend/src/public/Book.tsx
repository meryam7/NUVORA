import { BedSingle, BellRing, Cake, Car, Dumbbell, Flower2, Map as MapIcon, Shirt, Sparkles, SquareParking, Sunrise, Sunset, UtensilsCrossed, Waves, type LucideIcon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate, useOutletContext, useSearchParams } from 'react-router-dom'
import { defaultStay, useAvailability, useCart, useQuote, type Site, type Stay } from '../lib/booking'
import { addDays, m, nightsBetween, useI18n } from '../lib/i18n'
import { Button, cx, Stepper } from '../ui/kit'
import { toast } from '../ui/toast'
import { Lines, Totals } from './Price'
import { Free } from './Rooms'

export const ICONS: Record<string, LucideIcon> = { BedSingle, BellRing, Cake, Car, Dumbbell, Flower2, Map: MapIcon, Shirt, Sparkles, SquareParking, Sunrise, Sunset, UtensilsCrossed, Waves }
export const UNIT: Record<string, string> = { stay: m('per stay'), night: m('per night'), person: m('per guest'), person_night: m('per guest per night'), unit: m('each') }

export default function Book() {
  const site = useOutletContext<Site>()
  const { t, loc, money } = useI18n()
  const cart = useCart()
  const go = useNavigate()
  const [sp] = useSearchParams()
  const editKey = sp.get('edit')
  const [s, set] = useState<Stay>(() => {
    const e = cart.items.find(i => i.key === editKey)
    if (e) return e
    const d = defaultStay(site), a = sp.get('in'), b = sp.get('out')
    const last = cart.items.at(-1)
    return { ...d, ...(a && b && b > a && a >= site.today ? { check_in: a, check_out: b } : last ? { check_in: last.check_in, check_out: last.check_out } : {}),
      adults: Math.max(1, Number(sp.get('adults')) || d.adults), children: Number(sp.get('children')) || 0, category_id: site.categories.find(c => c.slug === sp.get('room'))?.id ?? '' }
  })
  const up = (p: Partial<Stay>) => set(x => ({ ...x, ...p }))
  const { data: av } = useAvailability(s.check_in, s.check_out)
  const cat = site.categories.find(c => c.id === s.category_id)
  const { data: q, error, isFetching } = useQuote(cat ? [s] : [])
  const n = nightsBetween(s.check_in, s.check_out), guests = s.adults + s.children
  const need = (max: number) => Math.max(Math.ceil(guests / max), 1)
  const full = q?.conflicts?.length > 0
  const ready = cat && q && !error && !full && !isFetching
  useEffect(() => { if (s.quantity > s.adults) up({ quantity: s.adults }) }, [s.adults])
  const toggle = (id: string) => up({ services: s.services.some(x => x.service_id === id) ? s.services.filter(x => x.service_id !== id) : [...s.services, { service_id: id, quantity: 1 }] })
  const save = () => { cart.save(s, editKey); toast(t(editKey ? 'Selection updated.' : 'Added to your booking.')); go('/cart') }
  const H = ({ children }: { children: string }) => <h2 className="mb-5 font-display text-2xl text-navy">{children}</h2>
  const soon = nightsBetween(site.today, s.check_in)

  return <div className="wrap py-10 pb-32 lg:py-16">
    <h1 className="font-display text-5xl text-navy sm:text-6xl">{t(editKey ? 'Change your selection' : 'Book your stay')}</h1>
    <div className="mt-10 grid gap-12 lg:grid-cols-[1fr_23rem] lg:gap-16">
      <div className="min-w-0 space-y-14">
        <section><H>{t('Dates and guests')}</H>
          <div className="grid gap-5 sm:grid-cols-2">
            <label className="text-sm font-medium text-navy">{t('Check-in')}<input type="date" className="input mt-1.5" min={site.today} value={s.check_in} onChange={e => e.target.value && up({ check_in: e.target.value, check_out: e.target.value >= s.check_out ? addDays(e.target.value, 1) : s.check_out })} /></label>
            <label className="text-sm font-medium text-navy">{t('Check-out')}<input type="date" className="input mt-1.5" min={addDays(s.check_in, 1)} value={s.check_out} onChange={e => e.target.value && up({ check_out: e.target.value })} /></label></div>
          <div className="mt-6 flex flex-wrap gap-8">{([['adults', m('Adults'), 1, 20], ['children', m('Children'), 0, 12], ['quantity', m('Rooms'), 1, Math.min(10, s.adults)]] as const).map(([k, l, lo, hi]) => <div key={k}><p className="mb-1.5 text-sm font-medium text-navy">{t(l)}</p><Stepper label={t(l)} value={s[k]} min={lo} max={hi} onChange={v => up({ [k]: v })} /></div>)}</div></section>

        <section><H>{t('Your room')}</H><div role="radiogroup" aria-label={t('Your room')} className="border-t border-line">{site.categories.map(c => {
          const v = av?.categories[c.id], small = guests > c.max_occupancy * s.quantity, off = v && v.free < s.quantity, on = c.id === s.category_id
          return <label key={c.id} className={cx('grid grid-cols-[6.5rem_1fr] items-center gap-4 border-b border-line py-4 sm:grid-cols-[10rem_1fr_auto] sm:gap-6', on && 'bg-white ring-2 ring-navy ring-inset', (off || small) && !on && 'opacity-60')}>
            <img src={c.images[0]} alt="" className={cx('h-24 w-full object-cover sm:h-28', on && 'ms-2')} />
            <span className="min-w-0 pe-3"><span className="flex items-center gap-3 font-display text-xl text-navy"><input type="radio" name="room" className="size-4 accent-navy" checked={on} disabled={off || small} onChange={() => up({ category_id: c.id })} />{loc(c, 'name')}</span>
              <span className="mt-1 block text-sm text-mute">{t('Up to {n} guests', { n: c.max_occupancy })}, {t(c.beds)}, {c.size_m2} m²</span>
              {small ? <span className="text-sm text-warn">{need(c.max_occupancy) <= s.adults ? t('Choose {n} rooms for {g} guests', { n: need(c.max_occupancy), g: guests }) : t('Too small for your group')}</span> : <Free n={v?.free} />}</span>
            <span className="tnum col-start-2 sm:col-start-3 sm:pe-5 sm:text-end">{money(Math.round(v?.average ?? c.base_price))}<span className="text-sm text-mute sm:block"> {t('per night')}</span></span></label>
        })}</div></section>

        <section><H>{t('Meals')}</H><div role="radiogroup" aria-label={t('Meals')} className="border-t border-line">{site.meal_plans.map(p => <label key={p.id} className="flex items-start gap-4 border-b border-line py-4"><input type="radio" name="meal" className="mt-1.5 size-4 accent-navy" checked={p.id === s.meal_plan_id} onChange={() => up({ meal_plan_id: p.id })} />
          <span className="flex-1"><span className="font-medium text-navy">{loc(p, 'name')}</span><span className="block text-sm text-mute">{loc(p, 'description')}</span>{p.includes.length > 0 && <span className="mt-1 block text-sm">{t('Includes')}: {p.includes.map(x => t(x)).join(', ')}</span>}</span>
          <span className="tnum shrink-0 text-end">{p.price_adult ? <>{money(p.price_adult)}<span className="block text-sm text-mute">{t('per adult per night')}</span>{p.price_child !== p.price_adult && <span className="block text-sm text-mute">{t('{p} per child', { p: money(p.price_child) })}</span>}</> : t('No extra cost')}</span></label>)}</div></section>

        <section><H>{t('Extras')}</H><div className="grid gap-x-8 border-t border-line sm:grid-cols-2">{site.services.map(v => {
          const x = s.services.find(k => k.service_id === v.id), I = ICONS[v.icon] ?? Sparkles, late = soon < v.min_notice_days
          return <div key={v.id} className={cx('flex flex-col border-b border-line py-4', late && 'opacity-55')}><label className="flex items-start gap-3"><input type="checkbox" className="mt-1.5 size-4 accent-navy" disabled={late && !x} checked={!!x} onChange={() => toggle(v.id)} />
            <span className="flex-1"><span className="flex items-center gap-2 font-medium text-navy"><I size={17} className="text-bronze" aria-hidden />{loc(v, 'name')}</span><span className="block text-sm text-mute">{late ? t('Book at least {n} days ahead', { n: v.min_notice_days }) : loc(v, 'description')}</span></span>
            <span className="tnum shrink-0 text-end text-sm">{v.price ? <>{money(v.price)}<span className="block text-mute">{t(UNIT[v.unit])}</span></> : t('Free')}</span></label>
            {x && v.max_quantity > 1 && <div className="mt-3 ps-7"><Stepper label={t('Quantity')} min={1} max={v.max_quantity} value={x.quantity} onChange={k => up({ services: s.services.map(y => (y === x ? { ...y, quantity: k } : y)) })} /></div>}</div>
        })}</div></section>
      </div>

      <aside aria-label={t('Price')} className="h-fit border border-line bg-white p-6 lg:sticky lg:top-24 lg:max-h-[calc(100dvh-7rem)] lg:overflow-y-auto">
        <h2 className="font-display text-2xl text-navy">{t('Your price')}</h2><p className="mt-1 text-sm text-mute">{t('{n} nights', { n })}, {t('{n} guests', { n: guests })}</p>
        <div className={cx('mt-5 transition-opacity', isFetching && 'opacity-60')} aria-live="polite">
          {!cat ? <p className="border-t border-line pt-4 text-mute">{t('Choose a room to see the full calculation.')}</p> : error ? <p role="alert" className="text-danger">{error.message}</p> : q && <><Lines lines={q.items[0].lines} /><div className="mt-5 border-t border-line pt-4"><Totals q={q} /></div></>}
          {full && <p role="alert" className="mt-4 text-danger">{t('Not enough rooms left on these dates.')}</p>}</div>
        <Button className="mt-6 w-full" size="lg" disabled={!ready} onClick={save}>{t(editKey ? 'Save changes' : 'Add to booking')}</Button>
        <p className="mt-3 text-sm text-mute">{t('You can add more rooms before sending your request.')}</p></aside>
    </div>
    {q && cat && <div className="fixed inset-x-0 bottom-(--banner) z-30 flex items-center justify-between border-t border-line bg-ivory px-5 py-3 lg:hidden"><span><span className="block text-sm text-mute">{t('Total')}</span><strong className="tnum font-display text-xl font-normal text-navy">{money(q.total)}</strong></span><Button disabled={!ready} onClick={save}>{t(editKey ? 'Save changes' : 'Add to booking')}</Button></div>}
  </div>
}

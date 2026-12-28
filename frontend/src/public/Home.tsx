import { ArrowLeft, ArrowRight, MapPin, Plus, Star } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useOutletContext } from 'react-router-dom'
import type { Site } from '../lib/booking'
import { addDays, m, useI18n } from '../lib/i18n'
import { Button, cx, LinkButton } from '../ui/kit'
import { PromoCard } from './Promo'

const FACILITIES: [string, string, string][] = [
  [m('The pool'), m('Open from sunrise to sunset, with loungers under the palms and towels at the door.'), 'pool'],
  [m('Spa and hammam'), m('Massages, a traditional hammam and a quiet room to finish with mint tea.'), 'spa'],
  [m('Gym'), m('Free weights and cardio machines, open daily from 06:00 to 22:00.'), 'gym'],
  [m('The beach'), m('A long stretch of sand, a short walk from the garden gate.'), 'beach'],
]

export default function Home() {
  const site = useOutletContext<Site>()
  const { t, tri, loc, money, date, rtl, num } = useI18n()
  const c = site.content
  const Arrow = rtl ? ArrowLeft : ArrowRight
  const featured = site.categories.filter(x => x.featured).slice(0, 4)
  const offers = site.promotions.filter(p => p.discount_percent || p.promo_code)
  return <>
    <section className="relative flex min-h-[calc(100svh-var(--banner,0px))] flex-col justify-end bg-navy text-ivory">
      <img src="/images/hero.webp" alt={t('White hotel walls and palm trees reflected in the pool at dusk')} fetchPriority="high" className="absolute inset-0 size-full object-cover" />
      <div className="absolute inset-0 bg-linear-to-t from-navy/85 via-navy/25 to-navy/35" />
      <div className="wrap relative pt-32 pb-8">
        <h1 className="anim-rise max-w-4xl font-display text-[clamp(2.6rem,6.5vw,5.5rem)] leading-[1.05]">{tri(c.hero_title)}</h1>
        <p className="mt-5 max-w-xl text-lg text-ivory/90">{tri(c.hero_text)}</p>
        <SearchBar site={site} />
      </div>
    </section>

    <section className="wrap grid gap-10 py-20 lg:grid-cols-[5fr_7fr] lg:gap-20 lg:py-32">
      <h2 className="font-display text-3xl leading-snug text-navy sm:text-4xl">{tri(c.intro_title)}</h2>
      <div><p className="max-w-[62ch] text-lg leading-relaxed">{tri(c.intro_text)}</p>
        {site.rating.n > 0 && <a href="#reviews" className="mt-8 inline-flex items-center gap-3 border-t border-line pt-5 text-navy"><Star size={20} className="fill-gold text-gold" /><span><strong className="tnum">{num(Number(site.rating.average), 1)}</strong> / 5, {t('from {n} guest reviews', { n: site.rating.n })}</span></a>}</div>
    </section>

    <section id="rooms" className="wrap">
      <div className="mb-10 flex flex-wrap items-end justify-between gap-4"><h2 className="font-display text-4xl text-navy sm:text-5xl">{t('Rooms and suites')}</h2><Link to="/rooms" className="inline-flex min-h-11 items-center gap-2 text-navy underline-offset-8 hover:underline">{t('See all rooms')}<Arrow size={18} /></Link></div>
      <div className="grid gap-x-8 gap-y-14 md:grid-cols-12">{featured.map((r, i) => <Link key={r.id} to={`/rooms/${r.slug}`} className={cx('group block', ['md:col-span-7', 'md:col-span-5 md:pt-24', 'md:col-span-5', 'md:col-span-7'][i])}>
        <div className="overflow-hidden"><img src={r.images[0]} alt={loc(r, 'name')} loading="lazy" className={cx('w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.025]', i % 3 === 0 ? 'aspect-[3/2]' : 'aspect-[4/3]')} /></div>
        <div className="mt-4 flex items-baseline justify-between gap-4"><h3 className="font-display text-2xl text-navy">{loc(r, 'name')}</h3><span className="shrink-0 text-sm text-mute">{t('from')} <span className="tnum text-base text-ink">{money(r.base_price)}</span></span></div>
        <p className="mt-1.5 max-w-prose text-mute">{loc(r, 'description')}</p></Link>)}</div>
    </section>

    <section id="facilities" className="mt-28 bg-beige/60 py-20 lg:py-28"><div className="wrap">
      <h2 className="max-w-2xl font-display text-4xl text-navy sm:text-5xl">{t('Days with nothing to rush')}</h2>
      <div className="mt-12 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">{FACILITIES.map(([name, text, img]) => <figure key={img}><img src={`/images/${img}.webp`} alt="" loading="lazy" className="aspect-[4/5] w-full object-cover max-sm:aspect-[3/2]" /><figcaption><h3 className="mt-4 font-display text-2xl text-navy">{t(name)}</h3><p className="mt-1.5 text-mute">{t(text)}</p></figcaption></figure>)}</div>
    </div></section>

    <section id="dining" className="wrap grid items-center gap-10 py-20 lg:grid-cols-[7fr_5fr] lg:gap-16 lg:py-32">
      <div className="grid grid-cols-5 gap-4"><img src="/images/restaurant.webp" alt={t('The restaurant dining room')} loading="lazy" className="col-span-3 h-full object-cover" /><img src="/images/dining.webp" alt={t('A plated main course')} loading="lazy" className="col-span-2 h-72 object-cover sm:h-96" /></div>
      <div><h2 className="font-display text-4xl text-navy">{t('A table for every appetite')}</h2><p className="mt-5 text-lg leading-relaxed">{t('Choose how you want to eat when you book. Every plan is priced per person and per night.')}</p>
        <dl className="mt-7">{site.meal_plans.filter(p => p.price_adult > 0).map(p => <div key={p.id} className="flex items-baseline justify-between gap-6 border-t border-line py-3"><dt><span className="font-medium text-navy">{loc(p, 'name')}</span><span className="block text-sm text-mute">{loc(p, 'description')}</span></dt><dd className="tnum shrink-0">{money(p.price_adult)}</dd></div>)}</dl></div>
    </section>

    {offers.length > 0 && <section id="offers" className="wrap pb-20"><h2 className="mb-8 font-display text-4xl text-navy">{t('Offers')}</h2><div className="grid gap-6">{offers.map(p => <div key={p.id} className="border border-line [&>div]:max-w-none"><PromoCard p={{ ...p, kind: 'popup', template: p.image ? 'split' : p.template }} />{p.ends_on && <p className="border-t border-line px-7 py-3 text-sm text-mute sm:px-10">{t('Valid until {d}', { d: date(p.ends_on) })}</p>}</div>)}</div></section>}

    {site.reviews.length > 0 && <Reviews list={site.reviews} />}

    <section id="faq" className="wrap grid gap-8 py-20 lg:grid-cols-[5fr_7fr] lg:gap-20"><h2 className="font-display text-4xl text-navy">{t('Before you arrive')}</h2>
      <div className="border-t border-line">{c.faqs?.map((f: any, i: number) => <details key={i} className="group border-b border-line"><summary className="flex min-h-14 list-none items-center justify-between gap-4 py-4 text-lg text-navy">{tri(f.q)}<Plus size={20} className="shrink-0 transition-transform group-open:rotate-45" /></summary><p className="max-w-[62ch] pb-6 leading-relaxed text-mute">{tri(f.a)}</p></details>)}</div></section>

    <section id="contact" className="relative mt-8 min-h-[32rem]"><img src="/images/terrace.webp" alt="" loading="lazy" className="absolute inset-0 size-full object-cover" />
      <div className="wrap relative flex min-h-[32rem] items-end py-10 sm:items-center"><div className="w-full max-w-md bg-ivory p-8 sm:p-10"><h2 className="font-display text-3xl text-navy">{t('Find us')}</h2><p className="mt-4">{site.hotel.address}</p>
        <p className="mt-3"><a dir="ltr" className="underline-offset-4 hover:underline" href={`tel:${site.hotel.phone?.replace(/\s/g, '')}`}>{site.hotel.phone}</a><br /><a className="break-all underline-offset-4 hover:underline" href={`mailto:${site.hotel.email}`}>{site.hotel.email}</a></p>
        <p className="mt-3 text-mute">{t('Check-in from {a}, check-out by {b}', { a: site.hotel.check_in_time, b: site.hotel.check_out_time })}</p>
        <div className="mt-6 flex flex-wrap gap-3"><LinkButton to="/book">{t('Book your stay')}</LinkButton>{site.hotel.map_url && <a href={site.hotel.map_url} target="_blank" rel="noreferrer" className="inline-flex min-h-11 items-center gap-2 px-3 text-navy hover:underline"><MapPin size={18} />{t('Open map')}</a>}</div></div></div></section>
  </>
}

function SearchBar({ site }: { site: Site }) {
  const { t } = useI18n()
  const go = useNavigate()
  const [a, setA] = useState(addDays(site.today, 7)), [b, setB] = useState(addDays(site.today, 10)), [n, setN] = useState(2), [k, setK] = useState(0)
  const f = 'flex flex-col gap-1 px-5 py-3 text-start text-sm text-mute sm:border-e sm:border-line [&>*:last-child]:min-h-8 [&>*:last-child]:w-full [&>*:last-child]:bg-transparent [&>*:last-child]:text-base [&>*:last-child]:text-ink'
  return <form onSubmit={e => { e.preventDefault(); go(`/book?in=${a}&out=${b}&adults=${n}&children=${k}`) }} className="mt-10 grid grid-cols-2 bg-ivory text-ink lg:grid-cols-[1.2fr_1.2fr_1fr_1fr_auto]">
    <label className={f}>{t('Check-in')}<input type="date" required min={site.today} value={a} onChange={e => { setA(e.target.value); if (e.target.value >= b) setB(addDays(e.target.value, 1)) }} /></label>
    <label className={f}>{t('Check-out')}<input type="date" required min={a ? addDays(a, 1) : site.today} value={b} onChange={e => setB(e.target.value)} /></label>
    <label className={f}>{t('Adults')}<select value={n} onChange={e => setN(+e.target.value)}>{[1, 2, 3, 4, 5, 6, 7, 8].map(x => <option key={x}>{x}</option>)}</select></label>
    <label className={f}>{t('Children')}<select value={k} onChange={e => setK(+e.target.value)}>{[0, 1, 2, 3, 4, 5, 6].map(x => <option key={x}>{x}</option>)}</select></label>
    <Button type="submit" variant="gold" size="lg" className="col-span-2 min-h-16 lg:col-span-1">{t('Check availability')}</Button>
  </form>
}

function Reviews({ list }: { list: any[] }) {
  const { t, date, rtl } = useI18n()
  const [i, set] = useState(0)
  const r = list[i % list.length]
  const step = (n: number) => set((i + n + list.length) % list.length)
  const [P, N] = rtl ? [ArrowRight, ArrowLeft] : [ArrowLeft, ArrowRight]
  return <section id="reviews" className="bg-navy py-20 text-ivory lg:py-28"><div className="wrap"><h2 className="font-display text-2xl text-gold">{t('From our guests')}</h2>
    <div className="mt-8 grid gap-10 lg:grid-cols-[1fr_auto] lg:items-end"><blockquote key={i} className="anim-fade min-h-64 sm:min-h-52" aria-live="polite"><p className="max-w-4xl font-display text-3xl leading-snug sm:text-4xl">{r.body}</p>
      <footer className="mt-7 flex flex-wrap items-center gap-x-4 gap-y-2 text-ivory/80"><span className="flex" role="img" aria-label={`${r.rating} / 5`}>{[1, 2, 3, 4, 5].map(n => <Star key={n} size={16} className={n <= r.rating ? 'fill-gold text-gold' : 'text-ivory/40'} />)}</span>{r.author_name}, {date(r.created_at, { month: 'long', year: 'numeric' })}</footer></blockquote>
      {list.length > 1 && <div className="flex gap-2"><button aria-label={t('Previous review')} onClick={() => step(-1)} className="grid size-12 place-items-center border border-ivory/40 hover:bg-ivory hover:text-navy"><P size={20} /></button><button aria-label={t('Next review')} onClick={() => step(1)} className="grid size-12 place-items-center border border-ivory/40 hover:bg-ivory hover:text-navy"><N size={20} /></button></div>}</div></div></section>
}

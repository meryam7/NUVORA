import { Menu, ShoppingBag, UserRound, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { homeOf, useAuth } from '../lib/auth'
import { useCart, useSite } from '../lib/booking'
import { LANGS, m, useI18n, type Lang } from '../lib/i18n'
import { cx, ErrorBox, IconButton, LinkButton, Loading } from '../ui/kit'
import { Promotions } from './Promo'

const NAV: [string, string][] = [[m('Rooms'), '/rooms'], [m('Facilities'), '/#facilities'], [m('Dining'), '/#dining'], [m('Contact'), '/#contact'], [m('My booking'), '/track']]

export function LangPicker({ className }: { className?: string }) {
  const { lang, setLang, t } = useI18n()
  return <select aria-label={t('Language')} value={lang} onChange={e => setLang(e.target.value as Lang)} className={cx('min-h-10 cursor-pointer bg-transparent text-sm', className)}>
    {LANGS.map(([k, l]) => <option key={k} value={k} className="text-ink">{l}</option>)}</select>
}
export const Logo = ({ to = '/' }: { to?: string }) => <Link to={to} aria-label="NUVORA" className="font-display text-2xl tracking-[.28em]">NUVORA</Link>

export default function PublicLayout() {
  const { t } = useI18n()
  const { user } = useAuth()
  const cart = useCart()
  const loc = useLocation()
  const [open, setOpen] = useState(false)
  const [scrolled, setScrolled] = useState(false)
  const { data: site, error, refetch } = useSite()
  useEffect(() => { const f = () => setScrolled(scrollY > 40); f(); addEventListener('scroll', f, { passive: true }); return () => removeEventListener('scroll', f) }, [])
  useEffect(() => {
    setOpen(false)
    if (loc.hash) { const h = setTimeout(() => document.getElementById(loc.hash.slice(1))?.scrollIntoView({ behavior: 'smooth' }), 80); return () => clearTimeout(h) }
    scrollTo(0, 0)
  }, [loc.pathname, loc.hash, !!site])
  const over = loc.pathname === '/' && !scrolled && !open
  const account = user ? homeOf(user) : '/login'
  return <div className="flex min-h-dvh flex-col">
    <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-white focus:p-3">{t('Skip to content')}</a>
    <header className={cx('fixed inset-x-0 top-0 z-40 transition-colors duration-300', over ? 'text-ivory' : 'border-b border-line bg-ivory text-navy')}>
      <div className="wrap flex h-18 items-center justify-between gap-4">
        <Logo />
        <nav aria-label={t('Main')} className="hidden items-center gap-8 text-[.9375rem] lg:flex">{NAV.map(([l, to]) => <NavLink key={to} to={to} className="py-2 underline-offset-8 hover:underline">{t(l)}</NavLink>)}</nav>
        <div className="flex items-center gap-1 sm:gap-2">
          <LangPicker className="hidden sm:block" />
          <Link to={account} aria-label={t('Account')} className="grid size-11 place-items-center"><UserRound size={20} /></Link>
          <Link to="/cart" aria-label={t('Your selection ({n})', { n: cart.items.length })} className="relative grid size-11 place-items-center"><ShoppingBag size={20} />{cart.items.length > 0 && <span className="tnum absolute end-0.5 top-0.5 grid size-5 place-items-center rounded-full bg-gold text-xs font-semibold text-navy">{cart.items.length}</span>}</Link>
          <LinkButton to="/book" variant={over ? 'gold' : 'primary'} size="sm" className="ms-1 hidden sm:inline-flex">{t('Book')}</LinkButton>
          <IconButton label={t('Menu')} aria-expanded={open} className="size-11 text-current lg:hidden" onClick={() => setOpen(!open)}>{open ? <X size={22} /> : <Menu size={22} />}</IconButton>
        </div>
      </div>
      {open && <nav className="anim-fade border-t border-line bg-ivory px-5 pt-2 pb-6 lg:hidden">{NAV.map(([l, to]) => <Link key={to} to={to} onClick={() => setOpen(false)} className="block border-b border-line py-3.5 font-display text-xl">{t(l)}</Link>)}
        <div className="mt-4 flex items-center justify-between"><LangPicker /><LinkButton to="/book">{t('Book your stay')}</LinkButton></div></nav>}
    </header>
    <main id="main" className={cx('flex-1', loc.pathname !== '/' && 'pt-18')}>
      {error ? <div className="wrap py-32"><ErrorBox error={error} retry={refetch} /></div> : !site ? <div className="pt-32"><Loading /></div> : <Outlet context={site} />}
    </main>
    {site && <><Footer site={site} /><Promotions list={site.promotions} path={loc.pathname} /></>}
  </div>
}

function Footer({ site }: { site: any }) {
  const { t } = useI18n()
  const L = ({ to, children }: { to: string; children: string }) => <li><Link className="inline-block py-1 hover:underline" to={to}>{children}</Link></li>
  return <footer className="mt-24 bg-navy text-ivory">
    <div className="wrap grid gap-10 py-14 sm:grid-cols-2 lg:grid-cols-[2fr_1fr_1fr_1fr]">
      <div><Logo /><p className="mt-4 max-w-xs text-ivory/75">{site.hotel.address}</p></div>
      <ul><li className="mb-2 font-display text-lg">{t('Stay')}</li><L to="/rooms">{t('Rooms')}</L><L to="/book">{t('Book your stay')}</L><L to="/#offers">{t('Offers')}</L></ul>
      <ul><li className="mb-2 font-display text-lg">{t('Your booking')}</li><L to="/track">{t('Find a booking')}</L><L to="/login">{t('Guest account')}</L><L to="/#faq">{t('Questions')}</L></ul>
      <ul><li className="mb-2 font-display text-lg">{t('Contact')}</li><li><a dir="ltr" className="inline-block py-1 hover:underline" href={`tel:${site.hotel.phone?.replace(/\s/g, '')}`}>{site.hotel.phone}</a></li><li><a className="inline-block py-1 break-all hover:underline" href={`mailto:${site.hotel.email}`}>{site.hotel.email}</a></li></ul>
    </div>
    <div className="wrap flex flex-wrap justify-between gap-3 border-t border-ivory/15 py-5 text-sm text-ivory/70"><span>© {site.today?.slice(0, 4)} {site.hotel.name}</span><Link to="/manager/login" className="hover:underline">{t('Staff')}</Link></div>
  </footer>
}

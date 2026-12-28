import { Bell, Boxes, CalendarCheck, CalendarDays, ChartColumn, ClipboardList, FileText, HandCoins, History, Hotel, LayoutDashboard, LogOut, Megaphone, Menu, Settings, Star, UserCog, UserMinus, Users, Wallet, X, KeyRound, type LucideIcon } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useGet, useSend } from '../lib/api'
import { useAuth } from '../lib/auth'
import { m, useI18n } from '../lib/i18n'
import { PasswordDialog } from '../public/Account'
import { LangPicker } from '../public/Layout'
import { Button, cx, IconButton } from '../ui/kit'

type Item = [string, string, LucideIcon, string?]   // label, path, icon, permission ('admin' = administrators only)
const GROUPS: [string, Item[]][] = [
  [m('Hotel'), [[m('Dashboard'), 'dashboard', LayoutDashboard, 'admin'], [m('Operations'), 'overview', ClipboardList, 'reservations.manage'], [m('Reservations'), 'reservations', CalendarCheck, 'reservations.manage'], [m('Calendar'), 'calendar', CalendarDays, 'reservations.manage'], [m('Rooms and prices'), 'rooms', Hotel, 'rooms.manage'], [m('Stock'), 'inventory', Boxes, 'inventory.manage']]],
  [m('Team'), [[m('Attendance & presence'), 'attendance', UserCog, 'hr.manage'], [m('Absences and leave'), 'absences', UserMinus, 'hr.manage'], [m('Employees'), 'employees', Users, 'hr.manage']]],
  [m('Business'), [[m('Finances'), 'finance', Wallet, 'finance.view'], [m('Expenses'), 'expenses', HandCoins, 'finance.view'], [m('Reports'), 'reports', ChartColumn], [m('Promotions'), 'promotions', Megaphone, 'promotions.manage'], [m('Reviews'), 'reviews', Star, 'reviews.moderate']]],
  [m('Administration'), [[m('Managers'), 'users', KeyRound, 'admin'], [m('Clients'), 'clients', Users, 'admin'], [m('Website content'), 'content', FileText, 'admin'], [m('Activity log'), 'audit', History, 'admin'], [m('Settings'), 'settings', Settings, 'admin']]],
]

export default function Shell() {
  const { t } = useI18n(), { user, can, logout } = useAuth(), go = useNavigate(), loc = useLocation()
  const [open, setOpen] = useState(false), [pw, setPw] = useState(false)
  const admin = user!.role === 'admin'
  useEffect(() => { setOpen(false); scrollTo(0, 0) }, [loc.pathname])
  const nav = <nav aria-label={t('Main')} className="flex-1 overflow-y-auto px-3 pb-6">{GROUPS.map(([g, items]) => {
    const show = items.filter(([, , , p]) => !p || (p === 'admin' ? admin : can(p)))
    return show.length > 0 && <div key={g} className="mt-5"><p className={cx('px-3 pb-1.5 text-sm', admin ? 'text-ivory/60' : 'text-mute')}>{t(g)}</p>{show.map(([l, to, I]) => <NavLink key={to} to={`/staff/${to}`} className={({ isActive }) => cx('flex min-h-10 items-center gap-3 rounded-sm px-3 text-[.9375rem]', isActive ? (admin ? 'bg-ivory/12 font-medium text-ivory' : 'bg-navy font-medium text-ivory') : admin ? 'text-ivory/80 hover:bg-ivory/8' : 'text-navy hover:bg-navy/6')}><I size={18} strokeWidth={1.75} />{t(l)}</NavLink>)}</div>
  })}</nav>
  return <div className="lg:grid lg:grid-cols-[15.5rem_minmax(0,1fr)]">
    {open && <button aria-label={t('Close')} className="fixed inset-0 z-40 bg-navy/50 lg:hidden" onClick={() => setOpen(false)} />}
    <aside className={cx('z-50 flex h-dvh w-64 flex-col max-lg:fixed max-lg:inset-y-0 max-lg:start-0 lg:sticky lg:top-0 lg:w-auto', admin ? 'bg-navy text-ivory' : 'border-e border-line bg-[#efe9dd] text-navy', !open && 'max-lg:hidden')}>
      <div className="flex h-16 shrink-0 items-center justify-between px-6"><Link to="/" className="font-display text-xl tracking-[.26em]">NUVORA</Link><button aria-label={t('Close')} className="grid size-10 place-items-center lg:hidden" onClick={() => setOpen(false)}><X size={20} /></button></div>{nav}
      <div className={cx('border-t p-4 text-sm', admin ? 'border-ivory/15' : 'border-line')}><p className="truncate font-medium">{user!.full_name}</p><p className={admin ? 'text-ivory/65' : 'text-mute'}>{t(admin ? 'Administrator' : 'Manager')}</p><div className="mt-2 flex gap-4"><button className="py-1 underline-offset-4 hover:underline" onClick={() => setPw(true)}>{t('Password')}</button><button className="inline-flex items-center gap-1.5 py-1 underline-offset-4 hover:underline" onClick={async () => { await logout(); go(admin ? '/admin/login' : '/manager/login') }}><LogOut size={15} />{t('Sign out')}</button></div></div>
    </aside>
    <div className="min-w-0"><div className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-line bg-ivory/95 px-4 sm:px-8"><IconButton label={t('Menu')} className="lg:invisible" onClick={() => setOpen(true)}><Menu size={22} /></IconButton><div className="flex items-center gap-2"><LangPicker /><Notifications /></div></div>
      <main className="px-4 py-7 sm:px-8"><Outlet /></main></div>
    {pw && <PasswordDialog onClose={() => setPw(false)} />}
  </div>
}

function Notifications() {
  const { t, time } = useI18n(), { send } = useSend(), go = useNavigate()
  const { data } = useGet('/api/notifications', { live: true })
  const [open, set] = useState(false), ref = useRef<HTMLDivElement>(null)
  useEffect(() => { if (!open) return; const f = (e: Event) => { if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) set(false) }; addEventListener('mousedown', f); addEventListener('keydown', f); return () => { removeEventListener('mousedown', f); removeEventListener('keydown', f) } }, [open])
  return <div ref={ref} className="relative"><button aria-label={t('Notifications, {n} unread', { n: data?.unread ?? 0 })} aria-expanded={open} onClick={() => set(!open)} className="relative grid size-11 place-items-center text-navy"><Bell size={20} />{data?.unread > 0 && <span className="tnum absolute end-0 top-0.5 min-w-5 rounded-full bg-danger px-1 text-center text-xs leading-5 font-semibold text-white">{data.unread > 99 ? '99+' : data.unread}</span>}</button>
    {open && <div className="anim-fade absolute end-0 top-12 w-[min(24rem,calc(100vw-2rem))] border border-line bg-white shadow-xl"><div className="flex items-center justify-between border-b border-line py-2 ps-4 pe-2"><h2 className="font-medium text-navy">{t('Notifications')}</h2><Button size="sm" variant="ghost" disabled={!data?.unread} onClick={() => send('/api/notifications/read', 'POST', {})}>{t('Mark all as read')}</Button></div>
      <ul className="max-h-[26rem] overflow-y-auto">{data?.rows.map((n: any) => <li key={n.id}><button className={cx('block w-full border-b border-line/60 px-4 py-3 text-start text-sm hover:bg-ivory', !n.read && 'bg-ivory/70')} onClick={() => { send('/api/notifications/read', 'POST', { id: n.id }); set(false); if (n.link) go(n.link) }}><span className={cx('block', !n.read && 'font-semibold text-navy')}>{n.title}</span>{n.body && <span className="block truncate text-mute">{n.body}</span>}<span className="block text-xs text-mute">{time(n.created_at)}</span></button></li>)}{data && !data.rows.length && <li className="p-8 text-center text-sm text-mute">{t('You are up to date.')}</li>}</ul></div>}</div>
}

export function Page({ title, text, actions, children }: { title: string; text?: string; actions?: ReactNode; children: ReactNode }) {
  return <><header className="mb-6 flex flex-wrap items-end justify-between gap-4"><div><h1 className="font-display text-3xl text-navy">{title}</h1>{text && <p className="mt-1 max-w-2xl text-mute">{text}</p>}</div>{actions && <div className="flex flex-wrap gap-2">{actions}</div>}</header>{children}</>
}

import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { api, ApiError, saveBookingToken, useGet, useSend } from '../lib/api'
import { homeOf, useAuth, type User } from '../lib/auth'
import { m, useI18n } from '../lib/i18n'
import { Button, Empty, ErrorBox, Field, LinkButton, Loading, Modal, Status } from '../ui/kit'
import { LangPicker, Logo } from './Layout'

type F = Record<string, string>
/** Small form with server-side field errors. */
export function SimpleForm({ fields, submit, onSubmit, children }: { fields: [string, string, string, string?, boolean?][]; submit: string; onSubmit: (f: F) => Promise<any>; children?: ReactNode }) {
  const { t } = useI18n()
  const [f, set] = useState<F>({}), [err, setErr] = useState<ApiError | null>(null), [busy, setBusy] = useState(false)
  const go = async (e: FormEvent) => { e.preventDefault(); setBusy(true); setErr(null); try { await onSubmit(f) } catch (x) { setErr(x as ApiError) } finally { setBusy(false) } }
  return <form onSubmit={go} className="space-y-4">{fields.map(([k, l, type, auto, opt]) => <Field key={k} label={t(l)} required={!opt} error={err?.fields?.[k]}>{p => <input {...p} className="input" type={type} autoComplete={auto} required={!opt} value={f[k] ?? ''} minLength={auto === 'new-password' ? 8 : undefined} onChange={e => set({ ...f, [k]: e.target.value })} />}</Field>)}
    {err && <p role="alert" className="text-sm text-danger">{err.message}</p>}<Button type="submit" size="lg" busy={busy} className="w-full">{t(submit)}</Button>{children}</form>
}
const Page = ({ title, text, children }: { title: string; text?: string; children: ReactNode }) => <div className="wrap grid gap-10 py-14 lg:grid-cols-2 lg:py-24"><div><h1 className="font-display text-5xl text-navy sm:text-6xl">{title}</h1>{text && <p className="mt-4 max-w-md text-lg text-mute">{text}</p>}</div><div className="w-full max-w-md lg:justify-self-end">{children}</div></div>

const useNext = () => { const [sp] = useSearchParams(); const n = sp.get('next'); return n && n.startsWith('/') && !n.startsWith('//') ? n : null }

export function Login() {
  const { t } = useI18n(), { user, setUser } = useAuth(), go = useNavigate(), next = useNext()
  if (user) return <Navigate to={user.role === 'client' ? next ?? '/account' : homeOf(user)} replace />
  return <Page title={t('Welcome back')} text={t('Sign in to follow your bookings, ask for changes and download invoices.')}><SimpleForm fields={[['email', m('Email'), 'email', 'email'], ['password', m('Password'), 'password', 'current-password']]} submit={m('Sign in')} onSubmit={async f => { const r = await api<{ user: User }>('/api/auth/login', 'POST', { ...f, portal: 'client' }); await setUser(r.user); go(next ?? '/account', { replace: true }) }}>
    <p className="flex flex-wrap justify-between gap-3 pt-2 text-sm"><Link className="underline underline-offset-4" to="/register">{t('Create an account')}</Link><Link className="underline underline-offset-4" to="/forgot-password">{t('Forgot your password?')}</Link></p></SimpleForm></Page>
}
export function Register() {
  const { t, lang } = useI18n(), { user, setUser } = useAuth(), go = useNavigate()
  if (user) return <Navigate to={homeOf(user)} replace />
  return <Page title={t('Create an account')} text={t('Keep all your stays in one place. You can also book without an account.')}><SimpleForm fields={[['full_name', m('Full name'), 'text', 'name'], ['email', m('Email'), 'email', 'email'], ['phone', m('Phone'), 'tel', 'tel', true], ['password', m('Password (8 characters or more)'), 'password', 'new-password']]} submit={m('Create account')} onSubmit={async f => { const r = await api<{ user: User }>('/api/auth/register', 'POST', { ...f, locale: lang }); await setUser(r.user); go('/account', { replace: true }) }}><p className="pt-2 text-sm"><Link className="underline underline-offset-4" to="/login">{t('I already have an account')}</Link></p></SimpleForm></Page>
}
export function Forgot() {
  const { t } = useI18n(), [done, set] = useState<'' | 'sent' | 'off'>('')
  return <Page title={t('Reset your password')}>{done ? <p className="text-lg">{done === 'sent' ? t('If an account exists for this email, a reset link is on its way.') : t('We cannot send emails yet. Please contact the hotel to reset your password.')}</p> : <SimpleForm fields={[['email', m('Email'), 'email', 'email']]} submit={m('Send reset link')} onSubmit={async f => { const r = await api<{ email: boolean }>('/api/auth/forgot', 'POST', f); set(r.email ? 'sent' : 'off') }} />}</Page>
}
export function Reset() {
  const { t } = useI18n(), [sp] = useSearchParams(), go = useNavigate()
  return <Page title={t('Choose a new password')}><SimpleForm fields={[['password', m('Password (8 characters or more)'), 'password', 'new-password']]} submit={m('Save password')} onSubmit={async f => { const r = await api('/api/auth/reset', 'POST', { ...f, token: sp.get('token') ?? '' }); go(r.role === 'client' ? '/login' : `/${r.role}/login`) }} /></Page>
}
export function StaffLogin({ portal }: { portal: 'manager' | 'admin' }) {
  const { t } = useI18n(), { user, setUser } = useAuth(), go = useNavigate(), next = useNext()
  if (user?.role === portal) return <Navigate to={next ?? homeOf(user)} replace />
  return <div className="grid min-h-dvh lg:grid-cols-2"><div className="relative hidden lg:block"><img src={portal === 'admin' ? '/images/night.webp' : '/images/hero.webp'} alt="" className="absolute inset-0 size-full object-cover" /></div>
    <main className={`flex flex-col ${portal === 'admin' ? 'bg-beige/50' : ''}`}><div className="flex items-center justify-between p-6 text-navy sm:p-10"><Logo /><LangPicker /></div><div className="m-auto w-full max-w-sm px-6 pb-20"><h1 className="mb-8 font-display text-4xl text-navy">{t(portal === 'admin' ? 'Administration' : 'Hotel operations')}</h1>
      <SimpleForm fields={[['email', m('Email'), 'email', 'email'], ['password', m('Password'), 'password', 'current-password']]} submit={m('Sign in')} onSubmit={async f => { const r = await api<{ user: User }>('/api/auth/login', 'POST', { ...f, portal }); await setUser(r.user); go(next ?? homeOf(r.user), { replace: true }) }}><p className="flex justify-between pt-2 text-sm"><Link className="underline underline-offset-4" to="/forgot-password">{t('Forgot your password?')}</Link><Link className="underline underline-offset-4" to={portal === 'admin' ? '/manager/login' : '/admin/login'}>{t(portal === 'admin' ? 'Manager sign-in' : 'Admin sign-in')}</Link></p></SimpleForm></div></main></div>
}
export function Track() {
  const { t } = useI18n(), go = useNavigate(), [sp] = useSearchParams()
  const [f, set] = useState({ reference: sp.get('ref') ?? '', email: '' }), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  return <Page title={t('Find a booking')} text={t('Enter the reference we gave you and the email you booked with.')}><form className="space-y-4" onSubmit={async e => { e.preventDefault(); setBusy(true); setErr(''); try { const r = await api('/api/public/track', 'POST', f); saveBookingToken(r.reference, r.token); go(`/booking/${r.reference}`) } catch (x) { setErr((x as Error).message) } finally { setBusy(false) } }}>
    <Field label={t('Booking reference')} required>{p => <input {...p} required placeholder="NUV-XXXXXXX" className="input uppercase placeholder:normal-case" value={f.reference} onChange={e => set({ ...f, reference: e.target.value })} />}</Field><Field label={t('Email')} required>{p => <input {...p} required type="email" autoComplete="email" className="input" value={f.email} onChange={e => set({ ...f, email: e.target.value })} />}</Field>
    {err && <p role="alert" className="text-sm text-danger">{err}</p>}<Button type="submit" size="lg" busy={busy} className="w-full">{t('Open booking')}</Button></form></Page>
}
export default function Account() {
  const { t, date, money, time } = useI18n(), { user, logout } = useAuth(), qc = useQueryClient(), go = useNavigate(), { send } = useSend()
  const { data, error } = useGet('/api/client/reservations', { live: true }), { data: notes } = useGet('/api/notifications?size=6', { live: true })
  const [dlg, set] = useState<'claim' | 'password' | null>(null)
  if (error) return <div className="wrap py-20"><ErrorBox error={error} /></div>
  if (!data || !user) return <Loading />
  const today = new Date().toISOString().slice(0, 10), groups: [string, any[]][] = [[m('Upcoming stays'), data.rows.filter((r: any) => r.departure >= today && !['cancelled', 'rejected', 'completed'].includes(r.status)).reverse()], [m('Previous bookings'), data.rows.filter((r: any) => r.departure < today || ['cancelled', 'rejected', 'completed'].includes(r.status))]]
  return <div className="wrap py-10 lg:py-16"><div className="flex flex-wrap items-end justify-between gap-6"><div><h1 className="font-display text-5xl text-navy">{t('My bookings')}</h1><p className="mt-2 text-mute">{user.full_name}, {user.email}</p></div><div className="flex flex-wrap gap-2"><Button variant="ghost" size="sm" onClick={() => set('claim')}>{t('Add a booking by reference')}</Button><Button variant="ghost" size="sm" onClick={() => set('password')}>{t('Change password')}</Button><Button variant="outline" size="sm" onClick={async () => { await logout(); go('/') }}>{t('Sign out')}</Button></div></div>
    <div className="mt-10 grid gap-12 lg:grid-cols-[1fr_20rem]"><div className="min-w-0 space-y-12">{!data.rows.length && <Empty title={t('No bookings yet')} text={t('Booked without an account? Add it with your reference.')} action={<LinkButton to="/book">{t('Book your stay')}</LinkButton>} />}
      {groups.map(([title, rows]) => rows.length > 0 && <section key={title}><h2 className="font-display text-2xl text-navy">{t(title)}</h2><ul className="mt-4 border-t border-line">{rows.map(r => <li key={r.reference}><Link to={`/account/bookings/${r.reference}`} className="grid grid-cols-[6rem_1fr] items-center gap-5 border-b border-line py-4 hover:bg-white sm:grid-cols-[8rem_1fr_auto]"><img src={r.image} alt="" className="h-20 w-full object-cover" /><div className="min-w-0"><p className="font-display text-lg text-navy">{r.rooms?.split(', ').map((x: string) => t(x)).join(', ')}</p><p className="text-sm text-mute">{date(r.arrival)} – {date(r.departure)}<span className="tnum"> · {r.reference}</span></p>{r.has_pending_change && <p className="text-sm text-warn">{t(r.status === 'awaiting_customer' ? 'Needs your answer' : 'Change requested')}</p>}</div><div className="col-start-2 flex flex-wrap items-center gap-x-5 text-sm sm:col-start-3 sm:block sm:pe-3 sm:text-end"><p className="tnum text-base">{money(r.total)}</p><Status value={r.status} /></div></Link></li>)}</ul></section>)}</div>
      <aside><div className="flex items-center justify-between"><h2 className="font-display text-2xl text-navy">{t('Updates')}</h2>{notes?.unread > 0 && <Button size="sm" variant="ghost" onClick={() => send('/api/notifications/read', 'POST', {})}>{t('Mark all as read')}</Button>}</div>{notes && !notes.rows.length && <p className="mt-3 text-sm text-mute">{t('No updates yet.')}</p>}<ul className="mt-3">{notes?.rows.map((n: any) => <li key={n.id} className="border-t border-line py-3"><Link to={n.link ?? '/account'} className="block text-sm"><span className={n.read ? '' : 'font-semibold text-navy'}>{t(n.title)}</span><span className="block text-mute">{time(n.created_at)}</span></Link></li>)}</ul></aside></div>
    {dlg === 'claim' && <Modal title={t('Add a booking by reference')} onClose={() => set(null)}><SimpleForm fields={[['reference', m('Booking reference'), 'text'], ['email', m('Email used for the booking'), 'email']]} submit={m('Add booking')} onSubmit={async f => { const r = await api('/api/client/claim', 'POST', f); await qc.invalidateQueries(); go(`/account/bookings/${r.reference}`) }} /></Modal>}
    {dlg === 'password' && <PasswordDialog onClose={() => set(null)} />}</div>
}
export function PasswordDialog({ onClose }: { onClose: () => void }) {
  const { t } = useI18n(), { send } = useSend()
  return <Modal title={t('Change password')} onClose={onClose}><SimpleForm fields={[['current', m('Current password'), 'password', 'current-password'], ['password', m('New password (8 characters or more)'), 'password', 'new-password']]} submit={m('Save password')} onSubmit={async f => { await send('/api/auth/password', 'POST', f, t('Password changed.'), { silent: true }); onClose() }} /></Modal>
}

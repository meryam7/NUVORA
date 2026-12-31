import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { api, ApiError, saveBookingToken, useSend } from '../lib/api'
import { homeOf, useAuth, type User } from '../lib/auth'
import { m, useI18n } from '../lib/i18n'
import { Button, Field, Modal } from '../ui/kit'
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

export function Forgot() {
  const { t } = useI18n(), [done, set] = useState<'' | 'sent' | 'off'>('')
  return <Page title={t('Reset your password')}>{done ? <p className="text-lg">{done === 'sent' ? t('If an account exists for this email, a reset link is on its way.') : t('We cannot send emails yet. Please contact the hotel to reset your password.')}</p> : <SimpleForm fields={[['email', m('Email'), 'email', 'email']]} submit={m('Send reset link')} onSubmit={async f => { const r = await api<{ email: boolean }>('/api/auth/forgot', 'POST', f); set(r.email ? 'sent' : 'off') }} />}</Page>
}
export function Reset() {
  const { t } = useI18n(), [sp] = useSearchParams(), go = useNavigate()
  return <Page title={t('Choose a new password')}><SimpleForm fields={[['password', m('Password (8 characters or more)'), 'password', 'new-password']]} submit={m('Save password')} onSubmit={async f => { const r = await api('/api/auth/reset', 'POST', { ...f, token: sp.get('token') ?? '' }); go(`/${r.role}/login`) }} /></Page>
}
type Portal = 'admin' | 'manager'
export function StaffLogin({ portal: initial }: { portal: Portal }) {
  const { t } = useI18n(), { user, setUser } = useAuth(), go = useNavigate(), next = useNext(), [portal, setPortal] = useState<Portal>(initial)
  if (user?.role === portal) return <Navigate to={next ?? homeOf(user)} replace />
  return <div className="grid min-h-dvh lg:grid-cols-2"><div className="relative hidden lg:block"><img src={portal === 'admin' ? '/images/night.webp' : '/images/hero.webp'} alt="" className="absolute inset-0 size-full object-cover" /></div>
    <main className="flex flex-col"><div className="flex items-center justify-between p-6 text-navy sm:p-10"><Logo /><LangPicker /></div><div className="m-auto w-full max-w-sm px-6 pb-20"><h1 className="mb-8 font-display text-4xl text-navy">{t('Sign in')}</h1>
      <fieldset className="mb-6"><legend className="mb-2 text-sm font-medium text-navy">{t('Sign in as')}</legend><div className="grid grid-cols-2 border border-navy">
        {([['admin', m('Administrator')], ['manager', m('Manager')]] as [Portal, string][]).map(([k, label]) => <label key={k} className="grid min-h-12 cursor-pointer place-items-center px-2 text-center text-navy has-checked:bg-navy has-checked:text-ivory has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-gold"><input type="radio" name="portal" className="sr-only" checked={portal === k} onChange={() => setPortal(k)} />{t(label)}</label>)}</div></fieldset>
      <SimpleForm fields={[['email', m('Email'), 'email', 'email'], ['password', m('Password'), 'password', 'current-password']]} submit={m('Sign in')} onSubmit={async f => { const r = await api<{ user: User }>('/api/auth/login', 'POST', { ...f, portal }); await setUser(r.user); go(next ?? homeOf(r.user), { replace: true }) }}><p className="pt-2 text-sm"><Link className="underline underline-offset-4" to="/forgot-password">{t('Forgot your password?')}</Link></p></SimpleForm></div></main></div>
}
export function Track() {
  const { t } = useI18n(), go = useNavigate(), [sp] = useSearchParams()
  const [f, set] = useState({ reference: sp.get('ref') ?? '', email: '' }), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  return <Page title={t('Find a booking')} text={t('Enter the reference we gave you and the email you booked with.')}><form className="space-y-4" onSubmit={async e => { e.preventDefault(); setBusy(true); setErr(''); try { const r = await api('/api/public/track', 'POST', f); saveBookingToken(r.reference, r.token); go(`/booking/${r.reference}`) } catch (x) { setErr((x as Error).message) } finally { setBusy(false) } }}>
    <Field label={t('Booking reference')} required>{p => <input {...p} required placeholder="NUV-XXXXXXX" className="input uppercase placeholder:normal-case" value={f.reference} onChange={e => set({ ...f, reference: e.target.value })} />}</Field><Field label={t('Email')} required>{p => <input {...p} required type="email" autoComplete="email" className="input" value={f.email} onChange={e => set({ ...f, email: e.target.value })} />}</Field>
    {err && <p role="alert" className="text-sm text-danger">{err}</p>}<Button type="submit" size="lg" busy={busy} className="w-full">{t('Open booking')}</Button></form></Page>
}
export function PasswordDialog({ onClose }: { onClose: () => void }) {
  const { t } = useI18n(), { send } = useSend()
  return <Modal title={t('Change password')} onClose={onClose}><SimpleForm fields={[['current', m('Current password'), 'password', 'current-password'], ['password', m('New password (8 characters or more)'), 'password', 'new-password']]} submit={m('Save password')} onSubmit={async f => { await send('/api/auth/password', 'POST', f, t('Password changed.'), { silent: true }); onClose() }} /></Modal>
}

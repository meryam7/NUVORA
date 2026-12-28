import { Copy, Pencil, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useOutletContext } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { api, ApiError, saveBookingToken } from '../lib/api'
import { useAuth } from '../lib/auth'
import { cleanStay, useCart, useQuote, type Site } from '../lib/booking'
import { COUNTRIES } from '../lib/countries'
import { m, useI18n } from '../lib/i18n'
import { Button, btn, Confirm, Empty, ErrorBox, Field, LinkButton, Loading } from '../ui/kit'
import { toast } from '../ui/toast'
import { Lines, Totals } from './Price'

function Promo() {
  const { t } = useI18n(), cart = useCart()
  const [v, set] = useState(cart.promo)
  useEffect(() => set(cart.promo), [cart.promo])
  return <form className="flex gap-2" onSubmit={e => { e.preventDefault(); cart.setPromo(v.trim().toUpperCase()) }}><input aria-label={t('Promo code')} placeholder={t('Promo code')} className="input" value={v} onChange={e => set(e.target.value)} />{cart.promo && cart.promo === v ? <Button variant="outline" onClick={() => cart.setPromo('')}>{t('Remove')}</Button> : <Button type="submit" variant="outline">{t('Apply')}</Button>}</form>
}

export default function Cart() {
  const { t, money, date } = useI18n(), cart = useCart(), go = useNavigate()
  const { data: q, error, isFetching, refetch } = useQuote(cart.items, cart.promo)
  const [del, setDel] = useState<string | null>(null)
  if (!cart.items.length) return <div className="wrap py-10 lg:py-16"><h1 className="font-display text-5xl text-navy sm:text-6xl">{t('Your booking')}</h1><Empty title={t('Your booking is empty')} text={t('Choose a room, meals and extras. You can combine several rooms in one booking.')} action={<LinkButton to="/book">{t('Book your stay')}</LinkButton>} /></div>
  return <div className="wrap py-10 lg:py-16"><h1 className="font-display text-5xl text-navy sm:text-6xl">{t('Your booking')}</h1>
    {error && <div className="mt-8"><ErrorBox error={error} retry={refetch} /><p className="mt-3 text-sm text-mute">{t('Edit or remove the selection below to continue.')}</p></div>}
    <div className="mt-10 grid gap-12 lg:grid-cols-[1fr_23rem] lg:gap-16"><div className="min-w-0 border-t border-line">{cart.items.map((it, i) => {
      const x = q?.items[i]?.category_id === it.category_id ? q.items[i] : null
      const clash = q?.conflicts.find((c: any) => c.category_id === it.category_id)
      return <article key={it.key} className="grid gap-5 border-b border-line py-8 sm:grid-cols-[11rem_1fr]">{x ? <img src={x.image} alt="" className="h-40 w-full object-cover sm:h-32" /> : <div className="h-32 bg-beige/60" />}
        <div className="min-w-0"><div className="flex flex-wrap items-baseline justify-between gap-2"><h2 className="font-display text-2xl text-navy">{it.quantity > 1 && `${it.quantity} × `}{x ? t(x.category_name) : '…'}</h2>{x && <span className="tnum text-lg">{money(x.total)}</span>}</div>
          <p className="mt-1 text-mute">{date(it.check_in)} – {date(it.check_out)}, {t('{n} adults', { n: it.adults })}{it.children > 0 && `, ${t('{n} children', { n: it.children })}`}</p>
          {clash && <p role="alert" className="mt-2 text-danger">{t('Only {n} left on {d}. Change the dates or the room.', { n: clash.free, d: date(clash.day) })}</p>}
          {x && <details className="mt-3"><summary className="inline-block py-1 text-sm text-navy underline underline-offset-4">{t('Price details')}</summary><div className="mt-3 max-w-md"><Lines lines={x.lines} /></div></details>}
          <div className="mt-3 -ms-3 flex flex-wrap gap-1"><Link className={btn({ variant: 'ghost', size: 'sm' })} to={`/book?edit=${it.key}`}><Pencil size={15} />{t('Edit')}</Link><Button variant="ghost" size="sm" onClick={() => { cart.duplicate(it.key); toast(t('Selection duplicated.')) }}><Copy size={15} />{t('Duplicate')}</Button><Button variant="ghost" size="sm" className="text-danger" onClick={() => setDel(it.key)}><Trash2 size={15} />{t('Remove')}</Button></div></div></article>
    })}<LinkButton to="/book" variant="outline" className="mt-8">{t('Add another room')}</LinkButton></div>
      <aside className="h-fit border border-line bg-white p-6 lg:sticky lg:top-24"><h2 className="mb-4 font-display text-2xl text-navy">{t('Summary')}</h2><Promo />{q?.promo_error && <p role="alert" className="mt-2 text-sm text-danger">{t(q.promo_error)}</p>}
        <div className="mt-5">{q ? <Totals q={q} /> : !error && <Loading />}</div><Button size="lg" className="mt-6 w-full" disabled={!q || !!error || isFetching || q.conflicts.length > 0} onClick={() => go('/checkout')}>{t('Continue')}</Button></aside></div>
    {del && <Confirm title={t('Remove this room?')} text={t('It will be removed from your booking.')} action={t('Remove')} danger onClose={() => setDel(null)} onConfirm={() => { cart.remove(del); setDel(null) }} />}
  </div>
}

export function Checkout() {
  const site = useOutletContext<Site>()
  const { t, money, date, lang } = useI18n(), cart = useCart(), go = useNavigate(), qc = useQueryClient(), { user } = useAuth()
  const client = user?.role === 'client' ? user : null
  const { data: q, error } = useQuote(cart.items, cart.promo)
  const [f, set] = useState({ full_name: '', email: '', phone: '', country: '', arrival_time: '', special_requests: '' })
  const [err, setErr] = useState<Record<string, string>>({}), [busy, setBusy] = useState(false), [done, setDone] = useState(false)
  useEffect(() => { if (client) set(x => ({ ...x, full_name: x.full_name || client.full_name, email: x.email || client.email, phone: x.phone || client.phone || '' })) }, [client?.id])
  if (!cart.items.length && !done) return <Navigate to="/cart" replace />
  const send = async () => {
    setBusy(true); setErr({})
    try {
      const r = await api('/api/public/reservations', 'POST', { ...f, locale: lang, items: cart.items.map(cleanStay), promo_code: cart.promo || undefined, expected_total: q.total })
      saveBookingToken(r.reference, r.token); setDone(true); cart.clear(); await qc.invalidateQueries()
      go(`/booking/${r.reference}?new=1`, { replace: true })
    } catch (e) { const x = e as ApiError; setErr(x.fields); toast(x.message, 'error'); if (x.data.price_changed) qc.invalidateQueries({ queryKey: ['quote'] }) } finally { setBusy(false) }
  }
  const I = (k: keyof typeof f, label: string, type = 'text', auto?: string, required = true) => <Field label={t(label)} required={required} error={err[k]}>{p => <input {...p} className="input" type={type} autoComplete={auto} required={required} value={f[k]} onChange={e => set({ ...f, [k]: e.target.value })} />}</Field>
  return <form className="wrap py-10 lg:py-16" onSubmit={e => { e.preventDefault(); send() }}><h1 className="font-display text-5xl text-navy sm:text-6xl">{t('Your details')}</h1>
    <div className="mt-10 grid gap-12 lg:grid-cols-[1fr_25rem] lg:gap-16"><div className="grid h-fit gap-5 sm:grid-cols-2">
      {I('full_name', m('Full name'), 'text', 'name')}{I('email', m('Email'), 'email', 'email')}{I('phone', m('Phone'), 'tel', 'tel')}
      <Field label={t('Country')} required error={err.country}>{p => <><input {...p} className="input" list="countries" autoComplete="country-name" required value={f.country} onChange={e => set({ ...f, country: e.target.value })} /><datalist id="countries">{COUNTRIES.map(c => <option key={c} value={c} />)}</datalist></>}</Field>
      {I('arrival_time', m('Arrival time'), 'time', undefined, false)}
      <Field className="sm:col-span-2" label={t('Special requests')} error={err.special_requests} hint={t('We do our best, but cannot guarantee every request.')}>{p => <textarea {...p} rows={4} maxLength={2000} className="input" value={f.special_requests} onChange={e => set({ ...f, special_requests: e.target.value })} />}</Field>
      <div className="border-t border-line pt-5 text-sm text-mute sm:col-span-2"><p>{t('You pay nothing now. Our team confirms your request first, then you pay at the hotel or by bank transfer.')}</p><p className="mt-2">{t('Free cancellation until {n} days before arrival. After that, {p}% of the total is charged.', { n: site.cancellation.free_days, p: site.cancellation.late_fee_percent })}</p></div></div>
      <aside className="h-fit border border-line bg-white p-6 lg:sticky lg:top-24"><div className="flex items-baseline justify-between"><h2 className="font-display text-2xl text-navy">{t('Check your booking')}</h2><Link to="/cart" className="text-sm underline underline-offset-4">{t('Edit')}</Link></div>
        {error ? <p role="alert" className="mt-4 text-danger">{error.message}</p> : !q ? <Loading /> : <>{q.items.map((x: any, i: number) => <div key={i} className="border-b border-line py-4"><p className="flex justify-between gap-3 font-medium text-navy"><span>{x.quantity > 1 && `${x.quantity} × `}{t(x.category_name)}</span><span className="tnum">{money(x.total)}</span></p><p className="mt-1 text-sm text-mute">{date(x.check_in)} – {date(x.check_out)}<br />{t('{n} adults', { n: x.adults })}{x.children > 0 && `, ${t('{n} children', { n: x.children })}`}, {t(x.meal_plan_name)}{x.services.length > 0 && <><br />{x.services.map((s: any) => t(s.name) + (s.quantity > 1 ? ` × ${s.quantity}` : '')).join(', ')}</>}</p></div>)}<div className="pt-4"><Totals q={q} />{q.promo_error && <p className="mt-2 text-sm text-danger">{t(q.promo_error)}</p>}</div></>}
        <Button type="submit" size="lg" busy={busy} disabled={!q || !!error || q.conflicts.length > 0} className="mt-6 w-full">{t('Send booking request')}</Button></aside></div></form>
}

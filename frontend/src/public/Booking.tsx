import { Download, Star } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link, useOutletContext, useParams, useSearchParams } from 'react-router-dom'
import { download, useGet, useSend } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useQuote, type Site, type Stay } from '../lib/booking'
import { m, useI18n } from '../lib/i18n'
import { Compare } from '../ui/Changes'
import { Button, Confirm, cx, ErrorBox, Field, LinkButton, Loading, Modal, Status } from '../ui/kit'
import { StayForm, stayOf } from '../ui/StayForm'
import { Lines, Totals } from './Price'

const NEXT: Record<string, string> = {
  pending: m('We have your request. Our team will review it, and the answer will appear on this page.'), under_review: m('Our team is reviewing your request.'), awaiting_customer: m('We suggest a change to your booking. Please review it below.'),
  confirmed: m('Your stay is confirmed. We look forward to welcoming you.'), rejected: m('We could not accept this request.'), cancelled: m('This booking is cancelled.'), completed: m('Thank you for staying with us.'),
}
export default function Booking() {
  const site = useOutletContext<Site>()
  const { ref } = useParams(), [sp] = useSearchParams()
  const { t, money, date, time, loc } = useI18n(), { user } = useAuth()
  const url = `/api/client/reservations/${ref}`
  const { data: r, error, refetch } = useGet(url, { live: true })
  const { send, busy } = useSend()
  const [dlg, setDlg] = useState<'cancel' | 'modify' | 'decline' | 'review' | null>(null)
  const [msg, setMsg] = useState('')
  if (error) return <div className="wrap py-20"><ErrorBox error={error} retry={refetch} /><LinkButton to={`/track?ref=${ref}`} className="mt-6">{t('Find a booking')}</LinkButton></div>
  if (!r) return <Loading />
  const proposal = r.changes.find((c: any) => c.kind === 'manager_proposal' && c.status === 'pending'), mine = r.changes.find((c: any) => c.kind === 'client_request' && c.status === 'pending')
  const act = async (path: string, body: any, ok: string) => { if (await send(`${url}/${path}`, 'POST', body, t(ok))) setDlg(null) }
  const canModify = ['pending', 'under_review', 'confirmed'].includes(r.status) && !r.checked_in_at && !mine && r.arrival >= site.today
  const Sec = ({ title, children }: { title: string; children: ReactNode }) => <section className="border-t border-line pt-6"><h2 className="mb-4 font-display text-2xl text-navy">{title}</h2>{children}</section>
  return <div className="wrap max-w-6xl py-10 lg:py-16">
    {user?.role === 'client' && <Link to="/account" className="text-sm text-mute hover:underline">{t('All my bookings')}</Link>}
    <h1 className="mt-2 font-display text-4xl text-navy sm:text-5xl">{sp.get('new') ? t('Thank you, we have your request') : t('Your booking')}</h1>
    <p className="mt-4 max-w-2xl text-lg">{t(NEXT[r.status])}</p>
    {r.decision_reason && ['rejected', 'cancelled'].includes(r.status) && <p className="mt-2 text-mute">{r.decision_reason}</p>}
    <dl className="mt-8 grid grid-cols-2 border border-line bg-white sm:grid-cols-4 [&>div]:p-5 [&_dt]:text-sm [&_dt]:text-mute"><div><dt>{t('Reference')}</dt><dd className="tnum mt-1 font-semibold tracking-wide select-all">{r.reference}</dd></div><div><dt>{t('Status')}</dt><dd className="mt-1"><Status value={r.status} /></dd></div><div><dt>{t('Payment')}</dt><dd className="mt-1"><Status value={r.payment_status} /></dd></div><div><dt>{t('Stay')}</dt><dd className="mt-1">{date(r.arrival, { day: 'numeric', month: 'short' })} – {date(r.departure)}</dd></div></dl>
    {sp.get('new') && !user && <p className="mt-4 text-sm text-mute">{t('Save your reference. You need it, with your email, to come back to this booking.')}</p>}

    {proposal && <section className="mt-8 border-2 border-gold bg-ivory p-5 sm:p-7"><h2 className="font-display text-2xl text-navy">{t('Please review this change')}</h2>{proposal.message && <p className="my-3 max-w-prose">{proposal.message}</p>}<div className="my-5"><Compare before={proposal.before} after={proposal.proposed} /></div>
      <div className="flex flex-wrap gap-3"><Button busy={busy} onClick={() => act('respond', { accept: true }, m('Thank you. Your booking is confirmed.'))}>{t('Accept and confirm')}</Button><Button variant="outline" onClick={() => setDlg('decline')}>{t('Decline')}</Button></div></section>}
    {mine && <section className="mt-8 border border-line bg-white p-5"><h2 className="font-medium text-navy">{t('Your change request is with our team')}</h2><div className="mt-4"><Compare before={mine.before} after={mine.proposed} afterLabel={t('Requested')} /></div></section>}

    <div className="mt-10 grid gap-12 lg:grid-cols-[1fr_22rem]"><div className="min-w-0 space-y-10">
      <Sec title={t('Rooms and extras')}>{r.items.map((i: any) => <div key={i.id} className="mb-8 grid gap-5 sm:grid-cols-[10rem_1fr]"><img src={i.image} alt="" className="h-36 w-full object-cover sm:h-28" /><div><h3 className="font-display text-xl text-navy">{i.quantity > 1 && `${i.quantity} × `}{loc(site.categories.find(c => c.id === i.category_id) ?? { name: i.category_name }, 'name')}</h3><p className="mb-4 text-sm text-mute">{date(i.check_in)} – {date(i.check_out)}, {t('{n} adults', { n: i.adults })}, {t('{n} children', { n: i.children })}</p><Lines lines={i.lines} /></div></div>)}
        {(r.special_requests || r.arrival_time) && <p className="border-t border-line pt-4 text-sm">{r.arrival_time && <>{t('Arrival time')}: {r.arrival_time}<br /></>}{r.special_requests && <>{t('Special requests')}: {r.special_requests}</>}</p>}</Sec>
      <Sec title={t('Messages')}><ul className="space-y-3">{r.messages.map((x: any) => <li key={x.id} className={cx('max-w-lg p-4', x.author === 'client' ? 'ms-auto bg-beige/60' : 'border border-line bg-white')}><p className="whitespace-pre-line">{x.body}</p><p className="mt-2 text-sm text-mute">{x.author === 'client' ? t('You') : 'NUVORA'}, {time(x.created_at)}</p></li>)}</ul>
        <form className="mt-4" onSubmit={async e => { e.preventDefault(); if (msg.trim() && await send(`${url}/messages`, 'POST', { body: msg }, t('Message sent.'))) setMsg('') }}><textarea aria-label={t('Write to the hotel')} placeholder={t('Write to the hotel')} rows={3} maxLength={2000} className="input" value={msg} onChange={e => setMsg(e.target.value)} /><Button type="submit" size="sm" variant="outline" className="mt-2" busy={busy} disabled={!msg.trim()}>{t('Send message')}</Button></form></Sec>
      {r.changes.some((c: any) => c.status !== 'pending') && <Sec title={t('Previous changes')}><ul className="space-y-4">{r.changes.filter((c: any) => c.status !== 'pending').map((c: any) => <li key={c.id}><details><summary className="flex flex-wrap items-center gap-x-4 gap-y-1 py-1"><Status value={c.status} /><span>{t(c.kind === 'client_request' ? 'Your request' : 'Hotel change')}</span><span className="text-sm text-mute">{date(c.created_at)}</span></summary>{c.response && <p className="my-2 text-sm">{c.response}</p>}<div className="mt-3"><Compare before={c.before} after={c.proposed} beforeLabel={t('Before')} afterLabel={t('After')} /></div></details></li>)}</ul></Sec>}
    </div>
      <aside className="h-fit space-y-6 lg:sticky lg:top-24"><div className="border border-line bg-white p-6"><Totals q={r} /><dl className="mt-3 text-sm [&>div]:flex [&>div]:justify-between [&>div]:py-1"><div><dt>{t('Paid')}</dt><dd className="tnum">{money(r.paid)}</dd></div><div className="font-medium"><dt>{t('Balance due')}</dt><dd className="tnum">{money(r.balance)}</dd></div>{r.cancellation_fee > 0 && <div><dt>{t('Cancellation fee')}</dt><dd className="tnum">{money(r.cancellation_fee)}</dd></div>}</dl>
        {r.payments.length > 0 && <ul className="mt-3 border-t border-line pt-3 text-sm text-mute">{r.payments.map((p: any) => <li key={p.id} className="flex justify-between py-0.5"><span>{date(p.paid_on)}, {t(p.kind)}{p.is_demo && ` (${t('demo')})`}</span><span className="tnum">{p.kind === 'refund' && '−'}{money(p.amount)}</span></li>)}</ul>}</div>
        <div className="flex flex-col gap-2">
          {r.status === 'completed' && !r.review && <Button variant="gold" onClick={() => setDlg('review')}><Star size={17} />{t('Review your stay')}</Button>}{r.review && <p className="text-sm text-mute">{t('Thank you for your review.')}</p>}
          {canModify && <Button onClick={() => setDlg('modify')}>{t('Request a change')}</Button>}
          <Button variant="outline" onClick={() => download(`${url}/confirmation.pdf`)}><Download size={17} />{t('Download booking summary')}</Button>{['confirmed', 'completed'].includes(r.status) && <Button variant="outline" onClick={() => download(`${url}/invoice.pdf`)}><Download size={17} />{t('Download invoice')}</Button>}
          {r.cancellation.allowed && <Button variant="danger" onClick={() => setDlg('cancel')}>{t('Cancel booking')}</Button>}</div></aside></div>

    {dlg === 'cancel' && <Confirm title={t('Cancel this booking?')} action={t('Cancel booking')} danger busy={busy} reason={{ label: t('Reason (optional)') }} onClose={() => setDlg(null)} onConfirm={x => act('cancel', { reason: x }, m('Your booking is cancelled.'))}><p>{r.cancellation.fee > 0 ? t('You are within {n} days of arrival, so a fee of {f} applies.', { n: r.cancellation.free_days, f: money(r.cancellation.fee) }) : t('This cancellation is free. It cannot be undone.')}</p></Confirm>}
    {dlg === 'decline' && <Confirm title={t('Decline this change?')} text={t('Our team will contact you with another option.')} action={t('Decline')} busy={busy} reason={{ label: t('Tell us what would suit you') }} onClose={() => setDlg(null)} onConfirm={x => act('respond', { accept: false, message: x }, m('We have told our team.'))} />}
    {dlg === 'modify' && <Modify site={site} r={r} busy={busy} onClose={() => setDlg(null)} onSend={(items, message) => act('modify', { items, message }, m('Your change request was sent.'))} />}
    {dlg === 'review' && <Review busy={busy} onClose={() => setDlg(null)} onSend={b => act('review', b, m('Thank you. Your review will appear after a quick check.'))} />}
  </div>
}

function Modify({ site, r, busy, onClose, onSend }: { site: Site; r: any; busy: boolean; onClose: () => void; onSend: (i: Stay[], msg: string) => void }) {
  const { t, money } = useI18n()
  const [items, set] = useState<Stay[]>(r.items.map(stayOf)), [msg, setMsg] = useState('')
  const { data: q, error } = useQuote(items)
  return <Modal wide title={t('Request a change')} onClose={onClose} footer={<><Button variant="ghost" onClick={onClose}>{t('Close')}</Button><Button busy={busy} disabled={!!error} onClick={() => onSend(items, msg)}>{t('Send request')}</Button></>}>
    <p className="mb-5 text-mute">{t('Nothing changes until our team approves your request.')}</p><StayForm items={items} onChange={set} options={site} minDate={site.today} />
    <Field className="mt-5" label={t('Message (optional)')}>{p => <textarea {...p} rows={2} className="input" value={msg} onChange={e => setMsg(e.target.value)} />}</Field>
    <div className="mt-5 border-t border-line pt-4" aria-live="polite">{error ? <p className="text-danger">{error.message}</p> : q && <p className="flex flex-wrap justify-between gap-2"><span>{t('Current total')}: <span className="tnum">{money(r.total)}</span></span><strong>{t('Estimated new total before discounts')}: <span className="tnum">{money(q.total)}</span></strong></p>}</div></Modal>
}
function Review({ busy, onClose, onSend }: { busy: boolean; onClose: () => void; onSend: (b: any) => void }) {
  const { t } = useI18n()
  const [f, set] = useState({ rating: 5, title: '', body: '' })
  return <Modal title={t('Review your stay')} onClose={onClose} footer={<Button busy={busy} disabled={f.body.trim().length < 10} onClick={() => onSend(f)}>{t('Send review')}</Button>}>
    <fieldset><legend className="mb-1 text-sm font-medium text-navy">{t('Your rating')}</legend><div className="flex">{[1, 2, 3, 4, 5].map(n => <button key={n} type="button" aria-label={`${n} / 5`} aria-pressed={f.rating === n} onClick={() => set({ ...f, rating: n })} className="grid size-11 place-items-center"><Star size={26} className={n <= f.rating ? 'fill-gold text-gold' : 'text-[#c9bfae]'} /></button>)}</div></fieldset>
    <Field className="mt-4" label={t('Title')}>{p => <input {...p} className="input" maxLength={120} value={f.title} onChange={e => set({ ...f, title: e.target.value })} />}</Field><Field className="mt-4" label={t('Your review')} required hint={t('At least 10 characters')}>{p => <textarea {...p} rows={5} className="input" maxLength={2000} value={f.body} onChange={e => set({ ...f, body: e.target.value })} />}</Field></Modal>
}

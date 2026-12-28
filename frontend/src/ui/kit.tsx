import { ChevronLeft, ChevronRight, LoaderCircle, Search, X } from 'lucide-react'
import { useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { Link } from 'react-router-dom'
import { m, tr, useI18n } from '../lib/i18n'

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(' ')

const VARIANT = {
  primary: 'bg-navy text-ivory hover:bg-navy-2 border border-navy',
  gold: 'bg-gold text-navy hover:bg-[#c8ab83] border border-gold',
  outline: 'border border-navy/35 text-navy hover:border-navy hover:bg-navy/5',
  ghost: 'text-navy hover:bg-navy/6 border border-transparent',
  danger: 'border border-danger/40 text-danger hover:bg-danger hover:text-white',
  light: 'border border-ivory/60 text-ivory hover:bg-ivory hover:text-navy',
}
type BtnLook = { variant?: keyof typeof VARIANT; size?: 'sm' | 'md' | 'lg' }
export const btn = ({ variant = 'primary', size = 'md' }: BtnLook = {}) =>
  cx('inline-flex items-center justify-center gap-2 rounded-sm font-medium transition-colors duration-150 disabled:opacity-50 text-center', VARIANT[variant],
    size === 'sm' ? 'min-h-9 px-3 text-sm' : size === 'lg' ? 'min-h-13 px-8 text-base' : 'min-h-11 px-5 text-[.9375rem]')
export function Button({ variant, size, busy, className, children, ...p }: BtnLook & { busy?: boolean } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type="button" {...p} disabled={p.disabled || busy} className={cx(btn({ variant, size }), className)}>{busy && <LoaderCircle size={16} className="animate-spin" />}{children}</button>
}
export function LinkButton({ variant, size, className, to, children }: BtnLook & { to: string; className?: string; children: ReactNode }) {
  return <Link to={to} className={cx(btn({ variant, size }), className)}>{children}</Link>
}
export function IconButton({ label, children, className, ...p }: { label: string } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type="button" aria-label={label} title={label} {...p} className={cx('grid size-9 shrink-0 place-items-center rounded-sm text-navy hover:bg-navy/8 disabled:opacity-35', className)}>{children}</button>
}

export function Field({ label, error, hint, required, children, className }: { label: string; error?: string; hint?: string; required?: boolean; className?: string; children: (p: { id: string; 'aria-invalid'?: true; 'aria-describedby'?: string }) => ReactNode }) {
  const id = useId()
  return <div className={className}>
    <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-navy">{label}{required && <span className="text-danger"> *</span>}</label>
    {children({ id, 'aria-invalid': error ? true : undefined, 'aria-describedby': error || hint ? id + 'd' : undefined })}
    {(error || hint) && <p id={id + 'd'} className={cx('mt-1 text-sm', error ? 'text-danger' : 'text-mute')}>{error ? tr(error) : hint}</p>}
  </div>
}

export function Stepper({ value, onChange, min = 0, max = 99, label }: { value: number; onChange: (n: number) => void; min?: number; max?: number; label: string }) {
  const b = 'grid size-11 place-items-center text-lg text-navy hover:bg-navy/6 disabled:opacity-30'
  return <div role="group" aria-label={label} className="inline-flex items-center rounded-sm border border-[#c9bfae] bg-white">
    <button type="button" className={b} aria-label={`${label} −`} disabled={value <= min} onClick={() => onChange(value - 1)}>−</button>
    <span className="tnum w-9 text-center" aria-live="polite">{value}</span>
    <button type="button" className={b} aria-label={`${label} +`} disabled={value >= max} onClick={() => onChange(value + 1)}>+</button>
  </div>
}

export function Loading({ label }: { label?: string }) {
  return <div role="status" className="flex items-center justify-center gap-3 py-20 text-mute"><LoaderCircle size={20} className="animate-spin" />{label ?? tr('Loading')}</div>
}
export function ErrorBox({ error, retry }: { error: Error; retry?: () => void }) {
  return <div role="alert" className="border-s-2 border-danger bg-white px-5 py-4 text-sm"><p>{error.message}</p>{retry && <Button size="sm" variant="outline" className="mt-3" onClick={retry}>{tr('Try again')}</Button>}</div>
}
export function Empty({ title, text, action }: { title: string; text?: string; action?: ReactNode }) {
  return <div className="px-6 py-16 text-center"><p className="font-display text-xl text-navy">{title}</p>{text && <p className="mx-auto mt-2 max-w-md text-mute">{text}</p>}{action && <div className="mt-6">{action}</div>}</div>
}

export function Modal({ title, onClose, children, footer, wide }: { title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => { const d = ref.current!; if (!d.open) d.showModal(); document.body.style.overflow = 'hidden'; return () => { document.body.style.overflow = '' } }, [])
  return createPortal(<dialog ref={ref} aria-labelledby={id} onCancel={e => { if (e.target === ref.current) { e.preventDefault(); onClose() } }}
    className={cx('anim-rise m-auto max-h-[92dvh] w-[calc(100%-1.5rem)] flex-col bg-ivory p-0 text-ink shadow-2xl backdrop:bg-navy/50 open:flex', wide ? 'max-w-4xl' : 'max-w-xl')}>
    <header className="flex items-center justify-between gap-4 border-b border-line px-5 py-4 sm:px-7"><h2 id={id} className="font-display text-xl text-navy">{title}</h2><IconButton label={tr('Close')} onClick={onClose}><X size={20} /></IconButton></header>
    <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5 sm:px-7">{children}</div>
    {footer && <footer className="flex flex-wrap justify-end gap-3 border-t border-line px-5 py-4 sm:px-7">{footer}</footer>}
  </dialog>, document.body)
}

/** Confirmation dialog; with `reason` it also collects a text. */
export function Confirm({ title, text, action, danger, reason, busy, onClose, onConfirm, children }: { title: string; text?: string; action: string; danger?: boolean; reason?: { label: string; required?: boolean }; busy?: boolean; onClose: () => void; onConfirm: (reason: string) => void; children?: ReactNode }) {
  const [v, set] = useState('')
  return <Modal title={title} onClose={onClose} footer={<><Button variant="ghost" onClick={onClose}>{tr('Keep as is')}</Button>
    <Button variant={danger ? 'danger' : 'primary'} busy={busy} disabled={reason?.required && v.trim().length < 3} onClick={() => onConfirm(v.trim())}>{action}</Button></>}>
    {text && <p>{text}</p>}{children}
    {reason && <Field className="mt-4" label={reason.label} required={reason.required}>{p => <textarea {...p} className="input" rows={3} value={v} onChange={e => set(e.target.value)} />}</Field>}
  </Modal>
}

export const STATUS: Record<string, [string, string]> = {
  pending: [m('Pending'), 'warn'], under_review: [m('Under review'), 'info'], awaiting_customer: [m('Awaiting customer approval'), 'info'], confirmed: [m('Confirmed'), 'ok'], rejected: [m('Rejected'), 'bad'], cancelled: [m('Cancelled'), 'mute'], completed: [m('Completed'), 'navy'],
  unpaid: [m('Unpaid'), 'warn'], partial: [m('Partially paid'), 'info'], paid: [m('Paid'), 'ok'], refunded: [m('Refunded'), 'mute'],
  approved: [m('Approved'), 'ok'], declined: [m('Declined'), 'bad'], applied: [m('Applied'), 'ok'], superseded: [m('Replaced'), 'mute'], active: [m('Active'), 'ok'], suspended: [m('Suspended'), 'bad'], inactive: [m('Inactive'), 'mute'],
  maintenance: [m('Maintenance'), 'warn'], on_leave: [m('On leave'), 'info'], present: [m('Present'), 'ok'], absent: [m('Absent'), 'bad'], leave: [m('Leave'), 'info'], sent: [m('Sent'), 'ok'], failed: [m('Failed'), 'bad'], not_sent: [m('Not sent'), 'mute'],
}
const TONE: Record<string, string> = { warn: 'bg-[#d19a2a]', info: 'bg-[#4f7ca8]', ok: 'bg-[#4c8259]', bad: 'bg-danger', mute: 'bg-[#a3a099]', navy: 'bg-navy' }
export function Status({ value }: { value: string }) {
  const [label, tone] = STATUS[value] ?? [value, 'mute']
  return <span className="inline-flex items-center gap-2 whitespace-nowrap"><span aria-hidden className={cx('size-2 rounded-full', TONE[tone])} />{tr(label)}</span>
}

export type Column<R = any> = { key: string; label: string; render?: (r: R) => ReactNode; end?: boolean; hide?: 'md' | 'lg' | 'xl'; wrap?: boolean }
export function Table<R extends Record<string, any>>({ columns, rows, onRow, rowKey = 'id', empty, dense, foot }: { columns: Column<R>[]; rows: R[]; onRow?: (r: R) => void; rowKey?: string; empty?: ReactNode; dense?: boolean; foot?: ReactNode }) {
  if (!rows.length) return <>{empty ?? <Empty title={tr('Nothing here yet')} />}</>
  const hide = (c: Column) => c.hide && { md: 'max-md:hidden', lg: 'max-lg:hidden', xl: 'max-xl:hidden' }[c.hide]
  return <div className="overflow-x-auto"><table className="w-full text-start text-sm">
    <thead><tr className="border-b border-line">{columns.map(c => <th key={c.key} scope="col" className={cx('px-4 py-3 font-medium whitespace-nowrap text-mute', c.end ? 'text-end' : 'text-start', hide(c))}>{tr(c.label)}</th>)}</tr></thead>
    <tbody>{rows.map((r, i) => <tr key={r[rowKey] ?? i} onClick={onRow && (e => { if (!(e.target as HTMLElement).closest('button,a,input,select')) onRow(r) })} className={cx('border-b border-line/60 last:border-0', onRow && 'cursor-pointer hover:bg-ivory/80')}>
      {columns.map(c => <td key={c.key} className={cx('px-4 align-middle', dense ? 'py-2' : 'py-3', c.end && 'tnum text-end', !c.wrap && 'whitespace-nowrap', hide(c))}>{c.render ? c.render(r) : r[c.key] ?? '–'}</td>)}</tr>)}</tbody>{foot}
  </table></div>
}

export function Pager({ page, size, total, onPage }: { page: number; size: number; total: number; onPage: (p: number) => void }) {
  const { t, rtl } = useI18n()
  const pages = Math.max(1, Math.ceil(total / size))
  const [Prev, Next] = rtl ? [ChevronRight, ChevronLeft] : [ChevronLeft, ChevronRight]
  return <div className="flex items-center justify-between gap-4 border-t border-line px-4 py-2 text-sm text-mute">
    <span>{t('{n} records', { n: total })}</span>
    {pages > 1 && <div className="flex items-center gap-1"><IconButton label={t('Previous page')} disabled={page <= 1} onClick={() => onPage(page - 1)}><Prev size={18} /></IconButton><span className="tnum px-1">{page} / {pages}</span><IconButton label={t('Next page')} disabled={page >= pages} onClick={() => onPage(page + 1)}><Next size={18} /></IconButton></div>}
  </div>
}

export function SearchBox({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder?: string }) {
  const [v, set] = useState(value)
  useEffect(() => { const h = setTimeout(() => v !== value && onChange(v), 300); return () => clearTimeout(h) }, [v])
  return <div className="relative min-w-48 flex-1 sm:max-w-xs"><Search size={16} className="absolute start-3 top-1/2 -translate-y-1/2 text-mute" aria-hidden />
    <input type="search" className="input ps-9" aria-label={placeholder ?? tr('Search')} placeholder={placeholder ?? tr('Search')} value={v} onChange={e => set(e.target.value)} /></div>
}

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: [T, string][] }) {
  return <div role="tablist" className="-mb-px flex gap-6 overflow-x-auto border-b border-line">{items.map(([k, l]) => <button key={k} role="tab" type="button" aria-selected={value === k} onClick={() => onChange(k)}
    className={cx('min-h-11 shrink-0 border-b-2 text-[.9375rem] whitespace-nowrap', value === k ? 'border-gold font-medium text-navy' : 'border-transparent text-mute hover:text-navy')}>{l}</button>)}</div>
}
export const Panel = ({ title, action, children, className, pad = true }: { title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) =>
  <section className={cx('min-w-0 border border-line bg-white', className)}>{title && <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3.5"><h2 className="font-medium text-navy">{title}</h2>{action}</header>}<div className={pad ? 'p-5' : ''}>{children}</div></section>

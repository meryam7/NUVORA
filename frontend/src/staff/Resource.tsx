import { FileText, Languages, Pencil, Plus, Trash2, Upload, X } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { api, ApiError, qs, useGet, useSend } from '../lib/api'
import { m, useI18n } from '../lib/i18n'
import { Button, Confirm, cx, Empty, ErrorBox, Field, IconButton, Loading, Modal, Pager, Panel, SearchBox, Table, type Column } from '../ui/kit'
import { toast } from '../ui/toast'

export type Opt = [string | number, string]
export interface FieldDef { key: string; label: string; type?: 'text' | 'textarea' | 'number' | 'money' | 'date' | 'email' | 'select' | 'check' | 'list' | 'weekdays' | 'images' | 'image' | 'file' | 'photo' | 'i18n'; options?: Opt[]; required?: boolean; hint?: string; wide?: boolean; initial?: any; show?: (f: any) => boolean; empty?: string; i18nFields?: [string, string][] }

export async function upload(kind: string, file: File): Promise<{ id: string; url: string; name: string } | null> {
  const fd = new FormData(); fd.append('kind', kind); fd.append('file', file)
  try { return await api('/api/files', 'POST', fd) } catch (e) { toast((e as Error).message, 'error'); return null }
}
export function FilePick({ label, accept = 'image/jpeg,image/png,image/webp', onPick, busy }: { label: string; accept?: string; onPick: (f: File) => void; busy?: boolean }) {
  return <label className={cx('inline-flex min-h-11 items-center gap-2 border border-dashed border-[#b8ac97] bg-white px-4 text-sm text-navy focus-within:outline-2 focus-within:outline-gold hover:border-navy', busy && 'opacity-50')}><Upload size={16} />{label}<input type="file" className="sr-only" accept={accept} disabled={busy} onChange={e => { const f = e.target.files?.[0]; if (f) onPick(f); e.target.value = '' }} /></label>
}

export function FieldInput({ d, form, set, error }: { d: FieldDef; form: any; set: (p: any) => void; error?: string }) {
  const { t, date } = useI18n(), v = form[d.key], [busy, setBusy] = useState(false), type = d.type ?? 'text'
  const up = async (kind: string, f: File, done: (r: any) => void) => { setBusy(true); const r = await upload(kind, f); setBusy(false); if (r) done(r) }
  if (type === 'check') return <label className={cx('flex min-h-11 items-center gap-2.5', d.wide && 'sm:col-span-2')}><input type="checkbox" className="size-4 accent-navy" checked={!!v} onChange={e => set({ [d.key]: e.target.checked })} />{t(d.label)}</label>
  if (type === 'i18n') return <details className="border border-line bg-white p-4 sm:col-span-2"><summary className="flex items-center gap-2 text-sm font-medium text-navy"><Languages size={16} />{t('French and Arabic text')}</summary>{(['fr', 'ar'] as const).map(l => <div key={l} className="mt-4 space-y-3" dir={l === 'ar' ? 'rtl' : 'ltr'} lang={l}><p className="text-sm text-mute">{l === 'fr' ? 'Français' : 'العربية'}</p>{(d.i18nFields ?? [['name', m('Name')], ['description', m('Description')]]).map(([k, lab]) => { const p = { 'aria-label': `${t(lab)} (${l})`, placeholder: t(lab), className: 'input', value: v?.[l]?.[k] ?? '', onChange: (e: any) => set({ [d.key]: { ...v, [l]: { ...v?.[l], [k]: e.target.value } } }) }; return k === 'description' ? <textarea key={k} rows={2} {...p} /> : <input key={k} {...p} /> })}</div>)}</details>
  return <Field label={t(d.label)} required={d.required} error={error} hint={d.hint && t(d.hint)} className={d.wide || ['textarea', 'list', 'images', 'weekdays', 'image'].includes(type) ? 'sm:col-span-2' : ''}>{p => {
    const base = { ...p, className: 'input', value: v ?? '', onChange: (e: any) => set({ [d.key]: e.target.value }) }
    switch (type) {
      case 'textarea': return <textarea rows={3} {...base} />
      case 'number': case 'money': return <input type="number" step={type === 'money' ? '0.01' : '1'} {...base} />
      case 'date': case 'email': return <input type={type} {...base} />
      case 'select': return <select {...base}>{(!d.required || v == null || v === '') && <option value="">{t(d.empty ?? 'Choose')}</option>}{d.options!.map(([k, l]) => <option key={k} value={k}>{t(l)}</option>)}</select>
      case 'list': return <textarea rows={4} {...p} className="input" value={(v ?? []).join('\n')} onChange={e => set({ [d.key]: e.target.value.split('\n') })} />
      case 'weekdays': return <div id={p.id} className="flex flex-wrap gap-2">{[1, 2, 3, 4, 5, 6, 7].map(n => { const on = v?.includes(n); return <button key={n} type="button" aria-pressed={!!on} onClick={() => set({ [d.key]: on ? v.filter((x: number) => x !== n) : [...(v ?? []), n].sort() })} className={cx('min-h-11 border px-3 text-sm', on ? 'border-navy bg-navy text-ivory' : 'border-[#c9bfae] bg-white')}>{date(`2024-01-0${n}`, { weekday: 'short' })}</button> })}</div>
      case 'images': return <div id={p.id} className="flex flex-wrap gap-3">{(v ?? []).map((s: string, i: number) => <div key={s + i} className="relative"><img src={s} alt="" className="h-24 w-36 object-cover" /><IconButton label={t('Remove')} className="absolute end-1 top-1 size-8 bg-white" onClick={() => set({ [d.key]: v.filter((_: any, k: number) => k !== i) })}><X size={16} /></IconButton>{i > 0 && <button type="button" className="absolute start-1 bottom-1 bg-white px-2 py-0.5 text-xs" onClick={() => set({ [d.key]: [s, ...v.filter((_: any, k: number) => k !== i)] })}>{t('Make cover')}</button>}</div>)}<FilePick busy={busy} label={t('Add photo')} onPick={f => up('public_image', f, r => set({ [d.key]: [...(v ?? []), r.url] }))} /></div>
      case 'image': return <div id={p.id} className="flex flex-wrap items-center gap-3">{v && <><img src={v} alt="" className="h-24 w-36 object-cover" /><Button size="sm" variant="ghost" onClick={() => set({ [d.key]: null })}>{t('Remove')}</Button></>}<FilePick busy={busy} label={t(v ? 'Replace image' : 'Add image')} onPick={f => up('public_image', f, r => set({ [d.key]: r.url }))} /></div>
      case 'photo': return <div id={p.id} className="flex items-center gap-3">{v && <><img src={`/api/files/${v}`} alt="" className="size-14 object-cover" /><IconButton label={t('Remove')} onClick={() => set({ [d.key]: null })}><X size={16} /></IconButton></>}<FilePick busy={busy} label={t('Choose photo')} onPick={f => up('employee_photo', f, r => set({ [d.key]: r.id }))} /></div>
      case 'file': return <div id={p.id} className="flex flex-wrap items-center gap-3">{v && <><a href={`/api/files/${v}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 text-sm underline"><FileText size={16} />{form.file_name ?? t('Open document')}</a><IconButton label={t('Remove')} onClick={() => set({ [d.key]: null })}><X size={16} /></IconButton></>}<FilePick busy={busy} accept="application/pdf,image/jpeg,image/png,image/webp" label={t('Attach PDF or image')} onPick={f => up('expense_document', f, r => set({ [d.key]: r.id, file_name: r.name }))} /></div>
      default: return <input {...base} />
    }
  }}</Field>
}

export function RecordForm({ title, fields, record, onClose, save, preview }: { title: string; fields: FieldDef[]; record: any | null; onClose: () => void; save: (f: any) => Promise<any>; preview?: (f: any) => ReactNode }) {
  const { t } = useI18n()
  const [f, setF] = useState<any>(() => record ?? Object.fromEntries(fields.map(d => [d.key, d.initial ?? (d.type === 'check' ? false : ['list', 'images', 'weekdays'].includes(d.type ?? '') ? [] : d.type === 'i18n' ? {} : d.type === 'select' && d.required ? d.options?.[0]?.[0] : '')])))
  const [err, setErr] = useState<ApiError | null>(null), [busy, setBusy] = useState(false)
  const submit = async () => { setBusy(true); setErr(null); try { await save(Object.fromEntries(fields.map(d => [d.key, f[d.key] === '' ? null : f[d.key]]))); onClose() } catch (e) { setErr(e as ApiError) } finally { setBusy(false) } }
  return <Modal wide={fields.length > 5} title={title} onClose={onClose} footer={<>{err && <p role="alert" className="me-auto max-w-sm text-sm text-danger">{err.message}</p>}<Button variant="ghost" onClick={onClose}>{t('Close')}</Button><Button busy={busy} onClick={submit}>{t('Save')}</Button></>}>
    <form onSubmit={e => { e.preventDefault(); submit() }}>{preview?.(f)}<div className="grid gap-4 sm:grid-cols-2">{fields.filter(d => !d.show || d.show(f)).map(d => <FieldInput key={d.key} d={d} form={f} set={p => setF((x: any) => ({ ...x, ...p }))} error={err?.fields[d.key]} />)}</div><button type="submit" hidden /></form></Modal>
}

export interface ResourceProps { name: string; singular: string; columns: Column[]; fields: FieldDef[]; filters?: { key: string; label: string; options: Opt[] }[]; dates?: boolean; add?: string; preview?: (f: any) => ReactNode; rowActions?: (r: any) => ReactNode; emptyText?: string; toolbar?: ReactNode; note?: (data: any) => ReactNode; noun?: (r: any) => string }
export function Resource({ name, singular, columns, fields, filters = [], dates, add, preview, rowActions, emptyText, toolbar, note, noun }: ResourceProps) {
  const { t } = useI18n(), { send, busy } = useSend(), [f, set] = useState<any>({ q: '', page: 1 }), [edit, setEdit] = useState<any>(null), [del, setDel] = useState<any>(null)
  const { data, error, refetch } = useGet(`/api/staff/crud/${name}?${qs(f)}`)
  const up = (p: any) => set({ ...f, page: 1, ...p }), title = (r: any) => noun?.(r) ?? r.name ?? r.title ?? r.number ?? r.code ?? r.full_name ?? ''
  const cols: Column[] = [...columns, { key: '_', label: '', end: true, render: r => <span className="inline-flex items-center">{rowActions?.(r)}<IconButton label={`${t('Edit')} ${title(r)}`} onClick={() => setEdit(r)}><Pencil size={16} /></IconButton><IconButton label={`${t('Delete')} ${title(r)}`} onClick={() => setDel(r)}><Trash2 size={16} /></IconButton></span> }]
  return <Panel pad={false}><div className="flex flex-wrap items-center gap-3 border-b border-line p-4"><SearchBox value={f.q} onChange={q => up({ q })} />{filters.map(x => <select key={x.key} aria-label={t(x.label)} className="input w-auto" value={f[x.key] ?? ''} onChange={e => up({ [x.key]: e.target.value })}><option value="">{t(x.label)}</option>{x.options.map(([k, l]) => <option key={k} value={k}>{t(l)}</option>)}</select>)}
    {dates && (['from', 'to'] as const).map(k => <label key={k} className="flex items-center gap-2 text-sm text-mute">{t(k === 'from' ? 'From' : 'To')}<input type="date" className="input w-auto" value={f[k] ?? ''} onChange={e => up({ [k]: e.target.value })} /></label>)}<div className="ms-auto flex gap-2">{toolbar}<Button onClick={() => setEdit({})}><Plus size={17} />{t(add ?? 'Add')}</Button></div></div>
    {error ? <div className="p-5"><ErrorBox error={error} retry={refetch} /></div> : !data ? <Loading /> : <>{note?.(data)}<Table columns={cols} rows={data.rows} empty={<Empty title={t(f.q ? 'Nothing matches your search' : 'Nothing here yet')} text={emptyText && t(emptyText)} />} /><Pager {...data} onPage={page => set({ ...f, page })} /></>}
    {edit && <RecordForm title={edit.id ? `${t('Edit')}: ${title(edit)}` : t(add ?? 'Add')} fields={fields} record={edit.id ? edit : null} preview={preview} onClose={() => setEdit(null)} save={b => send(`/api/staff/crud/${name}${edit.id ? '/' + edit.id : ''}`, edit.id ? 'PATCH' : 'POST', b, t('Saved.'), { silent: true })} />}
    {del && <Confirm title={t('Delete {x}?', { x: title(del) || t(singular) })} text={t('This cannot be undone.')} action={t('Delete')} danger busy={busy} onClose={() => setDel(null)} onConfirm={async () => { await send(`/api/staff/crud/${name}/${del.id}`, 'DELETE', undefined, t('Deleted.')); setDel(null) }} />}</Panel>
}

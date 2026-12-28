import { Plus, Trash2 } from 'lucide-react'
import type { Stay } from '../lib/booking'
import { addDays, m, useI18n } from '../lib/i18n'
import { Button, IconButton } from './kit'

export interface Options { categories: any[]; meal_plans: any[]; services: any[] }
export const stayOf = (i: any): Stay => ({ category_id: i.category_id, check_in: i.check_in, check_out: i.check_out, adults: i.adults, children: i.children, quantity: i.quantity, meal_plan_id: i.meal_plan_id, services: i.services.map((s: any) => ({ service_id: s.service_id, quantity: s.quantity })) })

/** Compact editor for all stays in a booking, shared by guest change requests and staff proposals. */
export function StayForm({ items, onChange, options, minDate }: { items: Stay[]; onChange: (s: Stay[]) => void; options: Options; minDate?: string }) {
  const { t, loc } = useI18n()
  const up = (i: number, p: Partial<Stay>) => onChange(items.map((x, k) => (k === i ? { ...x, ...p } : x)))
  const pick = (list: any[], id: string) => list.filter(o => o.active !== false || o.id === id)
  const N = (i: number, k: 'adults' | 'children' | 'quantity', l: string, min: number) => <label className="text-sm">{t(l)}<input type="number" className="input mt-1" min={min} max={30} value={items[i][k]} onChange={e => up(i, { [k]: Math.max(min, Number(e.target.value) || min) })} /></label>
  return <div className="space-y-5">{items.map((s, i) => <fieldset key={i} className="border border-line bg-white p-4 sm:p-5"><legend className="px-1 text-sm font-medium text-navy">{t('Room {n}', { n: i + 1 })}</legend>
    <div className="grid grid-cols-2 gap-4 sm:grid-cols-6">
      <label className="col-span-2 text-sm sm:col-span-3">{t('Room category')}<select className="input mt-1" value={s.category_id} onChange={e => up(i, { category_id: e.target.value })}>{pick(options.categories, s.category_id).map(c => <option key={c.id} value={c.id}>{loc(c, 'name')} ({c.max_occupancy})</option>)}</select></label>
      <label className="col-span-2 text-sm sm:col-span-3">{t('Meals')}<select className="input mt-1" value={s.meal_plan_id} onChange={e => up(i, { meal_plan_id: e.target.value })}>{pick(options.meal_plans, s.meal_plan_id).map(c => <option key={c.id} value={c.id}>{loc(c, 'name')}</option>)}</select></label>
      <label className="col-span-1 text-sm sm:col-span-3">{t('Check-in')}<input type="date" className="input mt-1" min={minDate} value={s.check_in} onChange={e => e.target.value && up(i, { check_in: e.target.value, check_out: e.target.value >= s.check_out ? addDays(e.target.value, 1) : s.check_out })} /></label>
      <label className="col-span-1 text-sm sm:col-span-3">{t('Check-out')}<input type="date" className="input mt-1" min={addDays(s.check_in, 1)} value={s.check_out} onChange={e => e.target.value && up(i, { check_out: e.target.value })} /></label>
      <div className="col-span-2 grid grid-cols-3 gap-4 sm:col-span-6">{N(i, 'adults', m('Adults'), 1)}{N(i, 'children', m('Children'), 0)}{N(i, 'quantity', m('Rooms'), 1)}</div></div>
    <p className="mt-4 mb-1 text-sm">{t('Extras')}</p><div className="grid gap-x-6 sm:grid-cols-2">{pick(options.services, '').concat(options.services.filter(o => o.active === false && s.services.some(x => x.service_id === o.id))).map(o => {
      const x = s.services.find(k => k.service_id === o.id)
      return <div key={o.id} className="flex min-h-10 items-center justify-between gap-3 text-sm"><label className="flex items-center gap-2.5"><input type="checkbox" className="size-4 accent-navy" checked={!!x} onChange={() => up(i, { services: x ? s.services.filter(k => k !== x) : [...s.services, { service_id: o.id, quantity: 1 }] })} />{loc(o, 'name')}</label>
        {x && o.max_quantity > 1 && <input type="number" aria-label={`${loc(o, 'name')}, ${t('Quantity')}`} className="input min-h-9 w-18 py-1" min={1} max={o.max_quantity} value={x.quantity} onChange={e => up(i, { services: s.services.map(k => (k === x ? { ...k, quantity: Math.min(o.max_quantity, Math.max(1, Number(e.target.value) || 1)) } : k)) })} />}</div>
    })}</div>{items.length > 1 && <div className="mt-3 flex justify-end"><IconButton label={t('Remove')} className="text-danger" onClick={() => onChange(items.filter((_, k) => k !== i))}><Trash2 size={17} /></IconButton></div>}</fieldset>)}
    {items.length < 10 && <Button variant="outline" size="sm" onClick={() => onChange([...items, { ...items.at(-1)!, services: [] }])}><Plus size={16} />{t('Add another room')}</Button>}</div>
}

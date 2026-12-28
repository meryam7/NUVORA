import { useI18n } from '../lib/i18n'

const text = (i: any, h: ReturnType<typeof useI18n>) => [`${i.quantity} × ${h.t(i.category_name)}`, `${h.date(i.check_in)} – ${h.date(i.check_out)}`, `${h.t('{n} adults', { n: i.adults })}, ${h.t('{n} children', { n: i.children })}`, h.t(i.meal_plan_name), i.services.map((s: any) => h.t(s.name) + (s.quantity > 1 ? ` × ${s.quantity}` : '')).join(', ')].filter(Boolean)

/** Before and after of a change, side by side. */
export function Compare({ before, after, beforeLabel, afterLabel }: { before: any; after: any; beforeLabel?: string; afterLabel?: string }) {
  const h = useI18n()
  const { t, money } = h
  const col = (label: string, d: any, other: any) => <div className="min-w-0 p-4"><p className="mb-2 text-sm text-mute">{label}</p>{d.items.map((i: any, n: number) => {
    const o = other.items[n] ? text(other.items[n], h) : []
    return <ul key={n} className="mb-3 space-y-0.5 text-sm">{text(i, h).map((l, k) => <li key={k} className={o.includes(l) ? '' : 'font-semibold text-navy'}>{l}</li>)}</ul>
  })}{!!d.adjustment && <p className="text-sm">{t('Price adjustment')}: {money(d.adjustment)}</p>}<p className="tnum mt-2 border-t border-line pt-2 font-medium">{money(d.total)}</p></div>
  return <div className="grid border border-line bg-white sm:grid-cols-2 sm:divide-x sm:divide-line rtl:sm:divide-x-reverse">{col(beforeLabel ?? t('Current booking'), before, after)}{col(afterLabel ?? t('Proposed'), after, before)}</div>
}

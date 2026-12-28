import { useI18n } from '../lib/i18n'
import { cx } from '../ui/kit'

/** Shows how each amount was reached, straight from the server's calculation. */
export function Lines({ lines }: { lines: any[] }) {
  const { t, money } = useI18n()
  const how = (l: any) => {
    const p = [money(l.unit_price)]
    const n = t('{n} nights', { n: l.nights }), g = t('{n} guests', { n: l.guests })
    if (l.kind === 'room') { p.push(n); if (l.quantity > 1) p.push(t('{n} rooms', { n: l.quantity })) }
    else if (l.kind === 'meal') p.push(t(l.who === 'adults' ? '{n} adults' : '{n} children', { n: l.quantity }), n)
    else { if (l.unit === 'person' || l.unit === 'person_night') p.push(g); if (l.unit === 'night' || l.unit === 'person_night') p.push(n); if (l.quantity > 1) p.push(String(l.quantity)) }
    return p.join(' × ')
  }
  return <ul className="space-y-3">{lines.map((l, i) => <li key={i} className="flex justify-between gap-4"><span>{t(l.label)}{l.note && <span className="text-mute"> ({t(l.note)})</span>}<span className="tnum block text-sm text-mute">{how(l)}</span></span><span className="tnum shrink-0">{l.amount ? money(l.amount) : t('Free')}</span></li>)}</ul>
}

export function Totals({ q, currentLabel }: { q: any; currentLabel?: string }) {
  const { t, money } = useI18n()
  const row = (k: string, v: number, c?: string) => <div key={k} className={cx('flex justify-between gap-4 py-1', c)}><dt>{k}</dt><dd className="tnum">{money(v)}</dd></div>
  return <dl>{row(t('Subtotal'), q.subtotal)}
    {q.discount > 0 && row(`${t('Discount')} (${q.promo_code})`, -q.discount, 'text-ok')}
    {!!q.adjustment && row(t('Price adjustment'), q.adjustment)}
    {q.tax_lines.map((x: any) => row(t(x.name) + (x.type === 'percent' ? ` ${x.value}%` : ''), x.amount, 'text-mute'))}
    <div className="mt-2 flex items-baseline justify-between gap-4 border-t border-gold pt-3"><dt className="font-medium">{currentLabel ?? t('Total')}</dt><dd className="tnum font-display text-3xl text-navy">{money(q.total)}</dd></div></dl>
}

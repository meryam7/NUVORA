import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { tr, useI18n } from '../lib/i18n'

// Validated on white for colour-vision deficiency and contrast; each measure keeps its colour everywhere.
export const COLOR = { revenue: '#1F63A8', expenses: '#C08A2E', profit: '#0E8C78', alert: '#B5472F' }
export type Series = { key: string; label: string; color: string }
const axis = { tick: { fill: '#62625e', fontSize: 12 }, tickLine: false, axisLine: false } as const

function Tip({ active, payload, label, title, fmt }: any) {
  if (!active || !payload?.length) return null
  return <div className="border border-line bg-white px-3 py-2 text-sm shadow-md"><p className="mb-1 text-mute">{title(label)}</p>{payload.map((p: any) => <p key={p.dataKey} className="flex items-center gap-2"><span className="h-0.5 w-3" style={{ background: p.color ?? p.stroke }} /><span className="flex-1 text-mute">{p.name}</span><strong className="tnum ms-3 font-semibold">{fmt(p.value)}</strong></p>)}</div>
}
export const Legend = ({ series }: { series: Series[] }) => <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-mute">{series.map(s => <li key={s.key} className="flex items-center gap-2"><span className="size-2.5 rounded-[2px]" style={{ background: s.color }} />{tr(s.label)}</li>)}</ul>

export function Bars({ data, x, series, label, fmt, height = 260 }: { data: any[]; x: string; series: Series[]; label: (v: any) => string; fmt: (n: number) => string; height?: number }) {
  const { compact, rtl } = useI18n()
  return <div dir="ltr">{series.length > 1 && <div className="mb-3" dir={rtl ? 'rtl' : 'ltr'}><Legend series={series} /></div>}<ResponsiveContainer width="100%" height={height}><BarChart data={data} barGap={2} barCategoryGap="28%" margin={{ top: 6, right: 4, left: 0, bottom: 0 }}><CartesianGrid vertical={false} stroke="#ece6da" />
    <XAxis dataKey={x} {...axis} tickFormatter={label} minTickGap={16} /><YAxis {...axis} width={44} tickFormatter={compact} /><ReferenceLine y={0} stroke="#b9b1a2" /><Tooltip cursor={{ fill: '#20303a0d' }} content={<Tip title={label} fmt={fmt} />} />
    {series.map(s => <Bar key={s.key} dataKey={s.key} name={tr(s.label)} fill={s.color} radius={[4, 4, 0, 0]} maxBarSize={26} isAnimationActive={false} />)}</BarChart></ResponsiveContainer></div>
}
export function Lines({ data, x, series, label, fmt, height = 240 }: { data: any[]; x: string; series: Series[]; label: (v: any) => string; fmt: (n: number) => string; height?: number }) {
  const { compact } = useI18n()
  return <div dir="ltr"><ResponsiveContainer width="100%" height={height}><LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}><CartesianGrid vertical={false} stroke="#ece6da" /><XAxis dataKey={x} {...axis} tickFormatter={label} minTickGap={24} /><YAxis {...axis} width={44} tickFormatter={compact} /><ReferenceLine y={0} stroke="#b9b1a2" /><Tooltip content={<Tip title={label} fmt={fmt} />} />
    {series.map(s => <Line key={s.key} dataKey={s.key} name={tr(s.label)} stroke={s.color} strokeWidth={2} dot={data.length < 14 ? { r: 4, fill: s.color, stroke: '#fff', strokeWidth: 2 } : false} activeDot={{ r: 5 }} isAnimationActive={false} />)}</LineChart></ResponsiveContainer></div>
}
export function Occupancy({ data, height = 220 }: { data: { day: string; rate: number }[]; height?: number }) {
  const { date, t } = useI18n()
  const d = (v: any) => date(v, { day: 'numeric', month: 'short' })
  return <div dir="ltr"><ResponsiveContainer width="100%" height={height}><AreaChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}><CartesianGrid vertical={false} stroke="#ece6da" /><XAxis dataKey="day" {...axis} tickFormatter={d} minTickGap={36} /><YAxis {...axis} width={44} domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickFormatter={v => v + '%'} /><Tooltip content={<Tip title={d} fmt={(n: number) => n + '%'} />} />
    <Area dataKey="rate" name={t('Occupancy')} stroke={COLOR.revenue} strokeWidth={2} fill={COLOR.revenue} fillOpacity={0.1} isAnimationActive={false} /></AreaChart></ResponsiveContainer></div>
}
/** Ranked amounts: a readable list first, bars second. */
export function Ranked({ rows, fmt, color = COLOR.revenue, onPick }: { rows: { label: string; value: number; note?: string; key?: string }[]; fmt: (n: number) => string; color?: string; onPick?: (key: string) => void }) {
  const max = Math.max(...rows.map(r => Math.abs(r.value)), 1), total = rows.reduce((a, r) => a + r.value, 0)
  if (!rows.length) return <p className="py-8 text-center text-sm text-mute">{tr('Nothing recorded in this period.')}</p>
  return <ul className="space-y-3">{rows.map(r => { const body = <><span className="flex justify-between gap-4 text-sm"><span>{r.label}{r.note && <span className="text-mute"> {r.note}</span>}</span><span className="tnum">{fmt(r.value)}{total > 0 && <span className="ms-2 inline-block w-9 text-end text-mute">{Math.round((100 * r.value) / total)}%</span>}</span></span><span className="mt-1.5 block h-1.5 bg-[#efeae0]"><span className="block h-full rounded-e-[4px]" style={{ width: `${(100 * Math.abs(r.value)) / max}%`, background: color }} /></span></>
    return <li key={r.key ?? r.label}>{onPick ? <button type="button" className="block w-full text-start hover:opacity-75" onClick={() => onPick(r.key!)}>{body}</button> : body}</li> })}</ul>
}
export const Figures = ({ items }: { items: { label: string; value: string | number; note?: string; to?: string }[] }) => <dl className="grid grid-cols-2 border-s border-t border-line bg-white md:grid-cols-4">{items.map(i => <div key={i.label} className="border-e border-b border-line px-5 py-4"><dt className="text-sm text-mute">{i.label}</dt><dd className="tnum mt-1 font-display text-2xl text-navy">{i.value}</dd>{i.note && <dd className="mt-0.5 text-sm text-mute">{i.note}</dd>}</div>)}</dl>

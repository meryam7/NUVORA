import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import dict from './dict'

export type Lang = 'en' | 'fr' | 'ar'
export const LANGS: [Lang, string][] = [['en', 'English'], ['fr', 'Français'], ['ar', 'العربية']]
const LOCALE = { en: 'en-GB', fr: 'fr-FR', ar: 'ar-TN' }
let current: Lang = (() => {
  const s = localStorage.getItem('lang') ?? navigator.language.slice(0, 2)
  return s === 'fr' || s === 'ar' ? s : 'en'
})()

/** Marks a string for translation where t() cannot be called yet. */
export const m = (s: string) => s

const ONE: Record<string, [string, string, string]> = {
  '{n} guests': ['1 guest', '1 personne', 'ضيف واحد'], '{n} nights': ['1 night', '1 nuit', 'ليلة واحدة'], '{n} adults': ['1 adult', '1 adulte', 'بالغ واحد'], '{n} children': ['1 child', '1 enfant', 'طفل واحد'], '{n} rooms': ['1 room', '1 chambre', 'غرفة واحدة'],
  '{n} days': ['1 day', '1 jour', 'يوم واحد'], '{n} records': ['1 record', '1 élément', 'سجل واحد'], '{n} supporting documents': ['1 supporting document', '1 justificatif', 'مستند داعم واحد'], 'Save {n} changes': ['Save 1 change', 'Enregistrer 1 modification', 'حفظ تغيير واحد'],
  'from {n} guest reviews': ['from 1 guest review', 'sur 1 avis client', 'من تقييم واحد'], 'Room, {n} nights': ['Room, 1 night', 'Chambre, 1 nuit', 'الغرفة، ليلة واحدة'], '{n} rooms available': ['1 room available', '1 chambre disponible', 'غرفة واحدة متاحة'],
}
export function tr(s: string, vars?: Record<string, string | number>) {
  if (vars?.n === 1 && ONE[s]) return ONE[s][current === 'en' ? 0 : current === 'fr' ? 1 : 2]
  let out = current === 'en' ? s : dict[s]?.[current === 'fr' ? 0 : 1] ?? s
  if (vars) for (const [k, v] of Object.entries(vars)) out = out.replaceAll(`{${k}}`, String(v))
  return out
}

const parse = (v: string) => new Date(v.length === 10 ? v + 'T00:00' : v)
export const isoDate = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
export const addDays = (iso: string, n: number) => { const d = parse(iso); d.setDate(d.getDate() + n); return isoDate(d) }
export const nightsBetween = (a: string, b: string) => Math.round((parse(b).getTime() - parse(a).getTime()) / 864e5)

const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void }>(null!)

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, set] = useState(current)
  current = lang
  useEffect(() => { document.documentElement.lang = lang; document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr'; localStorage.setItem('lang', lang) }, [lang])
  const value = useMemo(() => ({ lang, setLang: set }), [lang])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

let currency = 'TND'
export const setCurrency = (c?: string) => { if (c) currency = c }

export function useI18n() {
  const { lang, setLang } = useContext(Ctx)
  const L = LOCALE[lang]
  const t = useCallback((s: string, vars?: Record<string, string | number>) => tr(s, vars), [lang])
  return {
    lang, setLang, t, rtl: lang === 'ar',
    /** Translated database content with English fallback. */
    loc: (o: any, f: string): string => (lang !== 'en' && o?.i18n?.[lang]?.[f]) || o?.[f] || '',
    tri: (o: any): string => o?.[lang] || o?.en || '',
    num: (n: number, d = 0) => new Intl.NumberFormat(L, { maximumFractionDigits: d }).format(n),
    money: (n: number) => `${new Intl.NumberFormat(L, { minimumFractionDigits: Number.isInteger(n) ? 0 : 2, maximumFractionDigits: 2 }).format(n)}\u00a0${currency}`,
    compact: (n: number) => new Intl.NumberFormat(L, { notation: 'compact', maximumFractionDigits: 1 }).format(n),
    date: (v?: string | null, o: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' }) => (v ? new Intl.DateTimeFormat(L, o).format(parse(v)) : '–'),
    time: (v?: string | null) => (v ? new Intl.DateTimeFormat(L, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).format(parse(v)) : '–'),
  }
}

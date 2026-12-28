import { useQuery, keepPreviousData } from '@tanstack/react-query'
import { useEffect, useState, useSyncExternalStore } from 'react'
import { api, useGet, type ApiError } from './api'
import { addDays, setCurrency } from './i18n'

export interface Category { id: string; slug: string; name: string; description: string; images: string[]; amenities: string[]; max_occupancy: number; beds: string; bed_count: number; size_m2: number; base_price: number; featured: boolean; i18n: any }
export interface MealPlan { id: string; code: string; name: string; description: string; includes: string[]; price_adult: number; price_child: number; i18n: any }
export interface Service { id: string; name: string; description: string; icon: string; price: number; unit: string; max_quantity: number; min_notice_days: number; i18n: any }
export interface Site { hotel: any; content: any; rules: any; cancellation: any; today: string; categories: Category[]; meal_plans: MealPlan[]; services: Service[]; promotions: any[]; reviews: any[]; rating: { average: number | null; n: number } }
export interface Stay { category_id: string; check_in: string; check_out: string; adults: number; children: number; quantity: number; meal_plan_id: string; services: { service_id: string; quantity: number }[] }
export interface CartItem extends Stay { key: string }

export function useSite() {
  const q = useGet<Site>('/api/public/site')
  setCurrency(q.data?.hotel?.currency)
  return q
}

// ---- cart, kept in this browser until submission ----
type Cart = { items: CartItem[]; promo: string }
const KEY = 'nuvora-cart'
const read = (): Cart => { try { const c = JSON.parse(localStorage.getItem(KEY)!); return Array.isArray(c?.items) ? c : { items: [], promo: '' } } catch { return { items: [], promo: '' } } }
let cart = read()
const subs = new Set<() => void>()
const write = (c: Cart) => { cart = c; localStorage.setItem(KEY, JSON.stringify(c)); subs.forEach(f => f()) }
addEventListener('storage', e => { if (e.key === KEY) { cart = read(); subs.forEach(f => f()) } })
const newKey = () => Math.random().toString(36).slice(2, 10)

export function useCart() {
  const c = useSyncExternalStore(f => { subs.add(f); return () => subs.delete(f) }, () => cart)
  return {
    ...c,
    save: (s: Stay, key?: string | null) => write({ ...cart, items: key && cart.items.some(i => i.key === key) ? cart.items.map(i => (i.key === key ? { ...s, key } : i)) : [...cart.items, { ...s, key: newKey() }] }),
    remove: (key: string) => write({ ...cart, items: cart.items.filter(i => i.key !== key) }),
    duplicate: (key: string) => { const i = cart.items.findIndex(x => x.key === key); write({ ...cart, items: cart.items.toSpliced(i + 1, 0, { ...cart.items[i], key: newKey() }) }) },
    setPromo: (promo: string) => write({ ...cart, promo }),
    clear: () => write({ items: [], promo: '' }),
  }
}

export const cleanStay = ({ category_id, check_in, check_out, adults, children, quantity, meal_plan_id, services }: Stay) => ({ category_id, check_in, check_out, adults, children, quantity, meal_plan_id, services })

function useDebounced<T>(v: T, ms = 200) {
  const [d, set] = useState(v)
  const k = JSON.stringify(v)
  useEffect(() => { const h = setTimeout(() => set(v), ms); return () => clearTimeout(h) }, [k])
  return d
}

/** Live price from the server; the browser never calculates totals. */
export function useQuote(items: Stay[], promo = '', staff?: { reservation_id: string; adjustment?: number | string }) {
  const body = useDebounced({ items: items.map(cleanStay), promo_code: promo || undefined, ...staff })
  return useQuery<any, ApiError>({
    queryKey: ['quote', body], enabled: body.items.length > 0 && body.items.every(i => i.category_id && i.check_in && i.check_out && i.meal_plan_id),
    queryFn: () => api(staff ? '/api/staff/quote' : '/api/public/quote', 'POST', body), placeholderData: keepPreviousData, retry: false,
  })
}

export const useAvailability = (a: string, b: string) => useGet<any>(a && b && b > a ? `/api/public/availability?check_in=${a}&check_out=${b}` : null)

export const defaultStay = (site: Site): Stay => ({ category_id: '', check_in: addDays(site.today, 7), check_out: addDays(site.today, 10), adults: 2, children: 0, quantity: 1, meal_plan_id: (site.meal_plans.find(p => p.code === 'BB') ?? site.meal_plans[0])?.id ?? '', services: [] })

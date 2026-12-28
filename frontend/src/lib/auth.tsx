import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Navigate, useLocation } from 'react-router-dom'
import type { ReactNode } from 'react'
import { api } from './api'
import { Loading } from '../ui/kit'

export interface User { id: string; email: string; full_name: string; phone: string | null; role: 'client' | 'manager' | 'admin'; locale: string; permissions: string[] }

export function useAuth() {
  const qc = useQueryClient()
  const { data, isLoading } = useQuery({ queryKey: ['me'], queryFn: () => api<{ user: User | null }>('/api/auth/me'), staleTime: 60_000 })
  const user = data?.user ?? null
  const setUser = async (u: User | null) => { qc.clear(); qc.setQueryData(['me'], { user: u }) }
  return {
    user, loading: isLoading, setUser,
    can: (p: string) => !!user && (user.role === 'admin' || user.permissions.includes(p)),
    logout: async () => { await api('/api/auth/logout', 'POST'); await setUser(null) },
  }
}

const LANDING: [string, string][] = [['reservations.manage', 'overview'], ['hr.manage', 'attendance'], ['finance.view', 'finance'], ['rooms.manage', 'rooms'], ['promotions.manage', 'promotions'], ['reviews.moderate', 'reviews'], ['inventory.manage', 'inventory']]
/** First page this person may open. Reports is open to all staff, so there is always one. */
export const homeOf = (u: User) => (u.role === 'client' ? '/account' : u.role === 'admin' ? '/staff/dashboard' : '/staff/' + (LANDING.find(([p]) => u.permissions.includes(p))?.[1] ?? 'reports'))

export function Guard({ roles, perm, children }: { roles: User['role'][]; perm?: string; children: ReactNode }) {
  const { user, loading, can } = useAuth()
  const loc = useLocation()
  if (loading) return <Loading />
  const next = `?next=${encodeURIComponent(loc.pathname + loc.search)}`
  if (!user) return <Navigate to={(roles.includes('client') ? '/login' : roles.includes('manager') ? '/manager/login' : '/admin/login') + next} replace />
  if (!roles.includes(user.role) || (perm && !can(perm))) return <Navigate to={homeOf(user)} replace />
  return children
}

import '@fontsource/marcellus'
import '@fontsource-variable/figtree'
import '@fontsource/tajawal/400.css'
import '@fontsource/tajawal/500.css'
import './index.css'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Component, lazy, StrictMode, Suspense, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Guard, homeOf, useAuth } from './lib/auth'
import { I18nProvider, tr } from './lib/i18n'
import Account, { Forgot, Login, Register, Reset, StaffLogin, Track } from './public/Account'
import Book from './public/Book'
import Booking from './public/Booking'
import Cart, { Checkout } from './public/Cart'
import Home from './public/Home'
import PublicLayout from './public/Layout'
import Rooms, { RoomDetail } from './public/Rooms'
import { Button, LinkButton, Loading } from './ui/kit'
import { Toaster } from './ui/toast'

const pick = <T extends Record<string, any>>(load: () => Promise<T>, k: keyof T & string) => lazy(async () => ({ default: (await load())[k] }))
const cat = () => import('./staff/Catalog'), hr = () => import('./staff/Hr'), fin = () => import('./staff/Finance'), adm = () => import('./staff/Admin'), resv = () => import('./staff/Reservations')
const Shell = lazy(() => import('./staff/Shell'))
const STAFF: [string, any, string?][] = [
  ['dashboard', pick(fin, 'Dashboard'), 'admin'], ['overview', lazy(() => import('./staff/Overview')), 'reservations.manage'], ['reservations', pick(resv, 'default'), 'reservations.manage'], ['reservations/:id', pick(resv, 'ReservationDetail'), 'reservations.manage'], ['calendar', lazy(() => import('./staff/Calendar')), 'reservations.manage'],
  ['rooms', pick(cat, 'RoomsAndPrices'), 'rooms.manage'], ['inventory', pick(cat, 'Inventory'), 'inventory.manage'], ['attendance', pick(hr, 'Attendance'), 'hr.manage'], ['absences', pick(hr, 'Absences'), 'hr.manage'], ['employees', pick(cat, 'Employees'), 'hr.manage'],
  ['finance', pick(fin, 'Finance'), 'finance.view'], ['expenses', pick(cat, 'Expenses'), 'finance.view'], ['reports', pick(fin, 'Reports')], ['promotions', pick(cat, 'Promotions'), 'promotions.manage'], ['reviews', pick(adm, 'ReviewsPage'), 'reviews.moderate'],
  ['users', pick(adm, 'UsersPage'), 'admin'], ['clients', pick(adm, 'ClientsPage'), 'admin'], ['content', pick(adm, 'ContentPage'), 'admin'], ['audit', lazy(() => import('./staff/Audit')), 'admin'], ['settings', pick(adm, 'SettingsPage'), 'admin'],
]
class Boundary extends Component<{ children: ReactNode }, { e: Error | null }> {
  state = { e: null }
  static getDerivedStateFromError(e: Error) { return { e } }
  render() { return this.state.e ? <div className="p-12 text-center"><h1 className="font-display text-3xl text-navy">{tr('This page could not be shown')}</h1><Button className="mt-6" onClick={() => location.reload()}>{tr('Reload')}</Button></div> : this.props.children }
}
const NotFound = () => <div className="wrap py-28 text-center"><h1 className="font-display text-4xl text-navy">{tr('This page does not exist')}</h1><LinkButton to="/" className="mt-8">{tr('Back to the homepage')}</LinkButton></div>
const StaffHome = () => { const { user } = useAuth(); return <Navigate to={user ? homeOf(user) : '/manager/login'} replace /> }
const client = new QueryClient({ defaultOptions: { queries: { staleTime: 5000, retry: (n, e: any) => n < 2 && !(e?.status >= 400 && e.status < 500) } } })

createRoot(document.getElementById('root')!).render(<StrictMode><QueryClientProvider client={client}><I18nProvider><BrowserRouter><Boundary><Suspense fallback={<Loading />}><Routes>
  <Route element={<PublicLayout />}><Route index element={<Home />} /><Route path="rooms" element={<Rooms />} /><Route path="rooms/:slug" element={<RoomDetail />} /><Route path="book" element={<Book />} /><Route path="cart" element={<Cart />} /><Route path="checkout" element={<Checkout />} /><Route path="track" element={<Track />} /><Route path="booking/:ref" element={<Booking />} />
    <Route path="login" element={<Login />} /><Route path="register" element={<Register />} /><Route path="forgot-password" element={<Forgot />} /><Route path="reset-password" element={<Reset />} /><Route path="account" element={<Guard roles={['client']}><Account /></Guard>} /><Route path="account/bookings/:ref" element={<Guard roles={['client']}><Booking /></Guard>} /><Route path="*" element={<NotFound />} /></Route>
  <Route path="manager/login" element={<StaffLogin portal="manager" />} /><Route path="admin/login" element={<StaffLogin portal="admin" />} /><Route path="manager" element={<Navigate to="/staff" replace />} /><Route path="admin" element={<Guard roles={['admin']}><Navigate to="/staff/dashboard" replace /></Guard>} />
  <Route path="staff" element={<Guard roles={['manager', 'admin']}><Shell /></Guard>}><Route index element={<StaffHome />} />{STAFF.map(([p, C, perm]) => <Route key={p} path={p} element={<Guard roles={perm === 'admin' ? ['admin'] : ['manager', 'admin']} perm={perm === 'admin' ? undefined : perm}><C /></Guard>} />)}</Route>
</Routes></Suspense></Boundary></BrowserRouter></I18nProvider><Toaster /></QueryClientProvider></StrictMode>)

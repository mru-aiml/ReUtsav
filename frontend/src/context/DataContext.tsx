import { createContext, ReactNode, useCallback, useContext, useState } from 'react'
import { Listing, LType, Req, User, Wedding } from '../types'
import { api } from '../services/api'
import type { Match } from '../services/matching'

export const mapU = (u: any): User => ({ id: u.userId, name: u.name, email: u.email, role: u.role, city: u.city, verified: u.verified, accepts: u.accepts, distanceKm: u.distanceKm })
const mapL = (l: any, type: LType): Listing => ({ id: l.id, type, weddingId: l.weddingId, organizerId: l.organizerId, title: type === 'FOOD' ? l.foodName : l.flowerType, qty: l.quantityKg, city: l.city,
  mode: l.recoveryMode === 'DONATE' ? 'DONATE' : 'SELL', price: l.askingPrice ?? undefined, deadline: l.pickupDeadline, status: l.status, safety: type === 'FOOD' ? l.safetyStatus : undefined,
  detail: type === 'FOOD' ? `${l.category === 'VEG' ? 'Veg' : 'Non-veg'} · ${l.storageCondition}` : `Condition ${l.condition} · contamination ${(Array.isArray(l.contamination) ? l.contamination.join(', ') : String(l.contamination)).toLowerCase()}` })
const mapR = (q: any): Req => ({ id: q.requestId, listingId: q.listingId, type: q.listingType, recipientId: q.recipientId, recipient: q.recipientName, organizerId: q.organizerId, qty: q.requestedQuantityKg,
  price: q.offeredPrice ?? undefined, status: q.status, pickup: q.pickupTime ?? undefined, confirmed: q.confirmedBy.map((x: string) => (x === 'ORGANIZER' ? 'O' : 'P')) })
const mapW = (w: any): Wedding => ({ id: w.weddingId, organizerId: w.organizerId, name: w.weddingName, date: w.eventDate, venue: w.venue, guests: w.guestCount, city: w.city })

type Extra = { cat?: string; storage?: string; preparedAt?: string; storageDetails?: string; cond?: string; contam?: string }
interface Ctx {
  users: User[]; weddings: Wedding[]; listings: Listing[]; requests: Req[]; toast: { msg: string; err?: boolean } | null; loading: boolean; error: string | null
  notify: (msg: string, err?: boolean) => void; refresh: () => Promise<void>; reset: () => void
  addWedding: (w: Omit<Wedding, 'id'>) => Promise<boolean>
  addListing: (l: Omit<Listing, 'id' | 'status'>, x?: Extra) => Promise<boolean>
  review: (id: string, s: 'ELIGIBLE' | 'REJECTED') => Promise<void>
  verify: (id: string) => Promise<void>
  requestListing: (l: Listing, u: User, qty: number, price?: number) => Promise<void>
  setReq: (id: string, status: 'ACCEPTED' | 'REJECTED', pickup?: string) => Promise<void>
  confirmPickup: (id: string, who: 'O' | 'P') => Promise<void>
  fetchMatches: (l: Listing) => Promise<Match[]>
  register: (u: { name: string; email: string; password: string; role: string; city: string }) => Promise<User>
}
const C = createContext<Ctx>(null!)
export const useData = () => useContext(C)

export function DataProvider({ children }: { children: ReactNode }) {
  const [users, setU] = useState<User[]>([]), [weddings, setW] = useState<Wedding[]>([]), [listings, setL] = useState<Listing[]>([]), [requests, setR] = useState<Req[]>([])
  const [toast, setToast] = useState<Ctx['toast']>(null), [loading, setLoading] = useState(false), [error, setError] = useState<string | null>(null)
  const notify = useCallback((msg: string, err?: boolean) => { setToast({ msg, err }); setTimeout(() => setToast(null), 3500) }, [])
  // Clears every actor-scoped cache. Called on logout, account switch and session expiry.
  const reset = useCallback(() => {
    setU([]); setW([]); setL([]); setR([]); setError(null); setToast(null)
  }, [])
  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      const me = (await api('/users/me')).user, admin = me.role === 'ADMIN'
      const [f, fl, rq, pu] = await Promise.all([api('/food'), api('/flowers'), api('/requests'), api(admin ? '/users' : '/users/partners')])
      setL([...f.items.map((x: any) => mapL(x, 'FOOD')), ...fl.items.map((x: any) => mapL(x, 'FLOWER'))].reverse())
      setR(rq.items.map(mapR).reverse()); setU((admin ? pu.users : pu.partners).map(mapU))
      if (me.role === 'ORGANIZER') setW((await api('/weddings')).items.map(mapW))
      setError(null)
    } catch (e: any) { setError(e.message) } finally { setLoading(false) }
  }, [])
  const act = async (fn: () => Promise<string | void>): Promise<boolean> => {
    try { const m = await fn(); await refresh(); if (m) notify(m); return true } catch (e: any) { notify(e.message, true); return false }
  }
  const addWedding: Ctx['addWedding'] = w => act(async () => { await api('/weddings', 'POST', { weddingName: w.name, eventDate: w.date, venue: w.venue, guestCount: w.guests, city: w.city }); return 'Wedding saved' })
  const addListing: Ctx['addListing'] = (l, x) => act(async () => {
    const common = { weddingId: l.weddingId, quantityKg: l.qty, askingPrice: l.mode === 'SELL' ? l.price : undefined, pickupDeadline: l.deadline, city: l.city }
    if (l.type === 'FOOD') await api('/food', 'POST', { ...common, foodName: l.title, category: x?.cat ?? 'VEG', preparedAt: x?.preparedAt || new Date().toISOString(), storageCondition: x?.storage || 'Not specified', storageDetails: x?.storageDetails, recoveryMode: l.mode === 'DONATE' ? 'DONATE' : 'AFFORDABLE_SALE' })
    else await api('/flowers', 'POST', { ...common, flowerType: l.title, condition: x?.cond ?? 'GOOD', contamination: x?.contam ?? 'NONE', recoveryMode: l.mode })
    return 'Listing published'
  }).then(ok => ok)
  const review: Ctx['review'] = async (id, s) => { await act(async () => { await api(`/food/${id}/safety-review`, 'POST', { status: s }); return `Food marked ${s.toLowerCase()}` }) }
  const verify: Ctx['verify'] = async id => { await act(async () => { await api(`/users/${id}/verify`, 'PATCH') }) }
  const requestListing: Ctx['requestListing'] = async (l, _u, qty, price) => { await act(async () => { await api('/requests', 'POST', { listingId: l.id, listingType: l.type, requestedQuantityKg: qty, offeredPrice: price }); return 'Request sent to the organizer' }) }
  const setReq: Ctx['setReq'] = async (id, status, pickup) => { await act(async () => { await api(`/requests/${id}`, 'PATCH', { status, pickupTime: pickup }); return `Request ${status.toLowerCase()}` }) }
  const confirmPickup: Ctx['confirmPickup'] = async id => { await act(async () => { const r = await api(`/requests/${id}/complete`, 'POST'); return r.status === 'COMPLETED' ? 'Collection confirmed by both sides' : 'Confirmed. Waiting for the other side' }) }
  const fetchMatches: Ctx['fetchMatches'] = async l => (await api(`/matching/${l.type === 'FOOD' ? 'food' : 'flowers'}/${l.id}`, 'POST')).recommendations.map((m: any) => ({
    partner: { id: m.partnerId, name: m.partnerName, email: '', role: l.type === 'FOOD' ? 'NGO' : 'RECYCLER', city: l.city, verified: true } as User, score: m.compatibilityScore, reason: m.reason }))
  const register: Ctx['register'] = async u => { const r = await api('/auth/register', 'POST', u); return mapU(r.user) }
  return <C.Provider value={{ users, weddings, listings, requests, toast, loading, error, notify, refresh, reset, addWedding, addListing, review, verify, requestListing, setReq, confirmPickup, fetchMatches, register }}>{children}</C.Provider>
}

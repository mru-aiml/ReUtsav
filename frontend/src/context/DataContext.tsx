import { createContext, ReactNode, useCallback, useContext, useRef, useState } from 'react'
import { ImpactStats, Listing, ListingExtra, LType, NotificationItem, Req, User, Wedding } from '../types'
import { api, apiWithMeta, query } from '../services/api'
import type { Match } from '../services/matching'

export const mapU = (u: any): User => ({ id: u.userId, name: u.name, email: u.email, role: u.role, city: u.city, verified: u.verified, accepts: u.accepts, distanceKm: u.distanceKm })
const mapL = (l: any, type: LType): Listing => ({ id: l.foodId ?? l.flowerId ?? l.id, type, weddingId: l.weddingId, organizerId: l.organizerId, title: type === 'FOOD' ? l.foodName : l.flowerType, qty: l.quantityAvailable ?? l.quantityKg, city: l.city,
  mode: l.recoveryMode === 'DONATE' ? 'DONATE' : 'SELL', price: l.askingPrice ?? undefined, deadline: l.pickupDeadline, status: l.listingStatus ?? l.status, safety: type === 'FOOD' ? l.safetyStatus : undefined,
  detail: type === 'FOOD' ? `${l.category === 'VEG' ? 'Veg' : 'Non-veg'} · ${l.storageCondition}` : `Condition ${l.condition} · contamination ${(Array.isArray(l.contamination) ? l.contamination.join(', ') : String(l.contamination)).toLowerCase()}`,
  extra: type === 'FOOD'
    ? { cat: l.category, storage: l.storageCondition, storageDetails: l.storageDetails, preparedAt: l.preparedAt }
    : { cond: l.condition, contam: Array.isArray(l.contamination) ? l.contamination.join(', ') : String(l.contamination ?? '') } })
const mapR = (q: any): Req => ({ id: q.requestId, listingId: q.listingId, type: q.listingType, recipientId: q.recipientId, recipient: q.recipientName, organizerId: q.organizerId, qty: q.requestedQuantity ?? q.requestedQuantityKg,
  price: q.offeredPrice ?? undefined, status: q.status, pickup: q.pickupTime ?? undefined, confirmed: (q.confirmedBy ?? []).map((x: string) => (x === 'ORGANIZER' ? 'O' : 'P')) })
const mapW = (w: any): Wedding => ({ id: w.weddingId, organizerId: w.organizerId, name: w.weddingName ?? w.eventName, date: w.eventDate, venue: w.venue ?? w.venueName, guests: w.guestCount, city: w.city })

type Extra = { cat?: string; storage?: string; preparedAt?: string; storageDetails?: string; cond?: string; contam?: string }
interface Ctx {
  users: User[]; weddings: Wedding[]; listings: Listing[]; requests: Req[]; notifications: NotificationItem[]
  impact: ImpactStats | null; platformImpact: ImpactStats | null; toast: { msg: string; err?: boolean } | null
  loading: boolean; error: string | null; hasMore: { food: boolean; flowers: boolean; requests: boolean; weddings: boolean }
  notify: (msg: string, err?: boolean) => void; refresh: () => Promise<void>; refreshPublic: () => Promise<void>; loadMore: (kind: 'food' | 'flowers' | 'requests' | 'weddings') => Promise<void>; reset: () => void
  addWedding: (w: Omit<Wedding, 'id'>) => Promise<boolean>
  updateWedding: (id: string, w: Partial<Omit<Wedding, 'id' | 'organizerId'>>) => Promise<boolean>
  withdrawWedding: (id: string) => Promise<boolean>
  addListing: (l: Omit<Listing, 'id' | 'status'>, x?: Extra) => Promise<boolean>
  updateListing: (l: Listing, patch: Partial<Pick<Listing, 'title' | 'qty' | 'city' | 'deadline'>>, x?: ListingExtra) => Promise<boolean>
  withdrawListing: (l: Listing) => Promise<boolean>
  review: (id: string, s: 'ELIGIBLE' | 'REJECTED') => Promise<void>
  verify: (id: string) => Promise<void>
  requestListing: (l: Listing, u: User, qty: number, price?: number) => Promise<void>
  setReq: (id: string, status: 'ACCEPTED' | 'REJECTED', pickup?: string) => Promise<void>
  confirmPickup: (id: string) => Promise<void>
  fetchMatches: (l: Listing) => Promise<Match[]>
  markNotificationRead: (sortKey: string) => Promise<void>
  register: (u: { name: string; email: string; password: string; role: string; city: string }) => Promise<User>
}
const C = createContext<Ctx>(null!)
export const useData = () => useContext(C)

const EMPTY_MORE = { food: false, flowers: false, requests: false, weddings: false }

export function DataProvider({ children }: { children: ReactNode }) {
  const [users, setU] = useState<User[]>([]), [weddings, setW] = useState<Wedding[]>([]), [listings, setL] = useState<Listing[]>([]), [requests, setR] = useState<Req[]>([]), [notifications, setN] = useState<NotificationItem[]>([])
  const [impact, setImpact] = useState<ImpactStats | null>(null), [platformImpact, setPlatformImpact] = useState<ImpactStats | null>(null)
  const [toast, setToast] = useState<Ctx['toast']>(null), [loading, setLoading] = useState(false), [error, setError] = useState<string | null>(null)
  const [hasMore, setHasMore] = useState(EMPTY_MORE)
  const notify = useCallback((msg: string, err?: boolean) => { setToast({ msg, err }); setTimeout(() => setToast(null), 3500) }, [])
  // Clears every actor-scoped cache. Called on logout, account switch and session expiry.
  const reset = useCallback(() => {
    setU([]); setW([]); setL([]); setR([]); setN([]); setImpact(null); setError(null); setToast(null); setHasMore(EMPTY_MORE)
  }, [])

  const loadPublicImpact = useCallback(async () => {
    try { setPlatformImpact(await api<ImpactStats>('/impact/platform')) } catch { /* public landing still renders without stats */ }
  }, [])

  const pageTokens = useRef<Record<string, string | null>>({ food: null, flowers: null, requests: null, weddings: null })

  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      const me = (await api('/users/me')).user, admin = me.role === 'ADMIN'
      const [f, fl, rq, pu, imp, notes] = await Promise.all([
        apiWithMeta('/food?limit=20'), apiWithMeta('/flowers?limit=20'), apiWithMeta('/requests?limit=20'),
        api(admin ? '/users' : '/users/partners'), api<ImpactStats>('/impact/me'), api<{ items: NotificationItem[] }>('/notifications'),
      ])
      const tokens = { food: f.body.nextToken ?? null, flowers: fl.body.nextToken ?? null, requests: rq.body.nextToken ?? null, weddings: null }
      setL([...f.body.items.map((x: any) => mapL(x, 'FOOD')), ...fl.body.items.map((x: any) => mapL(x, 'FLOWER'))].reverse())
      setR(rq.body.items.map(mapR).reverse()); setU((admin ? pu.users : pu.partners).map(mapU))
      setImpact(imp); setN(notes.items ?? [])
      setHasMore({ food: !!tokens.food, flowers: !!tokens.flowers, requests: !!tokens.requests, weddings: false })
      if (me.role === 'ORGANIZER') {
        const wd = await apiWithMeta('/weddings?limit=20')
        setW(wd.body.items.map(mapW)); tokens.weddings = wd.body.nextToken ?? null
        setHasMore(prev => ({ ...prev, weddings: !!tokens.weddings }))
      } else setW([])
      pageTokens.current = tokens
      setError(null)
    } catch (e: any) { setError(e.message) } finally { setLoading(false) }
  }, [])

  const loadMore = useCallback(async (kind: 'food' | 'flowers' | 'requests' | 'weddings') => {
    const path = kind === 'weddings' ? '/weddings' : `/${kind}`
    const token = pageTokens.current[kind]
    if (!token) return
    try {
      const res = await api(`${path}${query({ nextToken: token, limit: 20 })}`)
      const next = res.nextToken ?? null
      pageTokens.current[kind] = next
      if (kind === 'food' || kind === 'flowers') setL(prev => [...prev, ...res.items.map((x: any) => mapL(x, kind === 'food' ? 'FOOD' : 'FLOWER'))])
      if (kind === 'requests') setR(prev => [...prev, ...res.items.map(mapR)])
      if (kind === 'weddings') setW(prev => [...prev, ...res.items.map(mapW)])
      setHasMore(prev => ({ ...prev, [kind]: !!next }))
    } catch (e: any) { notify(e.message, true) }
  }, [notify, pageTokens])

  const act = async (fn: () => Promise<string | void>): Promise<boolean> => {
    try { const m = await fn(); await Promise.all([refresh(), loadPublicImpact()]); if (m) notify(m); return true } catch (e: any) { notify(e.message, true); return false }
  }
  const addWedding: Ctx['addWedding'] = w => act(async () => { await api('/weddings', 'POST', { weddingName: w.name, eventDate: w.date, venue: w.venue, guestCount: w.guests, city: w.city }); return 'Wedding saved' })
  const updateWedding: Ctx['updateWedding'] = (id, w) => act(async () => {
    await api(`/weddings/${id}`, 'PATCH', { ...(w.name ? { weddingName: w.name } : {}), ...(w.date ? { eventDate: w.date } : {}), ...(w.venue ? { venue: w.venue } : {}), ...(w.guests ? { guestCount: w.guests } : {}), ...(w.city ? { city: w.city } : {}) })
    return 'Wedding updated'
  })
  const withdrawWedding: Ctx['withdrawWedding'] = id => act(async () => { await api(`/weddings/${id}`, 'DELETE'); return 'Wedding archived' })
  const addListing: Ctx['addListing'] = (l, x) => act(async () => {
    const common = { weddingId: l.weddingId, quantityKg: l.qty, askingPrice: l.mode === 'SELL' ? l.price : undefined, pickupDeadline: l.deadline, city: l.city }
    if (l.type === 'FOOD') await api('/food', 'POST', { ...common, foodName: l.title, category: x?.cat ?? 'VEG', preparedAt: x?.preparedAt || new Date().toISOString(), storageCondition: x?.storage || 'Not specified', storageDetails: x?.storageDetails, recoveryMode: l.mode === 'DONATE' ? 'DONATE' : 'AFFORDABLE_SALE' })
    else await api('/flowers', 'POST', { ...common, flowerType: l.title, condition: x?.cond ?? 'GOOD', contamination: x?.contam ?? 'NONE', recoveryMode: l.mode })
    return 'Listing published'
  }).then(ok => ok)
  const updateListing: Ctx['updateListing'] = (l, p, x) => act(async () => {
    const patch: Record<string, unknown> = {
      ...(p.title ? { ...(l.type === 'FOOD' ? { foodName: p.title } : { flowerType: p.title }) } : {}),
      ...(p.qty ? { quantityKg: p.qty, quantityAvailable: p.qty } : {}),
      ...(p.city ? { city: p.city } : {}), ...(p.deadline ? { pickupDeadline: p.deadline } : {}),
    }
    if (l.type === 'FOOD') {
      if (x?.cat) patch.category = x.cat
      if (x?.storage) { patch.storageCondition = x.storage; patch.storageDetails = x.storageDetails || x.storage }
    } else {
      if (x?.cond) patch.condition = x.cond
      if (x?.contam) patch.contamination = x.contam
    }
    if (!Object.keys(patch).length) return 'Nothing to update'
    await api(`/${l.type === 'FOOD' ? 'food' : 'flowers'}/${l.id}`, 'PATCH', patch)
    return 'Listing updated'
  })
  const withdrawListing: Ctx['withdrawListing'] = l => act(async () => { await api(`/${l.type === 'FOOD' ? 'food' : 'flowers'}/${l.id}`, 'DELETE'); return 'Listing withdrawn' })
  const review: Ctx['review'] = async (id, s) => { await act(async () => { await api(`/food/${id}/safety-review`, 'POST', { status: s }); return `Food marked ${s.toLowerCase()}` }) }
  const verify: Ctx['verify'] = async id => { await act(async () => { await api(`/users/${id}/verify`, 'PATCH') }) }
  const requestListing: Ctx['requestListing'] = async (l, _u, qty, price) => {
    const idempotencyKey = crypto.randomUUID()
    await act(async () => {
      const res = await apiWithMeta('/requests', 'POST', { listingId: l.id, listingType: l.type, requestedQuantityKg: qty, offeredPrice: price }, { 'Idempotency-Key': idempotencyKey })
      return res.body.status === 'PENDING' ? 'Request sent to the organizer' : `Request recorded (${res.body.status})`
    })
  }
  const setReq: Ctx['setReq'] = async (id, status, pickup) => {
    await act(async () => {
      await api(`/requests/${id}`, 'PATCH', { status, ...(status === 'ACCEPTED' && pickup ? { pickupTime: new Date(pickup).toISOString() } : {}) })
      return `Request ${status.toLowerCase()}`
    })
  }
  const confirmPickup: Ctx['confirmPickup'] = async id => { await act(async () => { const r = await api(`/requests/${id}/confirm-pickup`, 'POST'); return r.status === 'COMPLETED' ? 'Collection confirmed by both sides' : 'Confirmed. Waiting for the other side' }) }
  const fetchMatches: Ctx['fetchMatches'] = async l => {
    const res = await api(`/matching/${l.type === 'FOOD' ? 'food' : 'flowers'}/${l.id}`, 'POST')
    return (res.recommendations ?? []).map((m: any) => ({
      partner: { id: m.partnerId, name: m.partnerName, city: m.city, distanceKm: m.distanceKm, verified: true },
      score: m.compatibilityScore ?? m.score, reason: m.reason, reasonCodes: m.reasonCodes,
    }))
  }
  const markNotificationRead: Ctx['markNotificationRead'] = async sortKey => {
    try {
      await api(`/notifications/mark-read${query({ sortKey })}`, 'POST')
      setN(items => items.map(n => n.sortKey === sortKey ? { ...n, readAt: new Date().toISOString() } : n))
    } catch (e: any) { notify(e.message, true) }
  }
  const register: Ctx['register'] = async u => { const r = await api('/auth/register', 'POST', u); return mapU(r.user) }
  return <C.Provider value={{ users, weddings, listings, requests, notifications, impact, platformImpact, toast, loading, error, hasMore, notify, refresh, refreshPublic: loadPublicImpact, loadMore, reset, addWedding, updateWedding, withdrawWedding, addListing, updateListing, withdrawListing, review, verify, requestListing, setReq, confirmPickup, fetchMatches, markNotificationRead, register }}>{children}</C.Provider>
}

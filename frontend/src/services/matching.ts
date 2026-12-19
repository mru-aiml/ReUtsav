import { Listing, User } from '../types'
// Mock of POST /matching/{food|flowers}/{id}. Weights follow the blueprint; the real scoring runs in the backend.
export interface Match { partner: User; score: number; reason: string }
export function matchListing(l: Listing, partners: User[], draftCategory = 'VEG'): Match[] {
  const role = l.type === 'FOOD' ? 'NGO' : 'RECYCLER'
  return partners.filter(p => p.role === role && p.verified).map(p => {
    const dist = p.distanceKm ?? 10, loc = Math.max(0, 100 - dist * 6), qty = l.qty <= 25 ? 95 : 70, time = 90
    const accepts = (p.accepts ?? []).some(a => a.toLowerCase() === (l.type === 'FOOD' ? draftCategory : l.title).toLowerCase())
    const comp = accepts ? 100 : 0
    const score = l.type === 'FOOD' ? .35 * loc + .3 * qty + .2 * time + .15 * comp : .35 * comp + .25 * qty + .2 * loc + .2 * time
    return { partner: p, score: Math.round(score), reason: `${accepts ? `Accepts ${l.type === 'FOOD' ? 'veg food' : l.title.toLowerCase()}` : 'Does not list this type'}, ${dist} km away, can take ${l.qty} kg` }
  }).filter(m => m.score > 50).sort((a, b) => b.score - a.score)
}

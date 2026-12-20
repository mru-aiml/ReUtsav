export type Role = 'ORGANIZER' | 'NGO' | 'RECYCLER' | 'ADMIN'
export type LType = 'FOOD' | 'FLOWER'
export interface User { id: string; name: string; email: string; role: Role; city: string; verified: boolean; accepts?: string[]; distanceKm?: number }
export interface Wedding { id: string; organizerId: string; name: string; date: string; venue: string; guests: number; city: string }
/** Raw, editable listing attributes preserved from the API so the edit form can prefill without re-parsing the display string. */
export interface ListingExtra { cat?: string; storage?: string; storageDetails?: string; preparedAt?: string; cond?: string; contam?: string }
export interface Listing { id: string; type: LType; weddingId: string; organizerId: string; title: string; qty: number; city: string; mode: 'DONATE' | 'SELL'; price?: number; deadline: string; status: 'DRAFT' | 'AVAILABLE' | 'PARTIALLY_RESERVED' | 'RESERVED' | 'REQUESTED' | 'UNAVAILABLE' | 'COMPLETED' | 'EXPIRED' | 'CANCELLED'; safety?: 'PENDING' | 'PENDING_REVIEW' | 'NEEDS_INFORMATION' | 'ELIGIBLE' | 'REJECTED' | 'EXPIRED'; detail: string; image?: string; extra?: ListingExtra }
export interface Req { id: string; listingId: string; recipientId: string; recipient: string; organizerId: string; qty: number; price?: number; status: 'PENDING' | 'ACCEPTED' | 'REJECTED' | 'PICKUP_SCHEDULED' | 'COLLECTED' | 'COMPLETED' | 'CANCELLED' | 'DISPUTED'; type: LType; pickup?: string; confirmed?: ('O' | 'P')[] }

/** Authoritative aggregate from GET /impact/platform or GET /impact/me. */
export interface ImpactStats {
  success: boolean
  foodKg: number
  flowerKg: number
  completedCount: number
  foodCollections: number
  flowerCollections: number
  donations: number
  sales: number
  moneyRecoveredMinor: number
  moneyRecovered: number
  currency: string
  partners: number
  verifiedNote: string
}

export interface NotificationItem {
  notificationId: string
  sortKey: string
  type: string
  title: string
  message: string
  resourceType: string
  resourceId: string
  createdAt: string
  readAt: string | null
}


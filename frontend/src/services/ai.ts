import type { LType } from '../types'

export type RecoveryMode = 'DONATE' | 'SELL'

export interface AIFoodFields {
  foodName: string | null
  category: string | null
  quantityKg: number | null
  preparedAt: string | null
  storageCondition: string | null
  storageDetails: string | null
  recoveryMode: RecoveryMode | null
  askingPrice: number | null
  pickupDeadline: string | null
  city: string | null
  missingFields: string[]
}

export interface AIFlowerFields {
  flowerType: string | null
  quantityKg: number | null
  condition: string | null
  contamination: string[] | null
  recoveryMode: RecoveryMode | null
  askingPrice: number | null
  pickupDeadline: string | null
  city: string | null
  missingFields: string[]
}

export interface AIDraft {
  listingType: LType
  fields: AIFoodFields | AIFlowerFields
}

export interface AIParseResponse {
  success: boolean
  drafts: AIDraft[]
  requiresUserConfirmation: boolean
  humanReviewRequired: boolean
  published: boolean
  clarificationNeeded: boolean
  securityNote: string | null
  message: string
  requestId?: string
}

/** Form-shaped handoff; no AI response is ever submitted directly. */
export interface ListingPrefill {
  type: LType
  weddingId?: string
  title: string
  qty: string
  mode: RecoveryMode
  price: string
  deadline: string
  city: string
  cat: string
  a: string
  b: string
  preparedAt?: string
  storageDetails?: string
  rawDeadline?: string
}

export const FOOD_CATEGORIES = [
  'VEG', 'NON_VEG', 'RICE', 'CURRY', 'BREAD', 'SWEETS', 'SNACKS', 'BEVERAGE', 'OTHER',
]
export const FLOWER_CONDITIONS = ['GOOD', 'FAIR', 'MIXED', 'WET', 'DAMAGED', 'UNKNOWN']
export const CONTAMINATION_OPTIONS = ['NONE', 'PLASTIC', 'WIRE', 'FOAM', 'THREAD', 'OTHER', 'UNKNOWN']

const PREFILL_KEY = 'reutsav.ai.listingPrefill'

export function saveListingPrefill(prefill: ListingPrefill): void {
  if (typeof window === 'undefined') return
  sessionStorage.setItem(PREFILL_KEY, JSON.stringify(prefill))
}

export function readListingPrefill(): ListingPrefill | null {
  if (typeof window === 'undefined') return null
  const raw = sessionStorage.getItem(PREFILL_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as ListingPrefill
  } catch {
    clearListingPrefill()
    return null
  }
}

export function clearListingPrefill(): void {
  if (typeof window === 'undefined') return
  sessionStorage.removeItem(PREFILL_KEY)
}

/** Best-effort conversion for the existing datetime-local input; empty means "user must enter". */
export function toDatetimeLocal(value: string | null | undefined): string {
  if (!value) return ''
  const text = value.trim()
  const isoDate = /^(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}))?/.exec(text)
  if (isoDate) return isoDate[2] ? `${isoDate[1]}T${isoDate[2]}` : `${isoDate[1]}T12:00`

  const time = /(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b/i.exec(text)
  if (!time) return ''
  let hours = Number(time[1]) % 12
  if (time[3].toLowerCase() === 'pm') hours += 12
  const minutes = time[2] ?? '00'
  const when = new Date()
  if (/\btomorrow\b/i.test(text)) when.setDate(when.getDate() + 1)
  when.setHours(hours, Number(minutes), 0, 0)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${when.getFullYear()}-${pad(when.getMonth() + 1)}-${pad(when.getDate())}T${pad(hours)}:${minutes}`
}

const asText = (value: number | string | null | undefined): string =>
  value === null || value === undefined ? '' : String(value)

export function toListingPrefill(draft: AIDraft, weddingId: string): ListingPrefill {
  const f = draft.fields
  const common: ListingPrefill = {
    type: draft.listingType,
    weddingId,
    title: '',
    qty: asText(f.quantityKg),
    mode: f.recoveryMode === 'SELL' ? 'SELL' : 'DONATE',
    price: asText(f.askingPrice),
    deadline: toDatetimeLocal(f.pickupDeadline),
    rawDeadline: f.pickupDeadline ?? '',
    city: f.city ?? '',
    cat: 'VEG',
    a: '',
    b: 'NONE',
  }

  if (draft.listingType === 'FOOD') {
    const food = f as AIFoodFields
    const storage = [food.preparedAt ? `Prepared ${food.preparedAt}` : '', food.storageCondition ?? '', food.storageDetails ?? '']
      .filter(Boolean)
      .join(' · ')
    return {
      ...common,
      title: food.foodName ?? '',
      cat: food.category ?? 'OTHER',
      a: storage,
      preparedAt: food.preparedAt ?? '',
      storageDetails: food.storageDetails ?? '',
    }
  }

  const flower = f as AIFlowerFields
  return {
    ...common,
    title: flower.flowerType ?? '',
    a: flower.condition ?? 'UNKNOWN',
    b: flower.contamination?.join(', ') ?? 'UNKNOWN',
  }
}

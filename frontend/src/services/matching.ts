/** Backend-owned deterministic matching: POST /matching/{food|flowers}/{id}. */
export interface Match {
  partner: { id: string; name: string; city: string; distanceKm?: number; verified: boolean }
  score: number
  reason: string
  reasonCodes?: string[]
}

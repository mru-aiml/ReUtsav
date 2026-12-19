import { MapPin } from 'lucide-react'
import { Match } from '../services/matching'
export default function Matches({ items }: { items: Match[] }) {
  if (!items.length) return <p className="text-sm text-stone-500">No verified partners match yet. Check back soon or widen your pickup window.</p>
  return <ul className="space-y-2">{items.map((m, i) => <li key={m.partner.id} className="pop rounded-xl bg-cream p-3 text-sm">
    <div className="flex justify-between"><b>{i + 1}. {m.partner.name}</b><span className="font-semibold text-forest">{m.score}/100</span></div>
    <p className="flex items-center gap-1 text-xs text-stone-600"><MapPin size={12} />{m.reason}</p></li>)}</ul>
}

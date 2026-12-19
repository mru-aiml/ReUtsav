import { Flower2, HandCoins, HeartHandshake, Soup, Store } from 'lucide-react'
import { useData } from '../context/DataContext'
import { useAuth } from '../context/AuthContext'
import { Card, Stat } from '../components/ui'
export default function Impact() {
  const { requests, users } = useData(), { user } = useAuth()
  const done = requests.filter(r => r.status === 'COMPLETED' && (user!.role === 'ADMIN' || r.organizerId === user!.id || r.recipientId === user!.id))
  const food = done.filter(r => r.type === 'FOOD'), fl = done.filter(r => r.type === 'FLOWER'), sum = (a: typeof done) => a.reduce((s, r) => s + r.qty, 0)
  const money = done.reduce((s, r) => s + (r.price ?? 0), 0), max = Math.max(sum(food), sum(fl), 1)
  return <>
    <div><h1 className="text-2xl">Impact</h1><p className="text-sm text-stone-600">Counted only from collections both sides have confirmed. Sample records are illustrative.</p></div>
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <Stat icon={<Soup />} label="Food recovered (kg)" value={sum(food)} /><Stat icon={<Flower2 />} label="Flowers recovered (kg)" value={sum(fl)} tone="text-rose" />
      <Stat icon={<HandCoins />} label="Money recovered (₹)" value={money} tone="text-marigold" /><Stat icon={<HeartHandshake />} label="Completed donations" value={done.filter(r => !r.price).length} tone="text-plum" />
      <Stat icon={<Store />} label="Completed affordable sales" value={done.filter(r => r.price).length} tone="text-plum" /><Stat icon={<HeartHandshake />} label="Verified partners" value={users.filter(u => u.verified && (u.role === 'NGO' || u.role === 'RECYCLER')).length} /></div>
    <Card><h2 className="mb-4 text-lg">Kilograms recovered</h2>{[['Food', sum(food), 'bg-forest'], ['Flowers', sum(fl), 'bg-rose']].map(([n, v, c]) =>
      <div key={n as string} className="mb-3"><div className="mb-1 flex justify-between text-sm"><span>{n}</span><span>{v} kg</span></div>
        <div className="h-3 rounded-full bg-cream"><div className={`h-3 rounded-full transition-all duration-700 ${c}`} style={{ width: `${((v as number) / max) * 100}%` }} /></div></div>)}</Card>
  </>
}

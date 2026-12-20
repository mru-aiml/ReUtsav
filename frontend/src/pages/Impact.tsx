import { Flower2, HandCoins, HeartHandshake, Soup, Store } from 'lucide-react'
import { useData } from '../context/DataContext'
import { Card, Empty, Stat } from '../components/ui'

export default function Impact() {
  const { impact, loading } = useData()
  if (!impact) return <Card><h1 className="text-2xl">Impact</h1><Empty text={loading ? 'Loading verified impact…' : 'Impact statistics are unavailable. Use Retry above.'} /></Card>
  const max = Math.max(impact.foodKg, impact.flowerKg, 1)
  return <>
    <div><h1 className="text-2xl">Impact</h1><p className="text-sm text-stone-600">Counted only from collections both parties confirmed or an admin resolved.</p></div>
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <Stat icon={<Soup />} label="Food recovered (kg)" value={impact.foodKg} /><Stat icon={<Flower2 />} label="Flowers recovered (kg)" value={impact.flowerKg} tone="text-rose" />
      <Stat icon={<HandCoins />} label="Money recovered (₹)" value={impact.moneyRecovered} tone="text-marigold" /><Stat icon={<HeartHandshake />} label="Completed donations" value={impact.donations} tone="text-plum" />
      <Stat icon={<Store />} label="Completed affordable sales" value={impact.sales} tone="text-plum" /><Stat icon={<HeartHandshake />} label="Verified partners" value={impact.partners} />
      <Stat icon={<HeartHandshake />} label="Completed recoveries" value={impact.completedCount} tone="text-plum" /></div>
    <Card><h2 className="mb-4 text-lg">Kilograms recovered</h2>{[['Food', impact.foodKg, 'bg-forest'], ['Flowers', impact.flowerKg, 'bg-rose']].map(([n, v, c]) =>
      <div key={n as string} className="mb-3"><div className="mb-1 flex justify-between text-sm"><span>{n}</span><span>{v} kg</span></div>
        <div className="h-3 rounded-full bg-cream"><div className={`h-3 rounded-full transition-all duration-700 ${c}`} style={{ width: `${((v as number) / max) * 100}%` }} /></div></div>)}
      <p className="mt-4 text-xs text-stone-500">{impact.verifiedNote}</p></Card>
  </>
}

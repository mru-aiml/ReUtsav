import { FormEvent, useState } from 'react'
import { Bot, Send } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useData } from '../context/DataContext'
import { Btn, Card, Field, inp } from '../components/ui'
import Matches from '../components/Matches'
import { delay } from '../services/api'
import { matchListing } from '../services/matching'
import { Listing } from '../types'

type Draft = Omit<Listing, 'id' | 'status'>
// Mock of POST /agent/parse-listing. Replace with the Strands agent response.
function parse(text: string, orgId: string, wedId: string, city: string): Draft[] {
  const t = text.toLowerCase(), out: Draft[] = [], dl = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 16)
  const base = { weddingId: wedId, organizerId: orgId, city, deadline: dl, mode: (/sell|price/.test(t) ? 'SELL' : 'DONATE') as Draft['mode'] }
  const kg = (w: string) => +(t.match(new RegExp(`(\\d+)\\s*kg[^.,]*?${w}|${w}[^.,]*?(\\d+)\\s*kg`))?.slice(1).find(Boolean) ?? 0)
  for (const fl of ['marigold', 'rose']) { const q = kg(fl); if (q) out.push({ ...base, type: 'FLOWER', title: fl[0].toUpperCase() + fl.slice(1), qty: q, price: base.mode === 'SELL' ? 200 : undefined, detail: 'Condition GOOD · contamination none' }) }
  const fq = kg('food|rice|dal|curry|pulao|paneer|roti'); if (fq) out.push({ ...base, type: 'FOOD', title: 'Surplus food', qty: fq, safety: 'PENDING', detail: 'Veg · storage details needed' })
  return out
}

export default function Assistant() {
  const { user } = useAuth(), { weddings, users, addListing } = useData(), w = weddings.find(x => x.organizerId === user!.id)
  const [text, setText] = useState(''), [busy, setBusy] = useState(false), [drafts, setDrafts] = useState<Draft[]>([]), [err, setErr] = useState(''), [asked, setAsked] = useState(false)
  const ask = async (e: FormEvent) => {
    e.preventDefault(); if (!w) return setErr('Register a wedding first so the assistant knows where to attach listings.')
    if (text.trim().length < 8) return setErr('Describe what is left, for example: 15 kg marigold flowers, we want to sell them.')
    setErr(''); setBusy(true); setAsked(false); const d = await delay(parse(text, user!.id, w.id, user!.city), 900); setBusy(false); setDrafts(d)
    if (!d.length) setErr('I could not find quantities. Include amounts like "15 kg marigold" or "20 kg food".')
  }
  const edit = (i: number, p: Partial<Draft>) => setDrafts(ds => ds.map((d, j) => j === i ? { ...d, ...p } : d))
  const publish = async (i: number) => { if (await addListing(drafts[i])) setDrafts(ds => ds.filter((_, j) => j !== i)) }
  return <>
    <div><h1 className="flex items-center gap-2 text-2xl"><Bot />AI assistant</h1><p className="text-sm text-stone-600">Describe your leftovers. You review and edit every draft before it is published.</p></div>
    <Card><form onSubmit={ask} className="space-y-3"><Field label="What is left after the wedding?" error={err}><textarea rows={3} className={inp} value={text} onChange={e => setText(e.target.value)} placeholder="We have 15 kg marigold flowers and 10 kg of roses. We want to sell them." /></Field>
      <Btn busy={busy}><Send size={14} />Create drafts</Btn></form></Card>
    {drafts.map((d, i) => <Card key={i} className="pop space-y-3"><h2 className="text-lg">Draft {i + 1}: {d.type === 'FOOD' ? 'food' : 'flower'} listing</h2>
      <div className="grid gap-3 sm:grid-cols-4"><Field label="Item"><input className={inp} value={d.title} onChange={e => edit(i, { title: e.target.value })} /></Field>
        <Field label="Quantity (kg)"><input type="number" className={inp} value={d.qty} onChange={e => edit(i, { qty: +e.target.value })} /></Field>
        <Field label="Recovery"><select className={inp} value={d.mode} onChange={e => edit(i, { mode: e.target.value as Draft['mode'] })}><option value="DONATE">Donate</option><option value="SELL">Sell</option></select></Field>
        {d.mode === 'SELL' && <Field label="Price (₹)"><input type="number" className={inp} value={d.price ?? ''} onChange={e => edit(i, { price: +e.target.value })} /></Field>}</div>
      <Field label="Details"><input className={inp} value={d.detail} onChange={e => edit(i, { detail: e.target.value })} /></Field>
      {d.type === 'FOOD' ? <p className="text-xs text-amber-700">Food needs a safety review by an authorised reviewer before matching. The assistant never decides food safety.</p>
        : <><Btn v="o" onClick={() => setAsked(true)}>Find recyclers</Btn>{asked && <Matches items={matchListing({ ...d, id: 'draft', status: 'AVAILABLE' }, users)} />}</>}
      <div className="flex gap-2"><Btn disabled={d.qty <= 0} onClick={() => publish(i)}>Publish listing</Btn><Btn v="o" onClick={() => setDrafts(ds => ds.filter((_, j) => j !== i))}>Discard</Btn></div></Card>)}
  </>
}

import { FormEvent, useEffect, useState } from 'react'
import { ImagePlus, Search, Sparkles } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useData } from '../context/DataContext'
import { Badge, Btn, Card, Empty, Field, inp } from '../components/ui'
import Matches from '../components/Matches'
import { Match } from '../services/matching'
import { clearListingPrefill, ListingPrefill, readListingPrefill } from '../services/ai'
import { Listing, LType } from '../types'

type FormState = {
  weddingId: string; title: string; qty: string; mode: 'DONATE' | 'SELL'; price: string
  deadline: string; city: string; a: string; b: string; cat: string
}

function NewListing({ type }: { type: LType }) {
  const { user } = useAuth(), { weddings, addListing, notify } = useData(), mine = weddings.filter(w => w.organizerId === user!.id)
  const [prefill] = useState<ListingPrefill | null>(() => readListingPrefill())
  const aiDraft = prefill?.type === type ? prefill : null
  const base = (): FormState => ({
    weddingId: mine[0]?.id ?? '', title: type === 'FLOWER' ? 'Marigold' : '', qty: '',
    mode: 'DONATE', price: '', deadline: '', city: user!.city,
    a: type === 'FOOD' ? '' : 'GOOD', b: type === 'FOOD' ? '' : 'NONE', cat: 'VEG',
  })
  const seeded = (): FormState => {
    const b = base()
    if (!aiDraft) return b
    return {
      ...b,
      weddingId: aiDraft.weddingId && mine.some(w => w.id === aiDraft.weddingId) ? aiDraft.weddingId : b.weddingId,
      title: aiDraft.title || b.title,
      qty: aiDraft.qty,
      mode: aiDraft.mode,
      price: aiDraft.price,
      deadline: aiDraft.deadline,
      city: aiDraft.city || b.city,
      a: aiDraft.a || b.a,
      b: aiDraft.b || b.b,
      cat: aiDraft.cat || b.cat,
    }
  }
  const [f, setF] = useState<FormState>(seeded), [err, setErr] = useState<Record<string, string>>({}), [busy, setBusy] = useState(false), [img, setImg] = useState<string>()
  useEffect(() => { if (aiDraft) clearListingPrefill() }, [aiDraft])
  const set = (k: string, v: string) => setF({ ...f, [k]: v })
  const save = async (e: FormEvent) => {
    e.preventDefault(); const er: Record<string, string> = {}
    if (!f.weddingId) er.weddingId = 'Register a wedding first'
    if (!f.title.trim()) er.title = type === 'FOOD' ? 'Enter a food name' : 'Enter a flower type'
    if (!(+f.qty > 0)) er.qty = 'Quantity must be greater than zero'
    if (f.mode === 'SELL' && !(+f.price > 0)) er.price = 'Enter an asking price in ₹'
    if (!f.deadline) er.deadline = 'Set a pickup deadline'
    if (!f.city.trim()) er.city = 'Enter a city'
    if (type === 'FOOD' && !f.a.trim()) er.a = 'Describe how the food is stored'
    setErr(er); if (Object.keys(er).length) return notify('Fix the highlighted fields', true)
    setBusy(true)
    const ok = await addListing({ type, weddingId: f.weddingId, organizerId: user!.id, title: f.title, qty: +f.qty, city: f.city, mode: f.mode as Listing['mode'], price: f.mode === 'SELL' ? +f.price : undefined, deadline: f.deadline,
      safety: type === 'FOOD' ? 'PENDING' : undefined, detail: type === 'FOOD' ? `${f.cat} · ${f.a}` : `Condition ${f.a} · contamination ${f.b.toLowerCase()}`, image: img },
      { cat: f.cat, storage: f.a, preparedAt: aiDraft?.preparedAt, storageDetails: aiDraft?.storageDetails, cond: f.a, contam: f.b })
    setBusy(false); if (ok) { setF(base()); setImg(undefined) }
  }
  return <Card><h2 className="mb-3 text-lg">New {type === 'FOOD' ? 'food' : 'flower'} listing</h2>
    {aiDraft && <p className="mb-3 rounded-xl bg-green-50 p-3 text-xs text-green-800">
      AI draft loaded into the form. Review every field before publishing.{aiDraft.rawDeadline && ` Pickup was described as “${aiDraft.rawDeadline}”; set an exact time below.`}
    </p>}
    <form onSubmit={save} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" noValidate>
      <Field label="Wedding" error={err.weddingId}><select className={inp} value={f.weddingId} onChange={e => set('weddingId', e.target.value)}>{mine.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}</select></Field>
      {type === 'FOOD' ? <Field label="Food name" error={err.title}><input className={inp} value={f.title} onChange={e => set('title', e.target.value)} /></Field>
        : <Field label="Flower type"><select className={inp} value={f.title} onChange={e => set('title', e.target.value)}>{['Marigold', 'Rose', 'Mixed'].map(x => <option key={x}>{x}</option>)}
            {f.title && !['Marigold', 'Rose', 'Mixed'].includes(f.title) && <option value={f.title}>{f.title}</option>}
          </select></Field>}
      <Field label="Quantity (kg)" error={err.qty}><input type="number" className={inp} value={f.qty} onChange={e => set('qty', e.target.value)} /></Field>
      {type === 'FOOD' ? <><Field label="Category"><select className={inp} value={f.cat} onChange={e => set('cat', e.target.value)}>{['VEG', 'NON_VEG', 'RICE', 'CURRY', 'BREAD', 'SWEETS', 'SNACKS', 'BEVERAGE', 'OTHER'].map(c => <option key={c} value={c}>{c}</option>)}
          {f.cat && !['VEG', 'NON_VEG', 'RICE', 'CURRY', 'BREAD', 'SWEETS', 'SNACKS', 'BEVERAGE', 'OTHER'].includes(f.cat) && <option value={f.cat}>{f.cat}</option>}
        </select></Field>
        <Field label="Storage and preparation" error={err.a}><input className={inp} placeholder="Cooked 2 h ago, kept hot" value={f.a} onChange={e => set('a', e.target.value)} /></Field></>
        : <><Field label="Condition"><select className={inp} value={f.a} onChange={e => set('a', e.target.value)}>{['GOOD', 'FAIR', 'MIXED', 'WET', 'DAMAGED', 'UNKNOWN'].map(x => <option key={x}>{x}</option>)}
          {f.a && !['GOOD', 'FAIR', 'MIXED', 'WET', 'DAMAGED', 'UNKNOWN'].includes(f.a) && <option value={f.a}>{f.a}</option>}
        </select></Field>
          <Field label="Contamination"><input className={inp} value={f.b} onChange={e => set('b', e.target.value)} placeholder="NONE, PLASTIC, WIRE" /></Field></>}
      <Field label="Recovery"><select className={inp} value={f.mode} onChange={e => set('mode', e.target.value)}><option value="DONATE">Donate</option><option value="SELL">{type === 'FOOD' ? 'Affordable sale' : 'Sell'}</option></select></Field>
      {f.mode === 'SELL' && <Field label="Asking price (₹)" error={err.price}><input type="number" className={inp} value={f.price} onChange={e => set('price', e.target.value)} /></Field>}
      <Field label="Pickup deadline" error={err.deadline}><input type="datetime-local" className={inp} value={f.deadline} onChange={e => set('deadline', e.target.value)} /></Field>
      <Field label="City" error={err.city}><input className={inp} value={f.city} onChange={e => set('city', e.target.value)} /></Field>
      <Field label="Photo"><span className="flex cursor-pointer items-center gap-2 rounded-xl border border-dashed border-stone-300 px-3 py-2 text-sm text-stone-500"><ImagePlus size={16} />{img ? 'Photo added' : 'Upload image'}
        <input type="file" accept="image/*" className="sr-only" onChange={e => e.target.files?.[0] && setImg(URL.createObjectURL(e.target.files[0]))} /></span></Field>
      <div className="flex items-end"><Btn busy={busy}>Publish listing</Btn></div></form></Card>
}

function Row({ l }: { l: Listing }) {
  const { user } = useAuth(), { fetchMatches, requestListing, notify } = useData(), [open, setOpen] = useState(false), [ms, setMs] = useState<Match[] | null>(null), [qty, setQty] = useState(String(l.qty)), [price, setPrice] = useState(l.price ? String(l.price) : ''), [busy, setBusy] = useState(false)
  const isOwner = l.organizerId === user!.id, partner = user!.role === 'NGO' || user!.role === 'RECYCLER'
  const send = async () => {
    if (!user!.verified) return notify('Only verified partners can send requests', true)
    if (l.type === 'FOOD' && l.safety !== 'ELIGIBLE') return notify('This food has not passed the safety review', true)
    if (!(+qty > 0) || +qty > l.qty) return notify(`Quantity must be between 1 and ${l.qty} kg`, true)
    setBusy(true); await requestListing(l, user!, +qty, price ? +price : undefined); setBusy(false); setOpen(false)
  }
  return <Card className="pop space-y-2">
    <div className="flex items-start justify-between gap-2"><div><h3 className="text-base">{l.title}</h3><p className="text-xs text-stone-500">{l.qty} kg · {l.city} · {l.mode === 'SELL' ? `₹${l.price}` : 'Donation'}</p></div>
      <div className="flex flex-col items-end gap-1"><Badge s={l.status} />{l.safety && <Badge s={l.safety} />}</div></div>
    {l.image && <img src={l.image} alt={l.title} className="h-32 w-full rounded-xl object-cover" />}
    <p className="text-sm text-stone-600">{l.detail}</p><p className="text-xs text-stone-500">Pick up before {new Date(l.deadline).toLocaleString()}</p>
    {isOwner && <><Btn v="o" onClick={() => { setOpen(!open); if (!open) { setMs(null); fetchMatches(l).then(setMs).catch(e => { setOpen(false); notify(e.message, true) }) } }}><Sparkles size={14} />{open ? 'Hide matches' : 'Find partners'}</Btn>
      {open && (l.type === 'FOOD' && l.safety !== 'ELIGIBLE' ? <p className="text-sm text-amber-700">Matching starts once a reviewer marks this food eligible.</p> : (ms ? <Matches items={ms} /> : <p className="text-sm text-stone-500">Finding partners…</p>))}</>}
    {partner && (l.status === 'AVAILABLE' || l.status === 'PARTIALLY_RESERVED') && (open ? <div className="flex flex-wrap items-end gap-2">
      <Field label="Quantity (kg)"><input type="number" className={inp + ' w-24'} value={qty} onChange={e => setQty(e.target.value)} /></Field>
      {l.mode === 'SELL' && <Field label="Your offer (₹)"><input type="number" className={inp + ' w-28'} value={price} onChange={e => setPrice(e.target.value)} /></Field>}
      <Btn busy={busy} onClick={send}>Send request</Btn></div> : <Btn onClick={() => setOpen(true)}>Request this</Btn>)}
  </Card>
}

export default function Loop({ type }: { type: LType }) {
  const { user } = useAuth(), { listings } = useData(), [q, setQ] = useState(''), [st, setSt] = useState('ALL'), [ft, setFt] = useState('ALL')
  const shown = listings.filter(l => l.type === type && (user!.role !== 'ORGANIZER' || l.organizerId === user!.id) && (st === 'ALL' || l.status === st) && (ft === 'ALL' || l.title === ft) && l.title.toLowerCase().includes(q.toLowerCase()))
  return <>
    <div><h1 className="text-2xl">{type === 'FOOD' ? 'FoodLoop' : 'FlowerLoop'}</h1><p className="text-sm text-stone-600">{type === 'FOOD' ? 'Surplus food, reviewed for safety before it reaches an NGO.' : 'Used flowers for incense, dhoop and compost.'}</p></div>
    {user!.role === 'ORGANIZER' && <NewListing type={type} />}
    <div className="flex flex-wrap gap-3"><div className="relative min-w-[220px] flex-1"><Search size={16} className="absolute left-3 top-2.5 text-stone-400" /><input aria-label="Search listings" placeholder="Search listings" className={inp + ' pl-9'} value={q} onChange={e => setQ(e.target.value)} /></div>
      <select aria-label="Filter by status" className={inp + ' w-44'} value={st} onChange={e => setSt(e.target.value)}>{['ALL', 'AVAILABLE', 'PARTIALLY_RESERVED', 'RESERVED', 'COMPLETED', 'CANCELLED'].map(s => <option key={s}>{s}</option>)}</select>
      {type === 'FLOWER' && <select aria-label="Filter by flower type" className={inp + ' w-44'} value={ft} onChange={e => setFt(e.target.value)}>{['ALL', 'Marigold', 'Rose', 'Mixed'].map(s => <option key={s}>{s}</option>)}</select>}</div>
    {shown.length ? <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{shown.map(l => <Row key={l.id} l={l} />)}</div> : <Empty text="No listings match. Clear the search or filter, or create a new listing." />}
  </>
}

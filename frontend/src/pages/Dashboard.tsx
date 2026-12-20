import { FormEvent, useState } from 'react'
import { Link } from 'react-router-dom'
import { CalendarHeart, Check, CheckCheck, ClipboardList, Flower2, Plus, ShieldCheck, Soup, Users, X } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useData } from '../context/DataContext'
import { Badge, Btn, Card, Empty, Field, Stat, inp } from '../components/ui'

function Organizer() {
  const { user } = useAuth(), { weddings, requests, listings, impact, hasMore, loadMore, addWedding, updateWedding, withdrawWedding, setReq, confirmPickup, notify } = useData()
  const [f, setF] = useState({ name: '', date: '', venue: '', guests: '', city: user!.city }), [err, setErr] = useState<Record<string, string>>({}), [busy, setBusy] = useState(false), [pick, setPick] = useState<Record<string, string>>({})
  const [editing, setEditing] = useState<string | null>(null), [edit, setEdit] = useState({ name: '', date: '', venue: '', guests: '', city: '' })
  const mine = weddings.filter(w => w.organizerId === user!.id), reqs = requests.filter(r => r.organizerId === user!.id)
  const save = async (e: FormEvent) => {
    e.preventDefault(); const er: Record<string, string> = {}
    if (!f.name.trim()) er.name = 'Give the wedding a name'
    if (!f.date) er.date = 'Pick the event date'
    if (!f.venue.trim()) er.venue = 'Add the venue'
    if (!(+f.guests > 0)) er.guests = 'Guest count must be greater than zero'
    setErr(er); if (Object.keys(er).length) return
    setBusy(true); const ok = await addWedding({ organizerId: user!.id, name: f.name, date: f.date, venue: f.venue, guests: +f.guests, city: f.city }); setBusy(false)
    if (ok) setF({ name: '', date: '', venue: '', guests: '', city: user!.city })
  }
  const saveEdit = async (id: string) => {
    if (!edit.name.trim() || !(+edit.guests > 0)) return notify('Name and guest count are required', true)
    if (await updateWedding(id, { name: edit.name, date: edit.date, venue: edit.venue, guests: +edit.guests, city: edit.city })) setEditing(null)
  }
  const recent = listings.filter(l => l.organizerId === user!.id).slice(0, 5)
  const accept = (id: string) => pick[id] ? setReq(id, 'ACCEPTED', pick[id]) : notify('Choose a pickup time before accepting', true)
  return <>
    <div className="flex flex-wrap items-center justify-between gap-3"><h1 className="text-2xl">Organizer dashboard</h1>
      <div className="flex flex-wrap gap-2"><Link to="/app/food"><Btn><Plus size={14} />Create food listing</Btn></Link><Link to="/app/flowers"><Btn v="o"><Plus size={14} />Create flower listing</Btn></Link></div></div>
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <Stat icon={<Soup />} label="Food recovered (kg)" value={impact?.foodKg ?? 0} />
      <Stat icon={<Flower2 />} label="Flowers recovered (kg)" value={impact?.flowerKg ?? 0} tone="text-rose" />
      <Stat icon={<Users />} label="Pending requests" value={reqs.filter(r => r.status === 'PENDING').length} tone="text-marigold" />
      <Stat icon={<CheckCheck />} label="Completed recoveries" value={reqs.filter(r => r.status === 'COMPLETED').length} tone="text-plum" /></div>
    <div className="grid gap-6 lg:grid-cols-2">
      <Card><h2 className="mb-3 text-lg">Register a wedding</h2><form onSubmit={save} className="grid gap-3 sm:grid-cols-2" noValidate>
        <Field label="Wedding name" error={err.name}><input className={inp} value={f.name} onChange={e => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Date" error={err.date}><input type="date" className={inp} value={f.date} onChange={e => setF({ ...f, date: e.target.value })} /></Field>
        <Field label="Venue" error={err.venue}><input className={inp} value={f.venue} onChange={e => setF({ ...f, venue: e.target.value })} /></Field>
        <Field label="Guests" error={err.guests}><input type="number" className={inp} value={f.guests} onChange={e => setF({ ...f, guests: e.target.value })} /></Field>
        <Field label="City"><input className={inp} value={f.city} onChange={e => setF({ ...f, city: e.target.value })} /></Field>
        <div className="flex items-end"><Btn busy={busy}>Save wedding</Btn></div></form></Card>
      <Card><h2 className="mb-3 text-lg">Your weddings</h2>{mine.length ? <ul className="space-y-2">{mine.map(w => <li key={w.id} className="rounded-xl bg-cream p-3 text-sm">
        {editing === w.id ? <div className="grid gap-2 sm:grid-cols-2">
          <input aria-label="Wedding name" className={inp} value={edit.name} onChange={e => setEdit({ ...edit, name: e.target.value })} />
          <input aria-label="Wedding date" type="date" className={inp} value={edit.date} onChange={e => setEdit({ ...edit, date: e.target.value })} />
          <input aria-label="Wedding venue" className={inp} value={edit.venue} onChange={e => setEdit({ ...edit, venue: e.target.value })} />
          <input aria-label="Wedding guests" type="number" className={inp} value={edit.guests} onChange={e => setEdit({ ...edit, guests: e.target.value })} />
          <input aria-label="Wedding city" className={inp} value={edit.city} onChange={e => setEdit({ ...edit, city: e.target.value })} />
          <div className="flex gap-2"><Btn onClick={() => void saveEdit(w.id)}>Save</Btn><Btn v="o" onClick={() => setEditing(null)}>Cancel</Btn></div></div>
          : <><b>{w.name}</b><br />{w.date} · {w.venue}, {w.city} · {w.guests} guests
            <div className="mt-2 flex gap-2"><Btn v="o" onClick={() => { setEditing(w.id); setEdit({ name: w.name, date: w.date, venue: w.venue, guests: String(w.guests), city: w.city }) }}>Edit</Btn>
              <Btn v="d" onClick={() => window.confirm('Archive this wedding?') && void withdrawWedding(w.id)}>Archive</Btn></div></>}
      </li>)}</ul> : <Empty text="No weddings yet. Register one to start listing." />}
        {hasMore.weddings && <Btn v="o" className="mt-3" onClick={() => void loadMore('weddings')}>Load more weddings</Btn>}</Card>
    </div>
    <Card><div className="mb-3 flex items-center justify-between"><h2 className="text-lg">Recent listings</h2><span className="flex gap-3 text-sm text-plum"><Link to="/app/food" className="underline">FoodLoop</Link><Link to="/app/flowers" className="underline">FlowerLoop</Link></span></div>
      {recent.length ? <ul className="space-y-2">{recent.map(l => <li key={l.id} className="flex items-center justify-between gap-2 rounded-xl border p-3 text-sm">
        <span className="flex items-center gap-2">{l.type === 'FOOD' ? <Soup size={16} className="text-forest" /> : <Flower2 size={16} className="text-rose" />}<b>{l.title}</b><span className="text-stone-500">{l.qty} kg · {l.mode === 'SELL' ? `₹${l.price}` : 'Donation'}</span></span><Badge s={l.status} /></li>)}</ul>
        : <Empty text="No listings yet. Use the buttons above to create your first food or flower listing." />}</Card>
    <Card><h2 className="mb-3 flex items-center gap-2 text-lg"><ClipboardList size={18} />Recovery requests</h2>
      {reqs.length ? <div className="space-y-3">{reqs.map(r => { const l = listings.find(x => x.id === r.listingId); return (
        <div key={r.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border p-3 text-sm">
          <div><b>{r.recipient}</b> wants {r.qty} kg {l ? `of ${l.title}` : 'from a past wedding'}{r.price ? ` · offer ₹${r.price}` : ''}{r.pickup && <span className="block text-xs text-stone-500">Pickup {new Date(r.pickup).toLocaleString()}</span>}</div>
          <div className="flex flex-wrap items-center gap-2"><Badge s={r.status} />
            {r.status === 'PENDING' && <><input type="datetime-local" aria-label="Pickup time" className={inp + ' w-48'} onChange={e => setPick({ ...pick, [r.id]: e.target.value })} />
              <Btn onClick={() => accept(r.id)}><Check size={14} />Accept</Btn><Btn v="d" onClick={() => setReq(r.id, 'REJECTED')}><X size={14} />Reject</Btn></>}
            {['ACCEPTED', 'PICKUP_SCHEDULED', 'COLLECTED'].includes(r.status) && (r.confirmed?.includes('O') ? <span className="text-xs text-stone-500">Waiting for partner</span> : <Btn onClick={() => window.confirm('Confirm that collection took place?') && confirmPickup(r.id)}>Confirm collection</Btn>)}</div></div>) })}</div>
        : <Empty text="No requests yet. They appear here when partners respond to your listings." />}
      {hasMore.requests && <Btn v="o" className="mt-3" onClick={() => void loadMore('requests')}>Load more requests</Btn>}</Card>
  </>
}

function Partner() {
  const { user } = useAuth(), { requests, listings, confirmPickup, hasMore, loadMore } = useData(), mine = requests.filter(r => r.recipientId === user!.id), done = mine.filter(r => r.status === 'COMPLETED')
  return <>
    <h1 className="text-2xl">{user!.role === 'NGO' ? 'NGO' : 'Recycler'} dashboard</h1>
    {!user!.verified && <p className="rounded-xl bg-amber-100 p-3 text-sm">Your organisation is awaiting admin verification. You can browse, but requests unlock once verified.</p>}
    <div className="grid gap-4 sm:grid-cols-3"><Stat icon={<ClipboardList />} label="Requests sent" value={mine.length} />
      <Stat icon={<Check />} label="Collections completed" value={done.length} tone="text-plum" /><Stat icon={<Users />} label="Open listings nearby" value={listings.filter(l => l.status === 'AVAILABLE').length} tone="text-rose" /></div>
    <Card><div className="mb-3 flex items-center justify-between"><h2 className="text-lg">Available now</h2><Link to={user!.role === 'NGO' ? '/app/food' : '/app/flowers'} className="text-sm text-plum underline">Browse all</Link></div>
      {(() => { const av = listings.filter(l => l.status === 'AVAILABLE' && l.type === (user!.role === 'NGO' ? 'FOOD' : 'FLOWER') && (l.type === 'FLOWER' || l.safety === 'ELIGIBLE')).slice(0, 3)
        return av.length ? <ul className="space-y-2">{av.map(l => <li key={l.id} className="flex justify-between rounded-xl border p-3 text-sm"><span><b>{l.title}</b> · {l.qty} kg · {l.city}</span><Badge s={l.status} /></li>)}</ul> : <Empty text="Nothing available right now." /> })()}</Card>
    <Card><h2 className="mb-3 text-lg">Your requests</h2>{mine.length ? <div className="space-y-2">{mine.map(r => <div key={r.id} className="flex items-center justify-between rounded-xl border p-3 text-sm">
      <span>{r.qty} kg · {listings.find(l => l.id === r.listingId)?.title ?? 'Earlier collection'}{r.pickup && ` · pickup ${new Date(r.pickup).toLocaleString()}`}</span><span className="flex items-center gap-2"><Badge s={r.status} />{['ACCEPTED', 'PICKUP_SCHEDULED', 'COLLECTED'].includes(r.status) && (r.confirmed?.includes('P') ? <span className="text-xs text-stone-500">Waiting for organizer</span> : <Btn onClick={() => window.confirm('Confirm that you collected this?') && confirmPickup(r.id)}>Confirm collection</Btn>)}</span></div>)}</div>
      : <Empty text="You have not requested anything yet. Browse FoodLoop or FlowerLoop to find listings." />}
      {hasMore.requests && <Btn v="o" className="mt-3" onClick={() => void loadMore('requests')}>Load more requests</Btn>}</Card>
  </>
}

function Admin() {
  const { users, listings, review, verify } = useData(), pend = listings.filter(l => l.type === 'FOOD' && (l.safety === 'PENDING' || l.safety === 'PENDING_REVIEW' || l.safety === 'NEEDS_INFORMATION'))
  return <>
    <h1 className="text-2xl">Admin dashboard</h1>
    <Card><h2 className="mb-3 flex items-center gap-2 text-lg"><ShieldCheck size={18} />Food safety reviews</h2>{pend.length ? pend.map(l => <div key={l.id} className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border p-3 text-sm">
      <span><b>{l.title}</b> · {l.qty} kg<br /><span className="text-xs text-stone-500">{l.detail}</span></span>
      <span className="flex gap-2"><Btn onClick={() => review(l.id, 'ELIGIBLE')}>Mark eligible</Btn><Btn v="d" onClick={() => review(l.id, 'REJECTED')}>Reject</Btn></span></div>) : <Empty text="No food listings waiting for review." />}</Card>
    <Card><h2 className="mb-3 text-lg">Partner verification</h2><div className="space-y-2">{users.filter(u => u.role === 'NGO' || u.role === 'RECYCLER').map(u =>
      <div key={u.id} className="flex items-center justify-between rounded-xl border p-3 text-sm"><span><b>{u.name}</b> · {u.role.toLowerCase()} · {u.city}</span>
        <span className="flex items-center gap-2"><Badge s={u.verified ? 'Verified' : 'Unverified'} /><Btn v="o" onClick={() => verify(u.id)}>{u.verified ? 'Revoke' : 'Verify'}</Btn></span></div>)}</div></Card>
  </>
}
export default function Dashboard() {
  const { user } = useAuth(); return user!.role === 'ORGANIZER' ? <Organizer /> : user!.role === 'ADMIN' ? <Admin /> : <Partner />
}

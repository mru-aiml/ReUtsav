import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, BadgeCheck, Bot, CalendarHeart, Flower2, HandHeart, Menu, Recycle, Soup, Truck, X } from 'lucide-react'
import { useData } from '../context/DataContext'
import { Btn, Logo } from '../components/ui'

const crop = (img: string, pos: string, size = '220%') => ({ backgroundImage: `url(/img/${img}.jpg)`, backgroundSize: size, backgroundPosition: pos })
const nav = [['How it works', '#how'], ['Impact', '#impact'], ['Partners', '#partners'], ['Journey', '#journey']]

export default function Landing() {
  const { requests, users } = useData(), [open, setOpen] = useState(false)
  const done = requests.filter(r => r.status === 'COMPLETED'), kg = (p: string) => done.filter(r => r.type === p).reduce((s, r) => s + r.qty, 0)
  const partners = users.filter(u => u.verified && (u.role === 'NGO' || u.role === 'RECYCLER'))
  return <div>
    <header className="sticky top-0 z-40 border-b border-amber-200/60 bg-cream/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-2"><Link to="/" aria-label="ReUtsav home"><Logo /></Link>
        <nav className="hidden gap-6 text-sm md:flex" aria-label="Main">{nav.map(([n, h]) => <a key={h} href={h} className="transition hover:text-plum">{n}</a>)}</nav>
        <div className="hidden gap-2 md:flex"><Link to="/login"><Btn v="o">Log in</Btn></Link><Link to="/register"><Btn>Get started</Btn></Link></div>
        <button className="md:hidden" aria-label="Menu" onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</button></div>
      {open && <div className="space-y-2 border-t bg-cream px-5 py-3 md:hidden">{nav.map(([n, h]) => <a key={h} href={h} onClick={() => setOpen(false)} className="block py-1 text-sm">{n}</a>)}
        <div className="flex gap-2 pt-2"><Link to="/login"><Btn v="o">Log in</Btn></Link><Link to="/register"><Btn>Get started</Btn></Link></div></div>}
    </header>

    <section className="mx-auto grid max-w-6xl items-center gap-10 px-5 py-14 md:grid-cols-2 md:py-20">
      <div><h1 className="font-serif text-4xl font-black leading-tight md:text-5xl">Every celebration deserves a second life.</h1>
        <p className="mt-5 max-w-md leading-relaxed text-stone-600">Weddings end, but the food and flowers do not have to. List what is left, and ReUtsav matches it with verified NGOs and flower recyclers near you.</p>
        <div className="mt-8 flex flex-wrap gap-3"><Link to="/register"><Btn className="px-7 py-3 text-base">List surplus <ArrowRight size={16} /></Btn></Link><a href="#partners"><Btn v="o" className="px-7 py-3 text-base">Find partners</Btn></a></div></div>
      <div className="relative mx-auto w-full max-w-sm">
        <div className="arch aspect-[3/4] w-full border-4 border-white shadow-2xl" style={crop('collage', 'center 30%', 'cover')} role="img" aria-label="Wedding diyas, rose petals and marigold garlands" />
        <div className="absolute -left-4 top-16 rounded-2xl bg-white p-3 shadow-xl sm:-left-10"><p className="text-2xl font-semibold text-forest">{kg('FOOD')} kg</p><p className="text-xs text-stone-500">food recovered</p></div>
        <div className="absolute -right-3 bottom-20 rounded-2xl bg-white p-3 shadow-xl sm:-right-10"><p className="text-2xl font-semibold text-rose">{kg('FLOWER')} kg</p><p className="text-xs text-stone-500">flowers recovered</p></div>
      </div>
    </section>

    <section className="mx-auto grid max-w-6xl gap-6 px-5 pb-16 md:grid-cols-2">
      {[['FoodLoop', Soup, 'Safety-reviewed surplus goes to NGOs as a donation, or to partners at an affordable price.', 'food', '/register'],
        ['FlowerLoop', Flower2, 'Marigolds and roses become incense, dhoop and compost. Sell them or donate them.', 'flowers', '/register']].map(([t, I, d, st, to]: any) =>
        <Link key={t} to={to} className="group overflow-hidden rounded-3xl border border-amber-200/60 bg-white shadow-sm transition hover:shadow-xl">
          <div className="h-56 overflow-hidden"><img src={`/img/${st}.jpg`} alt={t === 'FoodLoop' ? 'Wedding buffet with biryani, curries and sweets' : 'Baskets of marigold garlands and rose petals'} loading="lazy" className="h-full w-full object-cover transition duration-500 group-hover:scale-105" /></div>
          <div className="relative bg-white p-6"><I className="mb-2 text-plum" /><h2 className="text-xl">{t}</h2><p className="mt-1 text-sm text-stone-600">{d}</p></div></Link>)}
    </section>

    <section id="how" className="bg-white/80 py-16"><div className="mx-auto max-w-6xl px-5"><h2 className="mb-8 text-center text-3xl">How it works</h2>
      <ol className="grid gap-6 md:grid-cols-3">{[[CalendarHeart, 'Register your wedding', 'Add the date, venue, city and guest count.'], [Bot, 'Describe what is left', 'The assistant drafts a listing. You edit it before it goes live.'], [HandHeart, 'Approve a partner', 'Compare ranked matches, accept a request and confirm collection.']].map(([I, t, d]: any, i) =>
        <li key={t} className="rounded-2xl bg-cream p-6"><span className="mb-3 grid h-11 w-11 place-items-center rounded-full bg-forest text-white"><I size={20} /></span><h3 className="text-lg">Step {i + 1}: {t}</h3><p className="mt-1 text-sm text-stone-600">{d}</p></li>)}</ol></div></section>

    <section id="impact" className="mx-auto max-w-6xl px-5 py-16"><h2 className="mb-2 text-center text-3xl">Impact so far</h2><p className="mb-8 text-center text-sm text-stone-500">Counted from confirmed collections. Demo data is illustrative.</p>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{[[kg('FOOD'), 'kg food recovered', 'text-forest'], [kg('FLOWER'), 'kg flowers recovered', 'text-rose'], [done.length, 'collections completed', 'text-plum'], [partners.length, 'verified partners', 'text-marigold']].map(([v, l, c]: any) =>
        <div key={l} className="rounded-2xl border border-amber-200/60 bg-white p-6 text-center"><p className={`font-serif text-4xl font-black ${c}`}>{v}</p><p className="mt-1 text-sm text-stone-600">{l}</p></div>)}</div></section>

    <section id="partners" className="bg-white/80 py-16"><div className="mx-auto max-w-6xl px-5"><h2 className="mb-8 text-center text-3xl">Verified partners</h2>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{partners.map(p => <div key={p.id} className="rounded-2xl border p-5 transition hover:shadow-lg"><BadgeCheck className="text-forest" />
        <h3 className="mt-2 text-base">{p.name}</h3><p className="text-xs text-stone-500">{p.role === 'NGO' ? 'NGO' : 'Flower recycler'} · {p.city}</p></div>)}</div></div></section>

    <section id="journey" className="mx-auto max-w-6xl px-5 py-16"><h2 className="mb-8 text-center text-3xl">Two journeys, one platform</h2>
      <div className="grid gap-6 md:grid-cols-2">{[['Food journey', Soup, ['Listed', 'Safety review', 'NGO request', 'Collected'], 'text-forest'], ['Flower journey', Flower2, ['Listed', 'Matched', 'Offer accepted', 'Recycled'], 'text-rose']].map(([t, I, st, c]: any) =>
        <div key={t} className="rounded-3xl border border-amber-200/60 bg-white p-6"><h3 className={`mb-4 flex items-center gap-2 text-lg ${c}`}><I />{t}</h3>
          <ol className="flex flex-wrap items-center gap-2 text-sm">{st.map((s: string, i: number) => <li key={s} className="flex items-center gap-2"><span className="rounded-full bg-cream px-3 py-1">{s}</span>{i < st.length - 1 && <ArrowRight size={14} className="text-stone-400" />}</li>)}</ol></div>)}</div></section>

    <section className="px-5 pb-16"><div className="mx-auto max-w-4xl rounded-3xl bg-cover bg-center p-1 shadow-xl" style={{ backgroundImage: 'url(/img/invite.jpg)' }}>
      <div className="rounded-[22px] bg-white/85 px-6 py-14 text-center backdrop-blur-sm"><Recycle className="mx-auto mb-3 text-forest" /><h2 className="text-3xl">Give your wedding a second life</h2>
        <p className="mx-auto mt-2 max-w-md text-sm text-stone-600">It takes a few minutes to list what is left. Partners do the rest.</p><div className="mt-6 flex flex-wrap justify-center gap-3">{[['ORGANIZER', 'Join as organizer'], ['NGO', 'Join as NGO'], ['RECYCLER', 'Join as recycler']].map(([r, t]) => <Link key={r} to={`/register?role=${r}`}><Btn v={r === 'ORGANIZER' ? 'p' : 'o'} className="px-6 py-3 text-base">{t}</Btn></Link>)}</div></div></div></section>

    <footer className="bg-forest py-10 text-white"><div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5"><Logo light />
      <p className="flex items-center gap-2 text-sm text-white/80"><Truck size={16} />Every celebration deserves a second life.</p><p className="text-xs text-white/60">Demo data is illustrative</p></div></footer>
  </div>
}

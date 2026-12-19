import { useState } from 'react'
import { Link, NavLink, Navigate, Outlet, useNavigate } from 'react-router-dom'
import { BarChart3, Bell, Bot, Flower2, LayoutDashboard, LogOut, Menu, Soup, X } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useData } from '../context/DataContext'
import { Logo, cx } from './ui'

export default function Layout() {
  const { user, hydrated, logout } = useAuth(), { toast, requests, error, loading, refresh } = useData(), [bell, setBell] = useState(false), [open, setOpen] = useState(false), nav = useNavigate()
  if (!hydrated) return <div className="grid min-h-screen place-items-center text-sm text-stone-500">Checking your session…</div>
  if (!user) return <Navigate to="/login" replace />
  const mineR = requests.filter(r => r.organizerId === user.id || r.recipientId === user.id)
  const notes = mineR.filter(r => user.role === 'ORGANIZER' ? r.status === 'PENDING' : r.status !== 'PENDING').slice(0, 5).map(r => user.role === 'ORGANIZER' ? `${r.recipient} requested ${r.qty} kg` : `Your ${r.qty} kg request was ${r.status.toLowerCase()}`)
  const links = [
    { to: '/app', label: 'Dashboard', icon: LayoutDashboard, end: true },
    { to: '/app/food', label: 'FoodLoop', icon: Soup }, { to: '/app/flowers', label: 'FlowerLoop', icon: Flower2 },
    ...(user.role === 'ORGANIZER' ? [{ to: '/app/assistant', label: 'AI assistant', icon: Bot }] : []),
    { to: '/app/impact', label: 'Impact', icon: BarChart3 },
  ].filter(l => user.role !== 'ADMIN' || l.label !== 'FoodLoop' || true)
  return (
    <div className="min-h-screen md:flex">
      <aside className={cx('fixed inset-y-0 z-30 w-64 bg-forest p-5 text-white transition-transform md:static md:translate-x-0', open ? 'translate-x-0' : '-translate-x-full')}>
        <div className="mb-8 flex items-center justify-between"><Link to="/"><Logo light /></Link><button className="md:hidden" aria-label="Close menu" onClick={() => setOpen(false)}><X /></button></div>
        <nav className="space-y-1">{links.map(l => <NavLink key={l.to} to={l.to} end={l.end} onClick={() => setOpen(false)}
          className={({ isActive }) => cx('flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition', isActive ? 'bg-white/20' : 'hover:bg-white/10')}><l.icon size={18} />{l.label}</NavLink>)}</nav>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="flex items-center justify-between border-b border-amber-200/60 bg-white px-4 py-3">
          <button className="md:hidden" aria-label="Open menu" onClick={() => setOpen(true)}><Menu /></button>
          <p className="text-sm"><b>{user.name}</b> <span className="text-stone-500">· {user.role.toLowerCase()}</span></p>
          <div className="relative ml-auto mr-4"><button aria-label="Notifications" className="relative rounded-full p-2 hover:bg-cream" onClick={() => setBell(!bell)}><Bell size={18} />{notes.length > 0 && <span className="absolute right-1 top-1 h-2 w-2 rounded-full bg-rose" />}</button>
            {bell && <div className="pop absolute right-0 z-40 mt-2 w-72 rounded-2xl border bg-white p-3 text-sm shadow-xl">{notes.length ? notes.map(n => <p key={n} className="border-b py-2 last:border-0">{n}</p>) : <p className="py-2 text-stone-500">You are all caught up.</p>}</div>}</div>
          <button className="flex items-center gap-1 text-sm text-plum" onClick={async () => { await logout(); nav('/') }}><LogOut size={16} />Log out</button>
        </header>
        <main className="mx-auto max-w-6xl space-y-6 p-4 md:p-8">{error && <p role="alert" className="rounded-xl bg-red-100 p-3 text-sm text-red-700">{error} <button className="underline" onClick={refresh}>Retry</button></p>}{loading && <p className="text-sm text-stone-500">Loading…</p>}<Outlet /></main>
      </div>
      {toast && <div role="status" className={cx('pop fixed bottom-5 right-5 z-50 rounded-xl px-4 py-3 text-sm text-white shadow-lg', toast.err ? 'bg-rose' : 'bg-forest')}>{toast.msg}</div>}
    </div>
  )
}

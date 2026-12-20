import { useState } from 'react'
import { Link, NavLink, Navigate, Outlet, useNavigate } from 'react-router-dom'
import { BarChart3, Bell, Bot, Flower2, LayoutDashboard, LogOut, Menu, Soup, X } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useData } from '../context/DataContext'
import { Logo, cx } from './ui'

const relTime = (iso: string) => {
  const then = new Date(iso).getTime()
  if (!Number.isFinite(then)) return ''
  const mins = Math.round((Date.now() - then) / 60000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins}m ago`
  const hrs = Math.round(mins / 60)
  if (hrs < 24) return `${hrs}h ago`
  return `${Math.round(hrs / 24)}d ago`
}

export default function Layout() {
  const { user, hydrated, logout } = useAuth(), { toast, notifications, markNotificationRead, error, loading, refresh } = useData(), [bell, setBell] = useState(false), [open, setOpen] = useState(false), nav = useNavigate()
  if (!hydrated) return <div className="grid min-h-screen place-items-center text-sm text-stone-500">Checking your session…</div>
  if (!user) return <Navigate to="/login" replace />
  const unread = notifications.filter(n => !n.readAt)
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
          <div className="relative ml-auto mr-4"><button aria-label={unread.length ? `Notifications, ${unread.length} unread` : 'Notifications'} aria-expanded={bell} className="relative rounded-full p-2 hover:bg-cream" onClick={() => setBell(!bell)}><Bell size={18} />{unread.length > 0 && <span className="absolute right-0 top-0 grid h-4 min-w-4 place-items-center rounded-full bg-rose px-1 text-[10px] font-bold leading-none text-white">{unread.length > 9 ? '9+' : unread.length}</span>}</button>
            {bell && <div className="pop absolute right-0 z-40 mt-2 w-80 rounded-2xl border bg-white p-3 text-sm shadow-xl">
              <p className="mb-1 px-1 text-xs font-semibold uppercase tracking-wide text-stone-400">Notifications</p>
              {notifications.length ? <div className="max-h-80 space-y-1 overflow-y-auto">{notifications.map(n =>
                <button key={n.notificationId} onClick={() => { if (!n.readAt) void markNotificationRead(n.sortKey) }}
                  className={cx('block w-full rounded-xl px-3 py-2 text-left transition hover:bg-cream', !n.readAt && 'bg-amber-50')}>
                  <span className="flex items-start justify-between gap-2"><b className={cx('text-sm', n.readAt ? 'font-normal text-stone-600' : 'text-stone-900')}>{n.title}</b><span className="shrink-0 pt-0.5 text-[10px] text-stone-400">{relTime(n.createdAt)}</span></span>
                  <span className="mt-0.5 block text-xs text-stone-500">{n.message}</span>
                </button>)}</div> : <p className="py-2 text-stone-500">You are all caught up.</p>}
            </div>}</div>
          <button className="flex items-center gap-1 text-sm text-plum" onClick={async () => { await logout(); nav('/') }}><LogOut size={16} />Log out</button>
        </header>
        <main className="mx-auto max-w-6xl space-y-6 p-4 md:p-8">{error && <p role="alert" className="rounded-xl bg-red-100 p-3 text-sm text-red-700">{error} <button className="underline" onClick={refresh}>Retry</button></p>}{loading && <p className="text-sm text-stone-500">Loading…</p>}<Outlet /></main>
      </div>
      {toast && <div role="status" className={cx('pop fixed bottom-5 right-5 z-50 rounded-xl px-4 py-3 text-sm text-white shadow-lg', toast.err ? 'bg-rose' : 'bg-forest')}>{toast.msg}</div>}
    </div>
  )
}

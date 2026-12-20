import { FormEvent, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { mapU, useData } from '../context/DataContext'
import { api } from '../services/api'
import { Btn, Card, Field, Logo, inp } from '../components/ui'
import { Role } from '../types'

const Shell = ({ title, children }: { title: string; children: React.ReactNode }) =>
  <div className="grid min-h-screen place-items-center bg-cover bg-center p-4" style={{ backgroundImage: "url(/img/invite.jpg)" }}><Card className="pop w-full max-w-md space-y-4 bg-white/95 shadow-xl backdrop-blur"><Link to="/"><Logo /></Link><h1 className="text-2xl">{title}</h1>{children}</Card></div>

export function Login() {
  const { refresh, notify } = useData(), { login } = useAuth(), nav = useNavigate()
  const [email, setEmail] = useState(''), [pw, setPw] = useState(''), [err, setErr] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const go = async (e: FormEvent) => {
    e.preventDefault(); const er: Record<string, string> = {}
    if (!/^\S+@\S+\.\S+$/.test(email)) er.email = 'Enter a valid email address'
    if (!pw) er.pw = 'Enter your password'
    setErr(er); if (Object.keys(er).length) return
    setBusy(true)
    try { const r = await api('/auth/login', 'POST', { email, password: pw }); login(mapU(r.user)); await refresh(); notify(`Welcome, ${r.user.name}`); nav('/app') }
    catch (x: any) { setErr({ email: x.message }) } finally { setBusy(false) }
  }
  return <Shell title="Log in">
    <form onSubmit={go} className="space-y-3" noValidate>
      <Field label="Email" error={err.email}><input className={inp} value={email} onChange={e => setEmail(e.target.value)} /></Field>
      <Field label="Password" error={err.pw}><input type="password" className={inp} value={pw} onChange={e => setPw(e.target.value)} /></Field>
      <Btn busy={busy} className="w-full">Log in</Btn></form>
    <div className="border-t pt-3"><p className="mb-2 text-xs text-stone-500">Demo accounts (development seed password <code className="rounded bg-stone-100 px-1">DemoPass#1234</code>) — select an email, then log in</p>
      <div className="flex flex-wrap gap-2">{[['priya@example.com', 'organizer'], ['help@annapurna.org', 'ngo'], ['hello@phool.in', 'recycler'], ['admin@reutsav.in', 'admin']].map(([m, n]) =>
        <button key={m} className="rounded-full bg-cream px-3 py-1 text-xs text-plum" onClick={() => setEmail(m)}>{n}</button>)}</div></div>
    <p className="text-sm">New here? <Link className="text-plum underline" to="/register">Create an account</Link></p>
  </Shell>
}

export function Register() {
  const { register, refresh, notify } = useData(), { login } = useAuth(), nav = useNavigate(), [sp] = useSearchParams()
  const [f, setF] = useState({ name: '', email: '', password: '', city: 'Pune', role: (['ORGANIZER', 'NGO', 'RECYCLER'].includes(sp.get('role') ?? '') ? sp.get('role') : 'ORGANIZER') as Role }), [err, setErr] = useState<Record<string, string>>({}), [busy, setBusy] = useState(false)
  const set = (k: string, v: string) => setF({ ...f, [k]: v })
  const go = async (e: FormEvent) => {
    e.preventDefault(); const er: Record<string, string> = {}
    if (f.name.trim().length < 2) er.name = 'Enter your name or organisation'
    if (!/^\S+@\S+\.\S+$/.test(f.email)) er.email = 'Enter a valid email address'
    if (f.password.length < 8) er.password = 'Use at least 8 characters'
    if (!f.city.trim()) er.city = 'Enter your city'
    setErr(er); if (Object.keys(er).length) return
    setBusy(true)
    try { const u = await register({ name: f.name, email: f.email, password: f.password, role: f.role, city: f.city }); login(u); await refresh(); notify(u.verified ? 'Account created' : 'Account created. An admin will verify your organisation.'); nav('/app') }
    catch (x: any) { setErr({ email: x.message }) } finally { setBusy(false) }
  }
  return <Shell title="Create your account"><form onSubmit={go} className="space-y-3" noValidate>
    <Field label="I am a"><select className={inp} value={f.role} onChange={e => set('role', e.target.value)}>
      <option value="ORGANIZER">Wedding organizer</option><option value="NGO">NGO</option><option value="RECYCLER">Flower recycler / manufacturer</option></select></Field>
    <Field label="Name" error={err.name}><input className={inp} value={f.name} onChange={e => set('name', e.target.value)} /></Field>
    <Field label="Email" error={err.email}><input className={inp} value={f.email} onChange={e => set('email', e.target.value)} /></Field>
    <Field label="Password" error={err.password}><input type="password" className={inp} value={f.password} onChange={e => set('password', e.target.value)} /></Field>
    <Field label="City" error={err.city}><input className={inp} value={f.city} onChange={e => set('city', e.target.value)} /></Field>
    <Btn busy={busy} className="w-full">Create account</Btn></form>
    <p className="text-sm">Already registered? <Link className="text-plum underline" to="/login">Log in</Link></p></Shell>
}

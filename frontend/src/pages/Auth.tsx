import { FormEvent, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Check } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { mapU, useData } from '../context/DataContext'
import { api } from '../services/api'
import { Btn, Card, Field, Logo, cx, inp } from '../components/ui'
import { Role } from '../types'

// Public, intentionally shared credentials for the synthetic demo accounts only
// (backend/app/demo_seed.py). They must match the backend's DEMO_SEED_PASSWORD:
// if an instance seeded demo data before DEMO_SEED_PASSWORD was set, it used a
// one-time random password instead and these logins will be rejected until the
// store is re-seeded with DEMO_SEED_PASSWORD=ReUtsavDemo#2026.
const DEMO_PASSWORD = 'ReUtsavDemo#2026'
const DEMO_LOGINS = [
  { label: 'Organizer Demo', role: 'ORGANIZER', email: 'priya@example.com' },
  { label: 'NGO Demo', role: 'NGO', email: 'help@annapurna.org' },
  { label: 'Recycler Demo', role: 'RECYCLER', email: 'hello@phool.in' },
] as const
type DemoLogin = (typeof DEMO_LOGINS)[number]

const Shell = ({ title, children }: { title: string; children: React.ReactNode }) =>
  <div className="grid min-h-screen place-items-center bg-cover bg-center p-4" style={{ backgroundImage: "url(/img/invite.jpg)" }}><Card className="pop w-full max-w-md space-y-4 bg-white/95 shadow-xl backdrop-blur"><Link to="/"><Logo /></Link><h1 className="text-2xl">{title}</h1>{children}</Card></div>

export function Login() {
  const { refresh, notify } = useData(), { login } = useAuth(), nav = useNavigate()
  const [email, setEmail] = useState(''), [pw, setPw] = useState(''), [err, setErr] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false), [demo, setDemo] = useState<DemoLogin | null>(null)
  const go = async (e: FormEvent) => {
    e.preventDefault(); const er: Record<string, string> = {}
    if (!/^\S+@\S+\.\S+$/.test(email)) er.email = 'Enter a valid email address'
    if (!pw) er.pw = 'Enter your password'
    setErr(er); if (Object.keys(er).length) return
    setBusy(true)
    try { const r = await api('/auth/login', 'POST', { email, password: pw }); login(mapU(r.user)); await refresh(); notify(`Welcome, ${r.user.name}`); nav('/app') }
    catch (x: any) { setErr({ email: x.message }) } finally { setBusy(false) }
  }
  // Fill the form only — the visitor still presses "Log in" themselves.
  const pickDemo = (d: DemoLogin) => { setEmail(d.email); setPw(DEMO_PASSWORD); setErr({}); setDemo(d) }
  return <Shell title="Log in">
    <form onSubmit={go} className="space-y-3" noValidate>
      <Field label="Email" error={err.email}><input className={inp} value={email} onChange={e => { setEmail(e.target.value); setDemo(null) }} /></Field>
      <Field label="Password" error={err.pw}><input type="password" className={inp} value={pw} onChange={e => { setPw(e.target.value); setDemo(null) }} /></Field>
      <Btn busy={busy} className="w-full">Log in</Btn></form>
    <div className="space-y-2 border-t border-amber-200/60 pt-4">
      <h2 className="text-sm font-semibold text-plum">Explore ReUtsav with Demo Accounts</h2>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3" role="group" aria-label="Fill the login form with a demo account">
        {DEMO_LOGINS.map(d => (
          <button key={d.role} type="button" onClick={() => pickDemo(d)} aria-pressed={demo?.role === d.role}
            className={cx('rounded-full border px-3 py-2 text-xs font-medium transition', demo?.role === d.role ? 'border-plum bg-plum text-white' : 'border-plum/40 text-plum hover:bg-plum/10')}>
            {d.label}
          </button>))}
      </div>
      {demo && <p role="status" className="flex items-center gap-1.5 text-xs text-forest"><Check size={14} aria-hidden="true" />{demo.label} selected ({demo.email}) — credentials filled. Press "Log in" to continue.</p>}
      <p className="text-xs text-stone-500">Demo accounts contain fictional sample data and are shared for evaluation.</p>
      <p className="text-xs text-stone-500">No admin demo account is available.</p>
    </div>
    <p className="text-sm">New to ReUtsav? <Link className="text-plum underline" to="/register">Create an account</Link> to get started.</p>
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

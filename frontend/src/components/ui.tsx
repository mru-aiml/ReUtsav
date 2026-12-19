import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Loader2 } from 'lucide-react'
export const cx = (...a: (string | false | undefined)[]) => a.filter(Boolean).join(' ')
export function Btn({ v = 'p', busy, className, children, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { v?: 'p' | 'o' | 'd'; busy?: boolean }) {
  const s = { p: 'bg-forest text-white hover:bg-green-800', o: 'border border-forest text-forest hover:bg-forest/10', d: 'bg-rose text-white hover:bg-rose/90' }[v]
  return <button {...p} disabled={busy || p.disabled} className={cx('inline-flex items-center justify-center gap-2 rounded-full px-5 py-2 text-sm font-medium transition disabled:opacity-50', s, className)}>
    {busy && <Loader2 size={16} className="animate-spin" />}{children}</button>
}
export const Card = ({ children, className }: { children: ReactNode; className?: string }) =>
  <div className={cx('rounded-2xl border border-amber-200/60 bg-white p-5', className)}>{children}</div>
export const Stat = ({ icon, label, value, tone = 'text-forest' }: { icon: ReactNode; label: string; value: string | number; tone?: string }) =>
  <Card className="flex items-center gap-4"><div className={cx('rounded-xl bg-cream p-3', tone)}>{icon}</div>
    <div><p className="text-2xl font-semibold">{value}</p><p className="text-xs text-stone-500">{label}</p></div></Card>
const tone: Record<string, string> = { AVAILABLE: 'bg-green-100 text-green-800', ELIGIBLE: 'bg-green-100 text-green-800', ACCEPTED: 'bg-green-100 text-green-800', COMPLETED: 'bg-rose/15 text-rose',
  PENDING: 'bg-amber-100 text-amber-800', REQUESTED: 'bg-amber-100 text-amber-800', REJECTED: 'bg-red-100 text-red-700', Verified: 'bg-green-100 text-green-800', Unverified: 'bg-stone-200 text-stone-600' }
export const Badge = ({ s }: { s: string }) => <span className={cx('rounded-full px-2.5 py-0.5 text-xs font-medium', tone[s])}>{s.charAt(0) + s.slice(1).toLowerCase().replace('_', ' ')}</span>
export function Field({ label, error, children }: { label: string; error?: string; children: ReactNode }) {
  return <label className="block text-sm"><span className="mb-1 block font-medium">{label}</span>{children}
    {error && <span role="alert" className="mt-1 block text-xs text-rose">{error}</span>}</label>
}
export const inp = 'w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm focus:border-plum'
export const Empty = ({ text }: { text: string }) => <p className="rounded-2xl border border-dashed border-amber-300 p-8 text-center text-sm text-stone-500">{text}</p>
export const Logo = ({ light }: { light?: boolean }) =>
  <img src="/img/logo.png" alt="ReUtsav" className={cx('h-11 w-auto', light && 'rounded-xl bg-white px-2 py-1')} />

export const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://localhost:8000/api/v1'
let token: string | null = sessionStorage.getItem('ru_token')
export const getToken = () => token
export const setToken = (t: string | null) => { token = t; if (t) sessionStorage.setItem('ru_token', t); else sessionStorage.removeItem('ru_token') }
const getCookie = (name: string) => document.cookie.split('; ').find(r => r.startsWith(`${name}=`))?.split('=')[1]
export const delay = <T,>(v: T, ms = 500) => new Promise<T>(r => setTimeout(() => r(v), ms))
export async function api<T = any>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let res: Response
  const upper = method.toUpperCase()
  const csrf = !token && ['POST', 'PUT', 'PATCH', 'DELETE'].includes(upper) ? getCookie('ru_csrf') : undefined
  try {
    res = await fetch(API_BASE + path, {
      method: upper,
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(csrf ? { 'X-CSRF-Token': decodeURIComponent(csrf) } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    })
  } catch { throw new Error('Cannot reach the server. Is the backend running on port 8000?') }
  const j = await res.json().catch(() => ({}))
  if (!res.ok || j.success === false) throw new Error(j.error?.message ?? 'Something went wrong')
  return j
}

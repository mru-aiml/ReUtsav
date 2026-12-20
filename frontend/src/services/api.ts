export const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://localhost:8000/api/v1'
let token: string | null = sessionStorage.getItem('ru_token')
export const getToken = () => token
export const setToken = (t: string | null) => { token = t; if (t) sessionStorage.setItem('ru_token', t); else sessionStorage.removeItem('ru_token') }
const getCookie = (name: string) => document.cookie.split('; ').find(r => r.startsWith(`${name}=`))?.split('=')[1]

const CSRF_COOKIE = 'ru_csrf'
const CSRF_HEADER = 'X-CSRF-Token'
const MUTATING = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

/** Structured API error so callers can distinguish session expiry from validation failures. */
export class ApiError extends Error {
  readonly code: string
  readonly status: number
  constructor(message: string, code: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
  }
}

/** The CSRF cookie is readable by design (double-submit); the session cookie is HttpOnly. */
export const getCsrfToken = (): string | null => {
  if (typeof document === 'undefined') return null
  const entry = document.cookie.split(';').map(c => c.trim()).find(c => c.startsWith(CSRF_COOKIE + '='))
  return entry ? decodeURIComponent(entry.slice(CSRF_COOKIE.length + 1)) : null
}

const unauthorizedHandlers = new Set<() => void>()
/** Subscribe to expired/invalid session responses so cached state can be reset. */
export const onUnauthorized = (handler: () => void): (() => void) => {
  unauthorizedHandlers.add(handler)
  return () => unauthorizedHandlers.delete(handler)
}

export const delay = <T,>(v: T, ms = 500) => new Promise<T>(r => setTimeout(() => r(v), ms))

export async function api<T = any>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const upper = method.toUpperCase()
  const headers: Record<string, string> = {}
  if (body !== undefined && body !== null) headers['Content-Type'] = 'application/json'
  if (MUTATING.has(upper)) {
    const csrf = getCsrfToken()
    if (csrf) headers[CSRF_HEADER] = csrf
  }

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
    // Credentials are sent by the browser as an HttpOnly cookie; no token is
    // kept in sessionStorage or injected into URLs or logs.
    res = await fetch(API_BASE + path, {
      method: upper,
      headers,
      credentials: 'include',
      body: body !== undefined && body !== null ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError('Cannot reach the server. Is the backend running on port 8000?', 'NETWORK_ERROR', 0)
  }

  const j = await res.json().catch(() => ({}))
  if (!res.ok || j.success === false) {
    const code = j.error?.code ?? 'REQUEST_FAILED'
    const message = j.error?.message ?? 'Something went wrong'
    const isAuthExchange = path === '/auth/login' || path === '/auth/register'
    if (res.status === 401 && !isAuthExchange) unauthorizedHandlers.forEach(handler => handler())
    throw new ApiError(message, code, res.status)
  }
  return j
}

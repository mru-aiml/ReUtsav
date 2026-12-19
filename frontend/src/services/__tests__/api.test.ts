import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, getCsrfToken, onUnauthorized } from '../api'

const json = (body: unknown, status = 200): Response => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => body,
} as Response)

const setCsrfCookie = (value: string) => {
  document.cookie = `ru_csrf=${value}; path=/`
}

const clearCookies = () => {
  document.cookie = 'ru_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/'
}

describe('browser API client security', () => {
  beforeEach(() => {
    clearCookies()
    sessionStorage.clear()
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(json({ success: true })))
  })

  afterEach(() => {
    clearCookies()
    vi.unstubAllGlobals()
  })

  it('never writes an auth token to sessionStorage', async () => {
    setCsrfCookie('csrf-123')
    await api('/users/me')
    expect(sessionStorage.getItem('ru_token')).toBeNull()
    expect(sessionStorage.length).toBe(0)
  })

  it('sends the session cookie and CSRF header for mutating requests', async () => {
    setCsrfCookie('csrf-123')
    await api('/weddings', 'POST', { weddingName: 'Test' })
    const [, init] = vi.mocked(fetch).mock.calls[0]
    expect(init?.credentials).toBe('include')
    expect(init?.headers).toMatchObject({
      'Content-Type': 'application/json',
      'X-CSRF-Token': 'csrf-123',
    })
    expect(JSON.stringify(init?.body)).not.toContain('csrf-123')
    expect(getCsrfToken()).toBe('csrf-123')
  })

  it('does not attach a CSRF header to safe requests', async () => {
    await api('/food')
    const [, init] = vi.mocked(fetch).mock.calls[0]
    expect(init?.credentials).toBe('include')
    expect(init?.headers).not.toHaveProperty('X-CSRF-Token')
  })

  it('notifies subscribers only for expired sessions outside login/register', async () => {
    const handler = vi.fn()
    const unsubscribe = onUnauthorized(handler)
    vi.mocked(fetch).mockResolvedValue(json({ success: false, error: { code: 'UNAUTHORIZED', message: 'Please log in' } }, 401))

    await expect(api('/users/me')).rejects.toMatchObject({ code: 'UNAUTHORIZED', status: 401 })
    expect(handler).toHaveBeenCalledTimes(1)

    await expect(api('/auth/login', 'POST', { email: 'a@b.co', password: 'x' })).rejects.toBeInstanceOf(ApiError)
    expect(handler).toHaveBeenCalledTimes(1)
    unsubscribe()
  })

  it('surfaces consistent error envelopes without exposing internals', async () => {
    vi.mocked(fetch).mockResolvedValue(json({ success: false, error: { code: 'FORBIDDEN', message: 'Not allowed' } }, 403))
    await expect(api('/users', 'POST', {})).rejects.toMatchObject({
      code: 'FORBIDDEN',
      status: 403,
      message: 'Not allowed',
    })
  })

  it('reports network failures as a structured error', async () => {
    vi.mocked(fetch).mockRejectedValue(new Error('offline'))
    await expect(api('/food')).rejects.toMatchObject({ code: 'NETWORK_ERROR', status: 0 })
  })
})

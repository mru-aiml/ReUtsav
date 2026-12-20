import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider, useAuth } from '../AuthContext'
import { DataProvider, useData } from '../DataContext'
import type { User } from '../../types'

const org: User = { id: 'org_1', name: 'Priya Sharma', email: 'priya@example.com', role: 'ORGANIZER', city: 'Pune', verified: true }
const other: User = { id: 'org_2', name: 'New Organizer', email: 'new@example.com', role: 'ORGANIZER', city: 'Pune', verified: true }

const apiUser = (u: User) => ({ userId: u.id, name: u.name, email: u.email, role: u.role, city: u.city, verified: u.verified })
const json = (body: unknown, status = 200): Response => ({ ok: status < 400, status, json: async () => body } as Response)

interface State { user: User | null; expired: boolean; listings: number }
let state: State

const fakeFetch = vi.fn(async (input: string, _init?: RequestInit) => {
  const url = String(input)
  const path = url.replace(/^.*\/api\/v1/, '').split('?')[0]
  if (state.expired && !path.startsWith('/auth/')) {
    return json({ success: false, error: { code: 'UNAUTHORIZED', message: 'Please log in' } }, 401)
  }
  if (path === '/auth/logout') return json({ success: true })
  if (path === '/users/me') {
    return state.user
      ? json({ success: true, user: apiUser(state.user), csrfToken: 'csrf-test' })
      : json({ success: false, error: { code: 'UNAUTHORIZED', message: 'Please log in' } }, 401)
  }
  if (path === '/users/partners') return json({ success: true, partners: [] })
  if (path === '/users') return json({ success: true, users: [] })
  if (path === '/food' || path === '/flowers' || path === '/weddings') {
    return json({ success: true, items: path === '/food' ? Array.from({ length: state.listings }, (_, i) => ({ foodId: `f${i}` })) : [] })
  }
  if (path === '/requests') return json({ success: true, items: [] })
  if (path === '/impact/me' || path === '/impact/platform') {
    return json({ success: true, confirmedCompletions: 0, mealsRescued: 0, kgFlowersRecycled: 0, co2SavedKg: 0, waterSavedLitres: 0 })
  }
  if (path === '/notifications') return json({ success: true, items: [] })
  return json({ success: true })
})

function Consumer() {
  const { user, hydrated, login, logout } = useAuth()
  const { listings, refresh } = useData()
  return <div>
    <span data-testid="email">{user?.email ?? 'none'}</span>
    <span data-testid="hydrated">{String(hydrated)}</span>
    <span data-testid="listings">{listings.length}</span>
    <button onClick={() => login(other)}>switch</button>
    <button onClick={() => void logout()}>logout</button>
    <button onClick={() => void refresh()}>refresh</button>
  </div>
}

const renderApp = () => render(<DataProvider><AuthProvider><Consumer /></AuthProvider></DataProvider>)

describe('frontend authentication state', () => {
  beforeEach(() => {
    state = { user: org, expired: false, listings: 1 }
    sessionStorage.clear()
    document.cookie = 'ru_csrf=csrf-test; path=/'
    fakeFetch.mockClear()
    vi.stubGlobal('fetch', fakeFetch)
  })

  afterEach(() => {
    cleanup()
    document.cookie = 'ru_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/'
    vi.unstubAllGlobals()
  })

  it('hydrates the session from cookies without any stored token', async () => {
    renderApp()
    await waitFor(() => expect(screen.getByTestId('email')).toHaveTextContent(org.email))
    await waitFor(() => expect(screen.getByTestId('listings')).toHaveTextContent('1'))
    expect(screen.getByTestId('hydrated')).toHaveTextContent('true')
    expect(sessionStorage.getItem('ru_token')).toBeNull()
    const meCall = fakeFetch.mock.calls.find(c => String(c[0]).includes('/users/me'))
    expect(meCall?.[1]).toMatchObject({ credentials: 'include' })
  })

  it('fails closed when hydration is rejected', async () => {
    state.user = null
    renderApp()
    await waitFor(() => expect(screen.getByTestId('hydrated')).toHaveTextContent('true'))
    expect(screen.getByTestId('email')).toHaveTextContent('none')
    expect(screen.getByTestId('listings')).toHaveTextContent('0')
  })

  it('logout revokes the session and clears identity plus cached data', async () => {
    renderApp()
    await waitFor(() => expect(screen.getByTestId('listings')).toHaveTextContent('1'))
    fireEvent.click(screen.getByRole('button', { name: 'logout' }))
    await waitFor(() => expect(screen.getByTestId('email')).toHaveTextContent('none'))
    expect(screen.getByTestId('listings')).toHaveTextContent('0')
    const logoutCall = fakeFetch.mock.calls.find(c => String(c[0]).includes('/auth/logout'))
    expect(logoutCall?.[1]).toMatchObject({ method: 'POST', credentials: 'include' })
    expect(logoutCall?.[1]?.headers).toMatchObject({ 'X-CSRF-Token': 'csrf-test' })
  })

  it('switching accounts clears the previous actor cached state', async () => {
    renderApp()
    await waitFor(() => expect(screen.getByTestId('listings')).toHaveTextContent('1'))
    fireEvent.click(screen.getByRole('button', { name: 'switch' }))
    await waitFor(() => expect(screen.getByTestId('email')).toHaveTextContent(other.email))
    expect(screen.getByTestId('listings')).toHaveTextContent('0')
  })

  it('an expired session on a later request clears identity and caches', async () => {
    renderApp()
    await waitFor(() => expect(screen.getByTestId('listings')).toHaveTextContent('1'))
    state.expired = true
    fireEvent.click(screen.getByRole('button', { name: 'refresh' }))
    await waitFor(() => expect(screen.getByTestId('email')).toHaveTextContent('none'))
    expect(screen.getByTestId('listings')).toHaveTextContent('0')
  })
})

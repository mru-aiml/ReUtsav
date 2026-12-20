import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from 'react'
import { api, onUnauthorized } from '../services/api'
import { mapU, useData } from './DataContext'
import { User } from '../types'

interface AuthCtx {
  user: User | null
  hydrated: boolean
  login: (u: User) => void
  logout: () => Promise<void>
}
const A = createContext<AuthCtx>(null!)
export const useAuth = () => useContext(A)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null), { refresh } = useData()
  useEffect(() => { if (getToken()) api('/users/me').then(r => { setUser(mapU(r.user)); refresh() }).catch(() => setToken(null)) }, [])
  const logout = () => { api('/auth/logout', 'POST').catch(() => {}); setToken(null); setUser(null) }
  return <A.Provider value={{ user, login: setUser, logout }}>{children}</A.Provider>
  const [user, setUser] = useState<User | null>(null)
  const [hydrated, setHydrated] = useState(false)
  const { refresh, reset } = useData()

  useEffect(() => {
    let active = true
    // The HttpOnly session cookie is sent automatically. No token is read from
    // storage, so hydration works after a reload and fails closed on 401.
    api<{ user: any }>('/users/me')
      .then(r => { if (active) { setUser(mapU(r.user)); void refresh() } })
      .catch(() => { if (active) setUser(null) })
      .finally(() => { if (active) setHydrated(true) })

    // Expired or revoked sessions clear both identity and actor-scoped caches.
    const unsubscribe = onUnauthorized(() => {
      reset()
      setUser(null)
      setHydrated(true)
    })
    return () => { active = false; unsubscribe() }
  }, [refresh, reset])

  // Explicit login/register is an account transition: drop any cached data
  // belonging to the previous actor before installing the new identity.
  const login = useCallback((u: User) => {
    reset()
    setUser(u)
    setHydrated(true)
  }, [reset])

  const logout = useCallback(async () => {
    try { await api('/auth/logout', 'POST') } catch { /* clear locally even if the server rejects the request */ }
    reset()
    setUser(null)
  }, [reset])

  return <A.Provider value={{ user, hydrated, login, logout }}>{children}</A.Provider>
}

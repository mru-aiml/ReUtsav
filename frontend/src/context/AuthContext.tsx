import { createContext, ReactNode, useContext, useEffect, useState } from 'react'
import { api, getToken, setToken } from '../services/api'
import { mapU, useData } from './DataContext'
import { User } from '../types'
const A = createContext<{ user: User | null; login: (u: User) => void; logout: () => void }>(null!)
export const useAuth = () => useContext(A)
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null), { refresh } = useData()
  useEffect(() => { if (getToken()) api('/users/me').then(r => { setUser(mapU(r.user)); refresh() }).catch(() => setToken(null)) }, [])
  const logout = () => { api('/auth/logout', 'POST').catch(() => {}); setToken(null); setUser(null) }
  return <A.Provider value={{ user, login: setUser, logout }}>{children}</A.Provider>
}

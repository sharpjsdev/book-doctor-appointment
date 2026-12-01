import React, { createContext, useContext, useState, useEffect } from 'react'
import { authApi, tenantApi } from '../../services/api'

export interface AuthUser {
  id: string
  email: string
  full_name: string
  is_superadmin?: boolean
}

interface AuthState {
  user: AuthUser | null
  tenant: { id: string; name: string; business_type: string } | null
  isLoading: boolean
  login: (email: string, password: string) => Promise<AuthUser>
  logout: () => void
  setActiveTenant: (id: string, name: string, type: string) => void
}

const AuthContext = createContext<AuthState>({} as AuthState)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [tenant, setTenant] = useState<AuthState['tenant']>(null)
  const [isLoading, setIsLoading] = useState(true)

  const setActiveTenant = (id: string, name: string, type: string) => {
    localStorage.setItem('tenant_id', id)
    localStorage.setItem('tenant_name', name)
    localStorage.setItem('tenant_type', type)
    setTenant({ id, name, business_type: type })
  }

  const syncOwnTenant = async () => {
    try {
      const res = await tenantApi.listMy()
      const list = res.data.data || []
      if (list.length > 0) {
        const currentTid = localStorage.getItem('tenant_id')
        const matched = list.find((t: any) => t.id === currentTid) || list[0]
        setActiveTenant(matched.id, matched.name, matched.business_type)
      }
    } catch {
      // ignore if user has no tenant
    }
  }

  useEffect(() => {
    const token = localStorage.getItem('access_token')
    if (token) {
      authApi.me()
        .then(async (res) => {
          const u: AuthUser = res.data.data
          setUser(u)
          if (!u.is_superadmin) {
            await syncOwnTenant()
          }
        })
        .catch(() => localStorage.removeItem('access_token'))
        .finally(() => setIsLoading(false))
    } else {
      setIsLoading(false)
    }
  }, [])

  const login = async (email: string, password: string): Promise<AuthUser> => {
    localStorage.removeItem('tenant_id')
    localStorage.removeItem('tenant_name')
    localStorage.removeItem('tenant_type')
    setTenant(null)

    const res = await authApi.login({ email, password })
    const { access_token } = res.data.data
    localStorage.setItem('access_token', access_token)
    const me = await authApi.me()
    const u: AuthUser = me.data.data
    setUser(u)
    if (!u.is_superadmin) {
      await syncOwnTenant()
    }
    return u
  }

  const logout = () => {
    localStorage.clear()
    setUser(null)
    setTenant(null)
    window.location.href = '/login'
  }

  return (
    <AuthContext.Provider value={{ user, tenant, isLoading, login, logout, setActiveTenant }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)

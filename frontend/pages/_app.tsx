import '@/styles/globals.css'
import type { AppProps } from 'next/app'
import { createContext, useContext, useState, useEffect, ReactNode } from 'react'

// Types
interface User {
  id: string
  email: string
  name: string
  role: string
  avatar_url?: string
  google_connected?: boolean
}

interface Organization {
  id: string
  name: string
  slug: string
  branding: Branding
}

interface Branding {
  brand_name: string
  logo_url: string
  favicon_url: string
  primary_color: string
  secondary_color: string
  accent_color: string
}

interface AuthContextType {
  user: User | null
  organization: Organization | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  refreshUser: () => Promise<void>
}

// Context
const AuthContext = createContext<AuthContextType | null>(null)

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}

// Provider
function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [organization, setOrganization] = useState<Organization | null>(null)
  const [loading, setLoading] = useState(true)

  const refresh = async () => {
    try {
      const res = await fetch('/api/auth/me', { credentials: 'include' })
      if (res.ok) {
        const data = await res.json()
        setUser(data.user)
        setOrganization(data.organization)
      } else {
        setUser(null)
        setOrganization(null)
      }
    } catch {
      setUser(null)
      setOrganization(null)
    } finally {
      setLoading(false)
    }
  }

  const login = async (email: string, password: string) => {
    const res = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ email, password })
    })
    
    if (!res.ok) {
      const error = await res.json()
      throw new Error(error.error || 'Login failed')
    }
    
    const data = await res.json()
    setUser(data.user)
    setOrganization(data.organization)
  }

  const logout = async () => {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' })
    setUser(null)
    setOrganization(null)
  }

  useEffect(() => {
    refresh()
  }, [])

  return (
    <AuthContext.Provider value={{ user, organization, loading, login, logout, refreshUser: refresh }}>
      {children}
    </AuthContext.Provider>
  )
}

// Apply dynamic branding
function BrandingStyles({ branding }: { branding?: Branding }) {
  if (!branding) return null
  
  return (
    <style jsx global>{`
      :root {
        --primary: ${branding.primary_color};
        --secondary: ${branding.secondary_color};
        --accent: ${branding.accent_color};
      }
    `}</style>
  )
}

export default function App({ Component, pageProps }: AppProps) {
  return (
    <AuthProvider>
      <Component {...pageProps} />
    </AuthProvider>
  )
}

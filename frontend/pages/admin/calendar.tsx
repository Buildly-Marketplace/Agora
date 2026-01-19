import { useState, useEffect } from 'react'
import { useRouter } from 'next/router'
import { useAuth } from '../_app'
import AdminLayout from '../../components/AdminLayout'

export default function CalendarPage() {
  const { user, loading, refreshUser } = useAuth()
  const router = useRouter()
  const [connecting, setConnecting] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  useEffect(() => {
    if (!loading && !user) {
      router.push('/login')
    }
  }, [user, loading, router])

  const connectGoogle = async () => {
    setConnecting(true)
    setError('')

    try {
      const res = await fetch('/api/auth/google')
      const data = await res.json()

      if (data.auth_url) {
        window.location.href = data.auth_url
      } else {
        throw new Error('Failed to get Google auth URL')
      }
    } catch (err: any) {
      setError(err.message || 'Failed to connect to Google')
      setConnecting(false)
    }
  }

  const syncCalendar = async () => {
    setSyncing(true)
    setError('')
    setSuccess('')

    try {
      const res = await fetch('/api/calendar/sync', { method: 'POST' })
      const data = await res.json()

      if (!res.ok) {
        throw new Error(data.error || 'Failed to sync calendar')
      }

      setSuccess(`Synced ${data.synced_count || 0} events from Google Calendar`)
      await refreshUser()
    } catch (err: any) {
      setError(err.message || 'Failed to sync calendar')
    } finally {
      setSyncing(false)
    }
  }

  const disconnectGoogle = async () => {
    if (!confirm('Are you sure you want to disconnect Google Calendar?')) return

    try {
      await fetch('/api/auth/google/disconnect', { method: 'POST' })
      await refreshUser()
      setSuccess('Google Calendar disconnected')
    } catch (err: any) {
      setError(err.message || 'Failed to disconnect')
    }
  }

  if (loading || !user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-900">
        <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-primary-500"></div>
      </div>
    )
  }

  return (
    <AdminLayout title="Calendar">
      <div className="max-w-2xl">
        {error && (
          <div className="bg-red-500/10 border border-red-500/50 text-red-400 px-4 py-3 rounded-lg mb-6">
            {error}
          </div>
        )}

        {success && (
          <div className="bg-green-500/10 border border-green-500/50 text-green-400 px-4 py-3 rounded-lg mb-6">
            {success}
          </div>
        )}

        {/* Google Calendar Card */}
        <div className="card">
          <div className="flex items-start justify-between">
            <div className="flex items-start space-x-4">
              <div className="w-12 h-12 bg-white rounded-lg flex items-center justify-center">
                <svg className="w-8 h-8" viewBox="0 0 24 24" fill="none">
                  <path d="M12 11V16.5" stroke="#4285F4" strokeWidth="2" strokeLinecap="round"/>
                  <path d="M12 16.5L15.5 14" stroke="#4285F4" strokeWidth="2" strokeLinecap="round"/>
                  <rect x="3" y="4" width="18" height="18" rx="2" stroke="#4285F4" strokeWidth="2"/>
                  <path d="M3 9H21" stroke="#4285F4" strokeWidth="2"/>
                  <path d="M8 2V6" stroke="#4285F4" strokeWidth="2" strokeLinecap="round"/>
                  <path d="M16 2V6" stroke="#4285F4" strokeWidth="2" strokeLinecap="round"/>
                </svg>
              </div>
              <div>
                <h3 className="text-lg font-semibold text-white">Google Calendar</h3>
                <p className="text-slate-400 text-sm mt-1">
                  {user.google_connected 
                    ? 'Connected - Your meetings will sync automatically'
                    : 'Connect to sync your meetings with Google Calendar'
                  }
                </p>
              </div>
            </div>

            <div className={`px-3 py-1 rounded-full text-sm font-medium ${
              user.google_connected 
                ? 'bg-green-500/20 text-green-400' 
                : 'bg-slate-700 text-slate-400'
            }`}>
              {user.google_connected ? 'Connected' : 'Not connected'}
            </div>
          </div>

          <div className="mt-6 pt-6 border-t border-slate-700">
            {user.google_connected ? (
              <div className="flex items-center space-x-4">
                <button
                  onClick={syncCalendar}
                  disabled={syncing}
                  className="btn btn-primary"
                >
                  {syncing ? (
                    <span className="flex items-center">
                      <svg className="animate-spin -ml-1 mr-3 h-5 w-5 text-white" fill="none" viewBox="0 0 24 24">
                        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                      </svg>
                      Syncing...
                    </span>
                  ) : (
                    <>
                      <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                      </svg>
                      Sync Now
                    </>
                  )}
                </button>
                <button
                  onClick={disconnectGoogle}
                  className="btn btn-outline text-red-400 border-red-400/50 hover:bg-red-400/10"
                >
                  Disconnect
                </button>
              </div>
            ) : (
              <button
                onClick={connectGoogle}
                disabled={connecting}
                className="btn bg-white text-slate-900 hover:bg-slate-100"
              >
                {connecting ? (
                  <span className="flex items-center">
                    <svg className="animate-spin -ml-1 mr-3 h-5 w-5" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                    </svg>
                    Connecting...
                  </span>
                ) : (
                  <>
                    <svg className="w-5 h-5 mr-2" viewBox="0 0 24 24">
                      <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                      <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                      <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
                      <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
                    </svg>
                    Connect Google Calendar
                  </>
                )}
              </button>
            )}
          </div>
        </div>

        {/* How it works */}
        <div className="card mt-6">
          <h3 className="text-lg font-semibold text-white mb-4">How Calendar Sync Works</h3>
          <div className="space-y-4">
            <div className="flex items-start space-x-3">
              <div className="w-8 h-8 bg-primary-500/20 rounded-lg flex items-center justify-center flex-shrink-0">
                <span className="text-primary-400 font-semibold">1</span>
              </div>
              <div>
                <p className="text-white font-medium">Schedule meetings here</p>
                <p className="text-slate-400 text-sm">Create meetings through the Meetings page</p>
              </div>
            </div>
            <div className="flex items-start space-x-3">
              <div className="w-8 h-8 bg-primary-500/20 rounded-lg flex items-center justify-center flex-shrink-0">
                <span className="text-primary-400 font-semibold">2</span>
              </div>
              <div>
                <p className="text-white font-medium">Auto-sync to Google</p>
                <p className="text-slate-400 text-sm">Meetings are automatically added to your Google Calendar</p>
              </div>
            </div>
            <div className="flex items-start space-x-3">
              <div className="w-8 h-8 bg-primary-500/20 rounded-lg flex items-center justify-center flex-shrink-0">
                <span className="text-primary-400 font-semibold">3</span>
              </div>
              <div>
                <p className="text-white font-medium">Send invites</p>
                <p className="text-slate-400 text-sm">Participants receive calendar invites with meeting links</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </AdminLayout>
  )
}

import { useEffect, useState } from 'react'
import { useRouter } from 'next/router'
import Link from 'next/link'
import { useAuth } from '../_app'
import AdminLayout from '../../components/AdminLayout'

interface Meeting {
  id: number
  title: string
  room_name: string
  scheduled_at: string
  status: string
}

interface Stats {
  total_meetings: number
  upcoming_meetings: number
  total_users: number
}

export default function AdminDashboard() {
  const { user, loading } = useAuth()
  const router = useRouter()
  const [meetings, setMeetings] = useState<Meeting[]>([])
  const [stats, setStats] = useState<Stats>({ total_meetings: 0, upcoming_meetings: 0, total_users: 0 })
  const [loadingData, setLoadingData] = useState(true)

  useEffect(() => {
    if (!loading && !user) {
      router.push('/login')
    }
  }, [user, loading, router])

  useEffect(() => {
    const fetchData = async () => {
      try {
        const meetingsRes = await fetch('/api/meetings')
        const meetingsData = await meetingsRes.json()
        setMeetings(meetingsData.meetings || [])

        // Calculate stats
        const now = new Date()
        const upcomingCount = (meetingsData.meetings || []).filter(
          (m: Meeting) => new Date(m.scheduled_at) > now
        ).length

        setStats({
          total_meetings: meetingsData.meetings?.length || 0,
          upcoming_meetings: upcomingCount,
          total_users: 1 // TODO: Get from API
        })
      } catch (error) {
        console.error('Failed to fetch data:', error)
      } finally {
        setLoadingData(false)
      }
    }

    if (user) {
      fetchData()
    }
  }, [user])

  if (loading || !user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-900">
        <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-primary-500"></div>
      </div>
    )
  }

  return (
    <AdminLayout title="Dashboard">
      {/* Stats Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
        <div className="card">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-slate-400 text-sm">Total Meetings</p>
              <p className="text-3xl font-bold text-white mt-1">{stats.total_meetings}</p>
            </div>
            <div className="w-12 h-12 bg-primary-500/20 rounded-xl flex items-center justify-center">
              <svg className="w-6 h-6 text-primary-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
              </svg>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-slate-400 text-sm">Upcoming Meetings</p>
              <p className="text-3xl font-bold text-white mt-1">{stats.upcoming_meetings}</p>
            </div>
            <div className="w-12 h-12 bg-green-500/20 rounded-xl flex items-center justify-center">
              <svg className="w-6 h-6 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-slate-400 text-sm">Calendar Connected</p>
              <p className="text-xl font-bold text-white mt-1">
                {user.google_connected ? 'Yes' : 'Not connected'}
              </p>
            </div>
            <div className="w-12 h-12 bg-secondary-500/20 rounded-xl flex items-center justify-center">
              <svg className="w-6 h-6 text-secondary-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
              </svg>
            </div>
          </div>
        </div>
      </div>

      {/* Quick Actions */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-8">
        <div className="card bg-gradient-to-br from-primary-600/20 to-secondary-600/20 border-primary-500/30">
          <h3 className="text-xl font-semibold mb-2">Start Instant Meeting</h3>
          <p className="text-slate-400 mb-4">Create and join a meeting right now</p>
          <Link 
            href={`/meeting/${Date.now().toString(36)}`}
            className="btn btn-primary inline-flex items-center"
          >
            <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
            </svg>
            New Meeting
          </Link>
        </div>

        <div className="card">
          <h3 className="text-xl font-semibold mb-2">Schedule a Meeting</h3>
          <p className="text-slate-400 mb-4">Plan a meeting for later and invite participants</p>
          <Link href="/admin/meetings/new" className="btn btn-outline inline-flex items-center">
            <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
            </svg>
            Schedule Meeting
          </Link>
        </div>
      </div>

      {/* Recent Meetings */}
      <div className="card">
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-xl font-semibold">Recent Meetings</h2>
          <Link href="/admin/meetings" className="text-primary-400 hover:text-primary-300 text-sm font-medium">
            View all →
          </Link>
        </div>

        {loadingData ? (
          <div className="text-center py-8">
            <div className="animate-spin rounded-full h-8 w-8 border-t-2 border-b-2 border-primary-500 mx-auto"></div>
          </div>
        ) : meetings.length === 0 ? (
          <div className="text-center py-8">
            <svg className="w-12 h-12 mx-auto text-slate-600 mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
            </svg>
            <p className="text-slate-500">No meetings yet</p>
            <p className="text-slate-600 text-sm mt-1">Create your first meeting to get started</p>
          </div>
        ) : (
          <div className="space-y-3">
            {meetings.slice(0, 5).map(meeting => (
              <div 
                key={meeting.id} 
                className="flex items-center justify-between p-4 bg-slate-700/30 rounded-lg hover:bg-slate-700/50 transition"
              >
                <div>
                  <h3 className="font-medium text-white">{meeting.title}</h3>
                  <p className="text-sm text-slate-400">
                    {new Date(meeting.scheduled_at).toLocaleString()}
                  </p>
                </div>
                <Link 
                  href={`/meeting/${meeting.room_name}`}
                  className="btn btn-primary btn-sm"
                >
                  Join
                </Link>
              </div>
            ))}
          </div>
        )}
      </div>
    </AdminLayout>
  )
}

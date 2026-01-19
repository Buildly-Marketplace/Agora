import { useEffect, useState } from 'react'
import { useRouter } from 'next/router'
import Link from 'next/link'
import { useAuth } from '../../_app'
import AdminLayout from '../../../components/AdminLayout'

interface Meeting {
  id: number
  title: string
  description: string
  room_name: string
  scheduled_at: string
  duration_minutes: number
  status: string
}

export default function MeetingsPage() {
  const { user, loading } = useAuth()
  const router = useRouter()
  const [meetings, setMeetings] = useState<Meeting[]>([])
  const [loadingData, setLoadingData] = useState(true)
  const [filter, setFilter] = useState<'all' | 'upcoming' | 'past'>('all')

  useEffect(() => {
    if (!loading && !user) {
      router.push('/login')
    }
  }, [user, loading, router])

  useEffect(() => {
    const fetchMeetings = async () => {
      try {
        const res = await fetch('/api/meetings')
        const data = await res.json()
        setMeetings(data.meetings || [])
      } catch (error) {
        console.error('Failed to fetch meetings:', error)
      } finally {
        setLoadingData(false)
      }
    }

    if (user) {
      fetchMeetings()
    }
  }, [user])

  const deleteMeeting = async (id: number) => {
    if (!confirm('Are you sure you want to delete this meeting?')) return

    try {
      await fetch(`/api/meetings/${id}`, { method: 'DELETE' })
      setMeetings(meetings.filter(m => m.id !== id))
    } catch (error) {
      console.error('Failed to delete meeting:', error)
    }
  }

  const filteredMeetings = meetings.filter(meeting => {
    const meetingDate = new Date(meeting.scheduled_at)
    const now = new Date()
    
    if (filter === 'upcoming') return meetingDate > now
    if (filter === 'past') return meetingDate <= now
    return true
  })

  if (loading || !user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-900">
        <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-primary-500"></div>
      </div>
    )
  }

  return (
    <AdminLayout title="Meetings">
      {/* Header */}
      <div className="flex items-center justify-between mb-8">
        <div className="flex items-center space-x-4">
          <button
            onClick={() => setFilter('all')}
            className={`px-4 py-2 rounded-lg transition ${
              filter === 'all' 
                ? 'bg-primary-500 text-white' 
                : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
            }`}
          >
            All
          </button>
          <button
            onClick={() => setFilter('upcoming')}
            className={`px-4 py-2 rounded-lg transition ${
              filter === 'upcoming' 
                ? 'bg-primary-500 text-white' 
                : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
            }`}
          >
            Upcoming
          </button>
          <button
            onClick={() => setFilter('past')}
            className={`px-4 py-2 rounded-lg transition ${
              filter === 'past' 
                ? 'bg-primary-500 text-white' 
                : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
            }`}
          >
            Past
          </button>
        </div>

        <Link href="/admin/meetings/new" className="btn btn-primary">
          <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          Schedule Meeting
        </Link>
      </div>

      {/* Meetings List */}
      {loadingData ? (
        <div className="text-center py-16">
          <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-primary-500 mx-auto"></div>
        </div>
      ) : filteredMeetings.length === 0 ? (
        <div className="card text-center py-16">
          <svg className="w-16 h-16 mx-auto text-slate-600 mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
          </svg>
          <h3 className="text-xl font-semibold mb-2">No meetings found</h3>
          <p className="text-slate-400 mb-6">
            {filter === 'all' 
              ? 'Create your first meeting to get started'
              : filter === 'upcoming'
              ? 'No upcoming meetings scheduled'
              : 'No past meetings yet'
            }
          </p>
          <Link href="/admin/meetings/new" className="btn btn-primary inline-flex">
            Schedule a Meeting
          </Link>
        </div>
      ) : (
        <div className="space-y-4">
          {filteredMeetings.map(meeting => {
            const meetingDate = new Date(meeting.scheduled_at)
            const isPast = meetingDate <= new Date()

            return (
              <div 
                key={meeting.id} 
                className={`card hover:border-slate-600 transition ${isPast ? 'opacity-60' : ''}`}
              >
                <div className="flex items-start justify-between">
                  <div className="flex-1">
                    <div className="flex items-center space-x-3 mb-2">
                      <h3 className="text-lg font-semibold text-white">{meeting.title}</h3>
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                        isPast 
                          ? 'bg-slate-700 text-slate-400' 
                          : 'bg-green-500/20 text-green-400'
                      }`}>
                        {isPast ? 'Ended' : 'Scheduled'}
                      </span>
                    </div>
                    {meeting.description && (
                      <p className="text-slate-400 text-sm mb-3">{meeting.description}</p>
                    )}
                    <div className="flex items-center space-x-6 text-sm text-slate-400">
                      <div className="flex items-center space-x-2">
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
                        </svg>
                        <span>{meetingDate.toLocaleDateString()}</span>
                      </div>
                      <div className="flex items-center space-x-2">
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                        <span>{meetingDate.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                      </div>
                      <div className="flex items-center space-x-2">
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                        </svg>
                        <span>{meeting.duration_minutes} min</span>
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center space-x-2">
                    {!isPast && (
                      <Link 
                        href={`/meeting/${meeting.room_name}`}
                        className="btn btn-primary"
                      >
                        Join
                      </Link>
                    )}
                    <button
                      onClick={() => deleteMeeting(meeting.id)}
                      className="p-2 text-slate-400 hover:text-red-400 transition"
                      title="Delete meeting"
                    >
                      <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                      </svg>
                    </button>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </AdminLayout>
  )
}

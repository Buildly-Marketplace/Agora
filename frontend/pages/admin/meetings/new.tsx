import { useState } from 'react'
import { useRouter } from 'next/router'
import { useAuth } from '../../_app'
import AdminLayout from '../../../components/AdminLayout'

export default function NewMeetingPage() {
  const { user, loading } = useAuth()
  const router = useRouter()
  const [formData, setFormData] = useState({
    title: '',
    description: '',
    scheduled_at: '',
    scheduled_time: '',
    duration_minutes: 60,
    participants: ''
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [syncToCalendar, setSyncToCalendar] = useState(false)

  if (loading || !user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-900">
        <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-primary-500"></div>
      </div>
    )
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setSaving(true)

    try {
      // Combine date and time
      const scheduledAt = new Date(`${formData.scheduled_at}T${formData.scheduled_time}`)

      const res = await fetch('/api/meetings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: formData.title,
          description: formData.description,
          scheduled_at: scheduledAt.toISOString(),
          duration_minutes: formData.duration_minutes,
          participants: formData.participants.split(',').map(p => p.trim()).filter(Boolean),
          sync_to_calendar: syncToCalendar
        })
      })

      const data = await res.json()

      if (!res.ok) {
        throw new Error(data.error || 'Failed to create meeting')
      }

      router.push('/admin/meetings')
    } catch (err: any) {
      setError(err.message || 'Failed to create meeting')
    } finally {
      setSaving(false)
    }
  }

  // Get minimum date (today)
  const today = new Date().toISOString().split('T')[0]

  return (
    <AdminLayout title="Schedule Meeting">
      <div className="max-w-2xl">
        <div className="card">
          <h2 className="text-xl font-semibold mb-6">Create New Meeting</h2>

          {error && (
            <div className="bg-red-500/10 border border-red-500/50 text-red-400 px-4 py-3 rounded-lg mb-6">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-6">
            <div>
              <label htmlFor="title" className="block text-sm font-medium text-slate-300 mb-1">
                Meeting Title *
              </label>
              <input
                id="title"
                type="text"
                value={formData.title}
                onChange={(e) => setFormData({ ...formData, title: e.target.value })}
                className="input"
                placeholder="Weekly Team Standup"
                required
              />
            </div>

            <div>
              <label htmlFor="description" className="block text-sm font-medium text-slate-300 mb-1">
                Description
              </label>
              <textarea
                id="description"
                value={formData.description}
                onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                className="input min-h-[100px]"
                placeholder="Meeting agenda and notes..."
              />
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label htmlFor="date" className="block text-sm font-medium text-slate-300 mb-1">
                  Date *
                </label>
                <input
                  id="date"
                  type="date"
                  value={formData.scheduled_at}
                  onChange={(e) => setFormData({ ...formData, scheduled_at: e.target.value })}
                  className="input"
                  min={today}
                  required
                />
              </div>
              <div>
                <label htmlFor="time" className="block text-sm font-medium text-slate-300 mb-1">
                  Time *
                </label>
                <input
                  id="time"
                  type="time"
                  value={formData.scheduled_time}
                  onChange={(e) => setFormData({ ...formData, scheduled_time: e.target.value })}
                  className="input"
                  required
                />
              </div>
            </div>

            <div>
              <label htmlFor="duration" className="block text-sm font-medium text-slate-300 mb-1">
                Duration
              </label>
              <select
                id="duration"
                value={formData.duration_minutes}
                onChange={(e) => setFormData({ ...formData, duration_minutes: parseInt(e.target.value) })}
                className="input"
              >
                <option value={15}>15 minutes</option>
                <option value={30}>30 minutes</option>
                <option value={45}>45 minutes</option>
                <option value={60}>1 hour</option>
                <option value={90}>1.5 hours</option>
                <option value={120}>2 hours</option>
              </select>
            </div>

            <div>
              <label htmlFor="participants" className="block text-sm font-medium text-slate-300 mb-1">
                Invite Participants
              </label>
              <input
                id="participants"
                type="text"
                value={formData.participants}
                onChange={(e) => setFormData({ ...formData, participants: e.target.value })}
                className="input"
                placeholder="email1@example.com, email2@example.com"
              />
              <p className="text-xs text-slate-500 mt-1">
                Separate multiple emails with commas
              </p>
            </div>

            {user.google_connected && (
              <div className="flex items-center space-x-3 p-4 bg-slate-700/30 rounded-lg">
                <input
                  id="syncCalendar"
                  type="checkbox"
                  checked={syncToCalendar}
                  onChange={(e) => setSyncToCalendar(e.target.checked)}
                  className="w-4 h-4 text-primary-500 bg-slate-700 border-slate-600 rounded focus:ring-primary-500"
                />
                <label htmlFor="syncCalendar" className="text-sm text-slate-300">
                  Add to Google Calendar
                </label>
              </div>
            )}

            <div className="flex items-center justify-end space-x-4 pt-4 border-t border-slate-700">
              <button
                type="button"
                onClick={() => router.back()}
                className="btn btn-outline"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="btn btn-primary"
              >
                {saving ? (
                  <span className="flex items-center">
                    <svg className="animate-spin -ml-1 mr-3 h-5 w-5 text-white" fill="none" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                    </svg>
                    Creating...
                  </span>
                ) : (
                  'Create Meeting'
                )}
              </button>
            </div>
          </form>
        </div>
      </div>
    </AdminLayout>
  )
}

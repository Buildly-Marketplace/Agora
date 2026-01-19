import { useState, useEffect } from 'react'
import { useRouter } from 'next/router'
import { useAuth } from '../_app'
import AdminLayout from '../../components/AdminLayout'

export default function SettingsPage() {
  const { user, loading, refreshUser } = useAuth()
  const router = useRouter()
  const [formData, setFormData] = useState({
    email: '',
    current_password: '',
    new_password: '',
    confirm_password: ''
  })
  const [saving, setSaving] = useState(false)
  const [success, setSuccess] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    if (!loading && !user) {
      router.push('/login')
    }
  }, [user, loading, router])

  useEffect(() => {
    if (user) {
      setFormData(prev => ({ ...prev, email: user.email }))
    }
  }, [user])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setSuccess('')

    if (formData.new_password && formData.new_password !== formData.confirm_password) {
      setError('New passwords do not match')
      return
    }

    setSaving(true)

    try {
      const res = await fetch('/api/user/settings', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: formData.email,
          current_password: formData.current_password || undefined,
          new_password: formData.new_password || undefined
        })
      })

      const data = await res.json()

      if (!res.ok) {
        throw new Error(data.error || 'Failed to update settings')
      }

      setSuccess('Settings updated successfully')
      setFormData(prev => ({ ...prev, current_password: '', new_password: '', confirm_password: '' }))
      await refreshUser()
    } catch (err: any) {
      setError(err.message || 'Failed to update settings')
    } finally {
      setSaving(false)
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
    <AdminLayout title="Settings">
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

        {/* Account Settings */}
        <div className="card">
          <h2 className="text-xl font-semibold mb-6">Account Settings</h2>

          <form onSubmit={handleSubmit} className="space-y-6">
            <div>
              <label htmlFor="email" className="block text-sm font-medium text-slate-300 mb-1">
                Email Address
              </label>
              <input
                id="email"
                type="email"
                value={formData.email}
                onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                className="input"
                required
              />
            </div>

            <div className="border-t border-slate-700 pt-6">
              <h3 className="text-lg font-medium text-white mb-4">Change Password</h3>
              
              <div className="space-y-4">
                <div>
                  <label htmlFor="current_password" className="block text-sm font-medium text-slate-300 mb-1">
                    Current Password
                  </label>
                  <input
                    id="current_password"
                    type="password"
                    value={formData.current_password}
                    onChange={(e) => setFormData({ ...formData, current_password: e.target.value })}
                    className="input"
                    placeholder="Leave blank to keep current"
                  />
                </div>

                <div>
                  <label htmlFor="new_password" className="block text-sm font-medium text-slate-300 mb-1">
                    New Password
                  </label>
                  <input
                    id="new_password"
                    type="password"
                    value={formData.new_password}
                    onChange={(e) => setFormData({ ...formData, new_password: e.target.value })}
                    className="input"
                    placeholder="Leave blank to keep current"
                    minLength={6}
                  />
                </div>

                <div>
                  <label htmlFor="confirm_password" className="block text-sm font-medium text-slate-300 mb-1">
                    Confirm New Password
                  </label>
                  <input
                    id="confirm_password"
                    type="password"
                    value={formData.confirm_password}
                    onChange={(e) => setFormData({ ...formData, confirm_password: e.target.value })}
                    className="input"
                    placeholder="Leave blank to keep current"
                  />
                </div>
              </div>
            </div>

            <div className="pt-4 border-t border-slate-700">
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
                    Saving...
                  </span>
                ) : (
                  'Save Changes'
                )}
              </button>
            </div>
          </form>
        </div>

        {/* Organization Info */}
        <div className="card mt-6">
          <h2 className="text-xl font-semibold mb-4">Organization</h2>
          <div className="space-y-3">
            <div className="flex justify-between items-center py-2 border-b border-slate-700">
              <span className="text-slate-400">Organization Name</span>
              <span className="text-white">{user.org_name || 'Buildly'}</span>
            </div>
            <div className="flex justify-between items-center py-2 border-b border-slate-700">
              <span className="text-slate-400">Your Role</span>
              <span className="text-white capitalize">{user.role}</span>
            </div>
            <div className="flex justify-between items-center py-2">
              <span className="text-slate-400">Account Created</span>
              <span className="text-white">
                {user.created_at ? new Date(user.created_at).toLocaleDateString() : 'N/A'}
              </span>
            </div>
          </div>
        </div>

        {/* Danger Zone */}
        <div className="card mt-6 border-red-500/30">
          <h2 className="text-xl font-semibold text-red-400 mb-4">Danger Zone</h2>
          <p className="text-slate-400 mb-4">
            Once you delete your account, there is no going back. Please be certain.
          </p>
          <button
            onClick={() => alert('Account deletion is disabled in demo mode')}
            className="btn bg-red-500/10 text-red-400 border border-red-500/50 hover:bg-red-500/20"
          >
            Delete Account
          </button>
        </div>
      </div>
    </AdminLayout>
  )
}

import { useState, useEffect } from 'react'
import { useRouter } from 'next/router'
import { useAuth } from '../_app'
import AdminLayout from '../../components/AdminLayout'

export default function BrandingPage() {
  const { user, organization, loading, refreshUser } = useAuth()
  const router = useRouter()
  const [formData, setFormData] = useState({
    brand_name: '',
    logo_url: '',
    primary_color: '#6366f1',
    secondary_color: '#8b5cf6',
    accent_color: '#06b6d4'
  })
  const [saving, setSaving] = useState(false)
  const [success, setSuccess] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!loading && !user) {
      router.push('/login')
    }
  }, [user, loading, router])

  useEffect(() => {
    if (organization) {
      setFormData({
        brand_name: organization.brand_name || '',
        logo_url: organization.logo_url || '',
        primary_color: organization.primary_color || '#6366f1',
        secondary_color: organization.secondary_color || '#8b5cf6',
        accent_color: organization.accent_color || '#06b6d4'
      })
    }
  }, [organization])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setSuccess(false)
    setSaving(true)

    try {
      const res = await fetch('/api/branding', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(formData)
      })

      const data = await res.json()

      if (!res.ok) {
        throw new Error(data.error || 'Failed to update branding')
      }

      setSuccess(true)
      await refreshUser()
      
      setTimeout(() => setSuccess(false), 3000)
    } catch (err: any) {
      setError(err.message || 'Failed to update branding')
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
    <AdminLayout title="Branding">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        {/* Settings */}
        <div className="card">
          <h2 className="text-xl font-semibold mb-6">Brand Settings</h2>

          {error && (
            <div className="bg-red-500/10 border border-red-500/50 text-red-400 px-4 py-3 rounded-lg mb-6">
              {error}
            </div>
          )}

          {success && (
            <div className="bg-green-500/10 border border-green-500/50 text-green-400 px-4 py-3 rounded-lg mb-6">
              Branding updated successfully!
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-6">
            <div>
              <label htmlFor="brand_name" className="block text-sm font-medium text-slate-300 mb-1">
                Brand Name
              </label>
              <input
                id="brand_name"
                type="text"
                value={formData.brand_name}
                onChange={(e) => setFormData({ ...formData, brand_name: e.target.value })}
                className="input"
                placeholder="Your Company Name"
              />
              <p className="text-xs text-slate-500 mt-1">
                This will appear in the meeting header and sidebar
              </p>
            </div>

            <div>
              <label htmlFor="logo_url" className="block text-sm font-medium text-slate-300 mb-1">
                Logo URL
              </label>
              <input
                id="logo_url"
                type="url"
                value={formData.logo_url}
                onChange={(e) => setFormData({ ...formData, logo_url: e.target.value })}
                className="input"
                placeholder="https://example.com/logo.png"
              />
              <p className="text-xs text-slate-500 mt-1">
                Recommended: Square image, at least 128x128 pixels
              </p>
            </div>

            <div className="grid grid-cols-3 gap-4">
              <div>
                <label htmlFor="primary_color" className="block text-sm font-medium text-slate-300 mb-1">
                  Primary Color
                </label>
                <div className="flex items-center space-x-2">
                  <input
                    id="primary_color"
                    type="color"
                    value={formData.primary_color}
                    onChange={(e) => setFormData({ ...formData, primary_color: e.target.value })}
                    className="w-10 h-10 rounded cursor-pointer border-0"
                  />
                  <input
                    type="text"
                    value={formData.primary_color}
                    onChange={(e) => setFormData({ ...formData, primary_color: e.target.value })}
                    className="input flex-1"
                    placeholder="#6366f1"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="secondary_color" className="block text-sm font-medium text-slate-300 mb-1">
                  Secondary Color
                </label>
                <div className="flex items-center space-x-2">
                  <input
                    id="secondary_color"
                    type="color"
                    value={formData.secondary_color}
                    onChange={(e) => setFormData({ ...formData, secondary_color: e.target.value })}
                    className="w-10 h-10 rounded cursor-pointer border-0"
                  />
                  <input
                    type="text"
                    value={formData.secondary_color}
                    onChange={(e) => setFormData({ ...formData, secondary_color: e.target.value })}
                    className="input flex-1"
                    placeholder="#8b5cf6"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="accent_color" className="block text-sm font-medium text-slate-300 mb-1">
                  Accent Color
                </label>
                <div className="flex items-center space-x-2">
                  <input
                    id="accent_color"
                    type="color"
                    value={formData.accent_color}
                    onChange={(e) => setFormData({ ...formData, accent_color: e.target.value })}
                    className="w-10 h-10 rounded cursor-pointer border-0"
                  />
                  <input
                    type="text"
                    value={formData.accent_color}
                    onChange={(e) => setFormData({ ...formData, accent_color: e.target.value })}
                    className="input flex-1"
                    placeholder="#06b6d4"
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

        {/* Preview */}
        <div className="card">
          <h2 className="text-xl font-semibold mb-6">Preview</h2>
          
          {/* Meeting Header Preview */}
          <div className="rounded-lg overflow-hidden border border-slate-600">
            <div 
              className="h-14 flex items-center px-4"
              style={{ backgroundColor: formData.primary_color + '20' }}
            >
              <div className="flex items-center space-x-3">
                <div 
                  className="w-8 h-8 rounded-lg flex items-center justify-center text-white font-bold text-sm"
                  style={{ backgroundColor: formData.primary_color }}
                >
                  {formData.brand_name?.[0] || 'B'}
                </div>
                <div>
                  <h3 className="text-white font-medium text-sm">
                    {formData.brand_name || 'Your Brand'} Meeting
                  </h3>
                  <p className="text-slate-400 text-xs">Room: demo-meeting</p>
                </div>
              </div>
            </div>
            <div className="h-48 bg-slate-900 flex items-center justify-center">
              <p className="text-slate-500 text-sm">Video Conference Area</p>
            </div>
          </div>

          {/* Button Preview */}
          <div className="mt-6">
            <h3 className="text-sm font-medium text-slate-400 mb-3">Button Styles</h3>
            <div className="flex items-center space-x-3">
              <button 
                className="px-4 py-2 rounded-lg text-white font-medium transition"
                style={{ backgroundColor: formData.primary_color }}
              >
                Primary
              </button>
              <button 
                className="px-4 py-2 rounded-lg text-white font-medium transition"
                style={{ backgroundColor: formData.secondary_color }}
              >
                Secondary
              </button>
              <button 
                className="px-4 py-2 rounded-lg text-white font-medium transition"
                style={{ backgroundColor: formData.accent_color }}
              >
                Accent
              </button>
            </div>
          </div>

          {/* Sidebar Preview */}
          <div className="mt-6">
            <h3 className="text-sm font-medium text-slate-400 mb-3">Sidebar Preview</h3>
            <div className="w-48 bg-slate-800 rounded-lg overflow-hidden border border-slate-700">
              <div className="h-12 flex items-center px-4 border-b border-slate-700">
                <div className="flex items-center space-x-2">
                  <div 
                    className="w-7 h-7 rounded flex items-center justify-center text-white font-bold text-xs"
                    style={{ backgroundColor: formData.primary_color }}
                  >
                    {formData.brand_name?.[0] || 'B'}
                  </div>
                  <span className="text-sm font-medium text-white">
                    {formData.brand_name || 'Brand'}
                  </span>
                </div>
              </div>
              <div className="p-2 space-y-1">
                <div 
                  className="px-3 py-2 rounded text-sm"
                  style={{ 
                    backgroundColor: formData.primary_color + '30',
                    color: formData.primary_color
                  }}
                >
                  Dashboard
                </div>
                <div className="px-3 py-2 rounded text-sm text-slate-400">
                  Meetings
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </AdminLayout>
  )
}

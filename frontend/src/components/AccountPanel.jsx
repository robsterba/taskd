import { useState } from 'react'
import { apiFetch } from '../utils/api'

// Self-service account settings for the signed-in user: change your
// own password. (API tokens live in the TokensPanel below this.)
export default function AccountPanel() {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)
  const [saving, setSaving] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError(null)
    setNotice(null)
    if (next !== confirm) {
      setError('New passwords do not match')
      return
    }
    setSaving(true)
    try {
      const res = await apiFetch('/api/v1/auth/change-password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ current_password: current, new_password: next })
      })
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data.detail || 'Could not change password')
      }
      setNotice('Password changed')
      setCurrent('')
      setNext('')
      setConfirm('')
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="settings-group">
      <label>Change password</label>
      <form className="account-form" onSubmit={handleSubmit}>
        <input
          type="password"
          value={current}
          placeholder="Current password"
          onChange={(e) => setCurrent(e.target.value)}
          aria-label="Current password"
          autoComplete="current-password"
        />
        <input
          type="password"
          value={next}
          placeholder="New password (8+ characters)"
          onChange={(e) => setNext(e.target.value)}
          aria-label="New password"
          autoComplete="new-password"
        />
        <input
          type="password"
          value={confirm}
          placeholder="Confirm new password"
          onChange={(e) => setConfirm(e.target.value)}
          aria-label="Confirm new password"
          autoComplete="new-password"
        />
        <button type="submit" disabled={saving || !current || !next}>
          {saving ? 'Saving…' : 'Update password'}
        </button>
      </form>
      {error && <p className="settings-error">{error}</p>}
      {notice && <p className="settings-notice">{notice}</p>}
    </div>
  )
}

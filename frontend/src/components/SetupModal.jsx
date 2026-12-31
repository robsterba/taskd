import { useState } from 'react'
import { apiFetch } from '../utils/api'
import './SetupModal.css'

// First-run account creation, shown from the header while the server
// still runs in legacy anonymous mode. The created account becomes the
// administrator and adopts all existing data.
export default function SetupModal({ onClose, onSuccess }) {
  const [username, setUsername] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!username.trim() || !password) return
    if (password !== confirm) {
      setError('Passwords do not match')
      return
    }
    setSaving(true)
    setError(null)
    try {
      const res = await apiFetch('/api/v1/auth/bootstrap', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: username.trim(),
          password,
          display_name: displayName.trim() || null
        })
      })
      if (res.ok) {
        onSuccess()
      } else if (res.status === 409) {
        setError('Setup was already completed elsewhere. Reload the page.')
      } else {
        const data = await res.json().catch(() => ({}))
        setError(data.detail || 'Could not create the account')
      }
    } catch {
      setError('Could not reach taskd')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="setup-overlay">
      <form className="setup-card card" onSubmit={handleSubmit}>
        <h2>Enable accounts</h2>
        <p className="setup-hint">
          taskd is running in single-user mode. Create the first account
          to turn on sign-in: it becomes the administrator and takes over
          the existing tasks, outcomes, and integrations. You can then
          invite family members from Settings.
        </p>
        <input
          type="text"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          placeholder="Username"
          aria-label="Username"
          autoFocus
        />
        <input
          type="text"
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          placeholder="Display name (optional)"
          aria-label="Display name"
        />
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Password (8+ characters)"
          aria-label="Password"
          autoComplete="new-password"
        />
        <input
          type="password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          placeholder="Confirm password"
          aria-label="Confirm password"
          autoComplete="new-password"
        />
        {error && <div className="setup-error">{error}</div>}
        <div className="setup-actions">
          <button type="button" className="btn" onClick={onClose} disabled={saving}>
            Not now
          </button>
          <button
            className="btn btn-primary setup-save"
            type="submit"
            disabled={saving || !username.trim() || !password}
          >
            {saving ? 'Creating…' : 'Create account'}
          </button>
        </div>
      </form>
    </div>
  )
}

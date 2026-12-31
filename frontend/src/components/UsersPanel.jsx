import { useState, useEffect } from 'react'
import { apiFetch } from '../utils/api'

// Admin-only user management: create accounts, reset passwords,
// promote/demote admins, deactivate users.
export default function UsersPanel({ currentUser }) {
  const [users, setUsers] = useState([])
  const [username, setUsername] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [isAdmin, setIsAdmin] = useState(false)
  const [error, setError] = useState(null)
  const [notice, setNotice] = useState(null)
  const [loading, setLoading] = useState(true)

  const loadUsers = async () => {
    try {
      const res = await apiFetch('/api/v1/auth/users')
      if (!res.ok) throw new Error()
      const data = await res.json()
      setUsers(data.users || [])
    } catch {
      setError('Could not load users')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { loadUsers() }, [])

  const clearFeedback = () => { setError(null); setNotice(null) }

  const createUser = async (e) => {
    e.preventDefault()
    if (!username.trim() || !password) return
    clearFeedback()
    try {
      const res = await apiFetch('/api/v1/auth/users', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: username.trim(),
          password,
          display_name: displayName.trim() || null,
          is_admin: isAdmin
        })
      })
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data.detail || 'Could not create user')
      }
      setUsername('')
      setDisplayName('')
      setPassword('')
      setIsAdmin(false)
      setNotice(`User '${username.trim()}' created`)
      loadUsers()
    } catch (err) {
      setError(err.message)
    }
  }

  const patchUser = async (user, patch, successMessage) => {
    clearFeedback()
    try {
      const res = await apiFetch(`/api/v1/auth/users/${user.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(patch)
      })
      if (!res.ok) {
        const data = await res.json().catch(() => ({}))
        throw new Error(data.detail || 'Update failed')
      }
      setNotice(successMessage)
      loadUsers()
    } catch (err) {
      setError(err.message)
    }
  }

  const resetPassword = (user) => {
    const next = window.prompt(`New password for '${user.username}' (8+ characters):`)
    if (!next) return
    if (next.length < 8) {
      setError('Password must be at least 8 characters')
      return
    }
    patchUser(user, { password: next }, `Password reset for '${user.username}'`)
  }

  return (
    <div className="settings-group">
      <label>Users</label>

      {users.map(user => (
        <div key={user.id} className="user-row">
          <div className="user-id">
            <span className="user-name">
              {user.username}
              {user.display_name && (
                <span className="user-display"> ({user.display_name})</span>
              )}
            </span>
            <span className="user-flags">
              {user.is_admin && <span className="user-flag admin">admin</span>}
              {!user.is_active && <span className="user-flag inactive">deactivated</span>}
              {currentUser && user.id === currentUser.id && (
                <span className="user-flag self">you</span>
              )}
            </span>
          </div>
          <div className="user-actions">
            <button type="button" onClick={() => resetPassword(user)}>Reset password</button>
            <button
              type="button"
              onClick={() =>
                patchUser(
                  user,
                  { is_admin: !user.is_admin },
                  `'${user.username}' ${user.is_admin ? 'demoted' : 'promoted to admin'}`
                )
              }
            >
              {user.is_admin ? 'Demote' : 'Make admin'}
            </button>
            <button
              type="button"
              className={user.is_active ? 'user-deactivate' : 'user-activate'}
              onClick={() =>
                patchUser(
                  user,
                  { is_active: !user.is_active },
                  `'${user.username}' ${user.is_active ? 'deactivated' : 'reactivated'}`
                )
              }
            >
              {user.is_active ? 'Deactivate' : 'Reactivate'}
            </button>
          </div>
        </div>
      ))}
      {users.length === 0 && !loading && (
        <p className="settings-hint">No users found.</p>
      )}

      <form className="user-create" onSubmit={createUser}>
        <input
          type="text"
          value={username}
          placeholder="Username"
          onChange={(e) => setUsername(e.target.value)}
          aria-label="New user's username"
        />
        <input
          type="text"
          value={displayName}
          placeholder="Display name (optional)"
          onChange={(e) => setDisplayName(e.target.value)}
          aria-label="New user's display name"
        />
        <input
          type="password"
          value={password}
          placeholder="Password (8+ chars)"
          onChange={(e) => setPassword(e.target.value)}
          aria-label="New user's password"
          autoComplete="new-password"
        />
        <label className="settings-checkbox">
          <input
            type="checkbox"
            checked={isAdmin}
            onChange={(e) => setIsAdmin(e.target.checked)}
          />
          Admin
        </label>
        <button type="submit" disabled={!username.trim() || !password}>
          Add user
        </button>
      </form>

      {error && <p className="settings-error">{error}</p>}
      {notice && <p className="settings-notice">{notice}</p>}
      <p className="settings-hint">
        Deactivated users keep their tasks but cannot sign in. Their
        sessions and API tokens stop working immediately.
      </p>
    </div>
  )
}
